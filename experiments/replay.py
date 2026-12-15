"""Replay a run from its log (design §9).

The engine is a pure function of its starting state and the operations, so a
run is replayed by feeding the logged operations back through a fresh engine,
not by rerunning the model. Every tick and every per-cycle tape hash must come
out identical; anything else means the log or the engine is wrong.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from substrate.engine import Engine, Law
from substrate.ops import from_json

from .log import EventLog
from .manifest import Manifest
from .manifest import load as load_manifest


@dataclass
class CycleState:
    """The engine's state after one cycle, with what changed and why."""

    cycle: int
    tape: list[int]
    laws: list[tuple[tuple[int, ...], tuple[int, ...]]]
    op: dict | None = None
    op_text: str | None = None
    result: str | None = None
    once_writes: list[tuple[int, int]] = field(default_factory=list)
    law_writes: list[tuple[tuple[int, ...], int]] = field(default_factory=list)
    before: list[int] | None = None  # tape before this cycle's operation


@dataclass
class ReplayReport:
    cycles: int = 0
    mismatches: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.mismatches


def open_run(run_dir: Path) -> tuple[Manifest, EventLog]:
    run_dir = Path(run_dir)
    return load_manifest(run_dir / "manifest.yaml"), EventLog(run_dir / "events.sqlite", readonly=True)


def states(run_dir: Path, report: ReplayReport | None = None) -> Iterator[CycleState]:
    """Rebuild each cycle by re-applying logged operations, checking against the log as it goes."""
    manifest, log = open_run(run_dir)
    report = report if report is not None else ReplayReport()
    engine = Engine.blank(manifest.params, manifest.start_symbol())
    if manifest.fork:
        # A fork starts from its parent's state plus one perturbation: begin from its first snapshot,
        # and check that undoing the perturbation gives back the parent's tape at the fork point.
        first = next(log.events({"snapshot"}))
        laws = [Law(tuple(p), tuple(r)) for p, r in first.payload["laws"]]
        engine = Engine(manifest.params, list(bytes.fromhex(first.payload["tape"])), laws)
        pert = next((e.payload for e in log.events({"operator"}) if e.payload.get("action") == "perturb"), None)
        if pert is not None:
            undone = list(engine.tape)
            for i, v in zip(pert["cells"], pert["before"]):
                undone[i] = v
            if hashlib.sha256(bytes(undone)).hexdigest() != pert["parent_tape_hash"]:
                report.mismatches.append("fork start does not match the parent's tape at the fork point")
    initial = engine.state()
    current: CycleState | None = None
    try:
        for ev in log.events({"operation", "result", "tick", "snapshot"}):
            p = ev.payload
            if ev.kind == "operation":
                current = CycleState(ev.cycle, [], [], op=p["op"], op_text=p["text"], before=list(engine.tape))
                applied = engine.apply(from_json(p["op"]))
                current.result = applied.result.value
                current.once_writes = applied.writes
            elif ev.kind == "result":
                if current is None or current.result != p["result"]:
                    report.mismatches.append(f"cycle {ev.cycle}: result differs from the log")
            elif ev.kind == "tick":
                tick = engine.tick()
                logged = [[list(pat), pos] for pat, pos in tick.fired]
                if logged != p["fired"]:
                    report.mismatches.append(f"cycle {ev.cycle}: tick differs from the log")
                if current is not None:
                    current.law_writes = tick.fired
            elif ev.kind == "snapshot":
                if engine.tape_hash() != p["hash"]:
                    report.mismatches.append(f"cycle {ev.cycle}: tape hash differs from the log")
                state = current or CycleState(ev.cycle, [], [])
                state.cycle = ev.cycle
                state.tape = list(engine.tape)
                state.laws = [(law.pattern, law.replacement) for law in engine.laws]
                report.cycles = ev.cycle
                yield state
                current = None
                if manifest.amnesic and ev.cycle > 0:
                    engine = Engine.from_state(manifest.params, initial)
    finally:
        log.close()


def replay(run_dir: Path) -> ReplayReport:
    report = ReplayReport()
    for _ in states(run_dir, report):
        pass
    return report
