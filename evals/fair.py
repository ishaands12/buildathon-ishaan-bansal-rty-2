"""Fair, per-turn, paired 2048 benchmark: what the model adds, what the harness adds.

Four arms play the same seeded starting boards under the same proposal cap:

    bare_model         the model alone: rules, board, and its own recent moves
    harness_model      the same model, given legal moves and previews through the harness
    harness_lookahead  the harness with ranked lookahead and no model
    random_legal       a seeded random choice among legal moves

Both model arms get one model call per proposal, the same rules text, the same
temperature, and the same cap. Nothing is tuned after seeing results.
"""

import argparse
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from threading import Lock

from games.game2048 import DIRECTIONS, Game2048
from harness.agent_loop import lookahead, play

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "fair-results.json"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
RECENT = 6
RETRIES = 3
RULES = (
    "You are playing 2048 on a 4x4 board. 0 is an empty cell. A move slides every tile left, right, "
    "up, or down. Two equal tiles that collide merge into one tile of double value, and that value is "
    "added to the score. A new 2 or 4 then appears on an empty cell. A move that would not change the "
    "board is illegal. Good play keeps the largest tile in a corner, keeps rows and columns ordered, "
    "and prefers moves that merge tiles."
)
REPLY = " Reply with exactly one word: left, right, up, or down."
BARE_INSTRUCTION = RULES + REPLY
HARNESS_INSTRUCTION = (
    RULES + " The harness gives you legal_moves and, for each one, a preview of the board and score gain "
    "it would produce before the new tile appears. Choose one of the legal moves." + REPLY
)
ARMS = {
    "bare_model": "Model alone",
    "harness_model": "Model + harness",
    "harness_lookahead": "Harness, no model",
    "random_legal": "Random legal moves",
}
MOVE_WORD = re.compile(r"\b(left|right|up|down)\b")


def parse_move(reply):
    """Return the first direction word in the reply, or None."""
    found = MOVE_WORD.search((reply or "").lower())
    return found.group(1) if found else None


class TurnModel:
    """One model call per proposal, with bounded retries. Tests swap in a fake."""

    def __init__(self, model=None, timeout=15, base_url=None, api_key=None, rpm=0):
        self.model = model or DEFAULT_MODEL
        if base_url:
            from openai import OpenAI

            self.client = OpenAI(api_key=api_key or "local", base_url=base_url, timeout=timeout, max_retries=0)
            self.provider = base_url
        else:
            from harness.model import ModelPolicy

            self.client = ModelPolicy().client.with_options(timeout=timeout, max_retries=0)
            self.provider = str(self.client.base_url)
        self.lock = Lock()
        self.calls = self.retries = self.failures = 0
        self.interval = 60 / rpm if rpm else 0
        self.next_slot = 0.0

    def wait_for_slot(self):
        """Space calls out to stay under a requests-per-minute quota."""
        if not self.interval:
            return
        with self.lock:
            now = time.time()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.interval
        time.sleep(max(0, slot - now))

    def ask(self, instruction, context):
        """Return the reply text, or None when the provider stays unavailable."""
        from openai import OpenAIError

        for attempt in range(RETRIES + 1):
            self.wait_for_slot()
            with self.lock:
                self.calls += 1
            try:
                response = self.client.chat.completions.create(
                    model=self.model, temperature=0, max_tokens=64,
                    messages=[{"role": "system", "content": instruction},
                              {"role": "user", "content": json.dumps(context, separators=(",", ":"))}],
                )
                return (response.choices[0].message.content or "").strip()
            except OpenAIError:
                if attempt < RETRIES:
                    with self.lock:
                        self.retries += 1
                    time.sleep(1.5 * 2 ** attempt + random.random())
        with self.lock:
            self.failures += 1
        return None


def public(state):
    return {"board": state["board"], "score": state["score"], "move_count": state["move_count"]}


def row(seed, game_state, *, illegal=0, unavailable=0, fallbacks=0, **extra):
    return {"seed": seed, "score": game_state["score"], "illegal": illegal,
            "max_tile": max(map(max, game_state["board"])), "moves": game_state["move_count"],
            "unavailable": unavailable, "fallbacks": fallbacks, **extra}


