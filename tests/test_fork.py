"""Forks and the X3/X4 measures (methodology §5)."""

import pytest

from experiments.fork import choose_region, dependence_report, fork_manifest, made_mask
from experiments.log import EventLog
from experiments.manifest import ActorSpec, Budgets, Manifest, dump
from experiments.replay import replay, states
from experiments.runner import Runner
from substrate.params import Rung0Params


def parent(tmp_path, arm="scripted-heuristic"):
    m = Manifest(arm=arm, params=Rung0Params(n=256, k=16, l_max=4, w=4),
                 actor=ActorSpec(kind=arm, seed=3), budgets=Budgets(cycles=120), checkpoint_every=5)
    Runner(tmp_path, m).start()
    return m


def test_earlier_manifests_keep_their_run_ids():
    m = Manifest(arm="scripted-random", actor=ActorSpec(kind="scripted-random", seed=1))
    assert "fork" not in m.canonical() and "fork" not in dump(m)


def test_unperturbed_fork_reproduces_the_parent_exactly(tmp_path):
    p = parent(tmp_path)
    f = fork_manifest(p, at=10, region="none", cycles=60)
    Runner(tmp_path, f).start()
    parent_trace = {s.cycle: (s.op_text, s.tape) for s in states(tmp_path / p.run_id())}
    fork_trace = {s.cycle: (s.op_text, s.tape) for s in states(tmp_path / f.run_id())}
    assert min(fork_trace) == 10 and max(fork_trace) == 70
    assert fork_trace[10][1] == parent_trace[10][1]  # same tape at the fork point
    for c in range(11, 71):  # then the same operation and tape every cycle
        assert fork_trace[c] == parent_trace[c], c
    assert replay(tmp_path / f.run_id()).ok


def test_perturbed_fork_logs_the_change_and_replays(tmp_path):
    p = parent(tmp_path)
    mask = made_mask(tmp_path / p.run_id(), 10)
    f = fork_manifest(p, at=10, region="untouched", cycles=30, length=6)
    Runner(tmp_path, f).start()
    log = EventLog(tmp_path / f.run_id() / "events.sqlite", readonly=True)
    pert = next(e.payload for e in log.events({"operator"}) if e.payload.get("action") == "perturb")
    assert len(pert["cells"]) == 6 and not any(mask[i] for i in pert["cells"])
    assert all(a != b for a, b in zip(pert["before"], pert["after"]))
    assert replay(tmp_path / f.run_id()).ok


def test_region_choice_refuses_when_it_cannot_tell_regions_apart():
    with pytest.raises(ValueError):
        choose_region([True] * 16, 4, "untouched")
    with pytest.raises(ValueError):
        choose_region([False] * 16, 4, "made")
    mask = [False] * 4 + [True] * 6 + [False] * 6
    assert choose_region(mask, 4, "made") == (4, 4)
    assert choose_region(mask, 4, "untouched") == (0, 4)


def test_forks_need_a_checkpoint_and_persistence(tmp_path):
    p = parent(tmp_path)
    with pytest.raises(RuntimeError, match="checkpoint"):
        Runner(tmp_path, fork_manifest(p, at=7, region="none", cycles=10)).start()
    amnesic = Manifest(arm="amnesic", actor=ActorSpec(kind="model", profile="x"))
    with pytest.raises(ValueError):
        fork_manifest(amnesic, at=5, region="none", cycles=10)


def test_dependence_report(tmp_path):
    p = parent(tmp_path)
    dirs = {}
    for region in ("none", "made", "untouched"):
        f = fork_manifest(p, at=20, region=region, cycles=40, length=6)
        Runner(tmp_path, f).start()
        dirs[region] = tmp_path / f.run_id()
    r = dependence_report(dirs["made"], dirs["untouched"], dirs["none"], window=40)
    x3 = r["X3_dependence"]
    assert 0 <= x3["divergence_made"] <= 1 and 0 <= x3["divergence_untouched"] <= 1
    assert x3["difference"] == pytest.approx(x3["divergence_made"] - x3["divergence_untouched"])
    for side in ("made", "untouched"):
        assert r["X4_repair"][side]["cells"] == 6
        assert 0 <= r["X4_repair"][side]["restored_at_end"] <= r["X4_repair"][side]["ever_restored"] <= 1
