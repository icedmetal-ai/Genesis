"""Checkpoints (design §11).

A checkpoint holds everything needed to continue a run exactly: tape, law
table, working context, cycle number, actor RNG state, budget counters,
tripwire state, the manifest hash and the last event hash. Writes are atomic,
so a crash leaves either the old checkpoint or the new one, never half of one.
A checkpoint that fails to write stops the run (fail closed).
"""

from __future__ import annotations

import json
import os
from pathlib import Path


class CheckpointError(RuntimeError):
    pass


def path_for(directory: Path, cycle: int) -> Path:
    return Path(directory) / f"c{cycle:09d}.json"


def save(directory: Path, cycle: int, data: dict) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    final = path_for(directory, cycle)
    tmp = final.with_suffix(".tmp")
    try:
        with open(tmp, "w") as f:
            json.dump(data, f, separators=(",", ":"), sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, final)
    except OSError as e:
        raise CheckpointError(f"checkpoint at cycle {cycle} failed: {e}") from e
    return final


def latest(directory: Path) -> Path | None:
    found = sorted(Path(directory).glob("c*.json"))
    return found[-1] if found else None


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text())
