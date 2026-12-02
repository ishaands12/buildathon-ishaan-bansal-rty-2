"""Run Drizzy's 2048 learning loop, then test what it learned on held-out seeds.

    python3 -m evals.pilot            # pilot + held-out evaluation + chart
    python3 -m evals.pilot --redraw   # redraw the chart from saved results

Each pilot game is played on a fresh seed with the active policy and, for
comparison, with the frozen starting policy. After each game the replay gate in
dashboard.workspace tests one candidate. When the pilot ends, the starting and
final policies are compared on seeds that neither the pilot nor the gate used.
"""

import argparse
import csv
import json
import multiprocessing
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import accumulate
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

from dashboard.telemetry import trial_evidence
from dashboard.workspace import (CONFIRM_SEEDS, CONFIRM_Z, SEEDS, STEPS, Workspace, decode, evaluate,
                                 feature_names, replay, weighted_move)
from evals.sweep import paired
from games.game2048 import Game2048
from harness.agent_loop import play
from harness.events import Events

GAMES = 300
WINDOW = 50
SEED_GENERATOR = 20481202
HELDOUT_GENERATOR = 61_220_260
HELDOUT_SEEDS = 200
UNCAPPED_SEEDS = 100
UNCAPPED_BUDGET = 5000
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "pilot-2048"


def run_episode(seed, weight, notes, *, trace=False):
    events = Events() if trace else None
    result = play(Game2048(seed), partial(weighted_move, weight=weight),
                  notes_dir=notes, events=events)
    return {
        "score": result["state"]["score"], "moves": result["state"]["move_count"],
        "illegal": result["illegal_moves"], "rejected": result["rejected_moves"],
        "terminal": result["terminal"],
    }, events


def episode(job):
    """One traced game in a worker: the result plus the evidence that guides the next trial."""
    seed, weight = job
    with TemporaryDirectory() as notes:
        result, events = run_episode(seed, weight, notes, trace=True)
    return result, trial_evidence(list(events.history))


def run_pilot(count=GAMES, *, confirm_seeds=CONFIRM_SEEDS, workers=8):
    seeds = Random(SEED_GENERATOR).sample(range(100_000, 10_000_000), count)
    rows, trials = [], []
    frozen_replays = 0
    context = multiprocessing.get_context("spawn")
    with TemporaryDirectory(prefix="drizzy-pilot-") as temporary, \
            ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        workspace = Workspace(Path(temporary) / "policy.sqlite3")

        def pooled(jobs):
            return list(pool.map(replay, jobs))

        for index, seed in enumerate(seeds, start=1):
            policy = workspace.policy("2048")
            active_weight = policy["weight"]
            jobs = [(seed, active_weight)] + ([(seed, 0)] if active_weight != 0 else [])
            played = list(pool.map(episode, jobs))
            online, (reason, ids) = played[0]
            # With the starting policy still active, both conditions are the same deterministic game.
            frozen = played[1][0] if len(played) > 1 else online
            frozen_replays += len(played) - 1
            preview = {
                "game": index, "seed": seed, "version_before": policy["version"],
                "weight_before": active_weight,
                **{f"online_{key}": val for key, val in online.items()},
                **{f"frozen_{key}": val for key, val in frozen.items()},
                "score_delta": online["score"] - frozen["score"],
            }
            trial = evaluate(workspace, "2048", reason=reason, run_id=f"pilot:{index}", event_ids=ids,
                             confirm_seeds=confirm_seeds, runner=pooled)
            if trial:
                trials.append({"after_game": index, **trial})
            next_policy = workspace.policy("2048")
            rows.append({**preview, "version_after": next_policy["version"],
                         "weight_after": next_policy["weight"]})
            if index % 25 == 0:
                print(f"{index}/{count} games · {len(trials)} trials · policy v{next_policy['version']} "
                      f"· {next_policy['weight']}", flush=True)
    return rows, trials, frozen_replays


