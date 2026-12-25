"""How a Factors page is made: the same cards, settings and answers as Portfolio's pages, about a factor instead of a portfolio."""

from __future__ import annotations

import json
import re
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from functools import cached_property
from pathlib import Path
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
    dated,
    falling,
    growth,
    inp,
    lines,
    out,
    written,
)
from app.services.studio_v3.core.options import Answer, Opt

from ..core import build, library, market, published
from ..core.build import Built, Recipe

__all__ = ["BOOL", "CARDS", "COUNT", "DATE", "DAYS", "INPUTS", "PCT", "RATIO", "TEXT", "TIMES", "YEAR_", "Answer", "Ctx", "Input", "Opt", "Out", "Recipe", "answer", "card", "clean", "dated", "falling", "growth", "inp", "library", "lines", "market", "out", "published"]

CARDS: dict[str, Card] = {}
INPUTS: dict[str, tuple[Input, ...]] = {}
RECIPE = (
    inp("Names", "most", "Only the names that trade most", 0, 0, 5000, 50, help="0 for all"), inp("Names", "dollars", "Least traded a day", 1.0, 0, 1000, 0.5, unit="$M"),
    inp("Names", "sector", "Only one sector", "", kind="text"),
    inp("Groups", "groups", "Groups", 5, 2, 20), inp("Groups", "weight", "Weights in a group", "equal", kind="choice", choices=(("equal", "Equal"), ("rank", "By rank"), ("traded", "By dollars traded"))),
    inp("Groups", "cap", "Most in one name", 1.0, 0.005, 1, 0.005, kind="share"), inp("Groups", "neutral", "Take out", "none", kind="choice", choices=(("none", "Nothing"), ("sector", "Sector"), ("beta", "Beta"), ("size", "Dollars traded"), ("all", "Sector, beta and dollars traded"))),
    inp("Trading", "every", "Change", "month", kind="choice", choices=(("week", "Every week"), ("month", "Every month"), ("quarter", "Every quarter"))),
    inp("Trading", "delay", "Days from score to trade", 1, 1, 21, unit="days"), inp("Trading", "cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"),
)


def card(page: str, key: str, outputs: Mapping[str, Out], opts: tuple[Opt, ...] = ()):
    def keep(run):
        if key in CARDS or not key.startswith("f"):
            raise ValueError(f"Two cards are called {key}, or it does not start with f")
        CARDS[key] = Card(key, page, opts, dict(outputs), run)
        return run

    return keep


def seen_through(payload: Mapping[str, Any]) -> market.View:
    """The names and days the reader set for every page, from the settings a page is asked with."""
    v = payload.get("view")
    v = v if isinstance(v, Mapping) else {}
    try:
        start, end = (str(pd.Timestamp(v[k]).date()) if v.get(k) else "" for k in ("start", "end"))
        price, size = (max(float(v.get(k) or 0), 0.0) for k in ("price", "size"))
    except (TypeError, ValueError):
        raise ValueError("The names and dates could not be read") from None
    if start and end and start >= end:
        raise ValueError("The first day comes after the last one")
    names: list[str] = []
    if v.get("names") == "list":
        names = re.split(r"[,;\s]+", str(v.get("list") or "").strip())
    elif v.get("names") == "screen":
        from app.services.screener_v2.core.state import get_universe

        try:
            names = get_universe(str(v.get("screen") or ""))
        except KeyError:
            raise ValueError("That list of the Screener is not kept any more") from None
    kept = tuple(sorted({market.data_loader.normalize_symbol(n.upper()) for n in names if n}))
    if v.get("names") in ("list", "screen") and not kept:
        raise ValueError("Give the names to look at, or choose all of them")
    return market.View(start, end, kept, price, size * 1e6)


