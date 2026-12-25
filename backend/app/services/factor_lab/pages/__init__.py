"""The pages of Factors. Importing this registers every card."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd

from ..core import ideas
from . import (  # noqa: F401  holdings, watch, deep and unseen add their cards to other pages
    bets,
    deep,
    holdings,
    mixing,
    model,
    now,
    shelf,
    trial,
    unnamed,
    unseen,
    watch,
)
from .base import (
    CARDS,
    INPUTS,
    Ctx,
    about,
    answer,
    clean,
    library,
    market,
    published,
    seen_through,
)

PAGES: dict[str, tuple[str, str, Callable[[Ctx, dict], str]]] = {
    "now": ("Overview", "Which factors are working now, and is that unusual?", now.headline),
    "library": ("Library", "Which factors are there, and which still work?", shelf.listed),
    "test": ("Test", "Is my factor real?", trial.headline),
    "exposure": ("Exposure", "Which factors am I betting on, and did they pay?", bets.headline),
    "risk": ("Risk model", "How much could it move, and is that right?", model.headline),
    "combine": ("Combine", "Which mix of factors, and should it change?", mixing.headline),
    "hidden": ("Hidden factors", "What moves these names that nobody named?", unnamed.headline),
    "factor": ("Factor", "What is this factor, and does it still work?", shelf.headline),
}


PCT, NUM = 100.0, 1.0
FIGURES: dict[str, tuple[tuple[str, str, str, float], ...]] = {  # what two runs of a page are compared on: label, card, figure, times
    "now": (("Best factor, %", "f_ranked", "best_made", PCT), ("Worst factor, %", "f_ranked", "worst_made", PCT), ("Factors that swing more than usual", "f_swings", "wild", NUM), ("Between a good name and a bad one, %", "f_room", "spread", PCT)),
    "library": (("Factors", "fl_all", "count", NUM), ("In their papers' years, %", "fl_all", "then", PCT), ("Since published, %", "fl_all", "after", PCT), ("Still more than luck", "fl_all", "alive", NUM)),
    "factor": (("Return a year, %", "fl_growth", "yearly", PCT), ("Volatility, %", "fl_growth", "volatility", PCT), ("Sharpe ratio", "fl_growth", "sharpe", NUM), ("Worst fall, %", "fl_growth", "fall", PCT), ("Built here, bought less sold, %", "fl_groups", "gap", PCT), ("Traded a year, times", "fl_trading", "traded", NUM), ("After costs, %", "fl_trading", "net", PCT)),
    "test": (("Return a year, %", "ft_verdict", "yearly", PCT), ("After costs, %", "ft_verdict", "net", PCT), ("Sharpe ratio", "ft_verdict", "sharpe", NUM), ("Worst fall, %", "ft_growth", "fall", PCT), ("Left after the others, %", "ft_adds", "left", PCT), ("Traded a year, times", "ft_groups", "traded", NUM), ("Tries counted", "ft_verdict", "tries", NUM)),
    "exposure": (("Explained by factors, %", "fe_returns", "explained", PCT), ("Return a year beyond them, %", "fe_returns", "left", PCT), ("Return a year above cash, %", "fe_returns", "total", PCT), ("Own risk, %", "fe_names", "own", PCT)),
    "risk": (("Likely swing a year, %", "fr_now", "yearly", PCT), ("One day in twenty loses, %", "fr_now", "bad_day", PCT), ("Own risk, %", "fr_now", "own", PCT), ("Swing against forecast", "fr_right", "bias", NUM)),
    "combine": (("Return a year, %", "fc_mix", "yearly", PCT), ("Sharpe ratio", "fc_mix", "sharpe", NUM), ("Worst fall, %", "fc_mix", "fall", PCT), ("Best timing, a year ahead, %", "fc_timing", "lead", PCT)),
    "hidden": (("Factors above noise", "fh_strength", "fair", NUM), ("Held by those used, %", "fh_strength", "held", PCT), ("Names", "fh_strength", "names", NUM), ("Trading what is left, % a year", "fh_traded", "yearly", PCT)),
}


def figures(page: str, detail: Mapping[str, Any]) -> list[dict[str, Any]]:
    got = [(label, (detail.get(card) or {}).get(k), times) for label, card, k, times in FIGURES[page]]
    return [{"label": label, "value": v * times} for label, v, times in got if isinstance(v, int | float)]


def feature_id(page: str) -> str:
    return f"fa{page}"


def page_of(fid: str) -> str:
    page = fid.removeprefix("fa")
    if page not in PAGES:
        raise KeyError(f"No page called {fid}")
    return page


def how_of(key: str) -> str:
    return " ".join((CARDS[key].run.__doc__ or "").split())


def manifest() -> list[dict[str, Any]]:
    out = []
    for page, (name, question, _) in PAGES.items():
        cards = [k for k in CARDS.values() if k.page == page]
        out.append({
            "id": feature_id(page), "name": name, "description": question, "inputs": [i.shown() for i in INPUTS[page]],
            "outputs": [{"key": key, "title": o.title, "source": "tables", "render": o.render, "how": how_of(k.key), "fields": {f: {"label": a, "unit": u, "part": p} for f, (a, u, p) in o.fields.items()}} for k in cards for key, o in k.outputs.items()],
            "settings": {k.key: [o.shown({}) for o in k.opts] for k in cards if k.opts},
        })
    return out


def run(page: str, payload: Mapping[str, Any], progress: Callable[[str, float], None] | None = None, only: list[str] | None = None) -> dict[str, Any]:
    """Every card of a page with the settings it starts with, or `only` some of them."""
    c = Ctx(page, payload)
    with market.looking(c.view):
        return _run(c, page, payload, progress, only)


def _run(c: Ctx, page: str, payload: Mapping[str, Any], progress: Callable[[str, float], None] | None, only: list[str] | None) -> dict[str, Any]:
    cards = [k for k in CARDS.values() if k.page == page and (only is None or k.key in only)]
    tables: dict[str, Any] = {}
    detail: dict[str, Any] = {}
    refused: dict[str, str] = {}
    took: dict[str, float] = {}
    for n, k in enumerate(cards):
        if progress:
            progress(next(iter(k.outputs.values())).title, 100 * n / len(cards))
        try:
            got = answer(c, k.key)
        except (ValueError, KeyError) as e:  # one card without an answer does not take the page with it
            refused[k.key] = str(e.args[0]) if e.args else "Not found"
            continue
        tables |= got["tables"]
        detail |= got["detail"]
        took[k.key] = got["took"]
    if page == "test" and only is None and (said := detail.get("ft_verdict")):
        ideas.tried(c.p["idea"], c.p, said["sharpe"])
    return clean({
        "feature_id": feature_id(page), "status": "ok", "summary_cards": [], "charts": {}, "tables": tables,
        "meta": {"headline": PAGES[page][2](c, detail) if only is None else "", "research_caveats": c.limits(), "detail": detail, "refused": refused, "figures": figures(page, detail) if only is None else [], "took": took, "as_of": c.as_of, "at": time.time(), "files": files_of(c, page),
                 "factor": about(c.key), "run": {"page": page, "payload": dict(payload), "lab": "factors"}},
    })


def files_of(c: Ctx, page: str) -> list[list[str]]:
    """The files behind a page and the day each was made or downloaded."""
    from ..core import statements
    from ..core.statements import FILED

    log, out = published.log(), []
    if c.builds:
        m = market.market()
        out.append(["Prices", f"{len(m.names):,} names to {m.dates[-1]:%-d %b %Y}"])
        if statements.source() == "filed":
            out.append(["Company figures", f"SEC, downloaded {pd.Timestamp(FILED.stat().st_mtime, unit='s'):%-d %b %Y}"])
    want = [c.series.key.split(":")[0]] if page == "factor" and not c.own_line and (c.key not in library.ALL or published.twin(c.key)) else ["french", "aqr", "q5", "jkp_usa", "osap"] if page == "library" else ["french", "aqr"]
    out += [[published.SETS.get(k, k), f"downloaded {pd.Timestamp(log[k]['downloaded']):%-d %b %Y}"] for k in want if k in log]
    return out


__all__ = ["CARDS", "INPUTS", "PAGES", "Ctx", "about", "answer", "library", "manifest", "page_of", "published", "run", "seen_through"]
