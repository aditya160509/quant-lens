"""How a Volatility page is made. A card answers with rows, a few leading figures, and how to draw them; one component on the page draws every card from that."""

from __future__ import annotations

import json
import math
import time
from collections import OrderedDict
from collections.abc import Mapping
from functools import cached_property
from threading import Lock
from typing import Any

import numpy as np
import pandas as pd

from app.services.portfolio_v2.pages.base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    PCT,
    RATIO,
    TEXT,
    TIMES,
    YEAR_,
    Card,
    Input,
    Out,
    clean,
    inp,
    out,
    written,
)
from app.services.studio_v3.core.options import Answer, Opt

from ..core import files, panel
from ..core.subject import Subject, subject

__all__ = ["BOOL", "CARDS", "COUNT", "DATE", "DAYS", "INPUTS", "PCT", "RATIO", "TEXT", "TIMES", "YEAR_", "Answer", "Ctx", "Input", "Opt", "Out", "answer", "bars", "card", "choice", "clean", "curve", "facts", "files", "forest", "heat", "hist", "inp", "lines", "money", "names", "np", "number", "out", "pairs", "panel", "pc", "pd", "put", "ranges", "ref", "rows_of", "scatter", "sides", "stack", "subject", "table", "tell", "thin", "tiles", "weekly"]

CARDS: dict[str, Card] = {}
INSIDE: dict[str, tuple[str, ...]] = {}
INPUTS: dict[str, tuple[Input, ...]] = {}
UNITS = {"year": ("a year", 252), "month": ("a month", 21), "week": ("a week", 5), "day": ("a day", 1)}


def card(page: str, key: str, outputs: Mapping[str, Out], opts: tuple[Opt, ...] = (), inside: tuple[str, ...] = ()):
    """`inside` names the settings shown on the card itself; the rest are in its menu."""

    def keep(run):
        if key in CARDS or not key.startswith("v"):
            raise ValueError(f"Two cards are called {key}, or it does not start with v")
        CARDS[key] = Card(key, page, opts, dict(outputs), run)
        INSIDE[key] = inside
        return run

    return keep


# --- how to draw ----------------------------------------------------------------
# Formats: pct0 pct1 pct2, spct1 (with a plus), f1 f2 f3, sf2, int, x (1.3x), money, date, text.


def lines(*series: tuple, x: str = "date", fmt: str = "pct1", **more: Any) -> dict[str, Any]:
    """Lines over days. Each series is (key, label) or (key, label, {dash, kind, muted, left, fmt}). `more`: band=(lo, hi, label), refs, regions, markers, log, robust, height, tag."""
    return {"kind": "lines", "x": x, "fmt": fmt, "series": [{"key": s[0], "label": s[1], **(s[2] if len(s) > 2 else {})} for s in series], **more}


def curve(x: str, *series: tuple, fmt: str = "pct1", **more: Any) -> dict[str, Any]:
    """Lines over a number. Each series is (key, label) or (key, label, {lo, hi, dash})."""
    return {"kind": "curve", "x": x, "fmt": fmt, "series": [{"key": s[0], "label": s[1], **(s[2] if len(s) > 2 else {})} for s in series], **more}


def bars(label: str, value: str, fmt: str = "pct1", **more: Any) -> dict[str, Any]:
    return {"kind": "bars", "label": label, "value": value, "fmt": fmt, **more}


def tiles(label: str, value: str, size: str, group: str, fmt: str = "pct1", **more: Any) -> dict[str, Any]:
    return {"kind": "tiles", "label": label, "value": value, "size": size, "group": group, "fmt": fmt, **more}


def forest(label: str, value: str, lo: str, hi: str, fmt: str = "pct1", **more: Any) -> dict[str, Any]:
    return {"kind": "forest", "label": label, "value": value, "lo": lo, "hi": hi, "fmt": fmt, **more}


def ranges(label: str, lo: str, hi: str, at: str, band: str, mark: str, fmt: str = "pct0") -> dict[str, Any]:
    return {"kind": "ranges", "label": label, "lo": lo, "hi": hi, "at": at, "band": band, "mark": mark, "fmt": fmt}


