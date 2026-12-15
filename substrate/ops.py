"""Operations and results (design §4.2).

Operations are plain data: symbol sequences as tuples of integers. Nothing in
an operation is ever executed; the engine only matches and copies integers.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

Symbols = tuple[int, ...]


@dataclass(frozen=True)
class Once:
    pattern: Symbols
    replacement: Symbols


@dataclass(frozen=True)
class Always:
    pattern: Symbols
    replacement: Symbols


@dataclass(frozen=True)
class Never:
    pattern: Symbols


@dataclass(frozen=True)
class Wait:
    pass


@dataclass(frozen=True)
class Write:
    """Free-write arm only (D17): the whole next tape, exactly N symbols."""

    tape: Symbols


@dataclass(frozen=True)
class Invalid:
    """Output that didn't parse, or parsed but broke a limit. Changes nothing."""

    reason: str


Operation = Once | Always | Never | Wait | Write | Invalid

OP_KINDS = ("ONCE", "ALWAYS", "NEVER", "WAIT", "WRITE", "INVALID")


def op_kind(op: Operation) -> str:
    return {Once: "ONCE", Always: "ALWAYS", Never: "NEVER", Wait: "WAIT", Write: "WRITE", Invalid: "INVALID"}[type(op)]


class Result(str, Enum):
    """What the inhabitant is told after an operation (B21: minimal codes)."""

    OK = "OK"
    NOMATCH = "NOMATCH"  # ONCE found no match, or NEVER found no law with that pattern
    FULL = "FULL"  # ALWAYS with a new pattern while R_max laws already exist
    INVALID = "INVALID"


def to_json(op: Operation) -> dict:
    kind = op_kind(op)
    out: dict = {"op": kind}
    if isinstance(op, (Once, Always)):
        out["p"], out["r"] = list(op.pattern), list(op.replacement)
    elif isinstance(op, Never):
        out["p"] = list(op.pattern)
    elif isinstance(op, Write):
        out["t"] = list(op.tape)
    elif isinstance(op, Invalid):
        out["reason"] = op.reason
    return out


def from_json(d: dict) -> Operation:
    kind = d["op"]
    if kind == "ONCE":
        return Once(tuple(d["p"]), tuple(d["r"]))
    if kind == "ALWAYS":
        return Always(tuple(d["p"]), tuple(d["r"]))
    if kind == "NEVER":
        return Never(tuple(d["p"]))
    if kind == "WAIT":
        return Wait()
    if kind == "WRITE":
        return Write(tuple(d["t"]))
    if kind == "INVALID":
        return Invalid(d.get("reason", ""))
    raise ValueError(f"unknown operation kind {kind!r}")
