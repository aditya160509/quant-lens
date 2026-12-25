"""The pages of Volatility. Importing this registers every card."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd

from ..core import files, forecast, panel
from . import events, links, name, now, options, outlook, screen, size
from .base import CARDS, INPUTS, INSIDE, UNITS, Ctx, answer, clean

PAGES: dict[str, tuple[str, str, Callable[[Ctx, dict], str]]] = {
    "now": ("Overview", "How nervous is the market, and is that unusual?", now.headline),
    "screen": ("Screen", "Which names are loud or quiet for them?", screen.headline),
    "name": ("Name", "How much does this move, and how much will it?", name.headline),
    "options": ("Options", "What does the market charge for movement?", options.headline),
    "events": ("Events", "What does this date add?", events.headline),
    "together": ("Together", "Do things move at once?", links.headline),
    "size": ("Size", "What should I do about it?", size.headline),
    "forecast": ("Forecast", "How right is the forecast?", outlook.headline),
}
FILES = {"now": ("cboe", "news"), "options": ("cboe", "futures", "india", "crypto"), "events": ("earnings", "events"), "together": ("cboe",), "name": ("earnings", "bars"), "forecast": ("earnings", "models")}


def page_of(fid: str) -> str:
    page = fid.removeprefix("vo")
    if page not in PAGES:
        raise KeyError(f"No page called {fid}")
    return page


def manifest() -> list[dict[str, Any]]:
    out = []
    for page, (title, question, _) in PAGES.items():
        cards = [k for k in CARDS.values() if k.page == page]
        out.append({
            "id": f"vo{page}", "name": title, "description": question, "inputs": [i.shown() for i in INPUTS[page]],
            "outputs": [{"key": key, "title": o.title, "source": "tables", "render": "voDraw", "how": " ".join((k.run.__doc__ or "").split()), "fields": {f: {"label": a, "unit": u, "part": p} for f, (a, u, p) in o.fields.items()}} for k in cards for key, o in k.outputs.items()],
            "settings": {k.key: [o.shown({}) for o in k.opts] for k in cards if k.opts},
            "inside": {k.key: list(INSIDE[k.key]) for k in cards if INSIDE[k.key]},
        })
    return out


def common() -> dict[str, Any]:
    """What can be set for every page: how a day is measured, and how volatility is written."""
    return {"measures": [[k, v[0]] for k, v in panel.KINDS.items()], "units": [[k, v[0].capitalize()] for k, v in UNITS.items()]}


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
        except (ValueError, KeyError) as e:  # one card without an answer does not take the page with it
            refused[k.key] = str(e.args[0]) if e.args else "Not found"
            continue
        tables |= got["tables"]
        detail |= got["detail"]
        took[k.key] = got["took"]
    return clean({
        "feature_id": f"vo{page}", "status": "ok", "summary_cards": [], "charts": {}, "tables": tables,
        "meta": {"headline": PAGES[page][2](c, detail) if only is None else "", "research_caveats": c.notes, "detail": detail, "refused": refused, "figures": figures(detail), "took": took, "as_of": c.as_of, "at": time.time(), "files": files_of(page), "subject": about(c), "run": {"page": page, "payload": dict(payload), "lab": "volatility"}},
    })


def figures(detail: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The leading figures of every card, for comparing two runs."""
    out: dict[str, Any] = {}
    for d in detail.values():
        for lead in d.get("lead", {}).values():
            for value, said, *_ in lead.get("leads", []):
                out.setdefault(said.split(",")[0], value)
    return [{"label": k, "value": v} for k, v in out.items()]


def about(c: Ctx) -> dict[str, Any] | None:
    try:
        s = c.s
    except ValueError:
        return None
    return {"name": s.name, "label": s.label, "family": s.family, "sector": s.sector, "currency": s.currency, "from": str(s.dates[0].date()), "price": float(s.close[-1]), "text": c.text}


def files_of(page: str) -> list[list[str]]:
    log = files.log()
    out = []
    try:
        p = panel.panel("share")
        out.append(["Prices", f"{len(p.names):,} shares to {p.dates[-1]:%-d %b %Y}"])
    except ValueError:
        pass
    for k in ("prices", *FILES.get(page, ())):
        if k in log:
            out.append([files.SOURCES.get(k, "Models"), f"{pd.Timestamp(log[k]['downloaded']):%-d %b %Y}: {log[k]['holds']}"])
    return out


__all__ = ["CARDS", "INPUTS", "PAGES", "Ctx", "about", "answer", "common", "forecast", "manifest", "page_of", "run"]