def bare_run(seed, model, turns, game_factory=Game2048):
    """The model alone. An illegal or unreadable reply changes nothing and uses the turn."""
    game = game_factory(seed)
    illegal = unavailable = 0
    recent = []
    for _ in range(turns):
        legal = game.legal_moves()
        if not legal:
            break
        reply = model.ask(BARE_INSTRUCTION, {"state": public(game.get_state()), "recent_moves": recent[-RECENT:]})
        if reply is None:
            unavailable += 1
            continue
        move = parse_move(reply)
        if move not in legal:
            illegal += 1
            recent.append({"move": move or reply[:20], "board_changed": False})
            continue
        game.apply_move(move)
        recent.append({"move": move, "board_changed": True})
    return row(seed, game.get_state(), illegal=illegal, unavailable=unavailable)


class HarnessedModel:
    """The same model behind the harness tools: legal moves and previews in, one move out."""

    def __init__(self, model):
        self.model = model
        self.fallbacks = 0
        self.recent = []
        self.pending = None

    def __call__(self, state, moves, tools):
        if self.pending:
            move, count = self.pending
            self.recent.append({"move": move, "board_changed": state["move_count"] > count})
        previews = {move: tools.simulate_move(move) for move in moves}
        reply = self.model.ask(HARNESS_INSTRUCTION, {
            "state": public(state), "recent_moves": self.recent[-RECENT:], "legal_moves": moves,
            "previews": {move: {"board": preview["resulting_state"]["board"],
                                "reward_delta": preview["reward_delta"]}
                         for move, preview in previews.items()},
        })
        if reply is None:
            self.fallbacks += 1
            choice = max(moves, key=lambda move: tools.game.rank_preview(previews[move]))
        else:
            choice = parse_move(reply) or (reply[:20] or "no-reply")
        self.pending = (choice, state["move_count"])
        return choice


def harness_model_run(seed, model, turns, game_factory=Game2048):
    policy = HarnessedModel(model)
    with TemporaryDirectory() as notes:
        summary = play(game_factory(seed), policy, budget=turns, notes_dir=notes)
    return row(seed, summary["state"], illegal=summary["illegal_moves"], fallbacks=policy.fallbacks,
               rejected=summary["rejected_moves"], recoveries=summary["recoveries"])


def harness_lookahead_run(seed, turns, game_factory=Game2048):
    with TemporaryDirectory() as notes:
        summary = play(game_factory(seed), lookahead, budget=turns, notes_dir=notes)
    return row(seed, summary["state"], illegal=summary["illegal_moves"],
               rejected=summary["rejected_moves"], recoveries=summary["recoveries"])


def random_legal_run(seed, turns, game_factory=Game2048):
    game = game_factory(seed)
    chooser = random.Random(1000 + seed)
    for _ in range(turns):
        legal = game.legal_moves()
        if not legal:
            break
        game.apply_move(chooser.choice(legal))
    return row(seed, game.get_state())


def paired(first, second):
    """Per-seed score comparison of two arms' runs: first minus second."""
    other = {run["seed"]: run["score"] for run in second}
    deltas = [run["score"] - other[run["seed"]] for run in first if run["seed"] in other]
    return {"mean_delta": round(mean(deltas), 1) if deltas else 0.0,
            "wins": sum(delta > 0 for delta in deltas), "losses": sum(delta < 0 for delta in deltas),
            "ties": sum(delta == 0 for delta in deltas)}


def assemble(runs, *, model_name, seeds, turns, notes):
    arms = {}
    for name, label in ARMS.items():
        done = sorted(runs.get(name, []), key=lambda run: run["seed"])
        arms[name] = {"label": label, "runs": done,
                      "mean_score": round(mean(run["score"] for run in done), 1) if done else 0.0,
                      "illegal_total": sum(run["illegal"] for run in done)}
    return {
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "game": "2048", "model": model_name, "seeds": list(seeds), "turn_cap": turns,
        "method": (
            f"Four arms play the same {len(seeds)} seeded 2048 starting boards with a cap of {turns} "
            "proposals per game, paired by seed. The two model arms use the same model at temperature 0, "
            "the same rules text, the same record of their own recent moves, and one model call per proposal. "
            "Model alone sees only the board and applies its reply directly; a reply that is not a legal "
            "move changes nothing and uses up the turn. Model + harness adds the legal-move list and "
            "simulate_move previews and runs through the harness loop, so illegal proposals are rejected "
            "and three rejections trigger a recovery move. Harness, no model uses the harness's ranked "
            "lookahead, and Random legal moves picks a seeded random legal move each turn."
        ),
        "arms": arms,
        "paired": {
            "harness_model_vs_bare_model": paired(arms["harness_model"]["runs"], arms["bare_model"]["runs"]),
            "harness_model_vs_harness_lookahead": paired(arms["harness_model"]["runs"],
                                                         arms["harness_lookahead"]["runs"]),
        },
        "notes": notes,
    }