def summarize(rows, trials, frozen_replays):
    start, end = rows[0], rows[-1]
    promoted_at = [trial["after_game"] for trial in trials if trial["promoted"]]
    after = [r for r in rows if r["game"] > promoted_at[-1]] if promoted_at else []
    return {
        "games": len(rows), "frozen_replays": frozen_replays, "gate_seeds": SEEDS,
        "confirm_seeds": len(CONFIRM_SEEDS), "confirm_z": CONFIRM_Z,
        "seed_generator": SEED_GENERATOR, "attempt_cap": Game2048.step_budget,
        "scores_online_mean": mean(r["online_score"] for r in rows),
        "scores_frozen_mean": mean(r["frozen_score"] for r in rows),
        "paired_mean_delta": mean(r["score_delta"] for r in rows),
        "online_wins": sum(r["score_delta"] > 0 for r in rows),
        "ties": sum(r["score_delta"] == 0 for r in rows),
        "online_losses": sum(r["score_delta"] < 0 for r in rows),
        "online_terminal": sum(r["online_terminal"] for r in rows),
        "frozen_terminal": sum(r["frozen_terminal"] for r in rows),
        "online_illegal": sum(r["online_illegal"] for r in rows),
        "frozen_illegal": sum(r["frozen_illegal"] for r in rows),
        "version_start": start["version_before"], "version_end": end["version_after"],
        "weight_end": end["weight_after"], "promoted_after_games": promoted_at,
        "after_last_promotion": {
            "games": len(after),
            "online_mean": mean(r["online_score"] for r in after) if after else None,
            "frozen_mean": mean(r["frozen_score"] for r in after) if after else None,
            "paired_mean_delta": mean(r["score_delta"] for r in after) if after else None,
        },
        "trials": trials,
    }


def heldout(final_weight, *, count=HELDOUT_SEEDS, workers=8):
    """Starting policy versus final policy on seeds no part of the learning loop has seen."""
    seeds = Random(HELDOUT_GENERATOR).sample(range(40_000_000, 50_000_000), count)
    context = multiprocessing.get_context("spawn")
    longer = Random(HELDOUT_GENERATOR + 1).sample(range(50_000_000, 60_000_000), UNCAPPED_SEEDS)
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        def pooled(jobs):
            return list(pool.map(replay, jobs))

        stats = paired("2048", 0, final_weight, seeds, runner=pooled)
        # The adapter stops games at its attempt cap, so repeat on other unseen seeds with room to finish.
        uncapped = paired("2048", 0, final_weight, longer, runner=pooled, budget=UNCAPPED_BUDGET)
    return ({**stats, "attempt_cap": Game2048.step_budget},
            {**uncapped, "attempt_cap": UNCAPPED_BUDGET})


