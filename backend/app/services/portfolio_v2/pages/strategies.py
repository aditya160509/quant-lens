"""What the strategies inside a portfolio hold, trade and can carry, shown on Risk when it holds any, and the portfolio on paper, shown on Rebalance."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core import inside, panel
from ..core.compare import summary
from .base import (
    COUNT,
    DATE,
    MONEY,
    PCT,
    PRICE,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    lines,
    out,
)


def group(c: Ctx) -> list[tuple[float, inside.Inside]]:
    if "_group" not in c.__dict__:
        c.__dict__["_group"] = inside.members(c.book)
    if not c.__dict__["_group"]:
        raise ValueError("No strategy is held")
    return c.__dict__["_group"]


def whole(c: Ctx) -> tuple[np.ndarray, np.ndarray, list[str]]:
    if "_spread" not in c.__dict__:
        c.__dict__["_spread"] = inside.spread(c.book, c.dates, group(c))
    return c.__dict__["_spread"]


@card("risk", "names", {"names": out("Names held inside", "pfNames", name=("Name", TEXT, "group"), net=("Held", PCT, "value"), long=("Long", PCT, "value"), short=("Short", PCT, "value"), money=("Money", MONEY, "value"), sector=("Sector", TEXT, "group"), through=("Through", TEXT, "group"))},
      (Opt("by", "By", "name", kind="choice", choices=(("name", "Name"), ("sector", "Sector"))),))
def names(c: Ctx, o: dict) -> Answer:
    a = Answer()
    if not any(panel.kind(r) in ("strategy", "portfolio") for r in c.book.refs):
        raise ValueError("No strategy or portfolio is held")
    sector = panel.data_loader.sectors()
    rows: dict[str, dict] = {}
    for x in inside.names(c.book):
        key = panel.label(x["symbol"]) if o["by"] == "name" else sector.get(x["symbol"], "") or "No sector known"
        r = rows.setdefault(key, {"name": key, "net": 0.0, "long": 0.0, "short": 0.0, "sector": sector.get(x["symbol"], "") if o["by"] == "name" else "", "_by": {}})
        r["net"] += x["weight"]
        r["long" if x["weight"] > 0 else "short"] += x["weight"]
        r["_by"][x["through"] or "Held straight"] = r["_by"].get(x["through"] or "Held straight", 0.0) + x["weight"]
    out_ = sorted(rows.values(), key=lambda r: -abs(r["net"]))
    for r in out_:
        parts = sorted(r.pop("_by").items(), key=lambda p: -abs(p[1]))
        r |= {"money": r["net"] * c.book.value, "through": ", ".join(f"{n} {w * 100:.1f}" for n, w in parts[:4])}
    a.tables["names"] = out_[:200]
    long, short = sum(r["long"] for r in out_), sum(r["short"] for r in out_)
    a.detail = {"gross": long - short, "net": long + short, "cash": max(1 - (long + short), 0.0), "borrowed": max(long - short - 1, 0.0), "count": len(out_), "sectors": bool(sector), "largest": out_[0]["name"] if out_ else ""}
    return a


@card("risk", "together", {"together": out("Strategies side by side", "pfTogether", a=("Strategy", TEXT, "group"), b=("And", TEXT, "group"), correlation=("Correlation", RATIO, "value"), alike=("Same names held", PCT, "value"), cancels=("Trades that meet", PCT, "value"), verdict=("Verdict", TEXT, "group"))},
      (Opt("cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), Opt("close", "Close to one above", 0.9, 0.5, 0.99, 0.01)))
def together(c: Ctx, o: dict) -> Answer:
    a, g = Answer(), group(c)
    if len(g) < 2:
        raise ValueError("Needs two strategies")
    _, flows, _ = whole(c)
    r = np.nan_to_num(np.column_stack([c.book.returns[c.start :, c.book.refs.index(x.ref)] for _, x in g]))
    apart, netted = inside.cancels(flows)
    each = [np.where(one.dates.get_indexer(c.dates)[:, None] >= 0, _on(one, c, whole(c)[2]), 0.0) for _, one in g]
    corr = np.corrcoef(r, rowvar=False)
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            meet, same = inside.pair(flows[i], flows[j]), inside.alike(each[i], each[j])
            says = "Close to one strategy" if corr[i, j] >= o["close"] else "Trade against each other" if meet > 0.2 else ""
            a.tables.setdefault("together", []).append({"a": g[i][1].name, "b": g[j][1].name, "correlation": corr[i, j], "alike": same, "cancels": meet, "verdict": says})
    a.tables["together"].sort(key=lambda x: -x["correlation"])
    years = len(c.dates) / 252
    a.detail = {"apart": apart / years, "netted": netted / years, "share": 1 - netted / apart if apart else 0.0, "saved": (apart - netted) / years * o["cost"] / 1e4 * c.book.value, "cost": o["cost"], "members": [{"id": x.ref[2:].split("@")[0], "weight": w} for w, x in g]}
    return a


def _on(one: inside.Inside, c: Ctx, symbols: list[str]) -> np.ndarray:
    """A member's own holdings on the portfolio's days and names."""
    out_ = np.zeros((len(c.dates), len(symbols)))
    row, col = one.dates.get_indexer(c.dates), np.array([symbols.index(s) for s in one.symbols], int)
    if len(col):
        out_[np.ix_(row >= 0, col)] = one.held[row[row >= 0]]
    return out_


@card("risk", "capacity", {"capacity": out("Money each can carry", "pfCapacity", name=("Strategy", TEXT, "group"), trades=("Trades", COUNT, "value"), size=("Average trade", MONEY, "value"), volume=("Traded a day in its names", MONEY, "value"), capacity=("It can carry", MONEY, "value"), portfolio=("Then the portfolio is", MONEY, "value"))},
      (Opt("part", "A trade is at most this share of a day's trading", 0.01, 0.001, 0.2, 0.001, kind="share"),))
def capacity(c: Ctx, o: dict) -> Answer:
    """The money at which a strategy's average trade is as large as the share of a day's trading the reader allows."""
    a = Answer()
    for w, one in group(c):
        most = o["part"] * one.volume / one.size if one.size > 0 and np.isfinite(one.volume) else None
        a.tables.setdefault("capacity", []).append({"name": one.name, "trades": one.trades, "size": one.size * w * c.book.value, "volume": one.volume, "capacity": most, "portfolio": most / w if most and w > 0 else None})
    known = [r["portfolio"] for r in a.tables["capacity"] if r["portfolio"]]
    a.detail = {"most": min(known) if known else None, "value": c.book.value, "part": o["part"]}
    return a


@card("risk", "name_limits", {"name_limits": out("With limits on the names inside", "pfNameLimits", measure=("Measure", TEXT, "group"), now=("Without", PCT, "was"), then=("With", PCT, "value"))},
      (Opt("one", "Most in one name", 0.1, 0, 2, 0.01, kind="share"), Opt("gross", "Longs plus shorts, 0 is off", 0.0, 0, 10, 0.05, kind="share"), Opt("net", "Longs less shorts, 0 is off", 0.0, 0, 10, 0.05, kind="share")))
def name_limits(c: Ctx, o: dict) -> Answer:
    """Every holding is cut by the same share on the day after a limit was broken, and the rest waits in cash."""
    a, (held, _, symbols) = Answer(), whole(c)
    if not (o["one"] or o["gross"] or o["net"]):
        raise ValueError("Set a limit")
    keep = inside.held_back(held, o["one"], o["gross"], o["net"])
    then = c.mix * keep + c.cash * (1 - keep)
    was, new = summary(c.mix, c.cash), summary(then, c.cash)
    top = np.abs(held).max(axis=1)
    rows = [("yearly", "Return a year", PCT), ("volatility", "Volatility", PCT), ("sharpe", "Sharpe", RATIO), ("fall", "Worst fall", PCT)]
    a.tables["name_limits"] = [{"key": k, "measure": n, "now": was[k], "then": new[k], "unit": u} for k, n, u in rows]
    a.detail = {"days": float((keep < 1 - 1e-9).mean()), "keep": float(keep.mean()), "largest": float(top.max()), "who": panel.label(symbols[int(np.unravel_index(np.abs(held).argmax(), held.shape)[1])])}
    return a


@card("rebalance", "strategy_orders", {"strategy_orders": out("Orders of the strategies", "pfStrategyOrders", side=("Order", TEXT, "group"), symbol=("Name", TEXT, "group"), shares=("Shares", COUNT, "value"), price=("Last price", PRICE, "value"), money=("Money", MONEY, "value"), through=("From", TEXT, "group"))})
def strategy_orders(c: Ctx, o: dict) -> Answer:
    a = Answer()
    group(c)
    each = inside.next_orders(c.book)
    a.tables["strategy_orders"], saved = inside.netted(each)
    a.detail = {"apart": len(each), "saved": saved, "date": str(c.book.dates[-1].date())}
    return a


@card("rebalance", "paper", {"paper": out("On paper", "pfPaper", date=("Date", DATE, "x"), paper=("Portfolio", RATIO, "value"), benchmark=("Benchmark", RATIO, "was")), "paper_by": out("What each made on paper", "pfPaperBy", name=("Holding", TEXT, "group"), weight=("Weight then", PCT, "was"), **{"return": ("Return", PCT, "value")}, added=("Added", PCT, "value"))})
def paper(c: Ctx, o: dict) -> Answer:
    """Bought at the close before the first day and left alone, with the weights and strategy versions of the start."""
    a, p = Answer(), c.book.doc.paper
    if p is None:
        a.detail = {"on": False}
        return a
    refs, w = list(p.weights), np.array(list(p.weights.values()))
    price = panel.prices(refs)
    at = max(int(price.index.searchsorted(pd.Timestamp(p.since))) - 1, 0)
    price = price.iloc[at:].ffill()
    base = {"on": True, "since": str(p.since), "started": str(p.started), "backdated": p.since < p.started, "benchmark": c.benchmark_name, "days": len(price) - 1}
    if len(price) < 2 or price.index[-1] < pd.Timestamp(p.since):
        a.detail = {**base, "waiting": True}
        return a
    grown = np.nan_to_num((price / price.bfill().iloc[0]).to_numpy(), nan=1.0)
    day = c.book.dates.get_indexer(price.index)
    idle = np.cumprod(np.r_[1.0, 1 + c.book.cash[day[1:]]])
    bench = np.cumprod(np.r_[1.0, 1 + c.book.benchmark[day[1:]]])
    value = grown @ w + idle * (1 - w.sum())
    a.tables["paper"] = lines(price.index, paper=value, benchmark=bench)
    a.tables["paper_by"] = sorted(({"name": panel.label(r), "weight": float(x), "return": float(g - 1), "added": float(x * (g - 1))} for r, x, g in zip(refs, w, grown[-1])), key=lambda r: -r["added"])
    daily = value[1:] / value[:-1] - 1
    s = summary(daily, c.book.cash[day[1:]])
    a.detail = {**base, "return": float(value[-1] - 1), "benchmark_return": float(bench[-1] - 1), "sharpe": s["sharpe"] if len(daily) > 20 else None, "fall": s["fall"] if len(daily) > 1 else None}
    return a
