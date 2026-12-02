"""Model roles run offline here with a scripted brain: the harness must still be in charge."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import agents
from games.game2048 import Game2048
from games.registry import GAMES
from harness.agent_loop import play
from harness.events import Events


class Bus(Events):
    def __init__(self):
        super().__init__()
        self.said = []

    def say(self, role, message, event_id):
        self.said.append((role, message, event_id))


class ScriptedBrain:
    model = "scripted"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.contexts = []

    def request(self, instruction, context, **_):
        self.contexts.append((instruction, context))
        reply = self.replies.pop(0) if self.replies else '{"move": "left", "why": "default"}'
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_model_player_reads_memory_and_its_legal_move_is_verified(tmp_path):
    (tmp_path / "2048.md").write_text("Keep the big tile in a corner.\n\n## Lessons\n- Coach: avoid moving up.\n", encoding="utf-8")
    bus = Bus()
    game = Game2048(11)
    legal = game.legal_moves()[0]
    brain = ScriptedBrain(json.dumps({"move": legal, "why": "keeps the corner"}))
    summary = play(game, agents.LivePlayer(brain, bus), budget=1, events=bus, notes_dir=tmp_path)
    context = brain.contexts[0][1]
    assert context["strategy_note"] == "Keep the big tile in a corner." and context["lessons"] == ["- Coach: avoid moving up."]
    assert set(context["previews"]) <= set(context["legal_moves"])
    kinds = [event["type"] for event in bus.history]
    assert "MODEL_MOVE" in kinds and "MOVE_VERIFIED" in kinds and summary["rejected_moves"] == 0
    assert bus.said and bus.said[0][0] == "Player · model"


def test_illegal_model_proposals_are_rejected_then_recovered(tmp_path):
    bus = Bus()
    brain = ScriptedBrain(*['{"move": "diagonal", "why": "looks fast"}'] * 3)
    summary = play(Game2048(11), agents.LivePlayer(brain, bus), budget=5, events=bus, notes_dir=tmp_path)
    errors = [event for event in bus.history if event["type"] == "ERROR"]
    assert len(errors) == 3 and all(event["error_type"] == "ILLEGAL_MOVE" for event in errors)
    assert summary["illegal_moves"] == 3 and summary["recoveries"] == 1
    assert summary["state"]["move_count"] >= 1


def test_player_falls_back_to_ranked_lookahead_after_its_call_budget(tmp_path):
    bus = Bus()
    player = agents.LivePlayer(ScriptedBrain(), bus, max_calls=2)
    play(Game2048(3), player, budget=6, events=bus, notes_dir=tmp_path)
    kinds = [event["type"] for event in bus.history]
    assert kinds.count("MODEL_MOVE") == 2 and kinds.count("MODEL_BUDGET") == 1


def test_coach_reply_only_links_events_that_exist():
    events = [{"id": 4, "type": "ERROR", "hint": "Choose a move returned by legal_moves."},
              {"id": 9, "type": "RECOVERY", "hint": "Applied left successfully."}]
    text, linked = agents.coach_reply(ScriptedBrain('{"reply": "It recovered at event 9.", "event_id": 9}'), events, "What happened?", [])
    assert text == "It recovered at event 9." and linked == 9
    _, invented = agents.coach_reply(ScriptedBrain('{"reply": "See event 77.", "event_id": 77}'), events, "What happened?", [])
    assert invented is None


@pytest.mark.parametrize("profile, style, difficulty", [
    (dict(moves=2), "Newcomer", "keep"),
    (dict(games=4, wins=3, moves=40, hints=16), "Careful planner", "harder"),
    (dict(games=5, wins=1, moves=50, agent_moves=30), "Delegator", "easier"),
    (dict(games=3, wins=1, moves=30, rejected=6), "Rule tester", "keep"),
    (dict(games=4, wins=2, moves=60, hints=2), "Improviser", "keep"),
])
def test_play_style_is_rule_based_and_reproducible(profile, style, difficulty):
    label, reasons, level = agents.play_style(agents.Profile(**profile))
    assert (label, level) == (style, difficulty) and reasons


def test_director_brief_and_profile_guardrails():
    brief = agents.remix_brief(agents.Profile(games=4, wins=4, moves=40), "a lighthouse keeper")
    assert "raise the difficulty" in brief and "lighthouse keeper" in brief and "five distinct story beats" in brief
    started = []

    async def start_remix(game, prompt):
        started.append((game, prompt))
        return {"id": "job-1"}

    app = FastAPI()
    app.include_router(agents.build_router(GAMES, start_remix))
    client = TestClient(app)
    reply = client.post("/api/v1/director/personalise", json={"game": "2048", "profile": {"games": 2, "wins": 2, "moves": 30}})
    assert reply.status_code == 202 and reply.json()["difficulty"] == "harder" and started[0][0] == "2048"
    for trait in ("gender", "caste", "religion", "race", "region", "age", "disability", "name"):
        refused = client.post("/api/v1/director/style", json={"moves": 5, trait: "x"})
        assert refused.status_code == 422
    assert client.post("/api/v1/director/personalise", json={"game": "nope", "profile": {}}).status_code == 404
