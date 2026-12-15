"""Run isolation (design §12, M2 gate): no network, no writes outside the run directory."""

import subprocess
import sys

import pytest

from experiments import sandbox
from experiments.log import EventLog
from experiments.manifest import ActorSpec, Budgets, Manifest
from experiments.manifest import dump
from experiments.replay import replay
from experiments.runner import IsolationFailure, Runner
from substrate.params import Rung0Params

needs_sandbox = pytest.mark.skipif(not sandbox.available(), reason="macOS sandbox-exec not available")


def small_manifest():
    return Manifest(arm="scripted-random", params=Rung0Params(n=24, k=5, l_max=3, w=4),
                    actor=ActorSpec(kind="scripted-random", seed=4), budgets=Budgets(cycles=30))


def test_profile_denies_network_and_limits_writes(tmp_path):
    text = sandbox.profile(tmp_path)
    assert "(deny network*)" in text and "(deny file-write*)" in text
    assert str(tmp_path.resolve()) in text


@needs_sandbox
def test_probes_are_blocked_inside_and_open_outside(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    outside = sandbox.probe(run_dir)
    assert not outside["write_outside_run_dir"]  # the probe itself works when nothing blocks it
    ok, details = sandbox.check(run_dir)
    assert ok, details


@needs_sandbox
def test_sandboxed_run_records_isolation_and_writes_only_its_directory(tmp_path):
    runs = tmp_path / "runs"
    m = small_manifest()
    mf = tmp_path / "m.yaml"
    mf.write_text(dump(m))
    out = subprocess.run([sys.executable, "-m", "experiments.cli", "--runs", str(runs), "run", str(mf)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    run_dir = runs / m.run_id()
    assert sorted(p.name for p in runs.iterdir()) == sorted([m.run_id(), "registry.jsonl"])
    first = next(EventLog(run_dir / "events.sqlite", readonly=True).events({"manifest"}))
    assert first.payload["isolation"]["mode"] == "macos-sandbox"
    assert all(first.payload["isolation"]["probes"].values())
    assert replay(run_dir).ok


def test_claimed_isolation_without_a_sandbox_refuses_to_run(tmp_path, monkeypatch):
    monkeypatch.setenv(sandbox.ENV_FLAG, "macos-sandbox")  # says sandboxed, but isn't
    with pytest.raises(IsolationFailure):
        Runner(tmp_path, small_manifest()).start()


def test_unsandboxed_runs_say_so(tmp_path, monkeypatch):
    monkeypatch.delenv(sandbox.ENV_FLAG, raising=False)
    m = small_manifest()
    Runner(tmp_path, m).start()
    first = next(EventLog(tmp_path / m.run_id() / "events.sqlite", readonly=True).events({"manifest"}))
    assert first.payload["isolation"] == {"mode": "none"}
