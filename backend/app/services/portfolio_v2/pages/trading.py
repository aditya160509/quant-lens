"""Rebalance, continued: limits checked before the orders go out, large orders cut into days, a sale planned lot by lot, and one set of targets over several accounts."""

from __future__ import annotations

import json
import re
from dataclasses import replace

import numpy as np

from ..core import orders, panel
from .base import (
    COUNT,
    DATE,
    DAYS,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    out,
)
from .overview import guards
from .rebalance import trades
from .track import open_lots


@card("rebalance", "check", {"check": out("Your limits after these orders", "pfCheck", name=("Limit", TEXT, "group"), now=("Now", RATIO, "was"), then=("After", RATIO, "value"), set=("Limit", RATIO, "was"), who=("Which", TEXT, "group"))},
      (Opt("near", "Near is within", 0.1, 0.01, 0.5, 0.01, kind="share"),))
def check(c: Ctx, o: dict) -> Answer:
    a, t, b = Answer(), trades(c), c.book
    if not any(v for k, v in b.doc.limits.model_dump().items() if k != "band"):
        raise ValueError("You have set no limits yet")
    after = panel.Book(b.id, b.doc, b.refs, b.names, b.groups, t.plan.after, b.value, b.prices, b.returns, b.dates, b.benchmark, b.cash, b.updated)
    was, then = ({r["limit"]: r for r in guards(Ctx(c.page, c.payload, x))} for x in (b, after))
    for k, r in then.items():
        state = "broken" if not r["ok"] else "near" if r["used"] >= 1 - o["near"] else "fine"
        a.tables.setdefault("check", []).append({"limit": k, "name": r["name"], "unit": r["unit"], "now": was[k]["now"] if k in was else None, "then": r["now"], "set": r["set"], "who": r["who"], "state": state, "was": bool(k in was and was[k]["ok"])})
    a.tables["check"] = sorted(a.tables.get("check", []), key=lambda r: ("broken", "near", "fine").index(r["state"]))
    a.detail = {k: sum(r["state"] == k for r in a.tables["check"]) for k in ("broken", "near", "fine")}
    return a


@card("rebalance", "schedule", {"schedule": out("Large orders over days", "pfSchedule", side=("Order", TEXT, "group"), name=("Holding", TEXT, "group"), money=("Money", MONEY, "value"), part=("Of a day's trading", PCT, "value"), days=("Days", DAYS, "value"), each=("Each day", MONEY, "value"), shares=("Shares a day", COUNT, "value"))},
      (Opt("part", "Of a day's trading, at most", 0.1, 0.005, 0.5, 0.005, kind="share"),))
def schedule(c: Ctx, o: dict) -> Answer:
    a, t, b = Answer(), trades(c), c.book
    traded = panel.dollars_traded(b.refs)
    for j in range(len(b.refs)):
        money = abs(float(t.plan.shares[j] * t.price[j]))
        if money < 0.005 or not np.isfinite(traded[j]) or not traded[j] > 0:
            continue
        days = max(1, int(np.ceil(money / (traded[j] * o["part"]) - 1e-9)))
        a.tables.setdefault("schedule", []).append({"ref": b.refs[j], "side": "Buy" if t.plan.shares[j] > 0 else "Sell", "name": b.names[j], "money": money, "part": money / traded[j], "days": days, "each": money / days, "shares": abs(float(t.plan.shares[j])) / days})
    if not a.tables:
        raise ValueError("There is nothing to trade")
    a.tables["schedule"].sort(key=lambda r: (-r["days"], -r["money"]))
    a.detail = {"longest": a.tables["schedule"][0]["days"], "over": sum(r["days"] > 1 for r in a.tables["schedule"]), "count": len(a.tables["schedule"])}
    return a


@card("rebalance", "sale", {"sale": out("A sale, lot by lot", "pfSale", bought=("Bought", DATE, "x"), shares=("Shares", COUNT, "value"), money=("Money", MONEY, "value"), gain=("Gain", MONEY, "value"), term=("Held", TEXT, "group"), tax=("Tax so far", MONEY, "value"), left=("Left after tax", MONEY, "value")), "sale_ways": out("Other ways to sell it", "pfSaleWays", way=("Way", TEXT, "group"), gain=("Gain", MONEY, "value"), tax=("Tax", MONEY, "value"), left=("Left after tax", MONEY, "value"))},
      (Opt("holding", "Holding", "", kind="text"), Opt("money", "Money to raise", 0, 0, 1e12, 100, unit="$")))
