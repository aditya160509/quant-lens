"""What a card lets the reader set, and what its question gives back. Validate's tests and Backtest's questions are both made of these, so the page draws their settings the same way."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Opt:
    """One thing the reader can set on a card. `default` may name a size in validate.PROFILES, so Quick, Standard and Full start from different numbers."""

    key: str
    label: str
    default: Any
    lo: float = 0
    hi: float = 1
    step: float = 1
    kind: str = "number"  # number, share (shown as percent), choice, switch, text, param (one of the strategy's own settings)
    choices: tuple[tuple[str, str], ...] = ()
    unit: str = ""
    needs: tuple[str, str] | None = None  # shown only while another setting has this value

    def read(self, given: Any, prof: dict) -> Any:
        start = prof[self.default] if isinstance(self.default, str) and self.default in prof else self.default
        if given is None or given == "":
            return start
        if self.kind == "switch":
            return bool(given)
        if self.kind in ("text", "param"):
            return str(given)[:400]
        if self.kind == "choice":
            if str(given) not in dict(self.choices):
                raise ValueError(f"{self.label} is one of {', '.join(dict(self.choices))}")
            return str(given)
        v = float(given)
        if not math.isfinite(v):
            raise ValueError(f"{self.label} needs a number")
        v = min(self.hi, max(self.lo, v))
        return round(v) if self.kind == "number" and float(self.step).is_integer() else v

    def shown(self, prof: dict) -> dict:
        return {"key": self.key, "label": self.label, "default": self.read(None, prof), "lo": self.lo, "hi": self.hi, "step": self.step, "kind": self.kind, "choices": [list(c) for c in self.choices], "unit": self.unit, "needs": list(self.needs) if self.needs else None}


@dataclass
class Answer:
    """What a check found: graded tests, rows for its card, and the odd number for the page's words."""

    tests: list[dict] = field(default_factory=list)
    tables: dict[str, list] = field(default_factory=dict)
    charts: dict[str, list] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)
    took: float = 0.0  # seconds

    def test(self, key: str, value, finding: str = "", reason: str = "", **more) -> None:
        self.tests.append({"key": key, "value": value, "finding": finding, "reason": reason, **more})
