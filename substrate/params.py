"""Rung 0 parameters (design §4, §16).

Every value here is provisional. Tape size `n` is swept rather than fixed
(D16); the others are open decisions until M1 and the exploratory batch. A run
records the values it used in its manifest, so changing a default never
changes what an old run meant.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class Rung0Params(BaseModel, frozen=True):
    n: int = Field(256, ge=2, description="N₀: tape cells (D16: swept, not fixed)")
    k: int = Field(16, ge=2, le=64, description="K: alphabet size")
    l_max: int = Field(8, ge=1, description="L_max: longest pattern or replacement")
    r_max: int = Field(16, ge=0, description="R_max: most laws at once")
    s_max: int = Field(64, ge=0, description="S_max: most law replacements per tick")
    w: int = Field(16, ge=1, description="W: cycles in the working context")
    g_max: int = Field(64, ge=1, description="G_max: most tokens generated per cycle")

    @model_validator(mode="after")
    def _pattern_fits(self) -> "Rung0Params":
        if self.l_max > self.n:
            raise ValueError("l_max cannot exceed the tape size")
        return self
