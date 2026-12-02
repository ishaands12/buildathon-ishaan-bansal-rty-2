"""People play through the same gated harness tools as the agent."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import arcade
from games.registry import GAMES, make_game


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(arcade.build_router(GAMES, make_game))
    with TestClient(app) as test_client:
        yield test_client


def start(client, game, seed=11):
    response = client.post("/api/v1/sessions", json={"game": game, "seed": seed})
    assert response.status_code == 201, response.text
    return response.json()


def kinds(payload):
    return [event["type"] for event in payload["events"]]


def test_session_opens_with_fresh_public_state(client):
    session = start(client, "2048")
    assert session["game"] == "2048" and session["seed"] == 11
    assert session["state"]["move_count"] == 0 and session["state"]["score"] == 0
    assert session["moves"] and session["over"] is False
    assert kinds(session) == ["RUN_START"]
    assert "strategy_note" not in session["state"]


def test_random_seed_when_none_is_given(client):
    seeds = {client.post("/api/v1/sessions", json={"game": "2048"}).json()["seed"] for _ in range(4)}
    assert len(seeds) > 1


def test_legal_move_is_previewed_verified_and_changes_state(client):
    session = start(client, "2048")
    played = client.post(f"/api/v1/sessions/{session['id']}/move", json={"move": session["moves"][0]}).json()
    assert played["ok"] is True and played["state"]["move_count"] == 1
    assert played["state"]["board"] != session["state"]["board"]
    seen = kinds(played)
    assert "LOOKAHEAD" in seen and "MOVE_VERIFIED" in seen and "SCORE" in seen
    assert seen.index("LOOKAHEAD") < seen.index("MOVE_VERIFIED")
    assert all(event["id"] > session["events"][-1]["id"] for event in played["events"])


def test_illegal_move_is_rejected_and_state_is_unchanged(client):
    session = start(client, "2048")
    rejected = client.post(f"/api/v1/sessions/{session['id']}/move", json={"move": "diagonal"}).json()
    assert rejected["ok"] is False and rejected["error"]["type"] == "ILLEGAL_MOVE"
    assert rejected["error"]["hint"]
    assert rejected["state"] == session["state"] and rejected["moves"] == session["moves"]
    assert "ERROR" in kinds(rejected) and "MOVE_VERIFIED" not in kinds(rejected)


def test_hint_ranks_three_moves_without_mutating_the_game(client):
    session = start(client, "2048")
    hints = client.get(f"/api/v1/sessions/{session['id']}/hint").json()
    assert 1 <= len(hints) <= 3 and set(hints[0]) == {"move", "reward_delta", "rank"}
    assert [item["rank"] for item in hints] == sorted((item["rank"] for item in hints), reverse=True)
    assert all(item["move"] in session["moves"] for item in hints)
    again = client.get(f"/api/v1/sessions/{session['id']}/hint").json()
    assert again == hints
    probe = client.post(f"/api/v1/sessions/{session['id']}/move", json={"move": "diagonal"}).json()
    assert probe["state"] == session["state"]
    assert "LOOKAHEAD" not in kinds(probe)


def test_agent_move_plays_the_top_hint(client):
    session = start(client, "2048")
    best = client.get(f"/api/v1/sessions/{session['id']}/hint").json()[0]["move"]
    played = client.post(f"/api/v1/sessions/{session['id']}/agent").json()
    assert played["ok"] is True and played["move"] == best and played["state"]["move_count"] == 1
    assert any(event["type"] == "SCORE" and event["by"] == "agent" for event in played["events"])


def test_a_person_can_play_several_2048_moves(client):
    session = start(client, "2048")
    moves, score = session["moves"], 0
    for _ in range(12):
        played = client.post(f"/api/v1/sessions/{session['id']}/move", json={"move": moves[0]}).json()
        assert played["ok"] is True and played["reward_delta"] == played["state"]["score"] - score
        moves, score = played["moves"], played["state"]["score"]
    assert played["state"]["move_count"] == 12


def test_wordle_reaches_game_over_through_agent_moves(client):
    session = start(client, "wordle", seed=3)
    payload = session
    for _ in range(7):
        if payload["over"]:
            break
        payload = client.post(f"/api/v1/sessions/{session['id']}/agent").json()
    assert payload["over"] is True and payload["moves"] == [] and payload["state"]["solved"] is True
    assert "answer" not in str(payload["state"]).lower()
    assert kinds(payload)[-1] == "RUN_END"
    assert client.post(f"/api/v1/sessions/{session['id']}/agent").status_code == 409


@pytest.mark.parametrize("game", sorted(GAMES))
def test_every_registered_game_accepts_a_human_move(client, game):
    session = start(client, game, seed=5)
    played = client.post(f"/api/v1/sessions/{session['id']}/move", json={"move": session["moves"][0]}).json()
    assert played["ok"] is True and played["state"]["move_count"] == 1


def test_unknown_session_and_game_are_refused(client):
    assert client.get("/api/v1/sessions/nope/hint").status_code == 404
    assert client.post("/api/v1/sessions/nope/move", json={"move": "left"}).status_code == 404
    assert client.post("/api/v1/sessions/nope/agent").status_code == 404
    assert client.post("/api/v1/sessions", json={"game": "chess"}).status_code == 422


@pytest.mark.parametrize("field", ["gender", "caste", "religion", "race", "region", "age", "disability", "answer"])
def test_extra_fields_are_rejected(client, field):
    assert client.post("/api/v1/sessions", json={"game": "2048", field: "x"}).status_code == 422
    session = start(client, "2048")
    response = client.post(f"/api/v1/sessions/{session['id']}/move", json={"move": "left", field: "x"})
    assert response.status_code == 422


def test_oldest_sessions_are_dropped_at_the_cap(client, monkeypatch):
    monkeypatch.setattr(arcade, "MAX_SESSIONS", 3)
    first = start(client, "2048")
    for _ in range(3):
        start(client, "2048")
    assert client.get(f"/api/v1/sessions/{first['id']}/hint").status_code == 404
