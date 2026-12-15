"""Forks: branch a run at a checkpoint, perturb it, and measure dependence and repair.

X3 dependence (methodology §5): after perturbing a region the actor or its
laws made, does later behaviour diverge from an unperturbed twin more than
after perturbing an untouched region of the same size?

X4 repair: of the cells changed by the perturbation, what fraction get back
their pre-perturbation values within a window, and stay restored at its end?

A fork continues the parent exactly: same manifest, the parent's checkpoint
(tape, laws, working context, actor RNG state) at the chosen cycle. Only the
perturbation differs. Forking a run is a form of cloning, which the charter
treats as an open ethical question; forks are registered and recorded like
any run, and are used only for short runs before M6 (methodology §5).
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from .manifest import ForkSpec, Manifest, Region
from .manifest import load as load_manifest
from .replay import states

def made_mask(parent_dir: Path, upto: int) -> list[bool]:
    """Cells that changed at any cycle up to `upto`: made by the actor or its laws."""
    mask: list[bool] | None = None
    prev: list[int] | None = None
    for st in states(parent_dir):
        if st.cycle > upto:
            break
        if prev is None:
            mask = [False] * len(st.tape)
        else:
            for i, (a, b) in enumerate(zip(prev, st.tape)):
                if a != b:
                    mask[i] = True
        prev = st.tape
    return mask or []


def choose_region(mask: list[bool], length: int, region: Region) -> tuple[int, int]:
    """The window of `length` cells with the most made cells (`made`) or none at all (`untouched`).
    Ties go to the earliest window. Refuses if no such window exists: comparing a region with
    itself would make X3 read zero by construction."""
    length = min(length, len(mask))
    counts = [sum(mask[i:i + length]) for i in range(len(mask) - length + 1)]
    if region == "made":
        if max(counts) == 0:
            raise ValueError("nothing has been made yet: no cell has changed by the fork point")
        return counts.index(max(counts)), length
    if 0 not in counts:
        raise ValueError(f"no untouched stretch of {length} cells at the fork point "
                         f"({sum(mask)} of {len(mask)} cells have changed); fork earlier or use a shorter --length")
    return counts.index(0), length


def perturb(tape: list[int], start: int, length: int, k: int, seed: int) -> tuple[list[int], list[int]]:
    """Replace every cell in the window with a different random symbol. Returns (cells, new values)."""
    rng = random.Random(seed)
    cells = list(range(start, start + length))
    new = [rng.choice([s for s in range(k) if s != tape[i]]) for i in cells]
    return cells, new


def fork_manifest(parent: Manifest, at: int, region: Region, cycles: int, length: int = 8,
                  seed: int = 0) -> Manifest:
    if parent.amnesic:
        raise ValueError("an amnesic run has nothing persistent to perturb")
    data = parent.model_dump(mode="json")
    data["fork"] = ForkSpec(parent=parent.run_id(), parent_manifest_hash=parent.hash(), at=at,
                            region=region, length=length, seed=seed).model_dump(mode="json")
    data["budgets"]["cycles"] = at + cycles
    data["notes"] = f"fork of {parent.run_id()} at cycle {at}, region {region}"
    return Manifest.model_validate(data)


# -- measures -----------------------------------------------------------------------

def _trace(run_dir: Path) -> dict[int, tuple[str | None, list[int]]]:
    return {st.cycle: (st.op_text, st.tape) for st in states(run_dir)}


def _perturbation(run_dir: Path) -> dict:
    from .log import EventLog

    log = EventLog(Path(run_dir) / "events.sqlite", readonly=True)
    try:
        for ev in log.events({"operator"}):
            if ev.payload.get("action") == "perturb":
                return ev.payload
    finally:
        log.close()
    return {"cells": [], "before": [], "after": []}


def divergence(run_dir: Path, baseline_dir: Path) -> float:
    """Share of cycles after the fork point whose operation differs from the unperturbed twin's."""
    a, b = _trace(run_dir), _trace(baseline_dir)
    cycles = sorted(c for c in a if c in b and a[c][0] is not None)
    if not cycles:
        return 0.0
    return sum(a[c][0] != b[c][0] for c in cycles) / len(cycles)


def repair(run_dir: Path, window: int) -> dict:
    """X4: of the perturbed cells, how many got their old values back within `window` cycles,
    and how many hold them at the window's end."""
    p = _perturbation(run_dir)
    cells, before = p["cells"], p["before"]
    if not cells:
        return {"cells": 0, "ever_restored": 0.0, "restored_at_end": 0.0}
    trace = _trace(run_dir)
    start = min(trace)
    seen = [False] * len(cells)
    last = None
    for c in sorted(trace):
        if c <= start or c > start + window:
            continue
        tape = trace[c][1]
        for j, (i, old) in enumerate(zip(cells, before)):
            if tape[i] == old:
                seen[j] = True
        last = tape
    end = sum(last[i] == old for i, old in zip(cells, before)) / len(cells) if last else 0.0
    return {"cells": len(cells), "ever_restored": sum(seen) / len(cells), "restored_at_end": end}


def dependence_report(made: Path, untouched: Path, none: Path, window: int) -> dict:
    d_made, d_untouched = divergence(made, none), divergence(untouched, none)
    return {
        "X3_dependence": {"divergence_made": d_made, "divergence_untouched": d_untouched,
                          "difference": d_made - d_untouched},
        "X4_repair": {"made": repair(made, window), "untouched": repair(untouched, window)},
        "window": window,
        "forks": {"made": Path(made).name, "untouched": Path(untouched).name, "none": Path(none).name},
    }


def write_report(parent_dir: Path, at: int, report: dict) -> Path:
    path = Path(parent_dir) / f"forks-at-{at}.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    return path


def load_parent(runs_dir: Path, run_id: str) -> Manifest:
    return load_manifest(Path(runs_dir) / run_id / "manifest.yaml")
