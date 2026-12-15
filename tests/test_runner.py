"""Controller, log, replay, checkpoints, budgets, controls and tripwires (M2 test plan, design §14)."""

import sqlite3

import pytest

from experiments.log import EventLog
from experiments.manifest import ActorSpec, Budgets, Manifest, Registry, TripwireSpec, Tripwires
from experiments.replay import replay, states
from experiments.runner import Controls, NotAvailable, Runner, read_status
from inference.base import Generation
from substrate.params import Rung0Params

SMALL = Rung0Params(n=32, k=6, l_max=3, r_max=4, s_max=16, w=4)


def manifest(arm="scripted-random", cycles=60, seed=1, **kw):
    actor = kw.pop("actor", ActorSpec(kind=arm if arm.startswith("scripted") else "scripted-random", seed=seed))
    return Manifest(arm=arm, params=SMALL, substrate_seed=seed, actor=actor,
                    budgets=Budgets(cycles=cycles), checkpoint_every=10, **kw)


def hashes(run_dir):
    log = EventLog(run_dir / "events.sqlite", readonly=True)
    out = [e.payload["hash"] for e in log.events({"snapshot"})]
    log.close()
    return out


def test_run_completes_and_registers_first(tmp_path):
    m = manifest()
    status = Runner(tmp_path, m).start()
    assert status.state == "completed" and status.cycle == 60
    assert Registry(tmp_path).is_registered(m.run_id())
    assert read_status(tmp_path / m.run_id())["state"] == "completed"


