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
ALLOWED_IMPORTS = {"random", "math", "copy", "collections", "itertools", "functools", "games.base"}
BANNED_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "input", "breakpoint", "exit", "quit", "help", "memoryview",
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
- Start with `from games.base import GameInterface`. You may also import only: random, math, copy, collections, itertools, functools.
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


class ForgeError(Exception):
    """The request cannot be forged; the message is safe to show."""


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:28] or "game"
    return slug


def code_guardrails(source):
    """Static allowlist check on model-written code. Returns a list of problems."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"SyntaxError line {error.lineno}: {error.msg}"]
    problems = []
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    if [node.name for node in classes].count("Game") != 1:
        problems.append("Define exactly one top-level class named Game.")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_IMPORTS:
                    problems.append(f"Import of '{alias.name}' is not allowed.")
        elif isinstance(node, ast.ImportFrom):
            if node.module not in ALLOWED_IMPORTS or node.level:
                problems.append(f"Import from '{node.module}' is not allowed.")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            problems.append(f"Use of '{node.id}' is not allowed.")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr not in ALLOWED_DUNDERS:
            problems.append(f"Access to '{node.attr}' is not allowed.")
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await, ast.With, ast.AsyncWith)):
            problems.append(f"{type(node).__name__} statements are not allowed.")
    if len(source.splitlines()) > 260:
        problems.append("Module is longer than 260 lines.")
    return sorted(set(problems))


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
        process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=PLAYTEST_SECONDS)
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
    code = re.search(r"```(?:python)?\n(.+?)```", text, re.S)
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
        self.models = [chosen] if chosen else ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"]

    def write(self, messages):
        last = None
        for model in self.models:
            try:
                response = self.policy.client.chat.completions.create(
                    model=model, messages=messages, temperature=0.4, max_tokens=6000)
                return (response.choices[0].message.content or ""), model
            except Exception as error:  # provider errors vary by backend
                last = error
        raise ForgeError(f"The model provider is unavailable ({type(last).__name__}). Try again in a moment.")


def forge(prompt, *, data_dir, remix=None, report=lambda *_: None, model=None):
    """Build one game from a prompt. Returns the published metadata dict.

    report(stage, status, detail) is called as the pipeline advances so a UI can
    show the agent working. Raises ForgeError with a user-safe message.
    """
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
    attempts = []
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