def sale(c: Ctx, o: dict) -> Answer:
    """The lots a sale would take, the tax as each is added, and the same sale by other rules or a little later."""
    a, b, p = Answer(), c.book, c.p
    lots = [x for x in open_lots(c) if x.cost is not None]
    if not lots:
        raise ValueError("Add what you paid, or your trades, to plan a sale")
    refs = list(dict.fromkeys(x.ref for x in lots))
    ref = o["holding"] if o["holding"] in refs else max(refs, key=lambda r: sum(x.shares * x.price for x in lots if x.ref == r))
    mine, today = [x for x in lots if x.ref == ref], b.dates[-1].date()
    price, whole = mine[0].price, sum(x.shares for x in mine)
    n = min(o["money"] / price, whole) if o["money"] else whole
    go = lambda how, day=today: orders.sell_lots(mine, {ref: n}, day, how, p["rate_short"], p["rate_long"])
    got = go(p["lots"])
    sold: list[orders.Sale] = []
    for x in got.sales:
        sold.append(x)
        so_far = orders.sell_lots([replace(q) for q in sold], {ref: sum(q.shares for q in sold)}, today, "fifo", p["rate_short"], p["rate_long"])
        days = x.held(today)
        a.tables.setdefault("sale", []).append({"bought": str(x.bought) if x.bought else None, "shares": x.shares, "money": x.shares * price, "gain": x.gain, "term": "Day unknown" if days is None else "Over a year" if days > 365 else f"{366 - days} days from a year", "tax": so_far.due, "left": sum(q.shares for q in sold) * price - so_far.due})
    ways = [("Least tax first", go("least_tax")), ("Oldest first", go("fifo")), ("Highest cost first", go("highest"))]
    waits = sorted(366 - x.held(today) for x in got.sales if x.held(today) is not None and x.held(today) <= 365 and (x.gain or 0) > 0)
    if waits:
        from datetime import timedelta

        ways.append((f"In {waits[-1]} days, when all are held over a year", go("least_tax", today + timedelta(days=waits[-1]))))
    a.tables["sale_ways"] = [{"way": name, "gain": w.short + w.long, "tax": w.due, "left": n * price - w.due} for name, w in ways]
    a.detail = {"ref": ref, "name": panel.label(ref), "choices": [[r, panel.label(r)] for r in refs], "money": n * price, "all": bool(n >= whole - 1e-9), "tax": got.due, "gain": got.short + got.long, "best": min(a.tables["sale_ways"], key=lambda r: r["tax"])["way"], "saved": got.due - min(w.due for _, w in ways)}
    return a


def _terms(text: str, names: list[str]) -> dict[str, dict]:
    try:
        got = json.loads(text) if text.strip() else {}
        return {n: {"income": float(got.get(n, {}).get("income", 0.0 if re.search(r"ira|401|pension|isa|roth|sipp|retire|super", n, re.IGNORECASE) else 0.3)), "gains": float(got.get(n, {}).get("gains", 0.0 if re.search(r"ira|401|pension|isa|roth|sipp|retire|super", n, re.IGNORECASE) else 0.15)), "cannot": str(got.get(n, {}).get("cannot", ""))} for n in names}
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Could not read the terms of the accounts") from None


@card("rebalance", "accounts", {"accounts": out("One plan over your accounts", "pfAccounts", account=("Account", TEXT, "group"), side=("Order", TEXT, "group"), name=("Holding", TEXT, "group"), money=("Money", MONEY, "value"), tax=("Tax", MONEY, "value")), "account_mix": out("What each account would hold", "pfAccountMix", account=("Account", TEXT, "group"), name=("Holding", TEXT, "group"), now=("Now", MONEY, "was"), then=("After", MONEY, "value"))},
      (Opt("terms", "Terms of each account", "", kind="text"), Opt("yields", "Income each pays, a year", "", kind="text"), Opt("growth", "Growth of the rest, a year", 0.05, 0, 0.5, 0.005, kind="share"), Opt("years", "Looked ahead", 10, 1, 50, 1, unit="years"), Opt("place", "Move holdings to where they are taxed least", True, kind="switch")))
