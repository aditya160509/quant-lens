"""What every study is made of: its settings, the data it is given and the answer it gives back.

A study is one function that answers one question. It is registered with `@study`, takes a `Frame` and its settings, and fills an `Answer`.
The page, the paper, the notebook and the API all read that one answer, so a new study needs no screen of its own."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

PAGES = ("regression", "survey", "events", "causal", "timeseries", "signals")
# What a column holds. `group` is words or codes, `scale` is an ordered answer (1 to 5), `yesno` has two values.
KINDS = ("number", "scale", "group", "yesno", "date", "text", "id")
NUMERIC = ("number", "scale", "yesno")
GROUPS = ("group", "yesno", "scale")


class Cannot(ValueError):
    """The study cannot be done, said so that the reader knows what to change."""


@dataclass(frozen=True)
class In:
    """One setting. `kind`: column, columns, choice, number, flag, text, date, names (tickers)."""

    key: str
    label: str
    kind: str = "column"
    default: Any = None
    options: tuple[tuple[str, str], ...] = ()
    takes: tuple[str, ...] = ()  # the kinds of column that fit; empty is any
    optional: bool = False
    more: bool = False  # behind "More settings"
    lo: float | None = None
    hi: float | None = None
    step: float | None = None
    help: str = ""
    when: tuple[str, tuple[Any, ...]] | None = None  # shown only while another setting has one of these values


@dataclass(frozen=True)
class Study:
    id: str
    page: str
    group: str
    question: str  # what the reader asks, "Do two groups differ?"
    method: str  # the name of the method, "Independent t-test"
    inputs: tuple[In, ...]
    run: Callable[[Frame, dict[str, Any], Answer], None]
    about: str  # what it does and when it fits, two or three sentences
    needs_data: bool = True
    mistakes: tuple[str, ...] = ()  # the usual ones, shown before the run
    words: str = ""  # other names it is searched by


STUDIES: dict[str, Study] = {}


def study(id: str, page: str, group: str, question: str, method: str, inputs: tuple[In, ...] = (), **more: Any) -> Callable:
    def keep(fn: Callable) -> Callable:
        assert page in PAGES and id not in STUDIES
        STUDIES[id] = Study(id, page, group, question, method, inputs, fn, " ".join((fn.__doc__ or "").split()), **more)
        return fn

    return keep


@dataclass
class Frame:
    """The reader's data after cleaning. `info[column]` has label, kind and, for coded answers, the words of each code."""

    df: pd.DataFrame
    info: dict[str, dict[str, Any]] = field(default_factory=dict)

    def label(self, col: str) -> str:
        return str(self.info.get(col, {}).get("label") or col)

    def kind(self, col: str) -> str:
        return str(self.info.get(col, {}).get("kind") or "number")

    def words(self, col: str) -> dict[str, str]:
        return self.info.get(col, {}).get("words") or {}

    def need(self, *cols: str) -> pd.DataFrame:
        """The rows with an answer in each of these columns, numbers as numbers."""
        missing = [c for c in cols if c not in self.df]
        if missing:
            raise Cannot(f"The data has no column {', '.join(missing)}")
        out = self.df[list(dict.fromkeys(cols))].dropna()
        if out.empty:
            raise Cannot(f"No row has a value in all of {', '.join(self.label(c) for c in cols)}")
        return out

    def number(self, col: str) -> pd.Series:
        """One column as numbers. A yes or no column becomes 0 and 1."""
        if col not in self.df:
            raise Cannot(f"The data has no column {col}")
        s = self.df[col]
        if self.kind(col) == "yesno" and not pd.api.types.is_numeric_dtype(s):
            first, *_ = self.levels(col)
            return s.map(lambda v: np.nan if pd.isna(v) else float(str(v) != first))
        out = pd.to_numeric(s, errors="coerce").astype(float)
        if out.notna().sum() == 0:
            raise Cannot(f"{self.label(col)} holds words, not numbers")
        return out

    def levels(self, col: str) -> list[str]:
        """The groups in a column, in the order of their codes, else of the alphabet."""
        seen = self.df[col].dropna()
        try:
            return [_word(v) for v in sorted(seen.unique())]
        except TypeError:
            return sorted(map(str, seen.unique()))

    def groups(self, col: str) -> pd.Series:
        """A column as the names of its groups."""
        words = self.words(col)
        return self.df[col].map(lambda v: np.nan if pd.isna(v) else words.get(_word(v), _word(v)))


def _word(v: Any) -> str:
    return str(int(v)) if isinstance(v, (float, np.floating)) and float(v).is_integer() else str(v)


def clean(v: Any) -> Any:
    """A value as JSON takes it: no NaN, no numpy."""
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray, pd.Series, pd.Index)):
        return [clean(x) for x in v]
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    return v if v is None or isinstance(v, str) else (None if v is pd.NaT else str(v))


