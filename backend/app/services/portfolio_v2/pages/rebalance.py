"""Rebalance: what do I trade?"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import numpy as np

from ..core import orders, panel, risk, routes, stress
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
from .track import open_lots, track

INPUTS["rebalance"] = (
    inp("Orders", "portfolio_id", "Portfolio", ""), inp("Orders", "how", "Trade", "target", kind="choice", choices=tuple(orders.HOW.items())), inp("Orders", "money", "Money in, or out below zero", 0.0, -1e10, 1e10, 100, unit="$"),
    inp("Orders", "band", "Band", 0.0, 0, 1, 0.005, kind="share", needs=("how", ("band", "edge")), help="0 uses the portfolio's own band"), inp("Orders", "relative", "Band is a share of the target", False, kind="switch", needs=("how", ("band", "edge"))),
    inp("Orders", "whole", "Whole shares", True, kind="switch"), inp("Orders", "smallest", "Smallest order", 0.0, 0, 1e7, 10, unit="$"),
    inp("Costs and tax", "cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), inp("Costs and tax", "lots", "Sell first", "least_tax", kind="choice", choices=tuple(LOTS.items())), inp("Costs and tax", "rate_short", "Your tax on gains within a year", 0.3, 0, 0.6, 0.01, kind="share"), inp("Costs and tax", "rate_long", "Your tax on older gains", 0.15, 0, 0.6, 0.01, kind="share"),
    WINDOW, ESTIMATOR,
)


def _marked(b: panel.Book, rule: str) -> np.ndarray:
    """Holdings the reader does not want sold, or bought. One left alone is both."""
    on = {h.ref for h in b.doc.holdings if not h.off and h.rule in (rule, "leave")}
    return np.array([r in on for r in b.refs])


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
        self.plan = orders.plan(self.shares, self.price, b.cash_weight * b.value, self.target, money=p["money"], how=p["how"], band=p["band"] or b.doc.limits.band, relative=p["relative"], whole=whole, smallest=p["smallest"], cost=p["cost"] / 1e4, may_sell=~_marked(b, "never_sell"), may_buy=~_marked(b, "never_buy"))
        self.today = b.dates[-1].date()
        self.lots = open_lots(c)
        sells = {r: float(-x) for r, x in zip(b.refs, self.plan.shares) if x < 0}
        self.tax = orders.sell_lots(self.lots, sells, self.today, p["lots"], p["rate_short"], p["rate_long"])
        self.left = b.value + p["money"] - self.plan.cost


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


COMMON = ("SPY", "VTI", "VOO", "QQQ", "IWM", "EFA", "VEA", "EEM", "VWO", "AGG", "BND", "TLT", "IEF", "LQD", "HYG", "GLD", "IAU", "SLV", "VNQ", "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "SMH")


def _swaps(c: Ctx, text: str):
    """What to hold in place of a name sold at a loss: the reader's own choice, or the common fund that moved most like it."""
    own: dict[str, str] = {}
    for part in text.replace(";", ",").replace("\n", ",").split(","):
        two = part.replace("->", " ").replace("=", " ").split()
        if len(two) == 2:
            a, b = (panel.data_loader.normalize_symbol(x) for x in two)
            if b not in panel.known():
                raise ValueError(f"No prices for {two[1]}")
            own[a] = b
        elif two:
            raise ValueError(f"Could not read “{part.strip()}”. Write it as SPY VTI, QQQ XLK.")
    b = c.book
    pool = [r for r in COMMON if r in panel.known() and r not in b.refs]
    pool = list(dict.fromkeys([*pool, *own.values()]))
    moves = panel.prices(pool).pct_change(fill_method=None).reindex(b.dates).to_numpy()[-756:] if pool else np.empty((0, 0))

    def like(ref: str) -> dict:
        if ref not in b.refs or not pool:
            return {"swap": "", "like": None}
        mine = b.returns[-756:, b.refs.index(ref)]
        got = []
        for j in range(len(pool)):
            ok = np.isfinite(mine) & np.isfinite(moves[:, j])
            got.append(float(np.corrcoef(mine[ok], moves[ok, j])[0, 1]) if ok.sum() > 120 and mine[ok].std() > 0 and moves[ok, j].std() > 0 else -1.0)
        k = pool.index(own[ref]) if ref in own else int(np.argmax(got))
        return {"swap": panel.label(pool[k]), "like": got[k]} if ref in own or got[k] > 0.6 else {"swap": "", "like": None}

    seen: dict[str, dict] = {}
    return lambda ref: seen.setdefault(ref, like(ref))


def _back(c: Ctx, today: date) -> list[dict]:
    """Names sold at a loss in the last 30 days, and the first day each may be bought again."""
    t = track(c)
    soon: dict[str, tuple[date, float]] = {}
    for x in t.replay.closed_lots if t.replay is not None else ():
        if x.sold is not None and x.price is not None and x.price < x.cost and (today - x.sold.date()).days <= 30:
            day, loss = soon.get(x.ref, (x.sold.date(), 0.0))
            soon[x.ref] = (max(day, x.sold.date()), loss + (x.cost - x.price) * x.shares)
    return sorted(({"name": panel.label(r), "sold": str(d), "loss": loss, "from_": str(d + timedelta(days=31))} for r, (d, loss) in soon.items()), key=lambda q: q["from_"])


