"""The rung 0 substrate engine (design §4).

A pure, deterministic state machine that owns the tape and the law table, and
is the only thing that changes substrate state. Given the same starting state
and the same operations it always produces the same tapes. Symbols are
integers with no meaning; laws are data matched by the engine, never code.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from .ops import Always, Invalid, Never, Once, Operation, Result, Symbols, Wait, Write
from .params import Rung0Params


class EngineInvariantError(RuntimeError):
    """The engine's state broke a rule it must always keep. Runs stop on this (fail closed)."""


class OperationRejected(ValueError):
    """An operation reached the engine that the parser should have turned into INVALID."""


@dataclass(frozen=True)
class Law:
    pattern: Symbols
    replacement: Symbols


@dataclass
class Applied:
    result: Result
    writes: list[tuple[int, int]] = field(default_factory=list)  # (start, length) spans written


@dataclass
class Tick:
    fired: list[tuple[Symbols, int]] = field(default_factory=list)  # (law pattern, position)

    @property
    def writes(self) -> list[tuple[int, int]]:
        return [(pos, len(p)) for p, pos in self.fired]


def _find_all(hay: bytes, needle: bytes) -> list[int]:
    """Every match position, overlapping matches included, in ascending order."""
    out, i = [], hay.find(needle)
    while i != -1:
        out.append(i)
        i = hay.find(needle, i + 1)
    return out


class Engine:
    def __init__(self, params: Rung0Params, tape: list[int], laws: list[Law] | None = None):
        self.params = params
        self.tape = list(tape)
        self.laws: list[Law] = list(laws or [])  # in creation order
        self.check_invariants()

    @classmethod
    def blank(cls, params: Rung0Params, start_symbol: int) -> "Engine":
        """Rung 0 start: every cell holds the same symbol (B24)."""
        return cls(params, [start_symbol] * params.n)

    # -- validation ---------------------------------------------------------

    def rejection(self, op: Operation) -> str | None:
        """Why the engine would refuse this operation, or None if it is acceptable."""
        if isinstance(op, (Wait, Invalid)):
            return None
        if isinstance(op, Write):
            if len(op.tape) != self.params.n:
                return f"write of {len(op.tape)} symbols, tape has {self.params.n}"
            if any(not 0 <= s < self.params.k for s in op.tape):
                return "symbol out of range"
            return None
        seqs = [op.pattern] if isinstance(op, Never) else [op.pattern, op.replacement]
        for seq in seqs:
            if not 1 <= len(seq) <= self.params.l_max:
                return f"length {len(seq)} outside 1..{self.params.l_max}"
            if any(not 0 <= s < self.params.k for s in seq):
                return "symbol out of range"
        if isinstance(op, (Once, Always)) and len(op.pattern) != len(op.replacement):
            return "pattern and replacement differ in length"
        return None

    # -- operations ----------------------------------------------------------

    def apply(self, op: Operation) -> Applied:
        reason = self.rejection(op)
        if reason:
            raise OperationRejected(reason)
        if isinstance(op, Invalid):
            return Applied(Result.INVALID)
        if isinstance(op, Wait):
            return Applied(Result.OK)
        if isinstance(op, Write):
            # Free-write arm (D17): the output is the next tape.
            self.tape = list(op.tape)
            return Applied(Result.OK, [(0, self.params.n)])
        if isinstance(op, Once):
            i = bytes(self.tape).find(bytes(op.pattern))  # first match from the start (B23)
            if i == -1:
                return Applied(Result.NOMATCH)
            self.tape[i:i + len(op.pattern)] = op.replacement
            return Applied(Result.OK, [(i, len(op.pattern))])
        if isinstance(op, Always):
            existing = self._law_index(op.pattern)
            if existing is not None:
                # One law per pattern: a new ALWAYS replaces the old law and counts as newly created.
                del self.laws[existing]
            elif len(self.laws) >= self.params.r_max:
                return Applied(Result.FULL)
            self.laws.append(Law(op.pattern, op.replacement))
            return Applied(Result.OK)
        if isinstance(op, Never):
            existing = self._law_index(op.pattern)
            if existing is None:
                return Applied(Result.NOMATCH)
            del self.laws[existing]
            return Applied(Result.OK)
        raise OperationRejected(f"unknown operation {op!r}")

    def tick(self) -> Tick:
        """Fire every law once against a snapshot of the tape (design §4.3).

        Matches are claimed earlier-created law first, then earlier position; a
        match overlapping cells already claimed is skipped. At most S_max are
        applied. All replacements are computed from the snapshot, so the result
        never depends on the order they are written in.
        """
        snapshot = bytes(self.tape)
        claimed = bytearray(len(snapshot))
        fired: list[tuple[Symbols, int]] = []
        for law in self.laws:
            if len(fired) >= self.params.s_max:
                break
            for pos in _find_all(snapshot, bytes(law.pattern)):
                if len(fired) >= self.params.s_max:
                    break
                span = range(pos, pos + len(law.pattern))
                if any(claimed[j] for j in span):
                    continue
                for j in span:
                    claimed[j] = 1
                fired.append((law.pattern, pos))
        by_pattern = {law.pattern: law.replacement for law in self.laws}
        for pattern, pos in fired:
            self.tape[pos:pos + len(pattern)] = by_pattern[pattern]
        return Tick(fired)

    def _law_index(self, pattern: Symbols) -> int | None:
        for i, law in enumerate(self.laws):
            if law.pattern == pattern:
                return i
        return None

    # -- state ---------------------------------------------------------------

    def tape_hash(self) -> str:
        return hashlib.sha256(bytes(self.tape)).hexdigest()

    def check_invariants(self) -> None:
        p = self.params
        if len(self.tape) != p.n:
            raise EngineInvariantError(f"tape has {len(self.tape)} cells, expected {p.n}")
        if any(not 0 <= s < p.k for s in self.tape):
            raise EngineInvariantError("tape holds a symbol out of range")
        if len(self.laws) > p.r_max:
            raise EngineInvariantError(f"{len(self.laws)} laws exceed R_max {p.r_max}")
        patterns = [law.pattern for law in self.laws]
        if len(set(patterns)) != len(patterns):
            raise EngineInvariantError("two laws share a pattern")
        for law in self.laws:
            if not 1 <= len(law.pattern) == len(law.replacement) <= p.l_max:
                raise EngineInvariantError("law with bad lengths")
            if any(not 0 <= s < p.k for s in law.pattern + law.replacement):
                raise EngineInvariantError("law holds a symbol out of range")

    def state(self) -> dict:
        return {
            "tape": list(self.tape),
            "laws": [[list(law.pattern), list(law.replacement)] for law in self.laws],
        }

    @classmethod
    def from_state(cls, params: Rung0Params, state: dict) -> "Engine":
        laws = [Law(tuple(p), tuple(r)) for p, r in state["laws"]]
        return cls(params, state["tape"], laws)
