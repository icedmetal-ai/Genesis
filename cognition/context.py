"""The working context (design §4.4, §9; B9).

The inhabitant's only short-term memory: the last W cycles, each recorded as
the operation, its result, and the whole tape after that cycle's tick. Nothing
older is shown. The law list is shown only in the visible-laws arm.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from substrate.encoding import Encoding
from substrate.engine import Law
from substrate.ops import Result


@dataclass(frozen=True)
class Record:
    op_text: str | None  # None for the starting tape, before any operation
    result: Result | None
    tape: tuple[int, ...]

    def to_json(self) -> dict:
        return {"op": self.op_text, "result": self.result.value if self.result else None, "tape": list(self.tape)}

    @classmethod
    def from_json(cls, d: dict) -> "Record":
        return cls(d["op"], Result(d["result"]) if d["result"] else None, tuple(d["tape"]))


class WorkingContext:
    def __init__(self, w: int, records: list[Record] | None = None):
        self.w = w
        self.records: deque[Record] = deque(records or [], maxlen=w)

    def append(self, record: Record) -> None:
        self.records.append(record)

    def render(self, enc: Encoding, laws: list[Law] | None = None, free_write: bool = False) -> str:
        """The text a model sees after its bootstrap. Ends with the current tape.

        In the free-write arm a valid output line already is the next tape, so the tape is
        repeated only after an invalid output (design §4.5); this halves the context cost.
        """
        lines: list[str] = []
        for rec in self.records:
            if rec.op_text is not None:
                lines.append(f"> {rec.op_text}")
                lines.append(f"< {enc.result(rec.result)}")
                if free_write and rec.result is Result.OK:
                    continue
            lines.append(enc.tape(list(rec.tape)))
        if laws and lines:
            lines[-1] = f"{lines[-1]} {enc.laws(laws)}"
        lines.append(">")
        return "\n".join(lines)

    def to_json(self) -> list[dict]:
        return [r.to_json() for r in self.records]

    @classmethod
    def from_json(cls, w: int, data: list[dict]) -> "WorkingContext":
        return cls(w, [Record.from_json(d) for d in data])
