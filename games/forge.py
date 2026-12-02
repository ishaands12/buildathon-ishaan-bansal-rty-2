"""Game Forge: an agent loop that writes, checks, playtests, and publishes new games.

The forge sits beside the harness, never inside it. A forged game is a normal
adapter that implements games.base.GameInterface, so the unchanged harness loop,
verifier, guardrails, and memory run it like any built-in game.

Pipeline, with a retry loop that feeds failures back to the model:
    brief -> write -> code guardrails -> playtest in a subprocess -> publish
"""

import ast
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
MAX_ATTEMPTS = 4
PLAYTEST_SECONDS = 25
# Importable modules and the members model-written code may touch. None means any public member.
MODULE_MEMBERS = {
    "random": {"Random"},
    "math": None,
    "itertools": None,
    "copy": {"deepcopy", "copy"},
    "collections": {"Counter", "deque", "defaultdict", "namedtuple", "OrderedDict"},
    "functools": {"reduce", "lru_cache", "cache", "partial"},
    "games.base": {"GameInterface"},
}
ALLOWED_IMPORTS = set(MODULE_MEMBERS)
STEP_LIMIT = 40_000_000
BANNED_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "input", "breakpoint", "exit", "quit", "help", "memoryview",
    "BaseException", "KeyboardInterrupt", "SystemExit", "GeneratorExit",
}
ALLOWED_DUNDERS = {"__init__", "__name__"}
UNSAFE_TOPICS = re.compile(
    r"\b(caste|religio\w*|race|racial|gender|disabilit\w*|ethnic\w*|nationalit\w*|harass\w*|"
    r"real money|betting|casino|gambl\w*|self.harm|suicide|weapon\w*|porn\w*|nsfw)\b", re.I)

CONTRACT = '''You are the builder agent of Drizzy, a game-agnostic agent harness. Write ONE new game adapter.

Return exactly three sections and nothing else:

### NAME
<short title, 2-4 words>

### SKILL
<8-14 lines of plain text: the rules, how an agent should use legal_moves and simulate_move, and what a good move looks like>

### CODE
```python
<one Python module>
```

Rules for the module:
- Start with `from games.base import GameInterface`. You may also `import random`, `import math`, `import copy`, `import itertools`, `import collections`, `import functools` (no aliases). From them use only: random.Random, anything public in math and itertools, copy.deepcopy, collections.Counter/deque/defaultdict, functools.reduce/lru_cache.
- No try/except with a bare `except:`. No dunder attributes other than __init__. No getattr, open, eval, exec, or reflection.
- Define exactly one class named `Game(GameInterface)` with `step_budget = <int up to 300>`.
- Never assign game_id anywhere; the forge assigns it. Read it as self.game_id inside get_state.
- `__init__(self, seed=0)`: build all state from `random.Random(seed)` stored on self. No globals, no I/O, no time, no network.
- `get_state(self) -> dict`: a fresh JSON-safe snapshot with keys "game" (use self.game_id), "grid" (a 2D list of short strings or ints, use "" for empty cells), "score" (number), "move_count" (int), "status" (one short sentence). Never use the keys "board", "player", "rooms", or "feedback". Never include hidden information such as a secret answer or unrevealed cells.
- `legal_moves(self) -> list[str]`: short string moves. Return [] exactly when the game is over. The game MUST end within step_budget moves no matter which legal moves are chosen.
- `apply_move(self, move) -> dict`: raise ValueError for a move outside legal_moves(). Otherwise mutate the game and return {"ok": True, "new_state": self.get_state(), "reward_delta": <score after minus score before>}.
- `simulate_move(self, move) -> dict`: raise ValueError for an illegal move. Must NOT change the live game or its random generator. Return {"resulting_state": <public state after the move>, "reward_delta": <number>}. For games with hidden information, return only what the player could already deduce.
- `rank_preview(self, preview) -> float`: a heuristic score of a simulate_move result; higher is better.
- If the game has an opponent, the opponent moves inside apply_move using self's seeded random generator, so every game is single-agent from the harness's point of view.
- Every attribute must be deep-copyable. Keep it under 150 lines. No comments needed.
- Abstract games only: no real people, no protected traits, no real-money stakes, nothing harmful.
'''


def complete(client, model, messages, *, tokens, temperature):
    """One chat completion that works across OpenAI-compatible providers.

    Newer OpenAI models take max_completion_tokens and a fixed temperature, so a
    rejected request is retried once in that shape.
    """
    try:
        response = client.chat.completions.create(model=model, messages=messages,
                                                  temperature=temperature, max_tokens=tokens)
    except Exception as error:
        if getattr(error, "status_code", None) != 400:
            raise
        response = client.chat.completions.create(model=model, messages=messages,
                                                  max_completion_tokens=tokens * 3)
    return response.choices[0].message.content or ""