class Ctx:
    """A page's settings, the factor it is about, and the factors built with them."""

    def __init__(self, page: str, payload: Mapping[str, Any]):
        self.page, self.payload = page, dict(payload)
        self.p: dict[str, Any] = {i.opt.key: i.read(payload.get(i.opt.key)) for i in INPUTS.get(page, ())}
        self.key = str(payload.get("factor") or "mom_12")
        self.view = seen_through(payload)
        self.notes: list[str] = []

    @cached_property
    def recipe(self) -> Recipe:
        p = self.p
        return Recipe(p.get("most", 0), p.get("dollars", 1.0) * 1e6, p.get("sector", ""), p.get("groups", 5), p.get("weight", "equal"), p.get("cap", 1.0), p.get("neutral", "none"), p.get("every", "month"), p.get("delay", 1), p.get("cost", 5.0) / 1e4)

    @cached_property
    def usable(self) -> list[str]:
        """The factors that can be built on this machine."""
        from ..core import statements

        have = {"prices"} | ({"sectors"} if market.sector_of() else set()) | ({"statements"} if statements.source() else set())
        return [k for k, f in library.ALL.items() if f.needs in have]

    @cached_property
    def all(self) -> dict[str, Built]:
        return build.build(self.usable, self.recipe)

    @cached_property
    def built(self) -> Built:
        """The page's factor, made from the names on this machine."""
        if self.key not in library.ALL:
            raise ValueError(f"{self.name} is not one this app builds itself. Pick one of ours to see its names and groups")
        if self.key not in self.usable:
            raise ValueError("This factor needs company figures, which are not on this computer yet")
        return build.one(self.key, self.recipe)

    @cached_property
    def series(self) -> published.Series:
        """The published record: the factor itself, or the one ours stands beside."""
        if self.key in library.ALL:
            if (s := published.twin(self.key)) is None:
                raise ValueError("Nobody publishes this one, or the factor files are not on this computer")
            return s
        return published.series(self.key)

    @property
    def own_line(self) -> bool:
        """A line the reader brought or kept: it has no paper and no year of publication."""
        return self.key.startswith(("file:", "hidden:"))

    @property
    def indian(self) -> bool:
        return self.key.startswith(("india:", "jkp_ind:", "invespar:"))

    @property
    def today(self):
        return market.market().dates[-1]

    @property
    def name(self) -> str:
        return library.ALL[self.key].name if self.key in library.ALL else published.series(self.key).name

    def limits(self) -> list[str]:
        out, v = list(self.notes), self.view
        if v != market.WHOLE:
            said = [f"{len(v.names):,} names of your list" if v.names else "", f"priced at ${v.price:g} or more" if v.price else "", f"worth ${v.size / 1e6:,.0f} m or more" if v.size else "", f"from {v.start}" if v.start else "", f"up to {v.end}" if v.end else ""]
            out.append(f"Every page looks at {', '.join(x for x in said if x)}, as you set it.")
        if self.builds and np.isfinite(market.market().level[-1]).mean() > 0.97:
            out.append("What is built here uses only companies that still trade. The ones that failed are missing, so its returns are not what an investor would have had. The published records include them.")
        return out

    @property
    def builds(self) -> bool:
        """Whether the page shows factors made from the names here."""
        return self.page in ("now", "hidden", "exposure", "test", "risk", "combine") or (self.page == "factor" and self.key in self.usable)

    @property
    def as_of(self) -> str:
        if self.builds:
            return str(self.today.date())
        s = self.series if self.page == "factor" else published.series(next(iter(published.factors()), ""))
        return str(s.dates[-1].date())


def answer(c: Ctx, key: str, given: Mapping[str, Any] | None = None) -> dict[str, Any]:
    with market.looking(c.view):
        asked = (_state(), c.page, key, json.dumps([c.payload, dict(given or {})], sort_keys=True, default=str))
        with _LOCK:
            if asked in _ANSWERS:
                _ANSWERS.move_to_end(asked)
                return {**_ANSWERS[asked]}
        got = _answer(c, key, given)
        with _LOCK:
            _ANSWERS[asked] = got
            while len(_ANSWERS) > 300:
                _ANSWERS.popitem(last=False)
        return {**got}


_ANSWERS: OrderedDict[tuple, dict[str, Any]] = OrderedDict()
_LOCK = Lock()


def _state() -> tuple:
    """Everything outside the settings that an answer can rest on: prices, files, and what the reader has saved in this lab, in Portfolio and in Studio. A change to any of them makes every answer new."""
    from app.services.portfolio_v2.core import store
    from app.services.studio_v3.core import store as studio

    from ..core import ideas, statements

    paths = [Path(f"{p}{end}") for p in (ideas.DB_PATH, store.DB_PATH, studio.DB_PATH) for end in ("", "-wal")]
    paths += [statements.FILED, statements.QUOTED, *(published.FILES / f"{n}.parquet" for n in ("shorts", "world", "assets", "managers"))]
    return (market.version(), published.version(), *((p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else 0 for p in paths))


def _answer(c: Ctx, key: str, given: Mapping[str, Any] | None) -> dict[str, Any]:
    k, began, given = CARDS[key], time.perf_counter(), given or {}
    o = {x.key: written(given[x.key]) if x.kind == "text" and given.get(x.key) else x.read(given.get(x.key), {}) for x in k.opts}
    a = k.run(c, o)
    return clean({"tables": a.tables, "charts": a.charts, "detail": {key: a.detail}, "options": o, "took": round(time.perf_counter() - began, 3)})


def about(key: str) -> dict[str, Any]:
    """What a factor is, in words."""
    if key in library.ALL:
        f = library.ALL[key]
        t = published.twin(key)
        return {"key": key, "name": f.name, "theme": f.theme, "says": f.says, "formula": f.formula, "paper": f.paper, "year": f.year, "sample": list(f.sample), "ours": True, "source": "Built here", "twin": t.name if t else None, "twin_key": t.key if t else None}
    s = published.series(key)
    return {"key": key, "name": s.name, "theme": s.theme, "says": s.says, "formula": "", "paper": s.paper, "year": s.year, "sample": list(s.sample), "ours": False, "source": s.source, "downloaded": s.downloaded, "twin": None, "twin_key": None}


Headline = Callable[[Ctx, dict], str]
