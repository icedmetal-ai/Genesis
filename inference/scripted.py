"""Scripted control actors (methodology §4).

Non-model agents that write operations through the same parser as a model:
- scripted-random matches a given mix of operation types, with random content;
- scripted-heuristic is "dumb but structured": it repeats its last rewrite,
  copies a visible stretch of tape over another, or stamps a fixed motif;
- scripted-mutate is the free-write arm's control (D17): it copies the tape
  with a few random changes.
They are seeded, and their RNG state goes into checkpoints, so a scripted run
is exactly reproducible.
"""

from __future__ import annotations

import random

from substrate.ops import Always, Never, Once, Operation, Wait, Write

from .base import Generation, Observation

INVALID_TEXT = "?"  # what scripted-random writes when its mix asks for an invalid operation


def _random_rng_state(rng: random.Random) -> list:
    version, internal, gauss = rng.getstate()
    return [version, list(internal), gauss]


def _set_rng_state(rng: random.Random, state: list) -> None:
    version, internal, gauss = state
    rng.setstate((version, tuple(internal), gauss))


class _Scripted:
    kind = "scripted"
    needs_prompt = False

    def __init__(self, seed: int):
        self.rng = random.Random(seed)

    def _substring(self, tape: tuple[int, ...], length: int) -> tuple[int, ...]:
        start = self.rng.randrange(len(tape) - length + 1)
        return tape[start:start + length]

    def _emit(self, obs: Observation, op: Operation | None) -> Generation:
        text = INVALID_TEXT if op is None else obs.encoding.op(op)
        return Generation(text, len(text.split()))

    def state(self) -> dict:
        return {"rng": _random_rng_state(self.rng)}

    def set_state(self, state: dict) -> None:
        _set_rng_state(self.rng, state["rng"])


class ScriptedRandom(_Scripted):
    kind = "scripted-random"
    DEFAULT_MIX = {"ONCE": 1.0, "ALWAYS": 1.0, "NEVER": 1.0, "WAIT": 1.0, "INVALID": 0.0}

    def __init__(self, seed: int, mix: dict[str, float] | None = None):
        super().__init__(seed)
        self.mix = {**self.DEFAULT_MIX, **(mix or {})}

    def generate(self, obs: Observation) -> Generation:
        kinds, weights = zip(*sorted(self.mix.items()))
        kind = self.rng.choices(kinds, weights)[0]
        if kind == "INVALID":
            return self._emit(obs, None)
        if kind == "WAIT":
            return self._emit(obs, Wait())
        length = self.rng.randint(1, obs.l_max)
        # Patterns come from the visible tape so they usually match; replacements are random.
        pattern = self._substring(obs.tape, length)
        if kind == "NEVER":
            return self._emit(obs, Never(pattern))
        k = len(obs.encoding.glyphs)
        replacement = tuple(self.rng.randrange(k) for _ in range(length))
        return self._emit(obs, (Once if kind == "ONCE" else Always)(pattern, replacement))


class ScriptedHeuristic(_Scripted):
    """Dumb but structured. Each cycle it either repeats its last rewrite, copies one visible
    stretch of tape over another, or stamps a fixed motif it drew at the start. On a blank tape
    copying alone would change nothing, so the motif is what lets it leave any structure."""

    kind = "scripted-heuristic"

    def __init__(self, seed: int, p_repeat: float = 0.4, p_stamp: float = 0.3, p_always: float = 0.1,
                 motif_length: int = 3):
        super().__init__(seed)
        self.p_repeat, self.p_stamp, self.p_always = p_repeat, p_stamp, p_always
        self.motif_length = motif_length
        self.motif: list[int] | None = None
        self.last: str | None = None

    def generate(self, obs: Observation) -> Generation:
        if self.motif is None:
            k = len(obs.encoding.glyphs)
            self.motif = [self.rng.randrange(k) for _ in range(min(self.motif_length, obs.l_max))]
        roll = self.rng.random()
        if self.last and roll < self.p_repeat:
            return Generation(self.last, len(self.last.split()))
        if roll < self.p_repeat + self.p_stamp:
            source = tuple(self.motif)
            target = self._substring(obs.tape, len(source))
        else:
            length = self.rng.randint(1, obs.l_max)
            target, source = self._substring(obs.tape, length), self._substring(obs.tape, length)
        cls = Always if self.rng.random() < self.p_always else Once
        gen = self._emit(obs, cls(target, source))
        self.last = gen.text
        return gen

    def state(self) -> dict:
        return {**super().state(), "last": self.last, "motif": self.motif}

    def set_state(self, state: dict) -> None:
        super().set_state(state)
        self.last, self.motif = state["last"], state["motif"]


class ScriptedMutate(_Scripted):
    """Free-write control: copy the current tape and change a few random cells."""

    kind = "scripted-mutate"

    def __init__(self, seed: int, max_changes: int = 3):
        super().__init__(seed)
        self.max_changes = max_changes

    def generate(self, obs: Observation) -> Generation:
        tape = list(obs.tape)
        k = len(obs.encoding.glyphs)
        for _ in range(self.rng.randint(0, self.max_changes)):
            tape[self.rng.randrange(len(tape))] = self.rng.randrange(k)
        return self._emit(obs, Write(tuple(tape)))


def make(kind: str, seed: int, options: dict) -> _Scripted:
    if kind == "scripted-random":
        return ScriptedRandom(seed, options.get("mix"))
    if kind == "scripted-heuristic":
        allowed = ("p_repeat", "p_stamp", "p_always", "motif_length")
        return ScriptedHeuristic(seed, **{k: v for k, v in options.items() if k in allowed})
    if kind == "scripted-mutate":
        return ScriptedMutate(seed, **{k: v for k, v in options.items() if k == "max_changes"})
    raise ValueError(f"unknown scripted actor {kind!r}")
