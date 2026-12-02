import json

from games.wordle import Wordle, feedback
from harness.agent_loop import play
from harness.events import Events


def test_duplicate_letters_match_only_the_remaining_inventory():
    assert feedback("apple", "maple") == ("yellow", "gray", "green", "green", "green")
    assert feedback("sheep", "spice") == ("green", "gray", "yellow", "gray", "yellow")


def test_lookahead_is_identical_for_different_hidden_answers():
    left = Wordle(answer="ocean")
    right = Wordle(answer="zebra")
    for move in left.legal_moves():
        before = left.get_state()
        preview = left.simulate_move(move)
        assert preview == right.simulate_move(move)
        assert set(preview["resulting_state"]) == {"partition_sizes"}
        assert sum(preview["resulting_state"]["partition_sizes"]) == len(left.candidates)
        assert not any(answer in json.dumps(preview) for answer in left.legal_moves())
        assert left.get_state() == before


def test_same_agent_loop_solves_and_candidates_shrink(tmp_path):
    events = Events()
    game = Wordle(answer="glaze")
    start = game.get_state()["candidate_count"]
    result = play(game, notes_dir=tmp_path, events=events)
    counts = [event["state"]["candidate_count"] for event in events.history if event["type"] == "SCORE"]
    assert all(a > b for a, b in zip([start, *counts], counts))
    assert counts[-1] == 0
    assert result["state"]["solved"] and result["terminal"]
    assert "## Lessons" in (tmp_path / "wordle.md").read_text()