def accounts(c: Ctx, o: dict) -> Answer:
    """The whole meets the targets while each account keeps its own money. Among all ways of doing that, the one with the least tax: on the sales now, and with `place` on the income and gains of the years looked ahead."""
    from scipy.optimize import linprog

    a, b, p = Answer(), c.book, c.p
    live = [h for h in b.doc.holdings if not h.off and h.shares]
    names = list(dict.fromkeys(h.account for h in live))
    if len(names) < 2:
        raise ValueError("This needs holdings in two accounts. Set accounts under Edit.")
    if b.targets is None:
        raise ValueError("Set a target for each holding first")
    price = dict(zip(b.refs, b.prices.ffill().iloc[-1].to_numpy(float), strict=True))
    refs = b.refs
    now = np.zeros((len(names), len(refs)))
    for h in live:
        now[names.index(h.account), refs.index(h.ref)] += h.shares * price[h.ref]
    if (now < 0).any():
        raise ValueError("This works for accounts without shorts")
    terms, pay = _terms(o["terms"], names), np.zeros(len(refs))
    at = {n.upper(): j for j, n in enumerate(b.names)}
    for part in re.split(r"[,;\n]", o["yields"]):
        if part.strip():
            m = re.fullmatch(r"\s*(\S+)\s+([\d.]+)\s*%?\s*", part)
            if not m or m[1].upper() not in at:
                raise ValueError(f"Could not read “{part.strip()}”. Write it as AGG 3.5, SPY 1.3.")
            pay[at[m[1].upper()]] = float(m[2]) / 100
    goal = np.maximum(b.targets, 0)
    want = goal / goal.sum() * now.sum()
    lots = open_lots(c)
    today = b.dates[-1].date()
    gain = np.zeros_like(now)  # tax on each dollar sold, on average over the lots there
    for i, n in enumerate(names):
        for j, r in enumerate(refs):
            here = [x for x in lots if x.ref == r and x.account == n and x.cost is not None]
            worth = sum(x.shares * x.price for x in here)
            if worth > 0:
                rate = terms[n]["gains"]
                gain[i, j] = max(sum((x.price - x.cost) * x.shares * (rate if x.held(today) is None or x.held(today) > 365 or not rate else max(rate, p["rate_short"])) for x in here) / worth, 0.0)
    k = now.size
    each_year = np.array([[pay[j] * terms[n]["income"] + o["growth"] * terms[n]["gains"] for j in range(len(refs))] for n in names])
    keep = each_year * o["years"] if o["place"] else np.zeros_like(now)
    # what each account holds after, then what it sells: least tax on holding and selling, and a hair on every trade
    cost = np.r_[keep.ravel(), (gain + 2e-4).ravel()]
    rows, most = np.hstack([-np.eye(k), -np.eye(k)]), -now.ravel()
    eq = np.zeros((len(names) + len(refs), 2 * k))
    for i in range(len(names)):
        eq[i, i * len(refs) : (i + 1) * len(refs)] = 1
    for j in range(len(refs)):
        eq[len(names) + j, j:k:len(refs)] = 1
    banned = [[r.upper() for r in re.split(r"[,;\s]+", terms[n]["cannot"]) if r] for n in names]
    top = [(0, 0 if b.names[j].upper() in banned[i] else None) for i in range(len(names)) for j in range(len(refs))]
    got = linprog(cost, A_ub=rows, b_ub=most, A_eq=eq[:-1], b_eq=np.r_[now.sum(axis=1), want][:-1], bounds=top + [(0, None)] * k, method="highs")
    if got.status != 0:
        raise ValueError("The accounts cannot meet these targets with what each may not hold")
    then = got.x[:k].reshape(now.shape)
    move, tax = then - now, 0.0
    for i, n in enumerate(names):
        for j, r in enumerate(refs):
            if abs(move[i, j]) > 0.5:
                due = float(-move[i, j] * gain[i, j]) if move[i, j] < 0 else 0.0
                tax += due
                a.tables.setdefault("accounts", []).append({"account": n or "No account", "side": "Buy" if move[i, j] > 0 else "Sell", "ref": r, "name": b.names[j], "money": abs(float(move[i, j])), "shares": abs(float(move[i, j])) / price[r], "tax": due})
            if now[i, j] > 0.5 or then[i, j] > 0.5:
                a.tables.setdefault("account_mix", []).append({"account": n or "No account", "name": b.names[j], "now": float(now[i, j]), "then": float(then[i, j])})
    a.tables.get("accounts", []).sort(key=lambda r: (names.index(r["account"]) if r["account"] in names else 99, r["side"] == "Buy", -r["money"]))
    a.detail = {"names": names, "terms": terms, "tax": tax, "yearly_now": float((now * each_year).sum()), "yearly_then": float((then * each_year).sum()), "yearly_even": float((np.outer(now.sum(axis=1), want / want.sum()) * each_year).sum()), "trades": len(a.tables.get("accounts", [])), "turnover": float(np.abs(move).sum() / 2), "left_out": b.cash_weight * b.value}
    return a
