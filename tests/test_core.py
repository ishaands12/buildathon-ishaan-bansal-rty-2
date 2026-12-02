from games.game2048 import Game2048, collapse
from harness.agent_loop import play
from harness.tools import Tools


def test_full_game_is_legal_and_terminates(tmp_path):
    result = play(Game2048(seed=11), notes_dir=tmp_path)
    assert result["terminal"]
    assert result["state"]["move_count"] > 0
    assert result["illegal_moves"] == 0
    assert max(map(max, result["state"]["board"])) >= 512


def test_illegal_attempt_and_preview_leave_game_and_rng_unchanged():
    game = Game2048(seed=2)
    tools = Tools(game)
    before = game.get_state()
    rng = game.random.getstate()
    outcome = tools.apply_move("diagonal")
    assert not outcome["ok"] and outcome["error"]["type"] == "ILLEGAL_MOVE"
    preview = tools.simulate_move(tools.legal_moves()["moves"][0])
    assert "resulting_state" in preview and "reward_delta" in preview
    assert game.get_state() == before
    assert game.random.getstate() == rng


def test_merge_once():
    assert collapse([2, 2, 2, 2]) == ([4, 4, 0, 0], 8)
    assert collapse([4, 0, 2, 2]) == ([4, 4, 0, 0], 4)