def benchmark(model, seeds, turns, workers=5, out=None, extra_notes=(), deadline=None):
    """Run all four arms and return the results dict. Saves partial results when out is set.

    deadline is a wall-clock budget in seconds. Seeds that have not started by then are
    left out of every arm, so the arms always cover the same seeds.
    """
    started = time.time()
    runs = {name: [] for name in ARMS}

    def save(notes):
        if out:
            result = assemble(runs, model_name=model.model, seeds=seeds, turns=turns, notes=notes)
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    requested = list(seeds)
    seeds = []
    batch = max(1, workers // 2)
    with ThreadPoolExecutor(max_workers=max(2, workers)) as pool:
        for start in range(0, len(requested), batch):
            if deadline and time.time() - started > deadline:
                break
            group = requested[start:start + batch]
            jobs = {}
            for seed in group:
                jobs[pool.submit(bare_run, seed, model, turns)] = "bare_model"
                jobs[pool.submit(harness_model_run, seed, model, turns)] = "harness_model"
            for job in as_completed(jobs):
                runs[jobs[job]].append(job.result())
                print(f"{jobs[job]} seed {job.result()['seed']}: score {job.result()['score']}, "
                      f"illegal {job.result()['illegal']} [{time.time() - started:.0f}s]", flush=True)
            for seed in group:
                runs["harness_lookahead"].append(harness_lookahead_run(seed, turns))
                runs["random_legal"].append(random_legal_run(seed, turns))
            seeds += group
            save([f"Partial: {len(seeds)} of {len(requested)} seeds finished."])
    if len(seeds) < len(requested):
        extra_notes = [*extra_notes, f"Time budget reached: {len(seeds)} of the {len(requested)} requested "
                                     "seeds were run. No arm includes the seeds that were left out."]
    unavailable = sum(run["unavailable"] for run in runs["bare_model"])
    fallbacks = sum(run["fallbacks"] for run in runs["harness_model"])
    notes = [
        f"Provider endpoint: {getattr(model, 'provider', 'test double')}.",
        f"{getattr(model, 'calls', 0)} model calls including {getattr(model, 'retries', 0)} retries; "
        f"wall time {time.time() - started:.0f}s with {workers} workers.",
        f"Provider failures after retries: {unavailable} bare turns skipped as unavailable, "
        f"{fallbacks} harness turns fell back to ranked lookahead.",
        "The cap counts proposals, so a rejected or illegal proposal uses up one of the "
        f"{turns} turns in every arm. Games are cut off at the cap and do not run to game over.",
        "Previews show the board before the new tile spawns and do not include the harness's own ranking.",
        f"One run per seed and arm. With {len(seeds)} seeds the differences carry wide uncertainty.",
        *extra_notes,
    ]
    result = assemble(runs, model_name=model.model, seeds=seeds, turns=turns, notes=notes)
    save(notes)
    return result


def table(result):
    lines = ["| Arm | Games | Mean score | Illegal proposals |", "|---|---:|---:|---:|"]
    for arm in result["arms"].values():
        lines.append(f"| {arm['label']} | {len(arm['runs'])} | {arm['mean_score']:,.1f} | {arm['illegal_total']} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=10, help="Number of paired seeds, starting at 0")
    parser.add_argument("--turns", type=int, default=40, help="Proposal cap per game")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--model", default=None, help=f"Model id (default {DEFAULT_MODEL})")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible endpoint, e.g. http://localhost:11434/v1")
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--rpm", type=float, default=0, help="Limit model calls per minute (0 = no limit)")
    parser.add_argument("--note", action="append", default=[], help="Extra note to record with the results")
    parser.add_argument("--deadline", type=float, default=None, help="Stop starting new seeds after this many seconds")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    model = TurnModel(args.model, base_url=args.base_url, api_key=args.api_key, rpm=args.rpm)
    result = benchmark(model, list(range(args.seeds)), args.turns, args.workers, args.out, args.note, args.deadline)
    print(table(result))
    print(json.dumps(result["paired"], indent=1))
    for note in result["notes"]:
        print("-", note)


if __name__ == "__main__":
    main()
