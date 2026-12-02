"""Serve the dashboard and stream public run events over a WebSocket."""

import asyncio
import logging
import os
import json
import secrets
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

# Accept the key under common names, and tolerate stray quotes or spaces from a dashboard paste.
for _name in ("HARNESS_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "HARNESS_BASE_URL", "HARNESS_MODEL"):
    if os.getenv(_name) is not None:
        os.environ[_name] = os.environ[_name].strip().strip('"').strip("'")
if not os.getenv("HARNESS_API_KEY") and os.getenv("OPENAI_API_KEY"):
    os.environ["HARNESS_API_KEY"] = os.environ["OPENAI_API_KEY"]
    os.environ.setdefault("HARNESS_BASE_URL", "https://api.openai.com/v1")
    os.environ.setdefault("HARNESS_MODEL", "gpt-4.1-mini")

from games import forge as game_forge

from games.registry import DEFAULT_GAME, DEFAULT_SEED, GAMES, make_game
from games.quest import Blueprint, DEFAULT_QUEST, Quest, shortest
from games.wordle import WORDS, Wordle
from dashboard.workspace import Workspace, evaluate, weighted_move
from dashboard.telemetry import envelope, trial_evidence
from dashboard import agents
from harness.agent_loop import play
from harness.memory import NOTES, Memory
from harness.events import Events


class WorkspaceEvents(Events):
    run_id = None

    def emit(self, kind, **payload):
        event = super().emit(kind, run_id=payload.pop("run_id", self.run_id), **envelope(kind), **payload)
        if kind == "RUN_START":
            self.reported_error = False
            self.say("Player", "Run started. I’ll play through the verified tools.", event["id"])
        elif kind in {"ERROR", "VERIFY_FAIL"} and not self.reported_error:
            self.reported_error = True
            role = "Verifier" if kind == "VERIFY_FAIL" else "Guardrails"
            self.say(role, "Rejected the proposal. " + event.get("hint", ""), event["id"])
        elif kind == "RECOVERY":
            self.reported_error = False
            self.say("Coach", event["hint"], event["id"])
        return event

    reported_error = False

    def say(self, role, message, event_id):
        item = app.state.workspace.message(self.run_id, role, message, event_id)
        self.emit("CHAT_MESSAGE", message=item)


app = FastAPI(title="Drizzy Harness")
app.state.events = WorkspaceEvents()
app.state.runner = None
app.state.stop_run = None
app.state.notes_dir = Path(os.getenv("DRIZZY_NOTES_DIR", str(NOTES)))
app.state.workspace = Workspace(Path(os.getenv("DRIZZY_DATA_DIR", str(app.state.notes_dir.parent))) / "workspace.sqlite3")
app.state.active_id = None
app.state.data_dir = Path(os.getenv("DRIZZY_DATA_DIR", str(app.state.notes_dir.parent)))
app.state.forged = {meta["id"]: meta for meta in game_forge.load_forged(app.state.data_dir, GAMES)}
app.state.forge_jobs = {}
BUILT_IN = ("2048", "wordle", "line-four", "mine-survey", "quest")
ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "static"
LOG = logging.getLogger(__name__)


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    game: str = DEFAULT_GAME
    seed: int = DEFAULT_SEED
    inject_failure: bool = False
    player: Literal["lookahead", "model"] = "lookahead"
    delay: float = Field(0.055, ge=0, le=1)
    blueprint: Blueprint | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=800)
    event_id: int | None = Field(None, gt=0)
    ask_coach: bool = False


def private_answer():
    """Pick the live hidden word on the server, independent of any public seed."""
    return secrets.choice(WORDS)


def live_game(name, seed):
    if name == Wordle.game_id:
        return Wordle(answer=private_answer())
    return make_game(name, seed)


class RunStopped(Exception):
    """The user stopped the local game at a proposal boundary."""


PAGES = {"": "home.html", "play": "index.html", "forge": "forge.html", "games": "games.html",
         "runs": "runs.html", "learning": "learning.html", "harness": "harness.html",
         "replay": "replay.html", "arcade": "arcade.html"}


@app.get("/")
def home():
    return FileResponse(STATIC / "home.html")


@app.get("/{page}", include_in_schema=False)
def page(page: str):
    if page in PAGES and page:
        return FileResponse(STATIC / PAGES[page])
    if page in {"app.css", "app.js", "workspace.js", "pilot.png", "director.js", "demo.mp4"}:
        return FileResponse(STATIC / page)
    raise HTTPException(404, "Page unavailable")


@app.get("/replay")
def replay_view():
    return FileResponse(STATIC / "replay.html")


@app.get("/workspace.js")
def workspace_script():
    return FileResponse(STATIC / "workspace.js", media_type="text/javascript")


