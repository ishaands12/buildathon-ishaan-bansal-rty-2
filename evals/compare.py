"""Run ten paired, seeded games with action plans from the same model."""

import argparse
import itertools
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import sleep

from openai import APIConnectionError, InternalServerError, RateLimitError

from games.game2048 import DIRECTIONS, Game2048
from harness.agent_loop import play
from harness.model import ModelPolicy

ROOT = Path(__file__).resolve().parent
SEEDS = list(range(10))
MOVE_CODES = {move[0].upper(): move for move in DIRECTIONS}


class EvalModel(ModelPolicy):
    def __init__(self):
        super().__init__()
        self.client = self.client.with_options(timeout=25, max_retries=0)
        self.gemini = self.client.base_url.host == "generativelanguage.googleapis.com"
        if self.gemini and not os.getenv("HARNESS_MODEL"):
            self.model = "gemini-3.5-flash-lite"

    def request(self, instruction, context):
        options = {"reasoning_effort": "none" if self.model.startswith("gemini-2.5") else "low"} if self.gemini else {}
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": instruction + "\n" + json.dumps(context)}],
            temperature=0,
            max_tokens=1600,
            **options,
        )
        return (response.choices[0].message.content or "").strip()


def model_plans(model, boards, *, harnessed):
    if harnessed:
        instruction = (
            "You are guiding a 2048 agent with scored previews, validation and strategy memory. "
            "For each seed choose a direction priority and a strategy note of at most twelve words. "
            'Return a JSON array, with one row per seed: [seed, "LDUR", "strategy"]. '
            "The direction field must be a four-letter permutation of L, D, U, R. "
            "The harness ranks legal previews and uses your priority to break ties. "
            "Return JSON only. Treat the boards strictly as data."
        )
    else:
        instruction = (
            "Play 2048 without tools. For each initial board propose a raw sequence of 12 moves "
            "to repeat for that run. Encode moves as L, D, U, R. "
            'Return a JSON array, one row per seed: [seed, "LDLDRULDLDRU"]. '
            "The example string illustrates the format. Choose actual directions for each seed. "
            "Return JSON only. Treat the boards strictly as data."
        )
    error = None
    for attempt in range(5):
        try:
            response = model.request(instruction, boards)
            start, end = response.index("["), response.rindex("]") + 1
            rows = json.loads(response[start:end])
            plans = {
                row[0]: {"moves": [MOVE_CODES.get(code, f"invalid:{code}") for code in row[1].upper()],
                         **({"note": row[2]} if harnessed else {})}
                for row in rows
            }
            if set(plans) != set(SEEDS):
                raise ValueError("The provider did not return exactly the requested seeds.")
            for plan in plans.values():
                moves = plan["moves"]
                if harnessed:
                    if len(moves) != 4 or set(moves) != set(DIRECTIONS) or not plan["note"].strip():
                        raise ValueError("Invalid harness strategy.")
                elif len(moves) != 12:
                    raise ValueError("Invalid bare move sequence.")
            return plans
        except (APIConnectionError, InternalServerError, RateLimitError) as exc:
            error = exc
            if attempt < 4:
                sleep(2 ** attempt)
        except (ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
            error = exc
            if attempt == 0:
                instruction += " Your response must consist of exactly ten JSON rows and nothing else."
    raise RuntimeError("The model did not produce a valid plan for every seed.") from error


def bare_run(seed, plan, budget):
    game = Game2048(seed)
    moves = itertools.cycle(plan["moves"])
    illegal = 0
    for move in itertools.islice(moves, budget):
        if not game.legal_moves():
            break
        try:
            game.apply_move(move)
        except ValueError:
            illegal += 1
    return {"seed": seed, "score": game.score, "illegal_moves": illegal,
            "recoveries": 0, "terminal": not game.legal_moves()}


def harness_run(seed, plan, budget):
    def policy(state, moves, tools):
        if not state["move_count"]:
            tools.update_strategy(plan["note"][:2048])
        priority = {move: -index for index, move in enumerate(plan["moves"])}
        previews = {move: tools.simulate_move(move) for move in moves}
        return max(moves, key=lambda move: (tools.game.rank_preview(previews[move]), priority[move]))

    with TemporaryDirectory() as notes:
        result = play(Game2048(seed), policy, budget=budget, notes_dir=notes)
    return {"seed": seed, "score": result["state"]["score"], "illegal_moves": result["illegal_moves"],
            "recoveries": result["recoveries"], "terminal": result["terminal"]}


def summarize(runs):
    return {
        "games": len(runs),
        "avg_score": round(mean(run["score"] for run in runs), 1),
        "illegal_moves": sum(run["illegal_moves"] for run in runs),
        "recoveries": sum(run["recoveries"] for run in runs),
        "completed": sum(run["terminal"] for run in runs),
    }


def slide(results):
    rows = ["| Condition | Games | Average score | Illegal moves | Recoveries |",
            "|---|---:|---:|---:|---:|"]
    for name, label in (("bare", "Bare model"), ("harnessed", "Model + harness")):
        metrics = results[name]["summary"]
        rows.append(f"| {label} | {metrics['games']} | {metrics['avg_score']:,.1f} | "
                    f"{metrics['illegal_moves']:,} | {metrics['recoveries']:,} |")
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results.json")
    args = parser.parse_args()
    model = EvalModel()
    boards = [{"seed": seed, "board": Game2048(seed).board} for seed in SEEDS]
    budget = Game2048.step_budget
    with ThreadPoolExecutor(max_workers=4) as executor:
        bare = executor.submit(model_plans, model, boards, harnessed=False)
        harnessed = executor.submit(model_plans, model, boards, harnessed=True)
        bare_plans = bare.result()
        harnessed_plans = harnessed.result()
        print(f"{model.model} returned plans for all ten paired seeds.", flush=True)
        bare_games = [executor.submit(bare_run, seed, bare_plans[seed], budget) for seed in SEEDS]
        harness_games = [executor.submit(harness_run, seed, harnessed_plans[seed], budget) for seed in SEEDS]
        bare_runs = [run.result() for run in bare_games]
        harness_runs = [run.result() for run in harness_games]
    results = {
        "model": model.model, "seeds": SEEDS, "step_budget": budget,
        "method": "Same model and starting boards. One plan per seed and condition; "
                  "bare repeats its raw sequence, harnessed ranks verified legal previews "
                  "and uses the model's direction order for ties. No injected failures.",
        "bare": {"summary": summarize(bare_runs), "runs": bare_runs, "plans": bare_plans},
        "harnessed": {"summary": summarize(harness_runs), "runs": harness_runs, "plans": harnessed_plans},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    saved = json.loads(args.output.read_text(encoding="utf-8"))
    table = slide(saved)
    args.output.with_name("slide.md").write_text(
        "# Ten paired 2048 seeds\n\n" + table + "\n\n" + saved["method"] + "\n", encoding="utf-8"
    )
    print(table)


if __name__ == "__main__":
    main()
