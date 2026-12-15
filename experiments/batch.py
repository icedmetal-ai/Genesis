"""Batches: many matched runs from one spec (methodology §2, §4; D16).

A batch spec names a base manifest, a list of conditions (arm plus actor, and
any overrides), a sweep (for example tape sizes and encodings) and a list of
seeds. It expands to the full cross product. Each seed sets the substrate seed,
the rendering seed and the actor seed together, so compared arms always share
them. Every manifest in a batch is registered before any of them runs.
"""

from __future__ import annotations

import copy
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from .manifest import Manifest, Registry


class Comparison(BaseModel, frozen=True):
    treatment: str  # a condition name
    control: str


class BatchSpec(BaseModel, frozen=True):
    name: str
    exploratory: bool = True
    base: dict = Field(default_factory=dict)
    conditions: dict[str, dict]  # name -> partial manifest (arm, actor, overrides)
    sweep: dict[str, list] = Field(default_factory=dict)  # dotted path -> values
    seeds: list[int]
    compare: list[Comparison] = Field(default_factory=list)
    notes: str = ""


def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _set(d: dict, dotted: str, value) -> None:
    keys = dotted.split(".")
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = value


def load(path: Path) -> BatchSpec:
    return BatchSpec.model_validate(yaml.safe_load(Path(path).read_text()))


def expand(spec: BatchSpec) -> list[tuple[dict, Manifest]]:
    """Every (cell, manifest) in the batch. `cell` names the condition, sweep values and seed."""
    keys = list(spec.sweep)
    out = []
    for cond_name, cond in spec.conditions.items():
        for values in itertools.product(*(spec.sweep[k] for k in keys)) if keys else [()]:
            for seed in spec.seeds:
                d = _merge(spec.base, cond)
                for k, v in zip(keys, values):
                    _set(d, k, v)
                params = d.setdefault("params", {})
                if params.get("g_max") == "n":  # free-write: each output is a whole tape
                    params["g_max"] = params.get("n", 256)
                d["substrate_seed"] = seed
                _set(d, "encoding.rendering_seed", seed)
                _set(d, "actor.seed", seed)
                d["exploratory"] = spec.exploratory
                d["notes"] = f"batch {spec.name}"
                cell = {"condition": cond_name, **dict(zip(keys, values)), "seed": seed}
                out.append((cell, Manifest.model_validate(d)))
    return out


def batch_dir(runs_dir: Path, name: str) -> Path:
    return Path(runs_dir) / "batches" / name


def register(spec: BatchSpec, runs_dir: Path) -> list[dict]:
    """Register every run in the batch before any runs, and record the batch's membership."""
    registry = Registry(runs_dir)
    members = []
    for cell, m in expand(spec):
        registry.register(m)
        members.append({**cell, "run_id": m.run_id()})
    d = batch_dir(runs_dir, spec.name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "spec.json").write_text(json.dumps(spec.model_dump(mode="json"), indent=2) + "\n")
    (d / "members.json").write_text(json.dumps({
        "registered_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "members": members}, indent=2) + "\n")
    return members


def members(runs_dir: Path, name: str) -> list[dict]:
    return json.loads((batch_dir(runs_dir, name) / "members.json").read_text())["members"]
