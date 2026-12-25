"""The pages of Portfolio. Importing this registers every card."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from . import (
    backtest,
    construct,
    overview,
    performance,
    plan,
    rebalance,
    stress,
)
from . import risk as risk_page
from .base import CARDS, INPUTS, Ctx, answer, clean

PAGES: dict[str, tuple[str, str, Callable[[Ctx, dict], str]]] = {
    "overview": ("Overview", "How is my portfolio, and what should I do?", lambda c, d: c.book.doc.name),
    "performance": ("Performance", "What did I earn, and what made it?", performance.headline),
    "risk": ("Risk", "What can I lose, and which holding causes it?", risk_page.headline),
    "stress": ("Stress", "What happens in a crisis?", stress.headline),
    "construct": ("Construct", "What should I hold?", construct.headline),
    "backtest": ("Backtest", "How would this mix have done, and does the rule matter?", backtest.headline),
    "plan": ("Plan", "Will the money last?", plan.headline),
    "rebalance": ("Rebalance", "What do I trade?", rebalance.headline),
}


def feature_id(page: str) -> str:
    """Ids are shared by every module of the app, so these carry their own start."""
    return f"pf{page}"


def page_of(fid: str) -> str:
    page = fid.removeprefix("pf")
    if page not in PAGES:
        raise KeyError(f"No page called {fid}")
    return page


def manifest() -> list[dict[str, Any]]:
    out = []
    for page, (name, question, _) in PAGES.items():
        cards = [k for k in CARDS.values() if k.page == page]
        out.append({
            "id": feature_id(page), "name": name, "description": question, "inputs": [i.shown() for i in INPUTS[page]],
            "outputs": [{"key": key, "title": o.title, "source": "tables", "render": o.render, "fields": {f: {"label": a, "unit": u, "part": p} for f, (a, u, p) in o.fields.items()}} for k in cards for key, o in k.outputs.items()],
            "settings": {k.key: [o.shown({}) for o in k.opts] for k in cards if k.opts},
        })
    return out


def run(page: str, payload: Mapping[str, Any], progress: Callable[[str, float], None] | None = None) -> dict[str, Any]:
    """Every card of a page with the settings it starts with."""
    c = Ctx(page, payload)
    cards = [k for k in CARDS.values() if k.page == page]
    tables: dict[str, Any] = {}
    detail: dict[str, Any] = {}
    refused: dict[str, str] = {}
    took: dict[str, float] = {}
    for n, k in enumerate(cards):
        if progress:
            progress(next(iter(k.outputs.values())).title, 100 * n / len(cards))
        try:
            got = answer(c, k.key)
        except ValueError as e:
            refused[k.key] = str(e)
            continue
        tables |= got["tables"]
        detail |= got["detail"]
        took[k.key] = got["took"]
    b = c.book
    if len(refused) == len(cards):
        raise ValueError(next(iter(refused.values())))
    return clean({
        "feature_id": feature_id(page), "status": "ok", "summary_cards": overview.strip(c) if page == "overview" else [], "charts": {}, "tables": tables,
        "meta": {"headline": PAGES[page][2](c, detail), "research_caveats": c.limits(), "detail": detail, "refused": refused, "took": took, "as_of": str(b.dates[-1].date()), "at": time.time(),
                 "portfolio": {"id": b.id, "name": b.doc.name, "updated": b.updated, "value": b.value, "benchmark": b.doc.benchmark, "benchmark_name": c.benchmark_name}, "run": {"page": page, "payload": dict(payload)}},
    })


__all__ = ["CARDS", "PAGES", "Ctx", "answer", "manifest", "page_of", "run"]