def pairs(label: str, a: str, b: str, a_said: str, b_said: str, fmt: str = "pct1", **more: Any) -> dict[str, Any]:
    return {"kind": "pairs", "label": label, "a": a, "b": b, "a_said": a_said, "b_said": b_said, "fmt": fmt, **more}


def heat(row: str, col: str, value: str, fmt: str = "pct0", centered: bool = False, **more: Any) -> dict[str, Any]:
    return {"kind": "heat", "row": row, "col": col, "value": value, "fmt": fmt, "centered": centered, **more}


def scatter(x: str, y: str, label: str, x_said: str, y_said: str, fx: str = "pct0", fy: str = "pct0", **more: Any) -> dict[str, Any]:
    return {"kind": "scatter", "x": x, "y": y, "label": label, "x_said": x_said, "y_said": y_said, "fx": fx, "fy": fy, **more}


def hist(value: str, said: str, fmt: str = "f1", **more: Any) -> dict[str, Any]:
    return {"kind": "hist", "value": value, "said": said, "fmt": fmt, **more}


def stack(*series: tuple[str, str], fmt: str = "pct0", **more: Any) -> dict[str, Any]:
    return {"kind": "stack", "series": [{"key": k, "label": s} for k, s in series], "fmt": fmt, **more}


def table(*cols: Any, link: str = "", **more: Any) -> dict[str, Any]:
    """Columns by key, or {key, fmt, tone, heat, place}. `link` is the column holding a name to open."""
    return {"kind": "table", "cols": [c if isinstance(c, dict) else {"key": c} for c in cols], "link": link, **more}


def facts(*pairs_: tuple[str, str]) -> dict[str, Any]:
    return {"kind": "facts", "rows": [list(p) for p in pairs_ if p]}


def ref(y: float, label: str = "") -> dict[str, Any]:
    return {"y": y, "label": label}


def put(a: Answer, key: str, rows: list[dict[str, Any]], draw: dict[str, Any]) -> None:
    """One output of a card: its rows and how to draw them."""
    a.tables[key] = rows
    a.detail.setdefault("draw", {})[key] = draw


def tell(a: Answer, *leads: tuple, say: str = "", key: str = "", **more: Any) -> None:
    """The leading figures of an output, (figure, what it is) or (figure, what it is, tone), and one sentence only where the picture cannot say it."""
    slot = a.detail.setdefault("lead", {}).setdefault(key or next(iter(a.tables), ""), {})
    slot["leads"] = [list(x) for x in leads if x and x[0] is not None]
    if say:
        slot["say"] = say
    a.detail |= more


# --- words and thinning ---------------------------------------------------------


def pc(v: float | None, d: int | None = None) -> str:
    if v is None or not math.isfinite(v):
        return "–"
    return f"{v * 100:.{d if d is not None else 1 if abs(v) < 0.0995 else 0}f}%"


def number(v: float | None, d: int = 1) -> str:
    return "–" if v is None or not math.isfinite(v) else f"{v:,.{d}f}"


SIGNS = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£", "JPY": "¥"}


def money(v: float, currency: str = "USD") -> str:
    v = float(f"{v:.3g}") if abs(v) < 1000 else round(v)
    return f"{SIGNS.get(currency, currency + ' ')}{v:,.0f}" if abs(v) >= 10 else f"{SIGNS.get(currency, currency + ' ')}{v:,.2f}"


def thin(n: int, most: int = 1200) -> np.ndarray:
    """Which days are drawn when there are too many: evenly spaced, the last one always."""
    if n <= most:
        return np.arange(n)
    step = math.ceil(n / most)
    return np.arange(n - 1, -1, -step)[::-1]


weekly = thin


def rows_of(dates: pd.DatetimeIndex, most: int = 1200, **series: np.ndarray) -> list[dict[str, Any]]:
    its = thin(len(dates), most)
    said = dates[its].strftime("%Y-%m-%d")
    got = {k: np.asarray(v, float)[its] for k, v in series.items()}
    return [{"date": d, **{k: float(v[i]) if math.isfinite(v[i]) else None for k, v in got.items()}} for i, d in enumerate(said)]


