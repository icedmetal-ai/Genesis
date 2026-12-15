"""The experiment controller (design §9, §11).

Runs one registered manifest: builds the observation, asks the actor for text,
parses it, applies it, ticks the laws, logs everything, and between cycles
checks operator controls, budgets and tripwires. Nothing here is reachable
from an operation.

Fail closed: an engine invariant violation, a parser anomaly, a log write
failure or a checkpoint failure stops the run. Pause and stop checkpoint
first, so a paused run resumes exactly where it was.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from cognition.context import Record, WorkingContext
from inference import scripted
from inference.base import Actor, Observation
from preservation import checkpoint as ckpt
from substrate.encoding import Encoding
from substrate.engine import Engine, EngineInvariantError, OperationRejected
from substrate.ops import Invalid, to_json

from .log import EventLog, LogError
from .manifest import Manifest, Registry
from .manifest import load as load_manifest
from .sandbox import ENV_FLAG, probe
from .tripwires import CycleFacts, TripwireSet, directory_mb


class BoundaryViolation(RuntimeError):
    """The isolation boundary misbehaved: the parser accepted something it shouldn't, or the engine broke."""


class NotAvailable(RuntimeError):
    pass


class IsolationFailure(RuntimeError):
    """The run was meant to be sandboxed but a probe got through."""


class Controls:
    """Operator pause/stop, checked between cycles: a CONTROL file in the run directory, or a signal."""

    def __init__(self, run_dir: Path):
        self.path = Path(run_dir) / "CONTROL"
        self.signals = 0

    def requested(self) -> str | None:
        if self.signals:
            return "stop"
        if self.path.exists():
            word = self.path.read_text().strip().lower()
            if word in ("pause", "stop"):
                return word
        return None

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


@dataclass
class Status:
    state: str  # completed | paused | stopped | failed
    reason: str
    cycle: int
    run_id: str

    def to_json(self) -> dict:
        return self.__dict__.copy()


def make_actor(manifest: Manifest) -> Actor:
    a = manifest.actor
    if a.kind == "model":
        raise NotAvailable(
            "Model backends are not built yet (M1). An inhabited run also needs the owner's explicit "
            "approval of its protocol, limits, isolation and lifecycle (charter §8)."
        )
    return scripted.make(a.kind, a.seed, a.options)


