"""Compare Drizzy's online policy gate with a frozen policy on 1,000 fresh seeds."""

import csv
import argparse
import json
from functools import partial
from itertools import accumulate
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import TemporaryDirectory

from dashboard.telemetry import trial_evidence
from dashboard.workspace import SEEDS, Workspace, evaluate, weighted_move
from games.game2048 import Game2048
from harness.agent_loop import play
from harness.events import Events

GAMES = 1000
WINDOW = 100
SEED_GENERATOR = 20481202
OUT = Path(__file__).resolve().parents[1] / "out" / "pilot-2048"


def run_episode(seed, weight, notes, *, trace=False):
    events = Events() if trace else None
    result = play(Game2048(seed), partial(weighted_move, weight=weight),
                  notes_dir=notes, events=events)
    return {
        "score": result["state"]["score"], "moves": result["state"]["move_count"],
        "illegal": result["illegal_moves"], "rejected": result["rejected_moves"],
        "terminal": result["terminal"],
    }, events


def run_pilot(count=GAMES):
    seeds = Random(SEED_GENERATOR).sample(range(100_000, 10_000_000), count)
    rows, trials = [], []
    frozen_replays = 0
    with TemporaryDirectory(prefix="drizzy-pilot-") as temporary:
        root = Path(temporary)
        workspace = Workspace(root / "policy.sqlite3")
        for index, seed in enumerate(seeds, start=1):
            policy = workspace.policy("2048")
            active_weight = policy["weight"]
            with TemporaryDirectory(dir=root) as notes:
                online, trace = run_episode(seed, active_weight, notes, trace=True)
            if active_weight == 0:
                # Both deterministic conditions start fresh with the same seed and weight.
                frozen = online
            else:
                with TemporaryDirectory(dir=root) as notes:
                    frozen, _ = run_episode(seed, 0, notes)
                frozen_replays += 1
            preview = {
                "game": index, "seed": seed, "version_before": policy["version"],
                "weight_before": active_weight,
                **{f"online_{key}": val for key, val in online.items()},
                **{f"frozen_{key}": val for key, val in frozen.items()},
                "score_delta": online["score"] - frozen["score"],
            }
            reason, ids = trial_evidence(list(trace.history))
            trial = evaluate(workspace, "2048", reason=reason, run_id=f"pilot:{index}", event_ids=ids)
            if trial:
                trials.append({"after_game": index, **trial})
            next_policy = workspace.policy("2048")
            rows.append({**preview, "version_after": next_policy["version"],
                         "weight_after": next_policy["weight"]})
            if index % 100 == 0:
                print(f"{index}/{count} games · policy v{next_policy['version']}", flush=True)
    return rows, trials, frozen_replays


def summarize(rows, trials, frozen_replays):
    start, end = rows[0], rows[-1]
    return {
        "games": len(rows), "frozen_replays": frozen_replays, "gate_seeds": SEEDS,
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
        "weight_end": end["weight_after"], "trials": trials,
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
    axes[0].legend(loc="upper right", frameon=False)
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
    if summary["trials"]:
        count = len(summary["trials"])
        cutoff = summary["trials"][-1]["after_game"]
        promoted = sum(item["promoted"] for item in summary["trials"])
        axes[2].axvspan(0, max(cutoff, len(rows) * .002), color="#e9a64f", alpha=.65)
        axes[2].annotate(f"{count} trials by game {cutoff} · {promoted} promoted",
                         xy=(cutoff, rows[cutoff-1]["version_after"]),
                         xytext=(min(len(rows) * .33, cutoff + len(rows) * .11), .73),
                         textcoords=("data", "axes fraction"), arrowprops={"arrowstyle":"-", "color":"#8d5a22"},
                         fontsize=9, color="#51361f")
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
    if parser.parse_args().redraw:
        with (OUT / "games.csv").open(encoding="utf-8", newline="") as handle:
            columns = ("game", "online_score", "frozen_score", "score_delta", "version_after")
            rows = [{key: int(row[key]) for key in columns} for row in csv.DictReader(handle)]
        result = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
        chart(rows, result, OUT / "improvement.png")
        return
    rows, trials, frozen_replays = run_pilot()
    result = summarize(rows, trials, frozen_replays)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "games.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    chart(rows, result, OUT / "improvement.png")
    print(json.dumps({key: value for key, value in result.items() if key != "trials"}, indent=2))


if __name__ == "__main__":
    main()
