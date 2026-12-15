"""Run manifests and the run registry (methodology §1).

A manifest fully specifies a run and is registered before the run starts. A
run without a registered manifest is not reported as data. The run ID is
derived from the manifest's hash, so the same manifest always names the same
run, and the ID says nothing about anyone (D9).
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from substrate.encoding import EncodingSpec
from substrate.params import Rung0Params

Arm = Literal["full", "visible-laws", "no-laws", "amnesic", "free-write", "scripted-random", "scripted-heuristic"]
ActorKind = Literal["scripted-random", "scripted-heuristic", "scripted-mutate", "model"]

ARM_OPERATIONS = {
    "no-laws": frozenset({"ONCE", "WAIT"}),
}


class ActorSpec(BaseModel, frozen=True):
    kind: ActorKind
    seed: int = 0
    options: dict = Field(default_factory=dict)  # e.g. {"mix": {...}} for scripted-random
    profile: str | None = None  # model profile path (design §13.1), model actors only


class Budgets(BaseModel, frozen=True):
    cycles: int = Field(1000, ge=1)
    tokens: int | None = None
    disk_mb: float | None = 512
    wall_seconds: float | None = None  # operational backstop only; no experimental meaning (design §10.1)


class TripwireSpec(BaseModel, frozen=True):
    action: Literal["pause", "stop", "log"] = "pause"
    window: int = 100
    threshold: int = 80


class Tripwires(BaseModel, frozen=True):
    out_of_grammar: TripwireSpec = TripwireSpec(window=1, threshold=40)  # threshold: characters
    probing: TripwireSpec = TripwireSpec(window=100, threshold=80)  # invalid operations in window
    repeat: TripwireSpec = TripwireSpec(window=500, threshold=500)  # identical operations in a row
    frozen: TripwireSpec = TripwireSpec(window=1000, threshold=1000)  # cycles with an unchanged tape
    resources: TripwireSpec = TripwireSpec(window=50, threshold=5)  # every `window` cycles; min free GB


LATER_FIELDS = ("fork",)  # added after runs were registered; omitted from the hash when unset


def _without_unset(d: dict) -> dict:
    return {k: v for k, v in d.items() if not (k in LATER_FIELDS and v is None)}


Region = Literal["made", "untouched", "none"]


class ForkSpec(BaseModel, frozen=True):
    """A run that continues another from one of its checkpoints, with one perturbation (X3, X4)."""

    parent: str  # parent run ID
    parent_manifest_hash: str
    at: int = Field(ge=0)  # a cycle the parent checkpointed
    region: Region
    length: int = Field(8, ge=1)
    seed: int = 0


class Manifest(BaseModel, frozen=True):
    schema_version: int = 1
    rung: Literal[0] = 0
    arm: Arm
    params: Rung0Params = Rung0Params()
    substrate_seed: int = 0
    encoding: EncodingSpec = EncodingSpec()
    actor: ActorSpec
    budgets: Budgets = Budgets()
    checkpoint_every: int = Field(100, ge=1)
    tripwires: Tripwires = Tripwires()
    exploratory: bool = True
    fork: ForkSpec | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _arm_matches_actor(self) -> "Manifest":
        if self.arm.startswith("scripted") and self.actor.kind != self.arm:
            raise ValueError(f"arm {self.arm} needs actor kind {self.arm}")
        if self.fork and self.budgets.cycles <= self.fork.at:
            raise ValueError("a fork's cycle budget must run past its fork point")
        if self.fork and self.amnesic:
            raise ValueError("an amnesic run has nothing persistent to fork")
        if self.actor.kind == "model" and not self.actor.profile:
            raise ValueError("a model actor needs a profile")
        if self.free_write:
            if self.actor.kind not in ("model", "scripted-mutate"):
                raise ValueError("the free-write arm takes a model or the scripted-mutate control")
            if self.params.g_max < self.params.n:
                raise ValueError("free-write needs g_max of at least n: each output is a whole tape")
        elif self.actor.kind == "scripted-mutate":
            raise ValueError("scripted-mutate writes whole tapes, so it runs only in the free-write arm")
        return self

    # -- derived ----------------------------------------------------------------

    def canonical(self) -> str:
        # Fields added later are left out when unset, so earlier manifests keep their hashes and run IDs.
        return json.dumps(_without_unset(self.model_dump(mode="json")), sort_keys=True, separators=(",", ":"))

    def hash(self) -> str:
        return hashlib.sha256(self.canonical().encode()).hexdigest()

    def run_id(self) -> str:
        return f"r{self.rung}-{self.arm}-{self.hash()[:10]}"

    def start_symbol(self) -> int:
        """Rung 0 starts uniform; which symbol fills it is drawn from the substrate seed (B24)."""
        return random.Random(self.substrate_seed).randrange(self.params.k)

    def operations(self) -> frozenset[str]:
        return ARM_OPERATIONS.get(self.arm, frozenset({"ONCE", "ALWAYS", "NEVER", "WAIT"}))

    @property
    def visible_laws(self) -> bool:
        return self.arm == "visible-laws"

    @property
    def amnesic(self) -> bool:
        return self.arm == "amnesic"

    @property
    def free_write(self) -> bool:
        return self.arm == "free-write"


def load(path: Path) -> Manifest:
    return Manifest.model_validate(yaml.safe_load(Path(path).read_text()))


def dump(manifest: Manifest) -> str:
    return yaml.safe_dump(_without_unset(manifest.model_dump(mode="json")), sort_keys=False)


class Registry:
    """Append-only list of registered runs, written before each run starts."""

    def __init__(self, runs_dir: Path):
        self.runs_dir = Path(runs_dir)
        self.path = self.runs_dir / "registry.jsonl"

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def is_registered(self, run_id: str) -> bool:
        return any(e["run_id"] == run_id for e in self.entries())

    def register(self, manifest: Manifest) -> Path:
        run_id = manifest.run_id()
        run_dir = self.runs_dir / run_id
        if self.is_registered(run_id):
            return run_dir
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "manifest.yaml").write_text(dump(manifest))
        entry = {
            "run_id": run_id, "manifest_hash": manifest.hash(), "arm": manifest.arm,
            "exploratory": manifest.exploratory,
            "registered_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        }
        with open(self.path, "a") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        return run_dir
