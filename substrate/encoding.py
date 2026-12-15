"""Encodings, rendering and the parser (design §7, §12).

An encoding is a surface form for the same information: which glyph stands
for which symbol, and whether operations are named (`ONCE`) or opaque glyph
codes. Encodings never change what the engine does, only what the text looks
like (D5). The parser is the isolation boundary: it accepts exactly the
grammar of one encoding, and anything else becomes INVALID and changes nothing.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from .ops import Always, Invalid, Never, Once, Operation, Result, Symbols, Wait, Write, op_kind

# Provisional glyph pool: two-letter strings that are not words in common languages.
# B2: the final set is vetted per tokenizer at M1 (each glyph exactly one token) and published.
GLYPH_POOL: tuple[str, ...] = (
    "bq", "bx", "cq", "cx", "dq", "dx", "fq", "fx", "fz", "gq",
    "gx", "gz", "hq", "hx", "jq", "jx", "jz", "kq", "kx", "kz",
    "mq", "mx", "pq", "px", "pz", "qb", "qd", "qf", "qg", "qj",
    "qk", "qz", "vq", "vx", "vz", "wq", "wx", "xj", "zd", "zq",
)
ARROW = "->"
LAW_SEPARATOR = "|"
MAX_ECHO = 200  # how much of an unparseable line is echoed back in the working context

NAMED_OPS = {"ONCE": "ONCE", "ALWAYS": "ALWAYS", "NEVER": "NEVER", "WAIT": "WAIT"}
NAMED_RESULTS = {r: r.value for r in Result}
ALL_KINDS = frozenset(NAMED_OPS)


class EncodingSpec(BaseModel, frozen=True):
    """What a manifest records about the surface form."""

    rendering_seed: int = 0
    op_naming: Literal["named", "opaque"] = "named"


@dataclass(frozen=True)
class Encoding:
    spec: EncodingSpec
    glyphs: tuple[str, ...]  # glyphs[symbol]
    op_codes: dict[str, str]  # kind -> token
    result_codes: dict[Result, str]

    @classmethod
    def build(cls, spec: EncodingSpec, k: int) -> "Encoding":
        pool = list(GLYPH_POOL)
        needed = k + (8 if spec.op_naming == "opaque" else 0)
        if needed > len(pool):
            raise ValueError(f"glyph pool has {len(pool)} glyphs; this encoding needs {needed}")
        random.Random(spec.rendering_seed).shuffle(pool)
        glyphs = tuple(pool[:k])
        if spec.op_naming == "named":
            ops, results = dict(NAMED_OPS), dict(NAMED_RESULTS)
        else:
            # Opaque: operation and result codes are glyphs too, learned from example lines (B5).
            extra = pool[k:k + 8]
            ops = dict(zip(NAMED_OPS, extra[:4]))
            results = dict(zip(Result, extra[4:8]))
        return cls(spec, glyphs, ops, results)

    # -- rendering ------------------------------------------------------------

    def symbols(self, seq: Symbols) -> str:
        return " ".join(self.glyphs[s] for s in seq)

    def tape(self, tape: list[int]) -> str:
        return self.symbols(tuple(tape))

    def op(self, op: Operation) -> str:
        """Canonical text of a valid operation."""
        if isinstance(op, Write):
            return self.symbols(op.tape)
        if isinstance(op, Wait):
            return self.op_codes["WAIT"]
        if isinstance(op, Never):
            return f"{self.op_codes['NEVER']} {self.symbols(op.pattern)}"
        if isinstance(op, (Once, Always)):
            return f"{self.op_codes[op_kind(op)]} {self.symbols(op.pattern)} {ARROW} {self.symbols(op.replacement)}"
        raise ValueError("invalid operations have no canonical text")

    def result(self, result: Result) -> str:
        return self.result_codes[result]

    def laws(self, laws) -> str:
        """Visible-laws arm only: the law list after the tape, separated by a glyph, no English label."""
        return " ".join(
            f"{LAW_SEPARATOR} {self.symbols(law.pattern)} {ARROW} {self.symbols(law.replacement)}" for law in laws
        )

    # -- parsing --------------------------------------------------------------

    def parse(self, text: str, l_max: int, allowed: frozenset[str] = ALL_KINDS) -> Operation:
        """The strict grammar. Only the first line counts; tokens are separated by spaces.

            op     := WAIT | NEVER seq | ONCE seq -> seq | ALWAYS seq -> seq
            seq    := glyph (glyph)*        1..L_max glyphs; both sides of -> the same length
        """
        line = text.split("\n", 1)[0].strip()
        tokens = line.split()
        if not tokens:
            return Invalid("empty")
        kinds = {code: kind for kind, code in self.op_codes.items()}
        kind = kinds.get(tokens[0])
        if kind is None or kind not in allowed:
            return Invalid("unknown operation")
        rest = tokens[1:]
        if kind == "WAIT":
            return Wait() if not rest else Invalid("trailing tokens")
        index = {g: i for i, g in enumerate(self.glyphs)}

        def seq(toks: list[str]) -> Symbols | str:
            if not 1 <= len(toks) <= l_max:
                return f"length {len(toks)} outside 1..{l_max}"
            if any(t not in index for t in toks):
                return "unknown glyph"
            return tuple(index[t] for t in toks)

        if kind == "NEVER":
            p = seq(rest)
            return Never(p) if isinstance(p, tuple) else Invalid(p)
        if rest.count(ARROW) != 1:
            return Invalid("expected one arrow")
        cut = rest.index(ARROW)
        p, r = seq(rest[:cut]), seq(rest[cut + 1:])
        for part in (p, r):
            if isinstance(part, str):
                return Invalid(part)
        if len(p) != len(r):
            return Invalid("pattern and replacement differ in length")
        return Once(p, r) if kind == "ONCE" else Always(p, r)

    def parse_tape(self, text: str, n: int) -> Operation:
        """The free-write grammar (D17): the first line must be exactly n known glyphs."""
        tokens = text.split("\n", 1)[0].split()
        if not tokens:
            return Invalid("empty")
        if len(tokens) != n:
            return Invalid(f"{len(tokens)} glyphs, tape has {n}")
        index = {g: i for i, g in enumerate(self.glyphs)}
        if any(t not in index for t in tokens):
            return Invalid("unknown glyph")
        return Write(tuple(index[t] for t in tokens))

    def echo(self, text: str) -> str:
        """How an unparseable line appears in the working context: the inhabitant's own first line, trimmed."""
        return text.split("\n", 1)[0].strip()[:MAX_ECHO]
