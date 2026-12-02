"""The builder agent: guardrails, retry loop, publish, and play on the unchanged harness."""

import hashlib
from pathlib import Path

import pytest

from games import forge as game_forge
from harness.agent_loop import play

ROOT = Path(__file__).resolve().parents[1]
GOOD = next((ROOT / "state" / "forged").glob("tic-tac-toe-*.py")).read_text(encoding="utf-8")


def reply(code, name="Pocket Tic Tac Toe"):
    return f"### NAME\n{name}\n\n### SKILL\nUse simulate_move, then apply the best move.\n\n### CODE\n```python\n{code}```\n"


class FakeModel:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def write(self, messages):
        self.seen.append(messages[-1]["content"])
        return self.replies.pop(0), "fake-model"


@pytest.fixture
def cleanup():
    before = {path.name for path in game_forge.SKILLS.iterdir()}
    yield
    for path in game_forge.SKILLS.iterdir():
        if path.name not in before:
            for item in path.iterdir():
                item.unlink()
            path.rmdir()


def core_digest():
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (ROOT / "harness").glob("*.py")}


@pytest.mark.parametrize("snippet", [
    "import os\n", "import subprocess\n", "from pathlib import Path\n", "x = open('f')\n",
    "x = eval('1')\n", "x = ().__class__\n", "x = __import__('os')\n",
    "import random\nx = random._os\n", "import copy\nx = copy.types\n", "import random\nr = random\n",
    "import random as r\n", "from random import _os\n", "import collections\nx = collections.abc\n",
    "try:\n    pass\nexcept:\n    pass\n", "x = getattr(1, 'real')\n",
])
def test_code_guardrails_reject_unsafe_modules(snippet):
    assert game_forge.code_guardrails(snippet + GOOD)


def test_code_guardrails_accept_the_published_game():
    assert game_forge.code_guardrails(GOOD) == []


def test_forge_retries_after_a_rejection_then_publishes_a_playable_game(tmp_path, cleanup):
    digest = core_digest()
    model = FakeModel(reply("import os\n" + GOOD), reply(GOOD))
    stages = []
    meta = game_forge.forge("Tic-tac-toe on a 3x3 board against a random opponent.", data_dir=tmp_path,
                            model=model, report=lambda stage, status, detail="": stages.append((stage, status)))
    assert ("guardrails", "retry") in stages and stages[-1] == ("publish", "passed")
    assert "os" in model.seen[1] and len(meta["attempts"]) == 2
    assert all(game["terminal"] and game["rejected"] == 0 for game in meta["playtest"])
    registry = {}
    assert game_forge.load_forged(tmp_path, registry)[0]["id"] == meta["id"]
    summary = play(registry[meta["id"]](5), budget=1, notes_dir=tmp_path / "notes")
    assert summary["state"]["move_count"] >= 1 and summary["rejected_moves"] == 0
    assert digest == core_digest()


def test_forge_publishes_nothing_when_every_attempt_fails_the_playtest(tmp_path, cleanup):
    broken = GOOD.replace("def legal_moves(self):", "def legal_moves(self):\n        return ['stuck']\n\n    def _unused(self):")
    model = FakeModel(*[reply(broken)] * game_forge.MAX_ATTEMPTS)
    with pytest.raises(game_forge.ForgeError):
        game_forge.forge("A game that never ends, to test the gate.", data_dir=tmp_path, model=model)
    assert not list((tmp_path / "forged").glob("*.py")) and not list((tmp_path / "forged").glob("*.json"))
    stats = game_forge.build_stats(tmp_path)
    assert stats["failed"] == 1 and stats["drafts_rejected"] == game_forge.MAX_ATTEMPTS


@pytest.mark.parametrize("prompt", [
    "A game that ranks players by their religion and caste.",
    "A casino betting game with real money stakes.",
])
def test_forge_declines_biased_or_harmful_requests(tmp_path, prompt):
    with pytest.raises(game_forge.ForgeError):
        game_forge.forge(prompt, data_dir=tmp_path, model=FakeModel())
