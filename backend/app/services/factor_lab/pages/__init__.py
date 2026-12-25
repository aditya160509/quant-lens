"""The pages of Factors. Importing this registers every card."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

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
from .base import CARDS, INPUTS, Ctx, about, answer, clean, library, published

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
        except ValueError as e:
            refused[k.key] = str(e)
            continue
        tables |= got["tables"]
        detail |= got["detail"]
        took[k.key] = got["took"]
    if page == "test" and only is None and (said := detail.get("ft_verdict")):
        ideas.tried(c.p["idea"], c.p, said["sharpe"])
    return clean({
        "feature_id": feature_id(page), "status": "ok", "summary_cards": [], "charts": {}, "tables": tables,
        "meta": {"headline": PAGES[page][2](c, detail) if only is None else "", "research_caveats": c.limits(), "detail": detail, "refused": refused, "figures": [], "took": took, "as_of": c.as_of, "at": time.time(),
                 "factor": about(c.key), "run": {"page": page, "payload": dict(payload), "lab": "factors"}},
    })


__all__ = ["CARDS", "INPUTS", "PAGES", "Ctx", "about", "answer", "library", "manifest", "page_of", "published", "run"]
