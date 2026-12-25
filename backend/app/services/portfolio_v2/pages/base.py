"""How a page is made. A page is a list of cards; a card is one question with its own settings and the rows that answer it.

Opening a page answers every card with the settings it starts with. Moving a setting asks one card again. Both run the same function."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import numpy as np
import pandas as pd

from app.services.studio_v3.core.options import Answer, Opt

from ..core import panel, risk
from ..core.compare import summary
from ..core.covariance import ESTIMATORS, covariance
from ..core.stress import CRISES

__all__ = ["Answer", "Ctx", "Opt", "card", "inp", "out", "summary"]

PCT, MONEY, RATIO, TEXT, DATE, COUNT, DAYS, PRICE, YEAR_, BOOL, TIMES = "pct", "money", "ratio", "text", "date", "count", "days", "price", "year", "bool", "times"


@dataclass(frozen=True)
class Out:
    """An output's name, how it is drawn and what each column means."""

    title: str
    render: str
    fields: dict[str, tuple[str, str, str]]


def out(title: str, render: str = "dataTable", **fields: tuple[str, str, str]) -> Out:
    return Out(title, render, fields)


@dataclass(frozen=True)
class Card:
    key: str
    page: str
    opts: tuple[Opt, ...]
    outputs: dict[str, Out]
    run: Callable[[Ctx, dict[str, Any]], Answer]


def written(given: Any) -> str:
    """Typed text as it is. Too long is refused, where cutting it short would change what it says."""
    text = str(given)
    if len(text) > 20_000:
        raise ValueError("That text is too long")
    return text


@dataclass(frozen=True)
class Input:
    """A setting of the whole page, shown in its settings panel."""

    opt: Opt
    group: str
    type: str = ""
    help: str = ""

    def shown(self) -> dict[str, Any]:
        o, times = self.opt, 100 if self.opt.kind == "share" else 1
        kind = self.type or {"number": "number", "share": "number", "choice": "select", "switch": "boolean"}.get(o.kind, "text")
        start = o.default if o.kind != "share" or o.default is None else round(o.default * times, 6)
        spec: dict[str, Any] = {"key": o.key, "label": o.label, "type": kind, "default": start, "group": self.group}
        if kind == "number":
            spec |= {"min": round(o.lo * times, 6), "max": round(o.hi * times, 6)}
        if o.unit or o.kind == "share":
            spec["unit"] = o.unit or "%"
        if o.choices:
            spec |= {"options": [k for k, _ in o.choices], "labels": dict(o.choices)}
        if o.needs:
            spec["depends_on"] = {"field": o.needs[0], "values": list(o.needs[1]) if isinstance(o.needs[1], tuple) else [o.needs[1]]}
        if self.help:
            spec["help"] = self.help
        return spec

    def read(self, given: Any) -> Any:
        if given is None or given == "":  # read like a typed one, so a run with every default is the same try as one without settings
            return self.opt.read(self.opt.default, {}) if self.opt.kind in ("number", "share") and self.opt.default is not None else self.opt.default
        if self.opt.kind == "share":
            return self.opt.read(float(given) / 100, {})
        if self.opt.kind == "text":
            return written(given)
        return self.opt.read(given, {})


def inp(group: str, key: str, label: str, default: Any, *rest: Any, type: str = "", help: str = "", **k: Any) -> Input:
    if default == "":
        k.setdefault("kind", "text")
    return Input(Opt(key, label, default, *rest, **k), group, type, help)


CARDS: dict[str, Card] = {}
INPUTS: dict[str, tuple[Input, ...]] = {}

WINDOW = inp("Estimates", "window", "Past days used", 756, 120, 5000, unit="days")
ESTIMATOR = inp("Estimates", "estimator", "Covariance", "ledoit_wolf", kind="choice", choices=tuple(ESTIMATORS.items()))
HALF_LIFE = inp("Estimates", "half_life", "Half-life", 63, 5, 504, unit="days", needs=("estimator", "ewma"))