@card("rebalance", "harvest", {"buy_back": out("Days to buy back", "pfBuyBack", name=("Holding", TEXT, "group"), sold=("Sold at a loss", DATE, "x"), loss=("Loss", MONEY, "value"), from_=("Buy again from", DATE, "x")), "harvest": out("Losses you could take", "pfHarvest", swap=("Hold instead", TEXT, "group"), like=("Correlation", RATIO, "value"), name=("Holding", TEXT, "group"), loss=("Loss", MONEY, "value"), saves=("Tax saved, at most", MONEY, "value"), bought=("Bought", DATE, "x"), shares=("Shares", COUNT, "value"), days=("Days held", DAYS, "value"), rule=("30-day rule", TEXT, "group"))},
      (Opt("smallest", "Smallest loss", 100, 0, 100000, 50, unit="$"), Opt("swaps", "Your replacements", "", kind="text")))
def harvest(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), trades(c)
    if not any(x.cost is not None for x in t.lots):
        raise ValueError("Add what you paid, or your trades, to see losses")
    bought: dict[str, list[date]] = {}
    for x in c.book.doc.trades:
        if x.kind in ("buy", "open"):
            bought.setdefault(x.ref, []).append(x.date)
    swaps = _swaps(c, o["swaps"])
    buys = {r for r, n in zip(c.book.refs, t.plan.shares) if n > 0}
    for x in orders.losses(t.lots, bought, buys, t.today, o["smallest"]):
        lot, d = x["lot"], x["lot"].held(t.today)
        rate = c.p["rate_long"] if d is not None and d > 365 else c.p["rate_short"]
        rule = f"Bought again on {x['recent']}, wait until {x['free_from']}" if x["recent"] else "These orders buy it" if x["planned"] else "" if d is not None else "Buy dates unknown"
        a.tables.setdefault("harvest", []).append({"name": panel.label(lot.ref), "loss": x["loss"], "saves": x["loss"] * rate, "bought": str(lot.bought) if lot.bought else None, "shares": lot.shares, "days": d, "rule": rule, **swaps(lot.ref)})
    a.tables["buy_back"] = _back(c, t.today)
    a.detail = {"loss": sum(r["loss"] for r in a.tables.get("harvest", [])), "saves": sum(r["saves"] for r in a.tables.get("harvest", []) if not r["rule"])}
    return a


@card("rebalance", "routes", {"routes": out("Ways to the target", "pfRoutes", route=("Way", TEXT, "group"), months=("Months until there", COUNT, "value"), tax=("Tax", MONEY, "value"), cost=("Costs", MONEY, "value"), gains=("Gains taken", MONEY, "value"), off=("Off at the end", PCT, "value"), stray=("Strays, on average", PCT, "value")),
                              "route_lines": out("How far off on the way", "pfRouteLines", month=("Month", COUNT, "x"), route=("Way", TEXT, "group"), off=("Off target", PCT, "value"))},
      (Opt("over", "Spread over", 6, 2, 60, 1, unit="months"), Opt("monthly", "New money each month", 1000, 0, 1e7, 100, unit="$"), Opt("gains", "Gains a year, at most", 10_000, 0, 1e9, 500, unit="$"), Opt("months", "Followed for", 36, 6, 120, 6, unit="months"), Opt("near", "There when off by", 0.02, 0.001, 0.2, 0.001, kind="share")))
def ways(c: Ctx, o: dict) -> Answer:
    """Four ways from what is held to the targets, with the lots held now. Prices stand still: this compares tax, time and drift, not markets."""
    a, t, b, p = Answer(), trades(c), c.book, c.p
    if (t.target < 0).any() or (b.weights < 0).any():
        raise ValueError("Ways to the target are for portfolios without shorts")
    held = b.weights * b.value
    more = {"months": int(o["months"]), "near": o["near"], "rate_short": p["rate_short"], "rate_long": p["rate_long"], "cost": p["cost"] / 1e4, "method": p["lots"], "money": o["monthly"]}
    plan = [("Today", {}), (f"Over {int(o['over'])} months", {"over": int(o["over"])}), ("With new money only", {"sell": False}), (f"Gains under ${o['gains']:,.0f} a year", {"gains": float(o["gains"])})]
    got = [routes.follow(name, t.lots, held, b.cash_weight * b.value, t.target, b.refs, c.cov, t.today, **more, **k) for name, k in plan]
    a.tables["routes"] = [{"route": r.name, "months": r.months, "tax": r.tax, "cost": r.cost, "gains": r.gains, "off": r.off[-1], "stray": float(np.mean(r.stray)), "first": r.taxes[0] if r.taxes else 0.0} for r in got]
    a.tables["route_lines"] = [{"month": m, "route": r.name, "off": v} for r in got for m, v in enumerate(r.off)]
    unknown = sum(x.shares * x.price for x in t.lots if x.cost is None)
    a.detail = {"months": int(o["months"]), "near": o["near"], "monthly": o["monthly"], "off": got[0].off[0] if len(got[2].off) == 0 else float(np.abs(b.weights - t.target).sum() / 2), "saved": got[0].tax - min(r.tax for r in got), "unknown": unknown, "dates": any(x.bought is None for x in t.lots)}
    return a