# How a column of a table is written: `n` whole number, `d1`..`d4` decimals, `p` a p-value (< .001), `pct` a share as %, `text`.
Col = tuple[str, str, str]


_HANDED: ContextVar[dict[str, pd.DataFrame] | None] = ContextVar("handed", default=None)


def hand(name: str, table: Callable[[], pd.DataFrame]) -> None:
    """A file that the study's code reads, `name`.csv, with the columns the code names. Only made when somebody asks for the code with its data."""
    if (kept := _HANDED.get()) is not None:
        kept[name] = table()


@dataclass
class Answer:
    """`say` is the finding in one sentence a reader can use. `write` is the same as a paper prints it. `limits` is what it does not show."""

    said: str = ""
    write: str = ""
    limits: list[str] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    charts: list[dict[str, Any]] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    facts: dict[str, dict[str, Any]] = field(default_factory=dict)
    code: str = ""
    sources: list[str] = field(default_factory=list)
    more: dict[str, Any] = field(default_factory=dict)

    def table(self, id: str, title: str, cols: list[Col], rows: list[dict[str, Any]], note: str = "", **opts: Any) -> None:
        """`cols` is (key, heading, format). The first table is the one a paper prints."""
        self.tables.append({"id": id, "title": title, "cols": [{"key": k, "label": h, "as": f} for k, h, f in cols], "rows": rows, "note": note, **opts})

    def chart(self, id: str, title: str, kind: str, **data: Any) -> None:
        """Shapes by `kind`, the same in the page and in print (`figures.py`):

        bars      items=[{label, value, lo?, hi?}], as="n|d2|pct", ylabel
        stacked   rows=[{label, parts: {name: share}}], order=[names]      shares that add to 1, one bar a row
        hist      values=[...], xlabel, normal=bool, mark=number?
        xy        points=[{x, y, label?, group?}], xlabel, ylabel, lines=[{label, points:[{x,y}], dash?}], band=[{x,lo,hi}]?, refx=[{x,label}]?
        line      rows=[{date, a, b, ...}], series=[{key, label, dash?, muted?}], ylabel, band={lo,hi}?, marks=[{date,label}]?   `date` is YYYY-MM-DD
        path      series=[{label, points:[{x, y, lo, hi}]}], xlabel, ylabel, event={x,label}?, ribbon=bool
        forest    rows=[{label, estimate, lo, hi, note?}], ref=0, xlabel
        spread    groups=[{label, values:[...]}], xlabel
        heat      rows=[..], cols=[..], values=[[..]], centered=bool, as="d2"
        specs     specs=[{id, estimate, lo, hi, significant, choices:{}}], dimensions=[{key,label}], ylabel
        model     nodes=[{id, label, r2?}], edges=[{from, to, value, p}]
        """
        self.charts.append({"id": id, "title": title, "kind": kind, **data})

    def check(self, name: str, ok: bool | None, said: str, instead: str = "", to: str = "", **settings: Any) -> None:
        """A condition of the method. `ok` None is "look at it yourself". `instead` says what to do, `to` is the id of the study to go to, with `settings`."""
        self.checks.append({"name": name, "ok": None if ok is None else bool(ok), "said": said, "instead": instead, "to": to, "settings": settings})

    def fact(self, key: str, label: str, value: Any, form: str = "d2") -> None:
        """A number a sentence of the paper can be tied to."""
        self.facts[key] = {"label": label, "value": value, "as": form}

    def out(self) -> dict[str, Any]:
        self.said, self.write = (re.sub(r"\?(\.|,)", r"\1", t) for t in (self.said, self.write))  # a question used as a name keeps no mark
        return clean(self.__dict__)


def p_text(p: float | None) -> str:
    """`p < .001`, `p = .032`."""
    if p is None or not math.isfinite(p):
        return "p not available"
    return "p < .001" if p < 0.001 else f"p = {f'{p:.3f}'.lstrip('0')}"


def num(v: float | None, dp: int = 2) -> str:
    """1,234.50, and never -0.00."""
    if v is None or not math.isfinite(v):
        return "n/a"
    t = f"{v:,.{dp}f}"
    return t[1:] if t.startswith("-") and not t.strip("-0.,") else t


def size_word(v: float, small: float, medium: float, large: float) -> str:
    v = abs(v)
    return "very small" if v < small else "small" if v < medium else "medium" if v < large else "large"


def sure(p: float, level: float = 0.05) -> str:
    """How sure the data makes us, in words."""
    if p < 0.001:
        return "Chance alone would almost never give this."
    if p < level:
        return f"Chance alone would give this about {max(1, round(p * 100))} time{'s' if round(p * 100) > 1 else ''} in 100."
    return "This could be chance, so it is not evidence of a difference. It is not proof that there is none either."