def card(page: str, key: str, outputs: Mapping[str, Out], opts: tuple[Opt, ...] = ()):
    """Register a card. Its outputs are named so that no two cards share one."""

    def keep(run):
        if key in CARDS:
            raise ValueError(f"Two cards are called {key}")
        CARDS[key] = Card(key, page, opts, dict(outputs), run)
        return run

    return keep


SPANNED = ("performance", "risk", "stress", "construct", "plan", "try")  # pages that learn from the days of a period the reader sets


class Ctx:
    """One portfolio with the settings of a page. What several cards need is worked out once."""

    def __init__(self, page: str, payload: Mapping[str, Any], book: panel.Book | None = None):
        self.page, self.payload = page, dict(payload)
        mine = presets()
        self.p: dict[str, Any] = {i.opt.key: i.read(payload.get(i.opt.key)) if payload.get(i.opt.key) not in (None, "") or i.opt.key not in mine else started(i.opt, mine) for i in INPUTS.get(page, ())}
        pid, draft = str(payload.get("portfolio_id") or ""), str(payload.get("draft") or "")
        stood = str(payload.get("as_of") or "")
        self.book = book or (panel.as_of(pid, stood) if stood else panel.drafted(pid, draft) if draft else panel.book(pid))
        if (only := str(payload.get("slice") or "")) and book is None:
            self.book = panel.sliced(self.book, only)
        if (against := str(payload.get("against_all") or "")) and book is None:
            self.book = panel.beside(self.book, against)
        self.span = (str(payload.get("since") or ""), str(payload.get("until") or ""))
        if stood and book is None:
            self.stood = f"This is the portfolio as it stood on {self.book.dates[-1].date()}."
        if any(self.span) and book is None and page in SPANNED:
            self.book = panel.within(self.book, *self.span)
        self.notes: list[str] = ["These are the weights you are trying, not the ones you hold."] if draft else []
        if stood and book is None:
            self.notes.append(self.stood)
        if only and book is None:
            self.notes.append("This is only the part that passes your filter, without cash.")

    @property
    def names(self) -> list[str]:
        return self.book.names

    @property
    def w(self) -> np.ndarray:
        return self.book.weights

    @cached_property
    def start(self) -> int:
        """The first day on which holdings with four fifths of the money had prices."""
        size = np.abs(self.w)
        if not size.sum():
            return 0
        have = np.isfinite(self.book.returns) @ (size / size.sum())
        return int(np.argmax(have >= 0.8 - 1e-9)) if (have >= 0.8 - 1e-9).any() else 0

    @cached_property
    def full(self) -> tuple[np.ndarray, np.ndarray]:
        """Every day since `start`, gaps estimated with their own noise, and what was estimated."""
        return self.book.complete(slice(self.start, None), noise=True)

    @cached_property
    def dates(self) -> pd.DatetimeIndex:
        return self.book.dates[self.start :]

    @cached_property
    def x(self) -> np.ndarray:
        """The days the estimates use."""
        return self.full[0][-int(self.p.get("window", 756)) :]

    @cached_property
    def cov(self) -> np.ndarray:
        return covariance(self.x, self.p.get("estimator", "ledoit_wolf"), self.p.get("half_life", 63), self.book.refs, self.dates[-len(self.x) :])

    @cached_property
    def cash(self) -> np.ndarray:
        return self.book.cash[self.start :]

    @cached_property
    def market(self) -> np.ndarray:
        return np.nan_to_num(panel.market_returns(self.book.dates)[self.start :])

    @cached_property
    def benchmark(self) -> np.ndarray:
        return self.book.benchmark[self.start :]

    @cached_property
    def benchmark_name(self) -> str:
        return panel.label(self.book.doc.benchmark)

    @cached_property
    def mix(self) -> np.ndarray:
        """Today's weights through the whole past, put back every day."""
        return self.full[0] @ self.w + self.cash * self.book.cash_weight

    @property
    def volatility(self) -> float:
        return risk.volatility(self.cov, self.w)

    @cached_property
    def estimated(self) -> list[tuple[str, str, float]]:
        """Holdings whose prices start after `start`: name, first day, weight."""
        gap = self.full[1]
        return [(self.names[j], str(self.dates[int(np.argmin(gap[:, j]))].date()), float(self.w[j])) for j in np.flatnonzero(gap.any(axis=0))]

    def limits(self) -> list[str]:
        """What the reader should know about the data, once for the page."""
        out = [f"{n} has prices from {d}. Before that its moves are estimated from the market." for n, d, _ in self.estimated[:4]]
        if len(self.estimated) > 4:
            out.append(f"{len(self.estimated) - 4} more holdings are estimated from the market in their first years.")
        return out + self.notes


