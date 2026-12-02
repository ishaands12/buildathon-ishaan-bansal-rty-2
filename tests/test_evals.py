import json

from evals.compare import SEEDS, bare_run, harness_run, model_plans, slide, summarize


class StubModel:
    def request(self, instruction, boards):
        if "without tools" in instruction:
            return json.dumps([[seed, "LDRULDRULDRU"] for seed in SEEDS])
        return json.dumps([[seed, "LDUR", "Keep the strongest tile anchored."] for seed in SEEDS])


def test_eval_preserves_model_plans_and_calculates_metrics():
    model = StubModel()
    bare_plan = model_plans(model, [], harnessed=False)[0]
    harness_plan = model_plans(model, [], harnessed=True)[0]
    bare = bare_run(0, bare_plan, 60)
    harnessed = harness_run(0, harness_plan, 60)
    assert bare["seed"] == harnessed["seed"] == 0
    assert harnessed["illegal_moves"] == 0
    results = {"bare": {"summary": summarize([bare])}, "harnessed": {"summary": summarize([harnessed])}}
    table = slide(results)
    assert f"{bare['score']:,.1f}" in table and f"{harnessed['score']:,.1f}" in table