def learning_results(summary, held, uncapped):
    trials = summary["trials"]
    promotions = sum(trial["promoted"] for trial in trials)
    search = [
        dict(step=step, candidate=str(trial["candidate"]), gate_mean_delta=trial["gate_mean_delta"],
             gate_wins=trial["gate_wins"], gate_losses=trial["gate_losses"], promoted=trial["promoted"],
             stage=trial["stage"], gate_seeds=(trial["confirm"] or trial["screen"])["seeds"],
             after_game=trial["after_game"])
        for step, trial in enumerate(trials, start=1) if step <= 40 or trial["promoted"]
    ]
    low, high = held["ci95"]
    delta = held["paired_mean_delta"]
    if not promotions:
        verdict = (f"No candidate passed the gate in {len(trials)} trials, so the policy did not change "
                   "and there is no improvement to report.")
    elif low > 0:
        verdict = (f"After {promotions} gated promotion{'s' if promotions > 1 else ''}, the tuned 2048 policy "
                   f"averaged {held['tuned_mean']:,.0f} against {held['baseline_mean']:,.0f} on "
                   f"{held['seeds']} held-out seeds, a paired gain of {delta:,.0f} points "
                   f"(95% CI {low:,.0f} to {high:,.0f}).")
    elif high < 0:
        verdict = (f"The gate promoted {promotions} change{'s' if promotions > 1 else ''}, but on {held['seeds']} "
                   f"held-out seeds the tuned policy scored {abs(delta):,.0f} points lower "
                   f"(95% CI {low:,.0f} to {high:,.0f}), so the loop made the policy worse.")
    else:
        verdict = (f"The gate promoted {promotions} change{'s' if promotions > 1 else ''}, but the held-out "
                   f"difference of {delta:,.0f} points on {held['seeds']} seeds is not distinguishable "
                   f"from zero (95% CI {low:,.0f} to {high:,.0f}).")
    return {
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "game": "2048",
        "method": (
            "The 2048 adapter exposes six named heuristic features of a move preview "
            f"({', '.join(feature_names('2048'))}); the learner tunes one additive weight per feature on top of "
            "the adapter's fixed ranking. After each completed game it proposes one candidate: the active "
            f"weights with a single feature changed by one of {list(STEPS)}. The candidate and the active policy "
            "replay the same seeds through the unchanged harness, first on 3 screening seeds and, if it leads "
            f"there, on {len(CONFIRM_SEEDS)} separate confirmation seeds that alone decide promotion. When the "
            "pilot ends, the starting and final policies each play held-out seeds that neither the pilot "
            "nor the gate used, paired by seed, with a bootstrap interval on the mean difference."
        ),
        "gate": {
            "seeds": len(SEEDS) + len(CONFIRM_SEEDS),
            "rule": (f"Promote only if, on {len(CONFIRM_SEEDS)} confirmation seeds, the paired mean score rises, wins "
                     f"outnumber losses, rejected moves do not increase, and the mean gain is at least {CONFIRM_Z:g} "
                     "standard errors above zero; a higher score at the attempt cap counts as a win."),
        },
        "pilot": {"games": summary["games"], "trials": len(trials), "promotions": promotions,
                  "policy_start": {}, "policy_end": decode(summary["weight_end"])},
        "search": search,
        "heldout": {key: held[key] for key in ("seeds", "baseline_mean", "tuned_mean", "paired_mean_delta",
                                               "ci95", "wins", "losses", "ties", "attempt_cap")},
        "heldout_uncapped": {key: uncapped[key] for key in (
            "seeds", "baseline_mean", "tuned_mean", "paired_mean_delta", "ci95", "wins", "losses", "ties",
            "attempt_cap", "baseline_at_cap", "tuned_at_cap")},
        "verdict": verdict,
        "notes": [
            f"A second held-out set of {uncapped['seeds']} other unseen seeds with a {uncapped['attempt_cap']:,}-move "
            f"cap, so games can finish: tuned {uncapped['tuned_mean']:,.0f} against {uncapped['baseline_mean']:,.0f}, "
            f"paired difference {uncapped['paired_mean_delta']:,.0f} (95% CI {uncapped['ci95'][0]:,.0f} to "
            f"{uncapped['ci95'][1]:,.0f}), {uncapped['wins']} wins and {uncapped['losses']} losses.",
            "The policy is deterministic one-step lookahead over harness tool previews. No model is involved in this experiment.",
            f"Games stop at {held['attempt_cap']} moves. {held['tuned_at_cap']} tuned and {held['baseline_at_cap']} "
            f"baseline held-out games were still alive at the cap, so scores there are a lower bound.",
            f"Rejected moves on held-out seeds: {held['tuned_rejected']} tuned, {held['baseline_rejected']} baseline.",
            (f"During the pilot itself, the {summary['after_last_promotion']['games']} games played after the last "
             f"promotion averaged {summary['after_last_promotion']['paired_mean_delta']:,.0f} points above the frozen "
             "policy on the same fresh seeds.") if summary["after_last_promotion"]["games"] else
            "No pilot games were played after a promotion.",
            "The search is a local coordinate search and many candidates are tested, which is why the result is "
            "judged on held-out seeds and not on the gate's own seeds.",
            "This tunes 2048's heuristic weights only. Adapters that expose no features keep the earlier "
            "reward-weight candidates under the same gate. An earlier 1,000-game pilot with a stricter "
            "three-seed gate promoted 0 of 4 candidates.",
        ],
    }