def sides(v: float) -> str:
    return "up" if v > 0 else "down"


def names(text: str, most: int = 40) -> list[str]:
    """Names typed one after another."""
    out = [t for t in "".join(" " if c in ",;\n\t" else c for c in str(text)).split(" ") if t]
    if len(out) > most:
        raise ValueError(f"At most {most} names at once")
    return out


def choice(key: str, label: str, default: str, *choices: tuple[str, str], **k: Any) -> Opt:
    return Opt(key, label, default, kind="choice", choices=choices, **k)


class Ctx:
    """A page's settings, the name it is about, and how the reader likes volatility written."""

    def __init__(self, page: str, payload: Mapping[str, Any]):
        self.page, self.payload = page, dict(payload)
        self.p: dict[str, Any] = {i.opt.key: i.read(payload.get(i.opt.key)) for i in INPUTS.get(page, ())}
        common = payload.get("common")
        common = common if isinstance(common, Mapping) else {}
        self.kind = str(common.get("measure") or "range")
        self.unit = str(common.get("unit") or "year")
        self.portfolio = str(common.get("portfolio") or "")
        try:
            self.hold = min(max(float(common.get("hold") or 10_000), 1), 1e12)
        except (TypeError, ValueError):
            raise ValueError("The amount held needs a number") from None
        if self.kind not in panel.KINDS or self.unit not in UNITS:
            raise ValueError("That measure or unit is not known")
        self.text = str(payload.get("name") or "SPY")
        self.chain = str(payload.get("chain") or "NIFTY")[:40]
        self.notes: list[str] = []

    @cached_property
    def s(self) -> Subject:
        return subject(self.text)

    @property
    def said_unit(self) -> str:
        return UNITS[self.unit][0]

    def u(self, v, per_year: int = 252):
        """Volatility a year in the unit the reader likes."""
        days = {"year": per_year, "month": per_year / 12, "week": per_year / 52, "day": 1}[self.unit]
        return v * math.sqrt(days / per_year)

    @property
    def fmt(self) -> str:
        return "pct1" if self.unit in ("year", "month") else "pct2"

    def say(self, v: float | None, per_year: int = 252) -> str:
        return pc(None if v is None else self.u(v, per_year), None if self.unit == "year" else 1 if self.unit == "month" else 2)

    @property
    def as_of(self) -> str:
        if self.page in ("name", "size"):
            return str(self.s.dates[-1].date())
        return str(panel.panel("share").dates[-1].date())


_ANSWERS: OrderedDict[tuple, dict[str, Any]] = OrderedDict()
_LOCK = Lock()


def _state() -> tuple:
    from app.services.portfolio_v2.core import store

    names_ = ("cboe", "futures", "prices", "bars_5m", "bars_60m", "events", "earnings", "news", "india", "india_points", "crypto", "crypto_index")
    book = store.DB_PATH
    uploads = files.KEPT / "uploads"
    return (*(panel.version(f) for f in ("share", "fund")), files.stamp(*names_), *((p.stat().st_mtime_ns if p.exists() else 0) for p in (book, book.with_name(book.name + "-wal"), uploads)))


def answer(c: Ctx, key: str, given: Mapping[str, Any] | None = None) -> dict[str, Any]:
    asked = (_state(), c.page, key, json.dumps([c.payload, dict(given or {})], sort_keys=True, default=str))
    with _LOCK:
        if asked in _ANSWERS:
            _ANSWERS.move_to_end(asked)
            return {**_ANSWERS[asked]}
    k, began, given = CARDS[key], time.perf_counter(), given or {}
    o = {x.key: written(given[x.key]) if x.kind == "text" and given.get(x.key) else x.read(given.get(x.key), {}) for x in k.opts}
    a = k.run(c, o)
    got = clean({"tables": a.tables, "charts": {}, "detail": {key: a.detail}, "options": o, "took": round(time.perf_counter() - began, 3)})
    with _LOCK:
        _ANSWERS[asked] = got
        while len(_ANSWERS) > 400:
            _ANSWERS.popitem(last=False)
    return {**got}
