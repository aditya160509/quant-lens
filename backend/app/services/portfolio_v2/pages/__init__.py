"""The pages of Portfolio. Importing this registers every card."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from . import (
    backtest,
    causes,
    construct,
    contest,
    decide,
    history,
    ideas,
    moves,
    overview,
    performance,
    phases,
    plan,
    rebalance,
    strategies,
    stress,
    trading,
    trial,
)
from . import risk as risk_page
from .base import CARDS, INPUTS, Ctx, Opt, answer, clean, presets, started
from .how import HOW

PAGES: dict[str, tuple[str, str, Callable[[Ctx, dict], str]]] = {
    "overview": ("Overview", "How is my portfolio, and what should I do?", lambda c, d: c.book.doc.name),
    "performance": ("Performance", "What did I earn, and what made it?", performance.headline),
    "risk": ("Risk", "What can I lose, and which holding causes it?", risk_page.headline),
    "stress": ("Stress", "What happens in a crisis?", stress.headline),
    "construct": ("Construct", "What should I hold?", construct.headline),
    "backtest": ("Backtest", "How would this mix have done, and does the rule matter?", backtest.headline),
    "plan": ("Plan", "Will the money last?", plan.headline),
    "rebalance": ("Rebalance", "What do I trade?", rebalance.headline),
    "try": ("Try", "What if I changed it?", trial.headline),
}


# What two runs of a page are compared on: the name, and where it is in the answers. A share is given in percent.
FIGURES: dict[str, dict[str, str]] = {
    "performance": {"Return a year, %": "earned.yearly", "Money gained": "earned.gain", "A year beyond the market, %": "skill.alpha", "Beta": "skill.beta", "Sharpe": "skill.sharpe"},
    "risk": {"Volatility a year, %": "shares.volatility", "Market beta": "shares.beta", "Bets by risk": "shares.bets_risk", "Volatility ahead, %": "volatility.now", "Usual worst fall in a year, %": "fall_chance.usual"},
    "stress": {"Worst crisis, %": "crises.worst.portfolio", "Worst crisis, money": "crises.worst.money", "Your own scenario, %": "scenario.result", "Volatility if correlations jump, %": "jump.then"},
    "construct": {"Volatility, %": "weights.then.volatility", "Expected Sharpe": "weights.then.sharpe", "To trade, %": "weights.turnover", "Place of equal weight": "methods.equal_rank", "Chance the best method is luck, %": "methods.luck"},
    "backtest": {"Return a year, %": "result.own.yearly", "Volatility, %": "result.own.volatility", "Sharpe": "result.own.sharpe", "Worst fall, %": "result.own.fall", "Traded a year, %": "result.own.turnover", "Cost a year, %": "result.own.cost"},
    "plan": {"Runs out, %": "outlook.fails", "Middle at the end": "outlook.middle", "Most to take out a month": "spending.monthly"},
    "rebalance": {"Off target before, %": "orders.off_before", "Off target after, %": "orders.off_after", "To sell": "orders.sold", "To buy": "orders.bought", "Costs": "orders.cost", "Tax, estimate": "orders.tax"},
}


def figures(page: str, detail: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    for name, path in FIGURES.get(page, {}).items():
        at: Any = detail
        for step in path.split("."):
            at = at.get(step) if isinstance(at, Mapping) else None
        if at is not None:
            out.append({"label": name, "value": at * 100 if name.endswith("%") else at})
    return out


def feature_id(page: str) -> str:
    """Ids are shared by every module of the app, so these carry their own start."""
    return f"pf{page}"


def page_of(fid: str) -> str:
    page = fid.removeprefix("pf")
    if page not in PAGES:
        raise KeyError(f"No page called {fid}")
    return page


def how_of(key: str) -> str:
    """In a few words, how a card gets its numbers."""
    return HOW.get(key) or " ".join((CARDS[key].run.__doc__ or "").split()).replace("`", "")


def with_start(shown: dict[str, Any], opt: Opt, mine: Mapping[str, Any]) -> dict[str, Any]:
    if opt.key in mine:
        v = started(opt, mine)
        shown["default"] = round(v * 100, 6) if opt.kind == "share" and v is not None else v
    return shown


def manifest() -> list[dict[str, Any]]:
    out, mine = [], presets()
    for page, (name, question, _) in PAGES.items():
        cards = [k for k in CARDS.values() if k.page == page]
        out.append({
            "id": feature_id(page), "name": name, "description": question, "inputs": [with_start(i.shown(), i.opt, mine) for i in INPUTS[page]],
            "outputs": [{"key": key, "title": o.title, "source": "tables", "render": o.render, "how": how_of(k.key), "fields": {f: {"label": a, "unit": u, "part": p} for f, (a, u, p) in o.fields.items()}} for k in cards for key, o in k.outputs.items()],
            "settings": {k.key: [{**o.shown({}), "default": started(o, mine)} if o.key in mine else o.shown({}) for o in k.opts] for k in cards if k.opts},
        })
    return out


PAGE_WIDE = ("period",)  # settings a reader gives once for all the cards of a page of their own


def run(page: str, payload: Mapping[str, Any], progress: Callable[[str, float], None] | None = None, only: list[str] | None = None, book: Any = None) -> dict[str, Any]:
    """Every card of a page with the settings it starts with, or `only` some of them. A setting of a card that is also one of the payload, such as its period, starts from there."""
    c = Ctx(page, payload, book)
    cards = [k for k in CARDS.values() if k.page == page and (only is None or k.key in only)]
    tables: dict[str, Any] = {}
    detail: dict[str, Any] = {}
    refused: dict[str, str] = {}
    took: dict[str, float] = {}
    for n, k in enumerate(cards):
        if progress:
            progress(next(iter(k.outputs.values())).title, 100 * n / len(cards))
        try:
            got = answer(c, k.key, {o.key: payload[o.key] for o in k.opts if o.key in PAGE_WIDE and payload.get(o.key)})
        except ValueError as e:
            refused[k.key] = str(e)
            continue
        tables |= got["tables"]
        detail |= got["detail"]
        took[k.key] = got["took"]
    b = c.book
    return clean({
        "feature_id": feature_id(page), "status": "ok", "summary_cards": overview.strip(c) if page == "overview" else [], "charts": {}, "tables": tables,
        "meta": {"headline": PAGES[page][2](c, detail) if only is None else "", "research_caveats": c.limits(), "detail": detail, "refused": refused, "figures": figures(page, detail), "took": took, "as_of": str(b.dates[-1].date()), "at": time.time(),
                 "portfolio": {"id": b.id, "name": b.doc.name, "updated": b.updated, "value": b.value, "benchmark": b.doc.benchmark, "benchmark_name": c.benchmark_name}, "run": {"page": page, "payload": dict(payload)}},
    })


__all__ = ["CARDS", "INPUTS", "PAGES", "Ctx", "answer", "causes", "contest", "decide", "history", "ideas", "manifest", "moves", "page_of", "phases", "run", "strategies", "trading"]
