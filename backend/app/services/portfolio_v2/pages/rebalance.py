"""Rebalance: what do I trade?"""

from __future__ import annotations

from datetime import date

import numpy as np

from ..core import orders, panel, risk, stress
from ..core.simulate import LOTS
from .base import (
    COUNT,
    DATE,
    DAYS,
    ESTIMATOR,
    INPUTS,
    MONEY,
    PCT,
    PRICE,
    RATIO,
    TEXT,
    WINDOW,
    Answer,
    Ctx,
    Opt,
    card,
    inp,
    out,
)
from .track import track

INPUTS["rebalance"] = (
    inp("Orders", "portfolio_id", "Portfolio", ""), inp("Orders", "how", "Trade", "target", kind="choice", choices=tuple(orders.HOW.items())), inp("Orders", "money", "Money in, or out below zero", 0.0, -1e10, 1e10, 100, unit="$"),
    inp("Orders", "band", "Band", 0.0, 0, 1, 0.005, kind="share", needs=("how", ("band", "edge")), help="0 uses the portfolio's own band"), inp("Orders", "relative", "Band is a share of the target", False, kind="switch", needs=("how", ("band", "edge"))),
    inp("Orders", "whole", "Whole shares", True, kind="switch"), inp("Orders", "smallest", "Smallest order", 0.0, 0, 1e7, 10, unit="$"),
    inp("Costs and tax", "cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), inp("Costs and tax", "lots", "Sell first", "least_tax", kind="choice", choices=tuple(LOTS.items())), inp("Costs and tax", "rate_short", "Your tax on gains within a year", 0.3, 0, 0.6, 0.01, kind="share"), inp("Costs and tax", "rate_long", "Your tax on older gains", 0.15, 0, 0.6, 0.01, kind="share"),
    WINDOW, ESTIMATOR,
)


class Trades:
    def __init__(self, c: Ctx):
        b, p = c.book, c.p
        if b.targets is None:
            raise ValueError("Set a target for each holding to see what to trade.")
        self.target = b.targets
        self.price = b.prices.ffill().iloc[-1].to_numpy(float)
        self.shares = b.weights * b.value / self.price
        self.asset = np.array([panel.kind(r) == "asset" for r in b.refs])
        whole = self.asset & bool(p["whole"]) & (not b.doc.by_weight)
        self.plan = orders.plan(self.shares, self.price, b.cash_weight * b.value, self.target, money=p["money"], how=p["how"], band=p["band"] or b.doc.limits.band, relative=p["relative"], whole=whole, smallest=p["smallest"], cost=p["cost"] / 1e4)
        self.today = b.dates[-1].date()
        self.lots = self._lots(c)
        sells = {r: float(-x) for r, x in zip(b.refs, self.plan.shares) if x < 0}
        self.tax = orders.sell_lots(self.lots, sells, self.today, p["lots"], p["rate_short"], p["rate_long"])
        self.left = b.value + p["money"] - self.plan.cost

    def _lots(self, c: Ctx) -> list[orders.Sale]:
        t, at = track(c), dict(zip(c.book.refs, self.price))
        if t.replay is not None:
            return [orders.Sale(x.ref, x.account, x.shares, at[x.ref], x.cost, x.bought.date()) for x in t.replay.open_lots if x.ref in at]
        return [orders.Sale(h.ref, h.account, h.shares, at[h.ref], h.cost, None) for h in c.book.doc.holdings if not h.off and h.shares and h.shares > 0]


def trades(c: Ctx) -> Trades:
    if "_trades" not in c.__dict__:
        c.__dict__["_trades"] = Trades(c)
    return c.__dict__["_trades"]


@card("rebalance", "orders", {"orders": out("Orders", "pfOrders", side=("Order", TEXT, "group"), name=("Holding", TEXT, "group"), shares=("Shares", COUNT, "value"), price=("Last price", PRICE, "value"), money=("Money", MONEY, "value"), gain=("Gain sold", MONEY, "value"), tax=("Tax, estimate", MONEY, "value"), of_volume=("Of a day's trading", PCT, "value"), ref=("Symbol", TEXT, "group"))},
      (Opt("big", "Flag orders above this share of a day's trading", 0.05, 0.005, 0.5, 0.005, kind="share"),))
def orders_(c: Ctx, o: dict) -> Answer:
    a, t, b = Answer(), trades(c), c.book
    traded = panel.dollars_traded(b.refs)
    gain: dict[str, float] = {}
    for s in t.tax.sales:
        gain[s.ref] = gain.get(s.ref, 0.0) + (s.gain or 0.0)
    known = {s.ref for s in t.tax.sales if s.cost is not None}
    whole = sum(x for x in gain.values() if x > 0)
    for j, r in enumerate(b.refs):
        n = t.plan.shares[j]
        if abs(n * t.price[j]) < 0.005:
            continue
        money = n * t.price[j]
        part = abs(money) / traded[j] if np.isfinite(traded[j]) and traded[j] > 0 else None
        a.tables.setdefault("orders", []).append({"side": "Buy" if n > 0 else "Sell", "ref": r, "name": b.names[j], "shares": abs(n), "price": t.price[j], "money": abs(money), "gain": gain.get(r) if n < 0 and r in known else None, "tax": t.tax.due * max(gain.get(r, 0), 0) / whole if n < 0 and whole > 0 and r in known else None, "of_volume": part, "big": bool(part and part > o["big"])})
    if "orders" in a.tables:
        a.tables["orders"].sort(key=lambda r: (r["side"] == "Buy", -r["money"]))
    sold = sum(x["money"] for x in a.tables.get("orders", []) if x["side"] == "Sell")
    bought = sum(x["money"] for x in a.tables.get("orders", []) if x["side"] == "Buy")
    was, then = np.abs(t.plan.now - t.target).sum() / 2, np.abs(t.plan.after - t.target).sum() / 2
    a.detail = {"sold": sold, "bought": bought, "cash": t.plan.cash, "cost": t.plan.cost, "tax": t.tax.due, "short": t.tax.short, "long": t.tax.long, "unknown": t.tax.unknown, "off_before": float(was), "off_after": float(then), "date": str(t.today), "count": len(a.tables.get("orders", [])), "how": c.p["how"], "by_weight": b.doc.by_weight, "big": [x["name"] for x in a.tables.get("orders", []) if x["big"]]}
    return a


@card("rebalance", "drift", {"drift": out("Now, target and after", "pfDrift", name=("Holding", TEXT, "group"), now=("Now", PCT, "was"), target=("Target", PCT, "value"), after=("After", PCT, "value"), low=("Band from", PCT, "low"), high=("Band to", PCT, "high"), outside=("Outside", TEXT, "group"))})
def drift(c: Ctx, o: dict) -> Answer:
    a, t, b = Answer(), trades(c), c.book
    band = c.p["band"] or b.doc.limits.band
    width = band * np.abs(t.target) if c.p["relative"] else np.full(len(t.target), band)
    rows = [{"name": n, "now": t.plan.now[j], "target": t.target[j], "after": t.plan.after[j], "low": t.target[j] - width[j] if t.target[j] < 0 else max(t.target[j] - width[j], 0), "high": min(t.target[j] + width[j], 0) if t.target[j] < 0 else t.target[j] + width[j], "outside": "Yes" if abs(t.plan.now[j] - t.target[j]) > width[j] else ""} for j, n in enumerate(b.names)]
    rest = 1 - t.target.sum()
    if abs(rest) > 1e-6 or abs(b.cash_weight) > 1e-6:
        rows.append({"name": "Cash", "now": b.cash_weight, "target": rest, "after": float(1 - t.plan.after.sum()), "low": None, "high": None, "outside": ""})
    a.tables["drift"] = sorted(rows, key=lambda r: -abs(r["now"] - r["target"]))
    a.detail = {"outside": sum(1 for r in rows if r["outside"]), "band": band}
    return a


@card("rebalance", "worth_it", {"worth_it": out("Is it worth trading", "pfWorthIt", measure=("Measure", TEXT, "group"), now=("Left alone", RATIO, "was"), then=("After the orders", RATIO, "value"))})
def worth_it(c: Ctx, o: dict) -> Answer:
    """What the trades cost against the drift they remove. Drift matters by how far the portfolio can stray from its plan in a year."""
    a, t, b = Answer(), trades(c), c.book
    cov = c.cov

    def stray(w):
        d = w - t.target
        return risk.YEAR * float(np.sqrt(max(d @ cov @ d, 0)))

    flat, gap = b.complete()

    def look(w):
        runs = [x["end"] for _, s, e in stress.CRISES if (x := stress.crisis(flat, gap, b.dates, w, b.cash, s, e))]
        mix = c.x @ w
        return {"volatility": risk.volatility(cov, w), "beta": risk.beta(mix, c.market[-len(c.x):]), "crisis": min(runs) if runs else None, "stray": stray(w), "largest": float(np.max(risk.shares(cov, w)))}

    was, then = look(t.plan.now), look(t.plan.after)
    a.tables["worth_it"] = [{"key": k, "measure": n, "now": was[k], "then": then[k], "unit": u} for k, n, u in (("stray", "Can stray from the plan in a year", PCT), ("volatility", "Volatility", PCT), ("crisis", "Worst past crisis", PCT), ("beta", "Market beta", RATIO), ("largest", "Largest share of the risk", PCT))]
    price = (t.plan.cost + max(t.tax.due, 0)) / max(b.value, 1e-9)
    saved = was["stray"] - then["stray"]
    a.detail = {"cost": t.plan.cost, "tax": t.tax.due, "share": price, "saved": saved, "stray": was["stray"], "ratio": saved / price if price > 1e-9 else None, "trade": bool(t.plan.shares.any()), "inside": bool(np.all(np.abs(t.plan.now - t.target) <= (c.p["band"] or b.doc.limits.band)))}
    return a


@card("rebalance", "lots_sold", {"lots_sold": out("Lots the orders sell", "pfLotsSold", name=("Holding", TEXT, "group"), bought=("Bought", DATE, "x"), shares=("Shares", COUNT, "value"), cost=("Paid", PRICE, "was"), price=("Price", PRICE, "value"), gain=("Gain", MONEY, "value"), days=("Days held", DAYS, "value"), term=("Term", TEXT, "group"), account=("Account", TEXT, "group"))})
def lots_sold(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), trades(c)
    for s in t.tax.sales:
        d = s.held(t.today)
        a.tables.setdefault("lots_sold", []).append({"name": panel.label(s.ref), "bought": str(s.bought) if s.bought else None, "shares": s.shares, "cost": s.cost, "price": s.price, "gain": s.gain, "days": d, "term": "Unknown" if d is None else "Over a year" if d > 365 else "Within a year", "account": s.account})
    a.detail = {"due": t.tax.due, "short": t.tax.short, "long": t.tax.long, "unknown": t.tax.unknown, "sells": bool(t.tax.sales)}
    return a


@card("rebalance", "harvest", {"harvest": out("Losses you could take", "pfHarvest", name=("Holding", TEXT, "group"), loss=("Loss", MONEY, "value"), saves=("Tax saved, at most", MONEY, "value"), bought=("Bought", DATE, "x"), shares=("Shares", COUNT, "value"), days=("Days held", DAYS, "value"), rule=("30-day rule", TEXT, "group"))},
      (Opt("smallest", "Smallest loss", 100, 0, 100000, 50, unit="$"),))
def harvest(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), trades(c)
    if not any(x.cost is not None for x in t.lots):
        raise ValueError("Add what you paid, or your trades, to see losses")
    bought: dict[str, list[date]] = {}
    for x in c.book.doc.trades:
        if x.kind in ("buy", "open"):
            bought.setdefault(x.ref, []).append(x.date)
    buys = {r for r, n in zip(c.book.refs, t.plan.shares) if n > 0}
    for x in orders.losses(t.lots, bought, buys, t.today, o["smallest"]):
        lot, d = x["lot"], x["lot"].held(t.today)
        rate = c.p["rate_long"] if d is not None and d > 365 else c.p["rate_short"]
        rule = f"Bought again on {x['recent']}, wait until {x['free_from']}" if x["recent"] else "These orders buy it" if x["planned"] else "" if d is not None else "Buy dates unknown"
        a.tables.setdefault("harvest", []).append({"name": panel.label(lot.ref), "loss": x["loss"], "saves": x["loss"] * rate, "bought": str(lot.bought) if lot.bought else None, "shares": lot.shares, "days": d, "rule": rule})
    a.detail = {"loss": sum(r["loss"] for r in a.tables.get("harvest", [])), "saves": sum(r["saves"] for r in a.tables.get("harvest", []) if not r["rule"])}
    return a


def headline(c: Ctx, detail: dict) -> str:
    d = detail.get("orders")
    if not d:
        return ""
    if not d["count"]:
        return "Nothing to trade"
    return f"{d['count']} orders bring the drift from {d['off_before']:.1%} to {d['off_after']:.1%}, for ${d['cost']:,.0f} in costs and about ${d['tax']:,.0f} in tax"
