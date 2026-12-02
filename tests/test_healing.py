from games.game2048 import Game2048
from harness.agent_loop import RECOVERY_NOTE, play
from harness.events import Events
from harness.memory import Memory
from harness.tools import Tools


def test_recovery_links_three_errors_and_persists_note(tmp_path):
    events = Events()
    run = play(Game2048(11), budget=12, events=events, notes_dir=tmp_path, inject_failures=3)
    trace = list(events.history)
    failures = [event for event in trace if event["type"] == "ERROR"]
    recovery = next(event for event in trace if event["type"] == "RECOVERY")
    strategy = next(event for event in trace if event["type"] == "STRATEGY")
    assert len(failures) == run["illegal_moves"] == 3
    assert recovery["error_id"] == failures[-1]["id"]
    assert recovery["related_ids"] == [event["id"] for event in failures] + [strategy["id"]]
    assert run["recoveries"] == 1
    assert (tmp_path / "2048.md").read_text().strip() == RECOVERY_NOTE

    second = play(Game2048(11), budget=1, events=events, notes_dir=tmp_path)
    beginning = events.history[0]
    assert beginning["type"] == "RUN_START"
    assert beginning["state"]["move_count"] == beginning["state"]["score"] == 0
    assert second["loaded_note"] == RECOVERY_NOTE
    memory = Memory.load("2048", tmp_path)
    assert "# 2048 skill" in memory.skill and memory.rolling_summary == []


def test_corruption_is_detected_and_rng_is_restored(tmp_path):
    game = Game2048(11)
    original = game.get_state(), game.random.getstate()
    tools = Tools(game, verify=True, corrupt_once=True)
    move = game.legal_moves()[0]
    tools.simulate_move(move)
    assert tools.apply_move(move)["error"]["type"] == "VERIFY_FAIL"
    assert (game.get_state(), game.random.getstate()) == original

    events = Events()
    play(game, budget=4, events=events, notes_dir=tmp_path, corrupt_once=True)
    verification = next(event for event in events.history if event["type"] == "VERIFY_FAIL")
    recovery = next(event for event in events.history if event["type"] == "RECOVERY")
    assert recovery["error_id"] == verification["id"]


def test_risky_move_has_to_be_previewed():
    game = Game2048(11)
    tools = Tools(game, verify=True)
    move = next(move for move in game.legal_moves() if game.requires_simulation(move))
    assert tools.apply_move(move)["error"]["type"] == "SIMULATION_REQUIRED"
    tools.simulate_move(move)
    assert tools.apply_move(move)["ok"]
