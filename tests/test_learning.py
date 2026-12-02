"""The replay gate: what it promotes, what it rejects, and what it leaves untouched."""

from dashboard.workspace import (CONFIRM_SEEDS, SEEDS, Workspace, decode, encode, evaluate, feature_names,
                                 next_candidate, weighted_move)
from games.game2048 import Game2048
from games.wordle import Wordle
from harness.agent_loop import lookahead
from harness.tools import Tools


def scripted(candidate_score, *, baseline_score=1000, terminal=True, rejected=0, calls=None):
    """A replay runner with fixed outcomes. Scores vary a little by seed so spread is not zero."""
    def runner(jobs):
        if calls is not None:
            calls.append(list(jobs))
        results = []
        for _game, weight, seed in jobs:
            if weight == 0:
                results.append(dict(score=baseline_score + seed % 7, rejected=0, terminal=True))
            else:
                score = candidate_score(seed) if callable(candidate_score) else candidate_score
                results.append(dict(score=score + seed % 5, rejected=rejected, terminal=terminal))
        return results
    return runner


def test_weight_keys_round_trip_and_zero_means_no_adjustment():
    assert decode(0) == {} and encode({}) == 0
    assert decode(4) == {"reward": 4}
    key = encode({"pairs": 6.0, "blanks": -3.0, "gain": 0})
    assert key == "blanks=-3 pairs=+6" and decode(key) == {"blanks": -3.0, "pairs": 6.0}


def test_starting_policy_plays_exactly_like_the_adapter_ranking():
    game = Game2048(11)
    for _ in range(40):
        tools = Tools(game)
        moves = game.legal_moves()
        assert weighted_move(game.get_state(), moves, tools, 0) == lookahead(game.get_state(), moves, tools)
        game.apply_move(moves[0])


def test_adapters_without_features_keep_the_reward_weight_candidates():
    assert feature_names("2048") == ["blanks", "corner", "disorder", "gain", "pairs", "rough"]
    assert feature_names("wordle") == [] and Wordle(1).preview_features({}) == {}
    assert next_candidate("wordle", 0, "completed run", []) == (1, None, False)
    candidate, step, recheck = next_candidate("2048", 0, "completed run", [])
    assert isinstance(candidate, str) and step[0] in feature_names("2048") and not recheck


def test_a_higher_score_at_the_attempt_cap_is_promoted_after_confirmation(tmp_path):
    workspace = Workspace(tmp_path / "policy.db")
    trial = evaluate(workspace, "2048", runner=scripted(5000, terminal=False))
    assert trial["promoted"] and trial["stage"] == "confirm" and len(trial["pairs"]) == len(SEEDS)
    assert trial["confirm"]["seeds"] == len(CONFIRM_SEEDS) and trial["confirm"]["wins"] == len(CONFIRM_SEEDS)
    policy = workspace.policy("2048")
    assert policy["weight"] == trial["candidate"] and policy["version"] == 1 and policy["history"] == [0]


def test_a_screen_failure_is_rejected_without_spending_confirmation_seeds(tmp_path):
    calls = []
    trial = evaluate(Workspace(tmp_path / "policy.db"), "2048", runner=scripted(900, calls=calls))
    assert not trial["promoted"] and trial["stage"] == "screen" and trial["confirm"] is None
    assert {seed for call in calls for _, _, seed in call} == set(SEEDS)


def test_a_screen_win_that_does_not_hold_on_confirmation_seeds_is_rejected(tmp_path):
    lucky = lambda seed: 5000 if seed in SEEDS else (1400 if seed % 2 else 600)
    workspace = Workspace(tmp_path / "policy.db")
    trial = evaluate(workspace, "2048", runner=scripted(lucky))
    assert trial["screen"]["wins"] == len(SEEDS) and trial["stage"] == "confirm"
    assert not trial["promoted"] and workspace.policy("2048")["weight"] == 0


def test_more_rejected_moves_block_promotion_even_with_a_higher_score(tmp_path):
    trial = evaluate(Workspace(tmp_path / "policy.db"), "2048", runner=scripted(5000, rejected=1))
    assert not trial["promoted"]


def test_promotion_reuses_candidate_replays_as_the_next_baseline(tmp_path):
    workspace = Workspace(tmp_path / "policy.db")
    first = evaluate(workspace, "2048", runner=scripted(5000))
    calls = []
    second = evaluate(workspace, "2048", runner=scripted(900, calls=calls))
    assert second["against"] == first["candidate"]
    assert all(weight != first["candidate"] for call in calls for _, weight, _ in call)


def test_screen_only_rejections_get_one_confirmation_recheck(tmp_path):
    workspace = Workspace(tmp_path / "policy.db")
    screened = []
    while True:
        trial = evaluate(workspace, "2048", runner=scripted(900))
        if trial["recheck"]:
            break
        screened.append(trial["candidate"])
    assert len(screened) == len(set(screened)) == 24
    assert trial["candidate"] == screened[0] and trial["stage"] == "confirm" and not trial["promoted"]
    remaining = 0
    while evaluate(workspace, "2048", runner=scripted(900)):
        remaining += 1
    assert remaining == 23 and workspace.policy("2048")["version"] == 0