def dated(dates: pd.DatetimeIndex, most: int = 1500) -> np.ndarray:
    """Positions of at most about `most` days, the last one always in."""
    n = len(dates)
    step = max(1, -(-n // most))
    return np.unique(np.r_[np.arange(0, n, step), n - 1]) if n else np.array([], int)


def lines(dates: pd.DatetimeIndex, most: int = 1500, **series: np.ndarray) -> list[dict[str, Any]]:
    """Rows for a line chart."""
    at = dated(dates, most)
    day = [str(d.date()) for d in dates[at]]
    cols = {k: np.asarray(v, float)[at] for k, v in series.items()}
    return [{"date": d, **{k: (float(v[i]) if np.isfinite(v[i]) else None) for k, v in cols.items()}} for i, d in enumerate(day)]


def growth(r: np.ndarray) -> np.ndarray:
    return np.cumprod(1 + r)


def falling(r: np.ndarray) -> np.ndarray:
    v = growth(r)
    return v / np.maximum.accumulate(np.maximum(v, 1.0)) - 1


def clean(value: Any) -> Any:
    """Plain JSON values; what is not a number becomes null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (pd.Timestamp,)):
        return str(value.date())
    return value


PRESET = {  # what the reader can set once for every page: the settings it stands for, by key
    "cost": ("cost",), "rate_short": ("rate_short", "short"), "rate_long": ("rate_long", "long"), "lots": ("lots",), "window": ("window",), "estimator": ("estimator",), "inflation": ("inflation",), "fee": ("fee",),
}


def presets() -> dict[str, Any]:
    """The reader's own starting values, by the key of the setting."""
    from ..core import store

    mine = store.kv("presets") or {}
    return {k: mine[name] for name, keys in PRESET.items() if mine.get(name) is not None for k in keys}


def started(x: Opt, mine: Mapping[str, Any], label: str = "") -> Any:
    """Where a setting starts: at the reader's own value when that one is allowed here."""
    if x.key in mine and not (x.key == "short" and "Tax" not in x.label) and not (x.key == "window" and x.unit != "days"):
        try:
            return x.read(mine[x.key], {})
        except (ValueError, TypeError):
            return x.default
    return x.default


def answer(c: Ctx, key: str, given: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One card's answer, as the page wants it. A question that cannot be answered gives its reason in place of rows."""
    k, began = CARDS[key], time.perf_counter()
    given, mine = given or {}, presets()
    given = {**{x.key: v for x in k.opts if (v := started(x, mine)) != x.default}, **{q: v for q, v in given.items() if v is not None}}
    o = {x.key: written(given[x.key]) if x.kind == "text" and given.get(x.key) else x.read(given.get(x.key), {}) for x in k.opts}
    a = k.run(c, o)
    return clean({"tables": a.tables, "charts": a.charts, "detail": {key: a.detail}, "options": o, "took": round(time.perf_counter() - began, 3)})


CRISIS_NAMES = tuple((n, n) for n, _, _ in CRISES)