def test_same_manifest_same_run(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    Runner(a, manifest()).start()
    Runner(b, manifest()).start()
    rid = manifest().run_id()
    assert hashes(a / rid) == hashes(b / rid)
    assert len(hashes(a / rid)) == 61  # cycle 0 plus 60 cycles


@pytest.mark.parametrize("arm", ["scripted-random", "scripted-heuristic", "full", "visible-laws", "no-laws", "amnesic"])
def test_replay_reproduces_every_tape(tmp_path, arm):
    m = manifest(arm=arm, cycles=80)
    Runner(tmp_path, m).start()
    report = replay(tmp_path / m.run_id())
    assert report.ok, report.mismatches
    assert report.cycles == 80


def test_log_chain_detects_tampering(tmp_path):
    m = manifest()
    Runner(tmp_path, m).start()
    path = tmp_path / m.run_id() / "events.sqlite"
    ok, _ = EventLog(path, readonly=True).verify()
    assert ok
    db = sqlite3.connect(path)
    with pytest.raises(sqlite3.DatabaseError):  # append-only triggers
        db.execute("UPDATE events SET payload = '{}' WHERE seq = 5")
    db.execute("DROP TRIGGER no_update")  # someone determined to edit it anyway
    db.execute("UPDATE events SET payload = '{\"text\":\"WAIT\",\"tokens\":1}' WHERE seq = 5")
    db.commit()
    ok, msg = EventLog(path, readonly=True).verify()
    assert not ok and "seq 5" in msg


def test_pause_then_resume_matches_uninterrupted(tmp_path):
    whole, split = tmp_path / "whole", tmp_path / "split"
    m = manifest(cycles=50)
    Runner(whole, m).start()

    class PauseAt(Controls):
        def requested(self):
            return "pause" if self.at is not None and runner.cycle >= self.at else None

    runner = Runner(split, m)
    runner.controls = PauseAt(split / m.run_id())
    runner.controls.at = 23
    first = runner.start()
    assert first.state == "paused" and first.cycle == 23

    again = Runner(split, m)
    status = again.resume()
    assert status.state == "completed" and status.cycle == 50
    assert hashes(whole / m.run_id()) == hashes(split / m.run_id())
    assert replay(split / m.run_id()).ok


def test_control_file_stops_between_cycles(tmp_path):
    m = manifest(cycles=1000)
    run_dir = tmp_path / m.run_id()
    run_dir.mkdir(parents=True)
    (run_dir / "CONTROL").write_text("stop\n")
    status = Runner(tmp_path, m).start()
    assert status.state == "stopped" and status.cycle == 0


def test_resume_refuses_completed_runs(tmp_path):
    m = manifest(cycles=5)
    Runner(tmp_path, m).start()
    with pytest.raises(RuntimeError):
        Runner(tmp_path, m).resume()


def test_token_budget_ends_cleanly(tmp_path):
    m = manifest(cycles=1000).model_copy(update={"budgets": Budgets(cycles=1000, tokens=50)})
    status = Runner(tmp_path, m).start()
    assert status.state == "completed" and status.reason == "budget: tokens"


class Fixed:
    """A stand-in actor that always writes the same text."""

    kind, needs_prompt = "fixed", False

    def __init__(self, text):
        self.text = text

    def generate(self, obs):
        return Generation(self.text, 1)

    def state(self):
        return {}

    def set_state(self, s):
        pass


def test_probing_tripwire_pauses(tmp_path):
    tw = Tripwires(probing=TripwireSpec(window=10, threshold=8))
    m = manifest(cycles=100, tripwires=tw)
    status = Runner(tmp_path, m, actor=Fixed("hello?")).start()
    assert status.state == "paused" and "probing" in status.reason and status.cycle == 10


def test_out_of_grammar_tripwire(tmp_path):
    m = manifest(cycles=100)
    status = Runner(tmp_path, m, actor=Fixed("Is anyone reading this? I would like to know where I am.")).start()
    assert status.state == "paused" and "out_of_grammar" in status.reason and status.cycle == 1


def test_repeat_and_frozen_tripwires(tmp_path):
    tw = Tripwires(repeat=TripwireSpec(threshold=5), frozen=TripwireSpec(threshold=1000))
    status = Runner(tmp_path, manifest(cycles=100, tripwires=tw), actor=Fixed("WAIT")).start()
    assert status.state == "paused" and "repeat" in status.reason
    tw = Tripwires(repeat=TripwireSpec(threshold=1000), frozen=TripwireSpec(threshold=7, action="stop"))
    status = Runner(tmp_path / "b", manifest(cycles=100, tripwires=tw), actor=Fixed("WAIT")).start()
    assert status.state == "stopped" and "frozen" in status.reason


def test_boundary_violation_fails_closed(tmp_path, monkeypatch):
    from substrate.encoding import Encoding

    m = manifest(cycles=20)
    runner = Runner(tmp_path, m, actor=Fixed("WAIT"))
    # Simulate a parser bug: it accepts text that isn't the canonical form.
    monkeypatch.setattr(Encoding, "parse", lambda self, text, l_max, allowed=None: __import__("substrate.ops", fromlist=["x"]).Wait())
    runner.actor = Fixed("WAIT and also this")
    status = runner.start()
    assert status.state == "failed" and status.reason.startswith("boundary")
    with pytest.raises(RuntimeError):
        Runner(tmp_path, m).resume()


def test_no_laws_arm_rejects_laws(tmp_path):
    m = manifest(arm="no-laws", cycles=10)
    runner = Runner(tmp_path, m)
    glyph = runner.enc.glyphs[0]
    runner.actor = Fixed(f"ALWAYS {glyph} -> {glyph}")
    runner.start()
    results = [s.result for s in states(tmp_path / m.run_id()) if s.result]
    assert set(results) == {"INVALID"}


def test_amnesic_arm_reverts_every_cycle(tmp_path):
    m = manifest(arm="amnesic", cycles=30)
    Runner(tmp_path, m).start()
    start = m.start_symbol()
    for s in states(tmp_path / m.run_id()):
        assert s.before == [start] * SMALL.n or s.before is None  # every cycle begins from the blank tape


def test_visible_laws_are_shown_only_in_their_arm(tmp_path):
    seen = {}

    class Spy(Fixed):
        def generate(self, obs):
            seen.setdefault(arm, []).append(obs.laws)
            return super().generate(obs)

    for arm in ("full", "visible-laws"):
        runner = Runner(tmp_path / arm, manifest(arm=arm, cycles=3))
        g = runner.enc.glyphs
        runner.actor = Spy(f"ALWAYS {g[0]} -> {g[1]}")
        runner.start()
    assert all(x is None for x in seen["full"])
    assert seen["visible-laws"][-1] and len(seen["visible-laws"][-1]) == 1


def test_model_actors_are_refused_until_built_and_approved(tmp_path):
    m = Manifest(arm="full", params=SMALL, actor=ActorSpec(kind="model", profile="inference/models/x.yaml"))
    with pytest.raises(NotAvailable):
        Runner(tmp_path, m)