def chart(rows, summary, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator, StrMethodFormatter

    games = [r["game"] for r in rows]
    delta = [r["score_delta"] for r in rows]
    running = [0, *accumulate(delta)]
    rolling = [(running[i] - running[max(0, i-WINDOW)]) / min(i, WINDOW) for i in games]
    fig, axes = plt.subplots(3, sharex=True, figsize=(11, 8), height_ratios=[2, 1.3, 1])
    fig.patch.set_facecolor("#f4f6f7")
    for axis in axes:
        axis.set_facecolor("#ffffff")
        axis.spines[["top", "right"]].set_visible(False)
        axis.spines[["bottom", "left"]].set_color("#b8c2cb")
        axis.grid(axis="y", color="#dce4eb")
        axis.set_axisbelow(True)

    for key, label, color, style in (
        ("online_score", "Online gate", "#087d73", "-"),
        ("frozen_score", "Frozen policy", "#334c85", "--"),
    ):
        average = [total / i for i, total in enumerate(accumulate(r[key] for r in rows), start=1)]
        axes[0].plot(games, average, label=label, color=color, linestyle=style, linewidth=2)
    axes[0].set_ylabel("Cumulative avg. score")
    axes[0].yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    axes[0].legend(loc="center right", frameon=False)
    axes[1].plot(games, rolling, color="#087d73", linewidth=2)
    axes[1].axhline(0, color="#627284", linestyle=":", zorder=1)
    axes[1].set_ylabel(f"Paired Δ (last {WINDOW})")
    if not any(delta):
        axes[1].set_yticks([0], ["0"])
        axes[1].set_ylim(-1, 1)
    axes[2].step([0, *games], [summary["version_start"], *(r["version_after"] for r in rows)],
                 where="post", color="#334c85", linewidth=2)
    axes[2].yaxis.set_major_locator(MaxNLocator(integer=True))
    if summary["version_start"] == summary["version_end"]:
        axes[2].set_yticks([summary["version_start"]])
        axes[2].set_ylim(summary["version_start"] - .4, summary["version_start"] + .8)
    axes[2].set_ylabel("Policy version")
    axes[2].set_xlabel("2048 games played")
    axes[2].set_xlim(0, len(rows))
    promoted_at = [item["after_game"] for item in summary["trials"] if item["promoted"]]
    for axis in axes:
        for game in promoted_at:
            axis.axvline(game, color="#e08a1e", linewidth=1.4, alpha=.9, zorder=1)
    count = len(summary["trials"])
    axes[2].annotate(f"{count} gate trials · {len(promoted_at)} promoted (orange lines)",
                     xy=(.3, .45), xycoords="axes fraction", fontsize=10, color="#51361f")
    fig.text(.09, .96, "Does Drizzy improve as it plays?", fontsize=20, weight="bold", color="#182638")
    fig.text(.09, .925,
             f'{len(rows):,} fresh seeded games · online replay gate vs. the same harness with learning frozen',
             fontsize=10, color="#475970")
    fig.text(.09, .025,
             "Scores are paired by seed. Shifts in both curves reflect seed variance. Dashed lines may overlap.",
             fontsize=9, color="#475970")
    fig.subplots_adjust(top=.88, bottom=.10, hspace=.33, left=.13, right=.97)
    fig.savefig(output, dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--redraw", action="store_true", help="Redraw the chart from saved pilot results.")
    parser.add_argument("--games", type=int, default=GAMES)
    args = parser.parse_args()
    if args.redraw:
        with (OUT / "games.csv").open(encoding="utf-8", newline="") as handle:
            columns = ("game", "online_score", "frozen_score", "score_delta", "version_after")
            rows = [{key: int(row[key]) for key in columns} for row in csv.DictReader(handle)]
        result = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
        chart(rows, result, OUT / "improvement.png")
        return
    rows, trials, frozen_replays = run_pilot(args.games)
    result = summarize(rows, trials, frozen_replays)
    held, uncapped = heldout(result["weight_end"])
    result["heldout"], result["heldout_uncapped"] = held, uncapped
    learned = learning_results(result, held, uncapped)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "games.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    chart(rows, result, OUT / "improvement.png")
    (ROOT / "evals" / "pilot-summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (ROOT / "evals" / "learning-results.json").write_text(json.dumps(learned, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(OUT / "improvement.png", ROOT / "dashboard" / "static" / "pilot.png")
    print(json.dumps({key: value for key, value in result.items() if key != "trials"}, indent=2))
    print(learned["verdict"])


if __name__ == "__main__":
    main()