@app.get("/api/games")
def games():
    return {"games": list(GAMES), "default": DEFAULT_GAME, "seed": DEFAULT_SEED, "model": agents.configured(),
            "model_env": {name: bool(os.getenv(name)) for name in ("HARNESS_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY")}}


class ForgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=12, max_length=1200)
    remix_of: str | None = None


def game_source(game_id):
    if game_id in app.state.forged:
        path = app.state.data_dir / "forged" / f"{game_id}.py"
    else:
        module = GAMES[game_id].__module__.split(".")[-1]
        path = ROOT / "games" / f"{module}.py"
    return path.read_text(encoding="utf-8")


def game_card(game_id):
    meta = app.state.forged.get(game_id)
    skill = ROOT / "skills" / f"game-{game_id}" / "SKILL.md"
    text = skill.read_text(encoding="utf-8") if skill.exists() else ""
    body = text.split("---")[-1].strip()
    card = dict(id=game_id, forged=bool(meta), name=meta["name"] if meta else game_id,
                skill=body, lines=len(game_source(game_id).splitlines()),
                step_budget=getattr(GAMES[game_id], "step_budget", 200))
    if meta:
        card.update(prompt=meta["prompt"], created=meta["created"], model=meta["model"],
                    attempts=len(meta["attempts"]), remix_of=meta.get("remix_of"), playtest=meta["playtest"])
    return card


@app.get("/api/v1/games")
def game_library():
    """Every playable game: built-in adapters and games published by the forge."""
    return [game_card(game_id) for game_id in GAMES]


@app.get("/api/v1/games/{game_id}")
def game_detail(game_id: str):
    if game_id not in GAMES:
        raise HTTPException(404, "Unknown game")
    meta = app.state.forged.get(game_id, {})
    return {**game_card(game_id), "code": game_source(game_id), "attempt_log": meta.get("attempts", [])}


@app.get("/api/v1/games/{game_id}/fresh")
def fresh_game(game_id: str, seed: int = DEFAULT_SEED):
    """Public opening state of a brand-new instance, so a board can be shown before a run."""
    if game_id not in GAMES:
        raise HTTPException(404, "Unknown game")
    return {**live_game(game_id, seed).get_state(), "seed": seed}


def run_forge(job, request):
    def report(stage, status, detail=""):
        job["steps"].append(dict(stage=stage, status=status, detail=str(detail)[:700],
                                 at=round(time.time() - job["started"], 1)))

    remix = None
    if request.remix_of:
        remix = dict(id=request.remix_of, code=game_source(request.remix_of))
    try:
        meta = game_forge.forge(request.prompt, data_dir=app.state.data_dir, remix=remix, report=report)
        path = app.state.data_dir / "forged" / f"{meta['id']}.py"
        GAMES[meta["id"]] = game_forge.load_adapter(path, meta["id"])
        app.state.forged[meta["id"]] = meta
        job.update(status="published", game=meta["id"], name=meta["name"])
    except game_forge.ForgeError as error:
        job.update(status="failed", error=str(error))
    except Exception:
        LOG.exception("Forge failed")
        job.update(status="failed", error="The forge stopped unexpectedly. Nothing was published.")


@app.post("/api/v1/forge", status_code=202)
async def start_forge(request: ForgeRequest):
    """Ask the builder agent to write, check, playtest, and publish a new game."""
    if request.remix_of and request.remix_of not in GAMES:
        raise HTTPException(422, "Unknown game to remix")
    if sum(job["status"] == "running" for job in app.state.forge_jobs.values()) >= 2:
        raise HTTPException(409, "Two builds are already running. Try again shortly.")
    if len(app.state.forged) >= 60:
        raise HTTPException(409, "This workspace has reached its limit of forged games.")
    job_id = str(uuid4())
    job = dict(id=job_id, status="running", prompt=request.prompt, remix_of=request.remix_of,
               steps=[], started=time.time())
    app.state.forge_jobs[job_id] = job
    asyncio.create_task(asyncio.to_thread(run_forge, job, request))
    return {"id": job_id, "status": "running"}


@app.get("/api/v1/forge/{job_id}")
def forge_status(job_id: UUID):
    job = app.state.forge_jobs.get(str(job_id))
    if job is None:
        raise HTTPException(404, "Build unavailable")
    return job


@app.get("/api/v1/evidence")
def evidence():
    """Saved benchmark and pilot results, exactly as recorded."""
    def load(name):
        path = ROOT / "evals" / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    results = load("results.json")
    benchmark = None
    if results:
        benchmark = {side: dict(games=len(results[side]["runs"]),
                                average=sum(run["score"] for run in results[side]["runs"]) / len(results[side]["runs"]),
                                illegal=sum(run.get("illegal_moves", 0) for run in results[side]["runs"]),
                                scores=[run["score"] for run in results[side]["runs"]])
                     for side in ("bare", "harnessed")}
    return dict(benchmark=benchmark, pilot=load("pilot-summary.json"), fair=load("fair-results.json"),
                learning=load("learning-results.json"), pilot_games=load("pilot-games.json"), forge=game_forge.build_stats(app.state.data_dir),
                policies={game: app.state.workspace.policy(game) for game in GAMES},
                counts=dict(games=len(GAMES), forged=len(app.state.forged), runs=len(app.state.workspace.runs())))


