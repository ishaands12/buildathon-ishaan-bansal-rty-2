"""Paired comparisons of 2048 policies on fresh seeds, outside the learning loop.

    python3 -m evals.sweep            # every single-step neighbour of the starting policy

The sweep is a diagnostic: it shows which one-step weight changes help on a
larger seed set than the gate uses. The learning loop never reads its output.
"""

import json
import sys
from random import Random
from statistics import mean

from dashboard.workspace import STEPS, encode, feature_names, run_jobs

SWEEP_SEEDS = 48
SWEEP_GENERATOR = 77_120_226


def bootstrap_ci(deltas, *, draws=10_000, seed=12_022_026):
    """95% percentile bootstrap interval for the mean of paired deltas."""
    rng = Random(seed)
    count = len(deltas)
    means = sorted(mean(rng.choices(deltas, k=count)) for _ in range(draws))
    return [round(means[int(draws * 0.025)], 1), round(means[int(draws * 0.975) - 1], 1)]


def paired(game, baseline, candidate, seeds, *, runner=run_jobs, budget=None):
    """Play both policies on the same seeds and summarise candidate minus baseline."""
    seeds = list(seeds)
    extra = () if budget is None else (budget,)
    results = runner([(game, baseline, seed, *extra) for seed in seeds]
                     + [(game, candidate, seed, *extra) for seed in seeds])
    old, new = results[:len(seeds)], results[len(seeds):]
    deltas = [b["score"] - a["score"] for a, b in zip(old, new)]
    return dict(
        seeds=len(seeds), baseline_mean=round(mean(run["score"] for run in old), 1),
        tuned_mean=round(mean(run["score"] for run in new), 1),
        paired_mean_delta=round(mean(deltas), 1), ci95=bootstrap_ci(deltas),
        wins=sum(d > 0 for d in deltas), losses=sum(d < 0 for d in deltas),
        ties=sum(d == 0 for d in deltas),
        baseline_at_cap=sum(not run["terminal"] for run in old),
        tuned_at_cap=sum(not run["terminal"] for run in new),
        baseline_rejected=sum(run["rejected"] for run in old),
        tuned_rejected=sum(run["rejected"] for run in new),
    )


def main():
    seeds = Random(SWEEP_GENERATOR).sample(range(20_000_000, 30_000_000), SWEEP_SEEDS)
    rows = []
    for step in STEPS:
        for name in feature_names("2048"):
            candidate = encode({name: step})
            stats = paired("2048", 0, candidate, seeds)
            rows.append({"candidate": candidate, **stats})
            print(f"{candidate:>14}  delta {stats['paired_mean_delta']:>8}  ci {stats['ci95']}  "
                  f"wins {stats['wins']}/{stats['seeds']}", flush=True)
    json.dump(rows, sys.stdout if "--json" in sys.argv else open("/dev/null", "w"))


if __name__ == "__main__":
    main()
