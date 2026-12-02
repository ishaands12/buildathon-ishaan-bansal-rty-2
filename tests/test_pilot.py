from random import Random

from dashboard.workspace import CONFIRM_SEEDS, SEEDS
from evals.pilot import (GAMES, HELDOUT_GENERATOR, HELDOUT_SEEDS, SEED_GENERATOR, run_episode, run_pilot,
                         summarize)


def test_frozen_policy_is_reproducible_across_fresh_runs(tmp_path):
    first, _ = run_episode(741_820, 0, tmp_path / "first", trace=True)
    second, _ = run_episode(741_820, 0, tmp_path / "second")
    assert first == second


def test_pilot_records_policy_only_after_playing_each_fresh_seed():
    rows, trials, frozen_replays = run_pilot(4, confirm_seeds=CONFIRM_SEEDS[:4], workers=2)
    assert {row["seed"] for row in rows}.isdisjoint({*SEEDS, *CONFIRM_SEEDS})
    assert len({row["seed"] for row in rows}) == 4
    assert all(previous["version_after"] == following["version_before"]
               for previous, following in zip(rows, rows[1:]))
    assert all(row["score_delta"] == 0 for row in rows if row["weight_before"] == 0)
    summary = summarize(rows, trials, frozen_replays)
    assert summary["online_wins"] + summary["ties"] + summary["online_losses"] == 4


def test_held_out_seeds_are_unseen_by_the_pilot_and_the_gate():
    pilot = set(Random(SEED_GENERATOR).sample(range(100_000, 10_000_000), GAMES))
    held = set(Random(HELDOUT_GENERATOR).sample(range(40_000_000, 50_000_000), HELDOUT_SEEDS))
    assert len(held) == HELDOUT_SEEDS
    assert held.isdisjoint(pilot | {*SEEDS, *CONFIRM_SEEDS})
