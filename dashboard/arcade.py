"""Arcade: a person plays any game through the same harness tools the agent uses.

Every human move goes through harness.tools.Tools with verification on, so the
legal-move gate, the preview rule, and the verifier protect a person exactly as
they protect the agent. Hints come from the adapter's own ranked lookahead.
"""

import random
from collections import OrderedDict
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from harness.events import Events
from harness.tools import Tools

MAX_SESSIONS = 300
HINT_MOVES = 150


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    game: str = Field(min_length=1, max_length=80)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)


class MoveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    move: str = Field(min_length=1, max_length=120)


class Session:
    def __init__(self, session_id, name, seed, game):
        self.id, self.name, self.seed, self.game = session_id, name, seed, game
        self.events = Events(history_limit=400)
        self.tools = Tools(game, "", self.events, verify=True)
        self.lock = Lock()
        self.cursor = 0

    def fresh_events(self):
        """Harness events emitted since the previous response."""
        events = [event for event in self.events.history if event["id"] > self.cursor]
        if events:
            self.cursor = events[-1]["id"]
        return events

    def view(self, **extra):
        moves = self.game.legal_moves()
        return {**extra, "state": self.game.get_state(), "moves": moves, "over": not moves,
                "events": self.fresh_events()}

    def ranked(self):
        """Legal moves ordered by the adapter's lookahead, without touching guardrail state."""
        scored = []
        for move in self.game.legal_moves()[:HINT_MOVES]:
            try:
                preview = self.game.simulate_move(move)
                scored.append({"move": move, "reward_delta": preview.get("reward_delta", 0),
                               "rank": round(float(self.game.rank_preview(preview)), 4)})
            except Exception:  # a forged adapter may fail to preview one move
                continue
        return sorted(scored, key=lambda item: item["rank"], reverse=True)

    def play(self, move, *, by="human"):
        """Preview, gate, apply, and verify one move through the harness tools."""
        tools = self.tools
        if move in self.game.legal_moves():
            try:
                tools.simulate_move(move)
            except Exception:
                pass
        try:
            result = tools.apply_move(move)
        except Exception as error:
            result = {"ok": False, "error": {"type": "ADAPTER_ERROR",
                                             "hint": f"The game adapter raised {type(error).__name__}."}}
        if not result.get("ok"):
            error = result["error"]
            tools.emit("VERIFY_FAIL" if error["type"] == "VERIFY_FAIL" else "ERROR", move=move[:60],
                       error_type=error["type"], hint=error["hint"], by=by)
            return self.view(ok=False, error=error)
        state = self.game.get_state()
        tools.emit("SCORE", move=move, delta=result["reward_delta"], score=state.get("score"), by=by)
        if not self.game.legal_moves():
            tools.emit("RUN_END", terminal=True, hint="Game finished.")
        return self.view(ok=True, move=move, reward_delta=result["reward_delta"])


def build_router(games: dict, make_game) -> APIRouter:
    """Create the arcade API. make_game(name, seed) returns a fresh adapter."""
    router = APIRouter(tags=["arcade"])
    sessions: OrderedDict[str, Session] = OrderedDict()
    guard = Lock()

    def find(session_id):
        with guard:
            session = sessions.get(session_id)
        if session is None:
            raise HTTPException(404, "Session unavailable")
        return session

    @router.post("/api/v1/sessions", status_code=201)
    def create_session(request: SessionRequest):
        """Start a human-played game. The seed is random unless one is given."""
        if request.game not in games:
            raise HTTPException(422, "Unknown game")
        seed = request.seed if request.seed is not None else random.randrange(1_000_000)
        try:
            game = make_game(request.game, seed)
        except Exception as error:
            raise HTTPException(422, "This game could not be started.") from error
        session = Session(uuid4().hex, request.game, seed, game)
        session.tools.emit("RUN_START", hint="Human session. Every move goes through the harness tools.")
        with guard:
            sessions[session.id] = session
            while len(sessions) > MAX_SESSIONS:
                sessions.popitem(last=False)
        return session.view(id=session.id, game=request.game, seed=seed)

    @router.post("/api/v1/sessions/{session_id}/move")
    def play_move(session_id: str, request: MoveRequest):
        """Apply a person's move. Illegal or rejected moves return ok=false and change nothing."""
        session = find(session_id)
        with session.lock:
            return session.play(request.move)

    @router.get("/api/v1/sessions/{session_id}/hint")
    def hint(session_id: str):
        """The agent's top three moves by ranked lookahead. Does not change the game."""
        session = find(session_id)
        with session.lock:
            return session.ranked()[:3]

    @router.post("/api/v1/sessions/{session_id}/agent")
    def agent_move(session_id: str):
        """Let the agent play its top-ranked move through the same gated path."""
        session = find(session_id)
        with session.lock:
            ranked = session.ranked()
            if not ranked:
                raise HTTPException(409, "The game is over")
            return session.play(ranked[0]["move"], by="agent")

    return router