class ForgeError(Exception):
    """The request cannot be forged; the message is safe to show."""


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:28] or "game"
    return slug


def member_allowed(module, name):
    allowed = MODULE_MEMBERS[module]
    return not name.startswith("_") and (allowed is None or name in allowed)


def code_guardrails(source):
    """Static allowlist check on model-written code. Returns a list of problems.

    Defence in depth, not a sandbox: only allowlisted modules and members, no
    private or dunder attribute access outside self, no module aliasing, no
    file, process, or reflection builtins, and no handler that could swallow
    the run's step-budget interrupt.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"SyntaxError line {error.lineno}: {error.msg}"]
    problems = []
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    if [node.name for node in classes].count("Game") != 1:
        problems.append("Define exactly one top-level class named Game.")
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS or alias.name == "games.base":
                    problems.append(f"Import of '{alias.name}' is not allowed.")
                elif alias.asname:
                    problems.append(f"Import '{alias.name}' without an alias.")
                else:
                    modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module not in ALLOWED_IMPORTS or node.level:
                problems.append(f"Import from '{node.module}' is not allowed.")
            else:
                for alias in node.names:
                    if not member_allowed(node.module, alias.name):
                        problems.append(f"'{alias.name}' may not be imported from {node.module}.")
    bases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            owner = node.value
            if isinstance(owner, ast.Name) and owner.id in modules:
                bases.add(id(owner))
                if not member_allowed(owner.id, node.attr):
                    problems.append(f"'{owner.id}.{node.attr}' is not an allowed member.")
            elif node.attr.startswith("__"):
                if node.attr not in ALLOWED_DUNDERS:
                    problems.append(f"Access to '{node.attr}' is not allowed.")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if node.id in BANNED_NAMES or (node.id.startswith("__") and node.id.strip("_")
                                           and node.id not in ALLOWED_DUNDERS):
                problems.append(f"Use of '{node.id}' is not allowed.")
            elif node.id in modules and id(node) not in bases:
                problems.append(f"Module '{node.id}' may only be used as '{node.id}.<member>'.")
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            problems.append("Bare 'except:' is not allowed; catch a specific exception.")
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await, ast.With, ast.AsyncWith)):
            problems.append(f"{type(node).__name__} statements are not allowed.")
    if len(source.splitlines()) > 260:
        problems.append("Module is longer than 260 lines.")
    return sorted(set(problems))


class BudgetExceeded(BaseException):
    """A forged game ran past its interpreter step budget."""


def step_budget(limit=STEP_LIMIT):
    """Trace function that interrupts runaway model-written code in the current thread."""
    steps = 0

    def tracer(frame, event, arg):
        nonlocal steps
        steps += 1
        if steps > limit:
            raise BudgetExceeded(f"Stopped after {limit:,} interpreter steps.")
        return tracer

    return tracer


def sandbox_limits():
    """Resource limits for the playtest subprocess (best effort, POSIX only)."""
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (PLAYTEST_SECONDS, PLAYTEST_SECONDS))
        resource.setrlimit(resource.RLIMIT_FSIZE, (2_000_000, 2_000_000))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    except Exception:  # limits are an extra layer; the timeout still applies
        pass


def load_adapter(path, game_id):
    """Import a forged module and return its Game class bound to game_id."""
    spec = importlib.util.spec_from_file_location(f"forged_{game_id.replace('-', '_')}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    base = module.Game

    class Forged(base):
        def __init__(self, seed=0):
            super().__init__(seed)
            self.game_id = game_id

    Forged.game_id = base.game_id = game_id
    Forged.__name__ = base.__name__
    return Forged


def playtest(path, game_id):
    """Contract checks plus full harness games. Runs inside a subprocess."""
    from harness.agent_loop import lookahead, play

    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:300]})
        return ok

    adapter = load_adapter(path, game_id)
    game = adapter(0)
    state = game.get_state()
    required = {"game", "grid", "score", "move_count", "status"}
    check("State has the public contract keys", isinstance(state, dict) and required <= set(state),
          f"missing {sorted(required - set(state))}" if isinstance(state, dict) else "state is not a dict")
    check("State avoids reserved keys", not {"board", "player", "rooms", "feedback"} & set(state))
    grid = state.get("grid")
    check("Grid is a rectangular 2D list", isinstance(grid, list) and grid and all(
        isinstance(row, list) and len(row) == len(grid[0]) for row in grid))
    try:
        json.dumps(state)
        check("State is JSON-safe", True)
    except (TypeError, ValueError) as error:
        check("State is JSON-safe", False, error)
    moves = game.legal_moves()
    check("Opening offers legal string moves", isinstance(moves, list) and moves and all(
        isinstance(move, str) for move in moves), moves[:6] if isinstance(moves, list) else moves)
    if not all(item["ok"] for item in checks):
        return checks
    frozen = deepcopy(vars(game))
    previews_ok, detail = True, ""
    for move in moves:
        preview = game.simulate_move(move)
        if not (isinstance(preview, dict) and {"resulting_state", "reward_delta"} <= set(preview)):
            previews_ok, detail = False, f"simulate_move({move!r}) returned {str(preview)[:120]}"
            break
        float(game.rank_preview(preview))
    check("simulate_move returns resulting_state and reward_delta", previews_ok, detail)
    unchanged = game.get_state() == state and all(
        (value.getstate() if hasattr(value, "getstate") else value) ==
        (frozen[key].getstate() if hasattr(frozen[key], "getstate") else frozen[key])
        for key, value in vars(game).items())
    check("simulate_move leaves the live game and RNG untouched", unchanged)
    try:
        game.apply_move("__not-a-move__")
        check("Illegal moves raise ValueError", False, "an illegal move was accepted")
    except ValueError:
        check("Illegal moves raise ValueError", game.get_state() == state)
    result = game.apply_move(moves[0])
    after = game.get_state()
    check("apply_move reports ok, new_state, and a consistent reward_delta",
          isinstance(result, dict) and result.get("ok") is True and result.get("new_state") == after
          and result.get("reward_delta") == after["score"] - state["score"],
          {key: result.get(key) for key in ("ok", "reward_delta")} if isinstance(result, dict) else result)
    check("move_count advances", after["move_count"] > state["move_count"],
          f"{state['move_count']} -> {after['move_count']}")
    summaries = []
    for seed in (0, 1, 2):
        with TemporaryDirectory() as notes:
            summary = play(adapter(seed), lookahead, notes_dir=notes)
        summaries.append(dict(seed=seed, score=summary["state"]["score"],
                              moves=summary["state"]["move_count"], rejected=summary["rejected_moves"],
                              terminal=summary["terminal"], status=summary["state"].get("status", "")))
    check("Three full harness games end within step_budget", all(item["terminal"] for item in summaries),
          summaries)
    check("The verifier accepted every move", all(item["rejected"] == 0 for item in summaries), summaries)
    with TemporaryDirectory() as notes:
        again = play(adapter(0), lookahead, notes_dir=notes)
    check("A repeated seed reproduces the same game",
          again["state"]["score"] == summaries[0]["score"] and again["state"]["move_count"] == summaries[0]["moves"])
    check("Games last more than one move", any(item["moves"] > 1 for item in summaries), summaries)
    return checks + [{"name": "playtest-summary", "ok": True, "detail": json.dumps(summaries)}]


def run_playtest(path, game_id):
    """Run the playtest in a separate interpreter with a hard timeout."""
    command = [sys.executable, "-B", "-m", "games.forge", "--playtest", str(path), game_id]
    try:
        clean = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
        process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=PLAYTEST_SECONDS,
                                 env=clean, preexec_fn=sandbox_limits if os.name == "posix" else None)
    except subprocess.TimeoutExpired:
        return [{"name": "Playtest finishes in time", "ok": False,
                 "detail": f"No result after {PLAYTEST_SECONDS}s. The game probably never ends."}]
    try:
        return json.loads(process.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        tail = (process.stderr or process.stdout).strip().splitlines()[-6:]
        return [{"name": "Playtest runs without crashing", "ok": False, "detail": " | ".join(tail)[:600]}]


def parse_reply(text):
    name = re.search(r"###\s*NAME\s*\n+(.+)", text)
    skill = re.search(r"###\s*SKILL\s*\n(.+?)###\s*CODE", text, re.S)
    code = re.search(r"```(?:python|py)?[ \t]*\n(.+?)(?:```|\Z)", text, re.S) or re.search(
        r"###\s*CODE\s*\n(.+)\Z", text, re.S)
    if not (name and skill and code):
        return None
    return name.group(1).strip().strip("#* ")[:48], skill.group(1).strip()[:2400], code.group(1).strip() + "\n"


class ForgeModel:
    """Model access for the builder. Tries each configured model in order."""

    def __init__(self):
        from harness.model import ModelPolicy

        self.policy = ModelPolicy()
        self.policy.client = self.policy.client.with_options(timeout=75, max_retries=0)
        chosen = os.getenv("FORGE_MODEL") or os.getenv("HARNESS_MODEL")
        gemini = "generativelanguage" in str(self.policy.client.base_url)
        self.models = [chosen] if chosen else (
            ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"] if gemini else [self.policy.model])

    def write(self, messages):
        last = None
        for pause in (0, 2, 5):
            time.sleep(pause)
            for model in self.models:
                try:
                    return complete(self.policy.client, model, messages, tokens=6000, temperature=0.4), model
                except Exception as error:  # provider errors vary by backend
                    last = error
        raise ForgeError(f"The model provider is unavailable ({type(last).__name__}). Try again in a moment.")


def forge(prompt, *, data_dir, remix=None, report=lambda *_: None, model=None):
    """Build one game from a prompt. Returns the published metadata dict.

    report(stage, status, detail) is called as the pipeline advances so a UI can
    show the agent working. Raises ForgeError with a user-safe message. Every
    build, published or not, is appended to forged/builds.jsonl.
    """
    attempts = []
    entry = dict(created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), prompt=str(prompt)[:300],
                 remix_of=remix["id"] if remix else None, status="failed", game=None)
    try:
        meta = build(prompt, data_dir=data_dir, remix=remix, report=report, model=model, attempts=attempts)
        entry.update(status="published", game=meta["id"])
        return meta
    except ForgeError as error:
        if "provider is unavailable" in str(error) or "No model is configured" in str(error):
            entry["status"] = "unavailable"
        elif not attempts:
            entry["status"] = "declined"
        entry["error"] = str(error)[:200]
        raise
    finally:
        entry["attempts"] = [dict(attempt=item["attempt"], failure=item.get("failure", "")[:240]) for item in attempts]
        try:
            folder = Path(data_dir) / "forged"
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / "builds.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(entry) + "\n")
        except OSError:
            pass


def build_stats(data_dir):
    """Counts from the build log: how often model drafts were rejected before publishing."""
    path = Path(data_dir) / "forged" / "builds.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []
    drafts = [attempt for row in rows for attempt in row["attempts"]]
    rejected = [attempt["failure"] for attempt in drafts if attempt["failure"]]
    built = [row for row in rows if row["status"] in {"published", "failed"}]
    return dict(
        builds=len(built), published=sum(row["status"] == "published" for row in rows),
        failed=sum(row["status"] == "failed" for row in rows), declined=sum(row["status"] == "declined" for row in rows),
        drafts=len(drafts), drafts_rejected=len(rejected),
        rejected_by_guardrails=sum(text.startswith("Code guardrails") for text in rejected),
        rejected_by_playtest=sum(text.startswith("Playtest") for text in rejected),
        first_try=sum(row["status"] == "published" and len(row["attempts"]) == 1 for row in rows),
        needed_retry=sum(row["status"] == "published" and len(row["attempts"]) > 1 for row in rows),
    )


def build(prompt, *, data_dir, remix, report, model, attempts):
    prompt = " ".join(str(prompt).split())
    if not 12 <= len(prompt) <= 1200:
        raise ForgeError("Describe the game in 12 to 1,200 characters.")
    report("brief", "running", "Checking the request against the content guardrails.")
    flagged = UNSAFE_TOPICS.search(prompt)
    if flagged:
        report("brief", "failed", f"Blocked term: {flagged.group(0)}")
        raise ForgeError("The forge builds abstract games only. Requests involving protected traits, "
                         "real-money stakes, or harmful content are declined.")
    report("brief", "passed", "Request accepted. Abstract game, no people or protected traits involved.")
    try:
        model = model or ForgeModel()
    except ValueError as error:
        report("write", "failed", str(error))
        raise ForgeError("No model is configured on this server. Set HARNESS_API_KEY or GEMINI_API_KEY.") from error
    forged = Path(data_dir) / "forged"
    forged.mkdir(parents=True, exist_ok=True)
    request = "Game request: " + prompt
    if remix:
        request = (f"Remix this existing Drizzy game. Keep what works and apply the change request.\n"
                   f"Change request: {prompt}\n\nExisting module:\n```python\n{remix['code']}\n```")
    messages = [{"role": "system", "content": CONTRACT}, {"role": "user", "content": request}]
    for attempt in range(1, MAX_ATTEMPTS + 1):
        report("write", "running", f"Attempt {attempt} of {MAX_ATTEMPTS}: the model is writing the adapter and skill.")
        started = time.time()
        reply, used = model.write(messages)
        parsed = parse_reply(reply)
        record = {"attempt": attempt, "model": used, "seconds": round(time.time() - started, 1)}
        attempts.append(record)
        if not parsed:
            record["failure"] = "Reply did not contain the NAME, SKILL, and CODE sections."
            report("write", "retry", record["failure"])
            messages += [{"role": "assistant", "content": reply[:4000]},
                         {"role": "user", "content": record["failure"] + " Resend all three sections."}]
            continue
        name, skill, code = parsed
        record["lines"] = len(code.splitlines())
        report("write", "passed", f"{used} wrote “{name}”: {record['lines']} lines in {record['seconds']}s.")
        report("guardrails", "running", "Static analysis: import allowlist, banned calls, no I/O.")
        problems = code_guardrails(code)
        if problems:
            record["failure"] = "Code guardrails: " + " ".join(problems[:6])
            report("guardrails", "retry", record["failure"])
            feedback = record["failure"]
        else:
            report("guardrails", "passed", "No disallowed imports, calls, or attribute access.")
            digest = hashlib.sha256((prompt + code).encode()).hexdigest()[:6]
            game_id = f"{slugify(name)}-{digest}"
            path = forged / f"{game_id}.py"
            path.write_text(code, encoding="utf-8")
            skill_dir = SKILLS / f"game-{game_id}"
            skill_dir.mkdir(parents=True, exist_ok=True)
            skill_text = (f"---\nname: game-{game_id}\ndescription: Forged skill for {name}. "
                          f"Loaded only when the active game is {game_id}.\n---\n# {name} skill\n{skill}\n")
            (skill_dir / "SKILL.md").write_text(skill_text, encoding="utf-8")
            report("playtest", "running", "The unchanged harness is playing three full seeded games in a sandboxed process.")
            checks = run_playtest(path, game_id)
            record["checks"] = checks
            failed = [item for item in checks if not item["ok"]]
            if not failed:
                games = json.loads(checks[-1]["detail"])
                report("playtest", "passed", f"{len(checks) - 1} checks passed. Scores "
                       + ", ".join(str(item["score"]) for item in games) + " over "
                       + ", ".join(str(item["moves"]) for item in games) + " moves.")
                meta = dict(id=game_id, name=name, prompt=prompt, skill=skill, attempts=attempts,
                            model=used, created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            remix_of=remix["id"] if remix else None, playtest=games,
                            lines=record["lines"])
                (forged / f"{game_id}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
                report("publish", "passed", f"Published as {game_id}. Zero changes to harness/.")
                return meta
            path.unlink(missing_ok=True)
            (skill_dir / "SKILL.md").unlink(missing_ok=True)
            skill_dir.rmdir()
            record["failure"] = "Playtest: " + "; ".join(
                f"{item['name']} ({item['detail']})" if item["detail"] else item["name"] for item in failed[:4])
            report("playtest", "retry", record["failure"])
            feedback = record["failure"]
        messages += [{"role": "assistant", "content": reply[:9000]},
                     {"role": "user", "content": "The harness rejected that module. " + feedback[:1500]
                      + "\nFix the cause and resend all three sections in full."}]
    report("publish", "failed", f"Stopped after {MAX_ATTEMPTS} attempts without a passing playtest.")
    raise ForgeError(f"The builder could not produce a game that passes the playtest in {MAX_ATTEMPTS} attempts. "
                     "Nothing was published. Try a simpler or more specific description.")


def load_forged(data_dir, registry):
    """Register every published forged game. Returns their metadata, newest first."""
    metas = []
    for meta_path in sorted((Path(data_dir) / "forged").glob("*.json")):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            path = meta_path.with_suffix(".py")
            if code_guardrails(path.read_text(encoding="utf-8")):
                continue
            skill_dir = SKILLS / f"game-{meta['id']}"
            if not (skill_dir / "SKILL.md").exists():
                skill_dir.mkdir(parents=True, exist_ok=True)
                (skill_dir / "SKILL.md").write_text(f"# {meta['name']} skill\n{meta['skill']}\n", encoding="utf-8")
            registry[meta["id"]] = load_adapter(path, meta["id"])
            metas.append(meta)
        except Exception:  # a broken forged file must never stop the server
            continue
    return sorted(metas, key=lambda item: item["created"], reverse=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--playtest":
        print(json.dumps(playtest(Path(sys.argv[2]), sys.argv[3])))