@card("rebalance", "large", {"large": out("One holding grown too large", "pfLarge", year=("Year", COUNT, "x"), share=("Share", PCT, "value"), sold=("Sold", MONEY, "value"), gain=("Gain", MONEY, "value"), tax=("Tax", MONEY, "value"), volatility=("Volatility", PCT, "value")),
                             "large_rest": out("The rest, built round it", "pfLargeRest", name=("Holding", TEXT, "group"), now=("Now", PCT, "was"), then=("In the first year", PCT, "value"))},
      (Opt("holding", "Holding", "", kind="text"), Opt("to", "Bring it down to", 0.1, 0, 0.9, 0.01, kind="share"), Opt("years", "Over", 3, 1, 15, 1, unit="years"), Opt("most", "Most in each other", 0.3, 0.05, 1, 0.01, kind="share")))
def large(c: Ctx, o: dict) -> Answer:
    """Sold down in even yearly steps, cheapest lots for tax first, with the other holdings weighted to carry the least risk beside what is left of it."""
    from ..core import construction

    a, b, p = Answer(), c.book, c.p
    w = b.weights
    if len(w) < 3 or (w < 0).any():
        raise ValueError("Needs three holdings and no shorts")
    j = b.refs.index(o["holding"]) if o["holding"] in b.refs else int(np.argmax(w))
    to, years, at = float(o["to"]), int(o["years"]), float(w[j])
    price = b.prices.ffill().iloc[-1].to_numpy(float)
    today = b.dates[-1].date()
    lots = [x for x in open_lots(c) if x.ref == b.refs[j]]
    if at <= to:
        raise ValueError(f"{b.names[j]} is {at:.0%} of the portfolio already")

    def beside(share: float) -> np.ndarray:
        """The least risk with this holding fixed at `share` and the cash there is left alone."""
        least, most = np.zeros(len(w)), np.full(len(w), float(max(o["most"], (w.sum() - share) / (len(w) - 1))))
        least[j] = most[j] = share
        return construction.quad(c.cov, np.zeros(len(w)), construction.Limits(least, most, float(w.sum())))

    steps = [at - (at - to) * (k + 1) / years for k in range(years)]
    left, was = [replace(x) for x in lots], at
    a.tables["large"] = [{"year": 0, "share": at, "sold": 0.0, "gain": 0.0, "tax": 0.0, "volatility": risk.volatility(c.cov, w)}]
    for k, share in enumerate(steps):
        day = today.replace(year=today.year + k) if not (today.month == 2 and today.day == 29) else today.replace(year=today.year + k, day=28)
        money = (was - share) * b.value
        got = orders.sell_lots(left, {b.refs[j]: money / price[j]}, day, p["lots"], p["rate_short"], p["rate_long"])
        routes._take(left, got.sales)
        a.tables["large"].append({"year": k + 1, "share": share, "sold": money, "gain": got.short + got.long, "tax": got.due, "volatility": risk.volatility(c.cov, beside(share))})
        was = share
    once = orders.sell_lots(lots, {b.refs[j]: (at - to) * b.value / price[j]}, today, p["lots"], p["rate_short"], p["rate_long"])
    first = beside(steps[0])
    a.tables["large_rest"] = sorted(({"ref": r, "name": b.names[i], "now": float(w[i]), "then": float(first[i]), "it": i == j} for i, r in enumerate(b.refs)), key=lambda q: -q["then"])
    share = risk.shares(c.cov, w)
    a.detail = {"ref": b.refs[j], "name": b.names[j], "choices": [[r, n] for r, n in zip(b.refs, b.names)], "share": at, "risk": float(share[j]), "to": to, "years": years, "tax": sum(q["tax"] for q in a.tables["large"]), "tax_once": once.due, "unknown": once.unknown, "volatility": risk.volatility(c.cov, w), "first": risk.volatility(c.cov, first), "end": a.tables["large"][-1]["volatility"], "cash": b.cash_weight}
    return a


def headline(c: Ctx, detail: dict) -> str:
    d = detail.get("orders")
    if not d:
        return ""
    if not d["count"]:
        return "Nothing to trade"
    return f"{d['count']} orders bring the drift from {d['off_before']:.1%} to {d['off_after']:.1%}, for ${d['cost']:,.0f} in costs and about ${d['tax']:,.0f} in tax"
