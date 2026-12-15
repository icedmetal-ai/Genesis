"""The interface every actor uses, model or scripted (design §13.1, D15).

The controller hands an actor an observation and gets text back. That text
goes through the same parser whether a model or a scripted control wrote it,
so controls and models share one loop. Scripted actors read the structured
observation; model backends read only the rendered prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from cognition.context import Record
from substrate.encoding import Encoding
from substrate.engine import Law


@dataclass(frozen=True)
class Observation:
    records: tuple[Record, ...]  # the working context, oldest first
    encoding: Encoding
    l_max: int
    laws: tuple[Law, ...] | None  # visible-laws arm only; None means hidden
    prompt: str | None  # rendered text for model backends; None for scripted actors

    @property
    def tape(self) -> tuple[int, ...]:
        return self.records[-1].tape


@dataclass(frozen=True)
class Generation:
    text: str
    tokens: int  # generated tokens as the backend counts them; scripted actors count words


class Actor(Protocol):
    kind: str
    needs_prompt: bool

    def generate(self, obs: Observation) -> Generation: ...

    def state(self) -> dict: ...

    def set_state(self, state: dict) -> None: ...
