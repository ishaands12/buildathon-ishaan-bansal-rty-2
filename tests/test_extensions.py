from games.line_four import LineFour
from games.mine_survey import MineSurvey
from games.quest import Blueprint, DEFAULT_QUEST, Quest
from harness.agent_loop import play


def test_four_in_a_row_ends_match_without_mutating_preview():
    game = LineFour()
    for column in ("1", "2", "1", "2", "1", "2"):
        game.apply_move(column)
    before = game.get_state()
    assert game.simulate_move("1")["reward_delta"] == 1
    assert game.get_state() == before
    assert game.apply_move("1")["new_state"]["winner"] == 1
    assert not game.legal_moves()


def test_mine_preview_only_uses_visible_constraints():
    games = [MineSurvey(), MineSurvey()]
    games[0].mines = {(1, 1), (4, 1), (4, 2), (4, 3)}
    games[1].mines = {(1, 1), (1, 4), (2, 4), (3, 4)}
    for move in games[0].legal_moves():
        assert games[0].simulate_move(move) == games[1].simulate_move(move)
    assert games[0].apply_move("4,1")["new_state"]["lost"]
    assert not games[1].apply_move("4,1")["new_state"]["lost"]


def test_quest_blueprint_changes_the_game_and_is_solved_with_shared_runner(tmp_path):
    layout = DEFAULT_QUEST.model_dump()
    layout["title"] = "Remixed Archive"
    layout["energy"] = 3
    game = Quest(blueprint=Blueprint.model_validate(layout))
    assert "Observatory" not in game.legal_moves()
    summary = play(game, notes_dir=tmp_path)
    assert summary["terminal"] and summary["state"]["won"]
    assert summary["state"]["title"] == "Remixed Archive"
    assert summary["state"]["energy"] == 2