def store_run(request, run_id, stop):
    app.state.events.run_id = run_id
    weight = app.state.workspace.policy(request.game)["weight"]

    live = None
    if request.player == "model" and not request.blueprint:
        live = agents.LivePlayer(agents.Brain(), app.state.events)

    def policy(state, moves, tools):
        if stop.is_set():
            raise RunStopped
        if live:
            return live(state, moves, tools)
        return weighted_move(state, moves, tools, weight)

    if live:
        policy.critique = live.critique

    workspace = app.state.workspace
    status = "finished"
    try:
        if request.game in app.state.forged:
            sys.settrace(game_forge.step_budget())
        if request.blueprint:
            with TemporaryDirectory() as notes:
                play(Quest(request.seed, request.blueprint), policy, events=app.state.events,
                     delay=request.delay, notes_dir=notes)
        else:
            play(live_game(request.game, request.seed), policy, events=app.state.events,
                 inject_failures=3 if request.inject_failure else 0, delay=request.delay,
                 notes_dir=app.state.notes_dir)
    except RunStopped:
        status = "stopped"
        app.state.events.emit("RUN_END", terminal=False, stopped_by_user=True)
    except game_forge.BudgetExceeded:
        sys.settrace(None)
        status = "failed"
        app.state.events.emit("ERROR", error_type="STEP_BUDGET", hint="The forged game exceeded its step budget and was stopped.")
        app.state.events.emit("RUN_END", terminal=False)
    except Exception:
        status = "failed"
        LOG.exception("Dashboard game failed")
        app.state.events.emit("ERROR", error_type="RUN_FAILED", hint="The game runner stopped unexpectedly.")
        app.state.events.emit("RUN_END", terminal=False)
    finally:
        sys.settrace(None)
    events = [event for event in app.state.events.history if event["type"] != "CHAT_MESSAGE"]
    end = next(event for event in reversed(events) if event["type"] == "RUN_END")
    if status == "finished" and not end.get("terminal"):
        status = "capped"
    workspace.message(run_id, "Player", f"Run {status}. Inspect the replay for the final state.", end["id"])
    if live and status in {"finished", "capped"}:
        try:
            memory = Memory.load(request.game, app.state.notes_dir)
            lesson = agents.write_lesson(live.brain, request.game, end, memory.note)
            if lesson:
                memory.add_lesson("Coach: " + lesson)
                saved = app.state.events.emit("LESSON_SAVED", hint="Saved for the next run: " + lesson)
                app.state.events.say("Coach · model", "Lesson saved for the next run: " + lesson, saved["id"])
        except Exception:
            LOG.exception("Lesson step failed")
    if status in {"finished", "capped"} and not request.blueprint and not live:
        reason, evidence = trial_evidence(events, injected_failure=request.inject_failure)
        app.state.events.emit("POLICY_TRIAL", hint=f"Testing a policy candidate after {reason}.",
                              related_ids=evidence)
        try:
            trial = evaluate(workspace, request.game, reason=reason, run_id=run_id, event_ids=evidence)
            if trial:
                outcome = "promoted" if trial["promoted"] else "rejected"
                seeds = "24 confirmation seeds" if trial.get("stage") == "confirm" else "the screening seeds"
                hint = f"Replay gate {outcome} policy candidate {trial['candidate']} on {seeds}."
            else:
                hint = "All policy candidates have been compared against the active policy."
            decision = app.state.events.emit("POLICY_DECISION", hint=hint, related_ids=evidence)
            app.state.events.say("Coach", hint, decision["id"])
        except Exception:
            LOG.exception("Replay gate failed")
            app.state.events.emit("POLICY_DECISION", hint="Replay trial failed. Active policy was retained.")
    events = [event for event in app.state.events.history if event["type"] != "CHAT_MESSAGE"]
    workspace.save_run(run_id, request.game, dict(
        id=run_id, game=request.game, seed=request.seed, status=status, events=events, weight=weight,
        blueprint=request.blueprint.model_dump() if request.blueprint else None,
    ))
    app.state.events.emit("WORKSPACE_READY", run_id=run_id)


