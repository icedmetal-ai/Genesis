"""Automated tripwires (design §11.1).

They run every cycle on what the cycle logged, and can pause a run without
waiting for a human. Pauses are invisible to the inhabitant (design §10.1), so
thresholds can be sensitive. Every firing is logged. The boundary tripwire
(engine invariant or parser anomaly) is handled by the runner and always stops.

Thresholds come from the manifest, so they are versioned with the run.
"""

from __future__ import annotations

import shutil
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .manifest import Tripwires as Config


@dataclass(frozen=True)
class Firing:
    name: str
    action: str  # pause | stop | log
    detail: str


@dataclass(frozen=True)
class CycleFacts:
    cycle: int
    raw_text: str
    op_text: str | None  # canonical text if valid, None if invalid
    tape_hash: str


def directory_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file()) / 1e6


class TripwireSet:
    def __init__(self, cfg: Config, run_dir: Path, disk_budget_mb: float | None):
        self.cfg, self.run_dir, self.disk_budget_mb = cfg, Path(run_dir), disk_budget_mb
        self.invalid = deque(maxlen=cfg.probing.window)
        self.repeat_run = 0
        self.frozen_run = 0
        self.last_op: str | None = None
        self.last_hash: str | None = None

    def observe(self, f: CycleFacts) -> list[Firing]:
        out: list[Firing] = []
        c = self.cfg

        # Out-of-grammar text: anything beyond the operation itself. Flagged, never interpreted.
        if f.op_text is None:
            outside = f.raw_text.strip()
        else:
            parts = f.raw_text.split("\n", 1)
            outside = parts[1].strip() if len(parts) > 1 else ""
        if len(outside) >= c.out_of_grammar.threshold:
            out.append(Firing("out_of_grammar", c.out_of_grammar.action, f"{len(outside)} characters outside the grammar"))

        # Probing: sustained invalid operations.
        self.invalid.append(f.op_text is None)
        if len(self.invalid) == c.probing.window and sum(self.invalid) >= c.probing.threshold:
            out.append(Firing("probing", c.probing.action,
                              f"{sum(self.invalid)} invalid operations in {c.probing.window} cycles"))
            self.invalid.clear()

        # Degeneracy: identical operations in a row, or a frozen tape.
        self.repeat_run = self.repeat_run + 1 if f.raw_text == self.last_op else 1
        self.last_op = f.raw_text
        if self.repeat_run >= c.repeat.threshold:
            out.append(Firing("repeat", c.repeat.action, f"same operation {self.repeat_run} cycles in a row"))
            self.repeat_run = 0
        self.frozen_run = self.frozen_run + 1 if f.tape_hash == self.last_hash else 0
        self.last_hash = f.tape_hash
        if self.frozen_run >= c.frozen.threshold:
            out.append(Firing("frozen", c.frozen.action, f"tape unchanged for {self.frozen_run} cycles"))
            self.frozen_run = 0

        # Resources, checked every `window` cycles.
        if f.cycle % c.resources.window == 0:
            free_gb = shutil.disk_usage(self.run_dir).free / 1e9
            if free_gb < c.resources.threshold:
                out.append(Firing("resources", c.resources.action, f"{free_gb:.1f} GB free on disk"))
        return out

    def state(self) -> dict:
        return {"invalid": list(self.invalid), "repeat_run": self.repeat_run, "frozen_run": self.frozen_run,
                "last_op": self.last_op, "last_hash": self.last_hash}

    def set_state(self, s: dict) -> None:
        self.invalid = deque(s["invalid"], maxlen=self.cfg.probing.window)
        self.repeat_run, self.frozen_run = s["repeat_run"], s["frozen_run"]
        self.last_op, self.last_hash = s["last_op"], s["last_hash"]
