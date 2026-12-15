"""Batches and cross-run comparison (methodology §2, §6; D16; X8)."""

import random

import pytest

from experiments import batch as batches
from experiments.compare import bootstrap_ci, compare, holm, permutation_p
from experiments.manifest import Registry
from experiments.runner import Runner

SPEC = {
    "name": "t",
    "base": {"params": {"k": 5, "l_max": 3, "w": 4, "g_max": 16}, "budgets": {"cycles": 25}},
    "conditions": {
        "random": {"arm": "scripted-random", "actor": {"kind": "scripted-random"}},
        "heuristic": {"arm": "scripted-heuristic", "actor": {"kind": "scripted-heuristic"}},
        "fw": {"arm": "free-write", "actor": {"kind": "scripted-mutate"}, "params": {"g_max": "n"}},
    },
    "sweep": {"params.n": [12, 16], "encoding.op_naming": ["named", "opaque"]},
    "seeds": [1, 2, 3],
    "compare": [{"treatment": "heuristic", "control": "random"}, {"treatment": "fw", "control": "random"}],
}


def test_expand_is_the_full_cross_product_with_shared_seeds():
    spec = batches.BatchSpec.model_validate(SPEC)
    cells = batches.expand(spec)
    assert len(cells) == 3 * 2 * 2 * 3
    for cell, m in cells:
        assert m.substrate_seed == m.encoding.rendering_seed == m.actor.seed == cell["seed"]
        assert m.params.n == cell["params.n"] and m.encoding.op_naming == cell["encoding.op_naming"]
        if m.arm == "free-write":
            assert m.params.g_max == m.params.n
    assert len({m.run_id() for _, m in cells}) == len(cells)


def test_register_records_every_run_before_any_runs(tmp_path):
    spec = batches.BatchSpec.model_validate(SPEC)
    members = batches.register(spec, tmp_path)
    reg = Registry(tmp_path)
    assert all(reg.is_registered(m["run_id"]) for m in members)
    assert not any((tmp_path / m["run_id"] / "events.sqlite").exists() for m in members)
    assert batches.members(tmp_path, "t") == members


def test_compare_reports_differences_and_x8(tmp_path):
    spec = batches.BatchSpec.model_validate(SPEC)
    for cell, m in batches.expand(spec):
        Runner(tmp_path, m).start()
    batches.register(spec, tmp_path)
    report = compare(tmp_path, "t")
    assert len(report["comparisons"]) == 2 * 4  # two comparisons, four sweep cells
    fw = [r for r in report["comparisons"] if r["treatment"] == "fw"][0]
    assert not any(e["measure"].startswith("X5") for e in fw["measures"])  # no laws in free-write
    for r in report["comparisons"]:
        for e in r["measures"]:
            assert e["ci95"][0] <= e["difference"] <= e["ci95"][1] + 1e-9
            assert 0 < e["p"] <= 1 and e["p"] <= e["p_holm"] <= 1
    # Scripted actors never read the text, so encodings can't change their numbers.
    assert report["x8_invariance"] and all(x["encodings"] == 2 for x in report["x8_invariance"])
    named = {(r["treatment"], r["cell"]["params.n"]): r for r in report["comparisons"]
             if r["cell"]["encoding.op_naming"] == "named"}
    for r in report["comparisons"]:
        if r["cell"]["encoding.op_naming"] == "opaque":
            twin = named[(r["treatment"], r["cell"]["params.n"])]
            assert [e["difference"] for e in r["measures"]] == [e["difference"] for e in twin["measures"]]


def test_statistics():
    rng = random.Random(1)
    assert permutation_p([10, 11, 12, 13], [0, 1, 2, 3], rng) < 0.05
    assert permutation_p([1, 2, 3], [1, 2, 3], rng) == pytest.approx(1.0)
    lo, hi = bootstrap_ci([10, 11, 12], [0, 1, 2], rng)
    assert 8 <= lo <= 10 <= hi <= 12
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