@app.post("/api/runs", status_code=202)
@app.post("/api/v1/runs", status_code=202)
async def start_run(request: RunRequest):
    if request.game not in GAMES:
        raise HTTPException(422, "Unknown game")
    if app.state.runner and not app.state.runner.done():
        raise HTTPException(409, "A run is already active")
    if request.player == "model" and not agents.configured():
        raise HTTPException(503, "No model is configured on this server.")
    if request.blueprint:
        if request.game != "quest" or request.inject_failure:
            raise HTTPException(422, "Blueprints are for ordinary Quest runs.")
        blueprint = request.blueprint
        key = blueprint.rooms[blueprint.start].key
        if shortest(blueprint, blueprint.start, {key} if key else set(), blueprint.energy) is None:
            raise HTTPException(422, "No path reaches the exit with the available keys and energy.")
    run_id = str(uuid4())
    app.state.active_id = run_id
    app.state.stop_run = Event()
    app.state.runner = asyncio.create_task(asyncio.to_thread(store_run, request, run_id, app.state.stop_run))
    return {"status": "running", "id": run_id}


@app.get("/api/v1/runs")
def run_list():
    return app.state.workspace.runs()


def saved_run(run_id):
    run = app.state.workspace.run(str(run_id))
    if run is None:
        raise HTTPException(404, "Run unavailable")
    return run


@app.get("/api/v1/runs/{run_id}")
def run_detail(run_id: UUID):
    return saved_run(run_id)


@app.get("/api/v1/runs/{run_id}/messages")
def messages(run_id: UUID):
    if str(run_id) != app.state.active_id:
        saved_run(run_id)
    return app.state.workspace.conversation(str(run_id))


@app.post("/api/v1/runs/{run_id}/messages", status_code=201)
def add_message(run_id: UUID, request: ChatRequest):
    run = app.state.workspace.run(str(run_id))
    if run is None and str(run_id) != app.state.active_id:
        raise HTTPException(404, "Run unavailable")
    events = run["events"] if run else list(app.state.events.history)
    if request.event_id is not None and not any(event["id"] == request.event_id for event in events):
        raise HTTPException(422, "Event must belong to this run")
    if not request.message.strip():
        raise HTTPException(422, "Message cannot be blank")
    item = app.state.workspace.message(str(run_id), "Collaborator", request.message.strip(), request.event_id)
    if str(run_id) == app.state.events.run_id:
        app.state.events.emit("CHAT_MESSAGE", run_id=str(run_id), message=item)
    if request.ask_coach and agents.configured():
        Thread(target=coach_answer, args=(str(run_id), events, request.message.strip()), daemon=True).start()
    return item


def coach_answer(run_id, events, question):
    """The Coach answers a collaborator's question from this run's events."""
    try:
        thread = [f"{item['role']}: {item['message']}" for item in app.state.workspace.conversation(run_id)]
        text, event_id = agents.coach_reply(agents.Brain(), events, question, thread)
        item = app.state.workspace.message(run_id, "Coach · model", text, event_id)
        if run_id == app.state.events.run_id:
            app.state.events.emit("CHAT_MESSAGE", run_id=run_id, message=item)
    except Exception:
        LOG.exception("Coach reply failed")
        item = app.state.workspace.message(run_id, "Coach · model",
                                           "I could not reach the model just now, so I have no answer. Ask again in a moment.")
        if run_id == app.state.events.run_id:
            app.state.events.emit("CHAT_MESSAGE", run_id=run_id, message=item)


@app.get("/api/v1/policies/{game}")
def policy_status(game: str):
    if game not in GAMES:
        raise HTTPException(404, "Unknown game")
    return app.state.workspace.policy(game)


@app.post("/api/v1/policies/{game}/rollback")
async def rollback(game: str):
    policy = policy_status(game)
    if app.state.runner and not app.state.runner.done():
        raise HTTPException(409, "Wait for the active run to finish")
    if not policy.get("history"):
        raise HTTPException(409, "No earlier promoted policy")
    policy["weight"] = policy["history"].pop()
    policy["version"] += 1
    app.state.workspace.set_policy(game, policy)
    return policy


@app.get("/api/v1/blueprint")
def example_blueprint():
    return DEFAULT_QUEST


@app.post("/api/runs/stop", status_code=202)
async def stop_run():
    if not app.state.runner or app.state.runner.done():
        raise HTTPException(409, "No run is active")
    app.state.stop_run.set()
    return {"status": "stopping"}


@app.websocket("/ws")
@app.websocket("/api/v1/events")
async def websocket(socket: WebSocket):
    await socket.accept()
    queue = app.state.events.subscribe()

    async def send():
        while True:
            await socket.send_json(await queue.get())

    async def receive():
        while True:
            await socket.receive_text()

    tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        app.state.events.unsubscribe(queue)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


try:
    from dashboard import arcade
except ImportError:  # the arcade module is optional
    arcade = None
if arcade:
    app.include_router(arcade.build_router(GAMES, live_game))


async def start_remix(game_id, prompt):
    return await start_forge(ForgeRequest(prompt=prompt, remix_of=game_id))


app.include_router(agents.build_router(GAMES, start_remix))