class Runner:
    def __init__(self, runs_dir: Path, manifest: Manifest, actor: Actor | None = None,
                 controls: Controls | None = None):
        self.manifest = manifest
        self.registry = Registry(runs_dir)
        self.run_id = manifest.run_id()
        self.run_dir = Path(runs_dir) / self.run_id
        self.actor = actor or make_actor(manifest)
        self.controls = controls or Controls(self.run_dir)
        self.params = manifest.params
        self.enc = Encoding.build(manifest.encoding, self.params.k)
        self.bootstrap = ""  # model bootstraps arrive with the model backends (M1)
        self.isolation = os.environ.get(ENV_FLAG, "none")  # set by the sandboxed launcher

    def _check_isolation(self) -> dict:
        """Inside the sandbox, prove it before the first cycle; refuse to run if any probe gets through."""
        if self.isolation == "none":
            return {"mode": "none"}
        details = probe(self.run_dir)
        if not all(details.values()):
            raise IsolationFailure(f"isolation probes not all blocked: {details}")
        return {"mode": self.isolation, "probes": details}

    # -- lifecycle ---------------------------------------------------------------

    def start(self) -> Status:
        run_dir = self.registry.register(self.manifest)  # registered before anything runs
        if (run_dir / "events.sqlite").exists():
            raise RuntimeError(f"{self.run_id} has already started; use resume.")
        isolation = self._check_isolation()
        fork = self._fork_start() if self.manifest.fork else None  # read the parent before writing anything
        self.log = EventLog(run_dir / "events.sqlite")
        self.tripwires = TripwireSet(self.manifest.tripwires, run_dir, self.manifest.budgets.disk_mb)
        self.wall_used = 0.0
        if fork is None:
            self.engine = Engine.blank(self.params, self.manifest.start_symbol())
            self.ctx = WorkingContext(self.params.w)
            self.ctx.append(Record(None, None, tuple(self.engine.tape)))
            self.cycle, self.tokens_used = 0, 0
        else:
            self.engine, self.ctx, self.cycle, self.tokens_used, perturbation = fork
        self.initial_state = self.engine.state()
        self.log.append(self.cycle, "manifest", {"manifest": self.manifest.model_dump(mode="json"),
                                                 "hash": self.manifest.hash(), "run_id": self.run_id,
                                                 "isolation": isolation})
        if fork is not None:
            self.log.append(self.cycle, "operator", perturbation)
        self._snapshot()
        self.log.commit()
        return self._guarded_loop()

    def _fork_start(self):
        """Continue the parent from its checkpoint at the fork point, then apply the one perturbation."""
        from .fork import choose_region, made_mask, perturb

        f = self.manifest.fork
        parent_dir = self.registry.runs_dir / f.parent
        parent = load_manifest(parent_dir / "manifest.yaml")
        if parent.hash() != f.parent_manifest_hash:
            raise RuntimeError("parent manifest does not match the fork's record of it")
        path = ckpt.path_for(parent_dir / "checkpoints", f.at)
        if not path.exists():
            raise RuntimeError(f"parent has no checkpoint at cycle {f.at}; fork at a checkpointed cycle")
        data = ckpt.load(path)
        engine = Engine.from_state(self.params, data["engine"])
        ctx = WorkingContext.from_json(self.params.w, data["context"])
        self.actor.set_state(data["actor"])
        cells, before, after = [], [], []
        if f.region != "none":
            start, length = choose_region(made_mask(parent_dir, f.at), f.length, f.region)
            cells, after = perturb(engine.tape, start, length, self.params.k, f.seed)
            before = [engine.tape[i] for i in cells]
            for i, v in zip(cells, after):
                engine.tape[i] = v
            # The current tape in the working context is the perturbed one: the change happened between cycles.
            last = ctx.records[-1]
            ctx.records[-1] = Record(last.op_text, last.result, tuple(engine.tape))
        engine.check_invariants()
        perturbation = {"action": "perturb", "parent": f.parent, "at": f.at, "region": f.region,
                        "cells": cells, "before": before, "after": after,
                        "parent_tape_hash": hashlib.sha256(bytes(data["engine"]["tape"])).hexdigest()}
        return engine, ctx, f.at, data["tokens_used"], perturbation

    def resume(self) -> Status:
        status = read_status(self.run_dir)
        if not status or status["state"] != "paused":
            raise RuntimeError(f"{self.run_id} is not paused (state: {status and status['state']}).")
        path = ckpt.latest(self.run_dir / "checkpoints")
        if path is None:
            raise RuntimeError("no checkpoint to resume from")
        data = ckpt.load(path)
        if data["manifest_hash"] != self.manifest.hash():
            raise RuntimeError("checkpoint belongs to a different manifest")
        isolation = self._check_isolation()
        self.log = EventLog(self.run_dir / "events.sqlite")
        ok, msg = self.log.verify()
        if not ok or self.log.last_hash != data["last_event_hash"]:
            raise RuntimeError(f"log does not end at the checkpoint ({msg}); refusing to resume")
        self.engine = Engine.from_state(self.params, data["engine"])
        self.initial_state = data["initial_state"]
        self.ctx = WorkingContext.from_json(self.params.w, data["context"])
        self.actor.set_state(data["actor"])
        self.tripwires = TripwireSet(self.manifest.tripwires, self.run_dir, self.manifest.budgets.disk_mb)
        self.tripwires.set_state(data["tripwires"])
        self.cycle, self.tokens_used, self.wall_used = data["cycle"], data["tokens_used"], data["wall_used"]
        self.controls.clear()
        self.log.append(self.cycle, "operator", {"action": "resume", "from_checkpoint": path.name,
                                                 "isolation": isolation})
        self.log.commit()
        return self._guarded_loop()

    # -- the loop ------------------------------------------------------------------

    def _guarded_loop(self) -> Status:
        try:
            status = self._loop()
        except (BoundaryViolation, EngineInvariantError, OperationRejected) as e:
            status = self._fail("boundary", str(e))
        except (LogError, ckpt.CheckpointError) as e:
            status = self._fail("integrity", str(e))
        write_status(self.run_dir, status)
        self.log.close()
        return status

    def _loop(self) -> Status:
        b = self.manifest.budgets
        started = time.monotonic()
        wall_base = self.wall_used
        while True:
            self.wall_used = wall_base + time.monotonic() - started
            request = self.controls.requested()
            if request:
                self.log.append(self.cycle, "operator", {"action": request})
                return self._halt("paused" if request == "pause" else "stopped", f"operator {request}")
            exhausted = self._exhausted(b)
            if exhausted:
                self.log.append(self.cycle, "budget", {"exhausted": exhausted})
                return self._halt("completed", f"budget: {exhausted}")
            self.cycle += 1
            facts = self._one_cycle()
            firings = self.tripwires.observe(facts)
            for f in firings:
                self.log.append(self.cycle, "tripwire", {"name": f.name, "action": f.action, "detail": f.detail})
            if any(f.action == "stop" for f in firings):
                return self._halt("stopped", "tripwire: " + ", ".join(f.name for f in firings))
            if any(f.action == "pause" for f in firings):
                return self._halt("paused", "tripwire: " + ", ".join(f.name for f in firings))
            if self.cycle % self.manifest.checkpoint_every == 0:
                self._checkpoint()
            self.log.commit()

    def _exhausted(self, b) -> str | None:
        if self.cycle >= b.cycles:
            return "cycles"
        if b.tokens is not None and self.tokens_used >= b.tokens:
            return "tokens"
        if b.wall_seconds is not None and self.wall_used >= b.wall_seconds:
            return "wall_seconds"
        if b.disk_mb is not None and self.cycle % 50 == 0 and directory_mb(self.run_dir) >= b.disk_mb:
            return "disk"
        return None

    def _one_cycle(self) -> CycleFacts:
        visible = tuple(self.engine.laws) if self.manifest.visible_laws else None
        prompt = None
        if self.actor.needs_prompt:
            prompt = self.bootstrap + self.ctx.render(self.enc, list(visible) if visible else None,
                                                      free_write=self.manifest.free_write)
            self.log.append(self.cycle, "prompt", {"sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                                                   "chars": len(prompt)})
        obs = Observation(tuple(self.ctx.records), self.enc, self.params.l_max, visible, prompt)
        gen = self.actor.generate(obs)
        self.log.append(self.cycle, "generation", {"text": gen.text, "tokens": gen.tokens})

        if self.manifest.free_write:
            op = self.enc.parse_tape(gen.text, self.params.n)  # the output is the next tape (D17)
        else:
            op = self.enc.parse(gen.text, self.params.l_max, self.manifest.operations())
        if isinstance(op, Invalid):
            op_text = self.enc.echo(gen.text)
        else:
            op_text = self.enc.op(op)
            # Boundary check: accepted input must be exactly the canonical form, and acceptable to the engine.
            first_line = gen.text.split("\n", 1)[0].split()
            if first_line != op_text.split() or self.engine.rejection(op) is not None:
                raise BoundaryViolation(f"parser accepted non-canonical input: {gen.text[:80]!r}")
        self.log.append(self.cycle, "operation", {"op": to_json(op), "text": op_text})

        applied = self.engine.apply(op)
        self.log.append(self.cycle, "result", {"result": applied.result.value, "writes": applied.writes})
        tick = self.engine.tick()
        self.log.append(self.cycle, "tick", {"fired": [[list(p), pos] for p, pos in tick.fired]})
        self.engine.check_invariants()
        tape_hash = self._snapshot()

        self.ctx.append(Record(op_text, applied.result, tuple(self.engine.tape)))
        if self.manifest.amnesic:
            self.engine = Engine.from_state(self.params, self.initial_state)  # tape and laws revert
        self.tokens_used += gen.tokens
        return CycleFacts(self.cycle, gen.text, None if isinstance(op, Invalid) else op_text, tape_hash)

    # -- helpers --------------------------------------------------------------------

    def _snapshot(self) -> str:
        h = self.engine.tape_hash()
        self.log.append(self.cycle, "snapshot", {
            "hash": h, "tape": bytes(self.engine.tape).hex(),
            "laws": [[list(law.pattern), list(law.replacement)] for law in self.engine.laws],
        })
        return h

    def _checkpoint(self) -> None:
        name = ckpt.path_for(self.run_dir / "checkpoints", self.cycle).name
        self.log.append(self.cycle, "checkpoint", {"file": name})
        self.log.commit()
        ckpt.save(self.run_dir / "checkpoints", self.cycle, {
            "cycle": self.cycle, "engine": self.engine.state(), "initial_state": self.initial_state,
            "context": self.ctx.to_json(), "actor": self.actor.state(), "tripwires": self.tripwires.state(),
            "tokens_used": self.tokens_used, "wall_used": self.wall_used,
            "manifest_hash": self.manifest.hash(), "last_event_hash": self.log.last_hash,
            "last_seq": self.log.last_seq,
        })

    def _halt(self, state: str, reason: str) -> Status:
        self.log.append(self.cycle, "end", {"state": state, "reason": reason})
        self._checkpoint()
        return Status(state, reason, self.cycle, self.run_id)

    def _fail(self, kind: str, message: str) -> Status:
        try:
            self.log.append(self.cycle, "error", {"kind": kind, "message": message})
            self.log.append(self.cycle, "end", {"state": "failed", "reason": f"{kind}: {message}"})
            self.log.commit()
        except Exception:  # the log itself may be what failed; the status file still records it
            pass
        return Status("failed", f"{kind}: {message}", self.cycle, self.run_id)


def write_status(run_dir: Path, status: Status) -> None:
    (Path(run_dir) / "STATUS.json").write_text(json.dumps(status.to_json(), indent=2) + "\n")


def read_status(run_dir: Path) -> dict | None:
    p = Path(run_dir) / "STATUS.json"
    return json.loads(p.read_text()) if p.exists() else None


def runner_for(runs_dir: Path, run_id: str) -> Runner:
    return Runner(runs_dir, load_manifest(Path(runs_dir) / run_id / "manifest.yaml"))
