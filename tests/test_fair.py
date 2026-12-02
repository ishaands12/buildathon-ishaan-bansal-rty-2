"""The fair benchmark, offline: a scripted model stands in for the provider."""

import json

from evals import fair
from games.game2048 import DIRECTIONS, Game2048


class FakeModel:
    """Replies with a fixed word, or with whatever a function of the context returns."""

    model = "fake-model"

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0
        self.contexts = []

    def ask(self, instruction, context):
        self.calls += 1
        self.contexts.append((instruction, context))
        return self.reply(context) if callable(self.reply) else self.reply


def seed_with_illegal_opening():
    for seed in range(200):
        blocked = [move for move in DIRECTIONS if move not in Game2048(seed).legal_moves()]
        if blocked:
            return seed, blocked[0]
    raise AssertionError("No seed has an illegal opening direction")


def test_parse_move_takes_the_first_direction_word():
    assert fair.parse_move("Left.") == "left"
    assert fair.parse_move("I would go UP, then right") == "up"
    assert fair.parse_move("banana") is None and fair.parse_move(None) is None


def test_bare_illegal_proposal_is_counted_and_uses_the_turn():
    seed, blocked = seed_with_illegal_opening()
    opening = Game2048(seed).get_state()
    model = FakeModel(blocked)
    run = fair.bare_run(seed, model, turns=7)
    assert model.calls == 7
    assert run["illegal"] == 7 and run["moves"] == 0 and run["score"] == 0
    assert run["max_tile"] == max(map(max, opening["board"]))
    unreadable = fair.bare_run(seed, FakeModel("banana"), turns=4)
    assert unreadable["illegal"] == 4 and unreadable["moves"] == 0


def test_bare_arm_sees_no_legal_moves_or_previews_and_skips_unavailable_turns():
    model = FakeModel(None)
    run = fair.bare_run(3, model, turns=5)
    assert run["unavailable"] == 5 and run["illegal"] == 0 and run["moves"] == 0
    instruction, context = model.contexts[0]
    assert set(context) == {"state", "recent_moves"}
    assert "legal_moves" not in instruction and "preview" not in instruction


def test_bare_arm_applies_legal_replies_directly():
    run = fair.bare_run(0, FakeModel(lambda context: Game2048(0).legal_moves()[0]), turns=1)
    assert run["moves"] == 1 and run["illegal"] == 0


def test_harness_arm_never_applies_an_illegal_move():
    seed, blocked = seed_with_illegal_opening()
    applied = []

    class Watched(Game2048):
        def apply_move(self, move):
            applied.append((move, move in self.legal_moves()))
            return super().apply_move(move)

    run = fair.harness_model_run(seed, FakeModel("banana"), turns=12, game_factory=Watched)
    live = [item for item in applied if item[0] != "banana"]
    assert live and all(legal for _, legal in applied)
    assert run["illegal"] == 9 and run["recoveries"] == 3 and run["moves"] == 3
    assert run["rejected"] == 9 and run["fallbacks"] == 0


def test_harness_arm_gets_previews_and_falls_back_when_the_model_is_unavailable():
    model = FakeModel(None)
    run = fair.harness_model_run(1, model, turns=6)
    _, context = model.contexts[0]
    assert set(context) == {"state", "recent_moves", "legal_moves", "previews"}
    assert set(context["previews"]) == set(context["legal_moves"])
    assert run["fallbacks"] == 6 and run["illegal"] == 0 and run["moves"] == 6
    assert run["score"] == fair.harness_lookahead_run(1, 6)["score"]


def test_paired_statistics():
    first = [{"seed": 0, "score": 10}, {"seed": 1, "score": 4}, {"seed": 2, "score": 7}, {"seed": 3, "score": 1}]
    second = [{"seed": 0, "score": 4}, {"seed": 1, "score": 8}, {"seed": 2, "score": 7}]
    assert fair.paired(first, second) == {"mean_delta": 0.7, "wins": 1, "losses": 1, "ties": 1}
    assert fair.paired([], []) == {"mean_delta": 0.0, "wins": 0, "losses": 0, "ties": 0}


def test_benchmark_output_has_the_published_schema(tmp_path):
    def first_legal(context):
        return context.get("legal_moves", ["left"])[0]

    out = tmp_path / "fair.json"
    result = fair.benchmark(FakeModel(first_legal), [0, 1], turns=5, workers=2, out=out)
    assert json.loads(out.read_text()) == json.loads(json.dumps(result))
    assert set(result) == {"created", "game", "model", "seeds", "turn_cap", "method", "arms", "paired", "notes"}
    assert result["game"] == "2048" and result["seeds"] == [0, 1] and result["turn_cap"] == 5
    assert list(result["arms"]) == ["bare_model", "harness_model", "harness_lookahead", "random_legal"]
    labels = [arm["label"] for arm in result["arms"].values()]
    assert labels == ["Model alone", "Model + harness", "Harness, no model", "Random legal moves"]
    for arm in result["arms"].values():
        assert set(arm) == {"label", "runs", "mean_score", "illegal_total"}
        assert [run["seed"] for run in arm["runs"]] == [0, 1]
        for run in arm["runs"]:
            assert {"seed", "score", "illegal", "max_tile", "moves", "unavailable", "fallbacks"} <= set(run)
        assert arm["illegal_total"] == sum(run["illegal"] for run in arm["runs"])
    assert set(result["paired"]) == {"harness_model_vs_bare_model", "harness_model_vs_harness_lookahead"}
    for comparison in result["paired"].values():
        assert set(comparison) == {"mean_delta", "wins", "losses", "ties"}
        assert comparison["wins"] + comparison["losses"] + comparison["ties"] == 2
    assert result["arms"]["harness_model"]["illegal_total"] == 0
    assert isinstance(result["notes"], list) and result["notes"]


def test_time_budget_leaves_out_whole_seeds_from_every_arm():
    result = fair.benchmark(FakeModel("left"), [0, 1, 2], turns=2, workers=2, deadline=-1)
    assert result["seeds"] == [] and all(not arm["runs"] for arm in result["arms"].values())
    assert any("Time budget reached" in note for note in result["notes"])
