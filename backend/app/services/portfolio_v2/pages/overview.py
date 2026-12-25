"""Overview: how is my portfolio, and what should I do?"""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd

from ..core import ledger, panel, risk, store
from .base import (
    COUNT,
    DATE,
    INPUTS,
    MONEY,
    PCT,
    PRICE,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    inp,
    lines,
    out,
)
from .track import PERIODS, first_day, own_rate, track, unrecorded, yearly

INPUTS["overview"] = (inp("Portfolio", "portfolio_id", "Portfolio", ""),)
VISIT = 6 * 3600


@card("overview", "value", {"value_line": out("Value", "pfValue", date=("Date", DATE, "x"), value=("Portfolio", MONEY, "value"), benchmark=("Same money in the benchmark", MONEY, "was"))},
      (Opt("period", "Period", "1y", kind="choice", choices=PERIODS),))
def value(c: Ctx, o: dict) -> Answer:
    whole = track(c)
    t = whole.since(first_day(whole.dates, o["period"]))
    same = ledger.same_flows(t.flows, t.against)
    a = Answer()
    a.tables["value_line"] = lines(t.dates, 800, value=t.value, benchmark=same)
    a.detail = {"own": t.own, "gain": float(t.value[-1] - t.flows.sum()), "apart": float(t.value[-1] - same[-1]), "benchmark": c.benchmark_name, "return": float(np.prod(1 + t.returns) - 1), "yearly": yearly(t.returns, t.dates), "own_rate": own_rate(t) if t.own else None,
                "fall": _fall(t.returns), "from": str(t.dates[0].date()), "unrecorded": unrecorded(c, t)}
    return a


def _fall(r: np.ndarray) -> float:
    v = np.r_[1.0, np.cumprod(1 + r)]
    return float((v / np.maximum.accumulate(v) - 1).min())


def last_day(c: Ctx) -> np.ndarray:
    """What each holding moved on the last trading day."""
    return np.nan_to_num(c.book.returns[-1])


def costs(c: Ctx) -> np.ndarray:
    """What was paid for each holding now held, NaN where it is not on record."""
    paid, sure = np.zeros(len(c.book.refs)), np.ones(len(c.book.refs), bool)
    at = {r: i for i, r in enumerate(c.book.refs)}
    t = track(c)
    if t.replay is not None:
        for x in t.replay.open_lots:
            if x.ref in at:
                paid[at[x.ref]] += x.shares * x.cost
        return np.where(paid > 0, paid, np.nan)
    for h in c.book.doc.holdings:
        if not h.off:
            if h.cost is None or h.shares is None:
                sure[at[h.ref]] = False
            else:
                paid[at[h.ref]] += h.cost * h.shares
    return np.where(sure, paid, np.nan)


_H = {"ref": ("Holding", TEXT, "group"), "name": ("Name", TEXT, "group"), "group": ("Group", TEXT, "group"), "price": ("Price", PRICE, "value"), "day": ("Day", PCT, "value"), "value": ("Value", MONEY, "value"), "weight": ("Weight", PCT, "value"), "target": ("Target", PCT, "was"),
      "drift": ("Off target", PCT, "value"), "gain": ("Gain", MONEY, "value"), "gain_share": ("Gain on cost", PCT, "value"), "risk": ("Of the risk", PCT, "value"), "year": ("1 year", PCT, "value")}


@card("overview", "holdings", {"holdings": out("Holdings", "pfHoldings", **_H)})
def holdings(c: Ctx, o: dict) -> Answer:
    b = c.book
    share, target, paid = risk.shares(c.cov, c.w), b.targets, costs(c)
    p = b.prices.ffill()
    last, day = p.iloc[-1].to_numpy(float), last_day(c)
    year = p.iloc[max(len(p) - 253, 0) :]
    money = c.w * b.value
    first = year.bfill().iloc[0].to_numpy(float)
    rows, spark = [], {}
    for j, ref in enumerate(b.refs):
        rows.append({"ref": ref, "name": b.names[j], "group": b.groups[j], "price": last[j] if panel.kind(ref) == "asset" else None, "day": day[j], "value": money[j], "weight": c.w[j], "target": None if target is None else target[j],
                     "drift": None if target is None else c.w[j] - target[j], "gain": money[j] - paid[j], "gain_share": money[j] / paid[j] - 1 if paid[j] > 0 else None, "risk": share[j], "year": last[j] / first[j] - 1})
        spark[ref] = [round(float(v), 4) for v in year.iloc[:: max(1, len(year) // 40), j].dropna()]
    rows.sort(key=lambda r: -abs(r["value"]))
    idle = b.cash_weight
    if abs(idle) > 1e-6:
        t = 1 - target.sum() if target is not None else None
        rows.append({"ref": "", "name": "Cash" if idle > 0 else "Borrowed", "group": "Cash", "price": None, "day": float(b.cash[-1]), "value": idle * b.value, "weight": idle, "target": t, "drift": None if t is None else idle - t, "gain": None, "gain_share": None, "risk": 0.0, "year": float(np.prod(1 + b.cash[-252:]) - 1)})
    a = Answer()
    a.tables["holdings"] = rows
    a.detail = {"spark": spark, "targets": target is not None, "costs": bool(np.isfinite(paid).any()), "groups": sorted({g for g in b.groups if g})}
    return a


@card("overview", "allocation", {"allocation": out("Where the money is", "pfAllocation", name=("Name", TEXT, "group"), group=("Group", TEXT, "group"), value=("Value", MONEY, "value"), weight=("Weight", PCT, "value"), target=("Target", PCT, "was"), day=("Day", PCT, "value"))})
def allocation(c: Ctx, o: dict) -> Answer:
    day, target = last_day(c), c.book.targets
    a = Answer()
    a.tables["allocation"] = [{"name": n, "group": g or n, "value": c.w[j] * c.book.value, "weight": c.w[j], "target": None if target is None else target[j], "day": day[j]} for j, (n, g) in enumerate(zip(c.names, c.book.groups))]
    if c.book.cash_weight > 1e-6:
        a.tables["allocation"].append({"name": "Cash", "group": "Cash", "value": c.book.cash_weight * c.book.value, "weight": c.book.cash_weight, "target": None if target is None else 1 - target.sum(), "day": 0.0})
    a.tables["allocation"].sort(key=lambda r: -abs(r["value"]))
    return a


def guards(c: Ctx) -> list[dict[str, Any]]:
    """The reader's own limits against what is true now."""
    g, w, rows = c.book.doc.limits, c.w, []

    def row(key, name, now, limit, unit, who=""):
        if limit is not None and now is not None:
            rows.append({"limit": key, "name": name, "now": float(now), "set": float(limit), "used": float(now) / float(limit), "ok": bool(now <= limit + 1e-9), "unit": unit, "who": who})

    if len(w):
        k = int(np.argmax(w))
        row("holding", "Largest holding", w[k], g.holding, PCT, c.names[k])
        by: dict[str, float] = {}
        for x, name in zip(w, c.book.groups):
            if name:
                by[name] = by.get(name, 0) + x
        if by:
            top = max(by, key=lambda n: by[n])
            row("group", "Largest group", by[top], g.group, PCT, top)
    if g.vol is not None:
        row("vol", "Volatility", c.volatility, g.vol, PCT)
    if g.loss is not None and len(c.mix) > 120:
        row("loss", "Daily loss, 1 day in 20", risk.loss_now(c.mix, "scaled", 0.95)[0], g.loss, PCT)
    if g.beta is not None:
        row("beta", "Market beta", risk.beta(c.mix[-756:], c.market[-756:]), g.beta, RATIO)
    if g.fall is not None:
        t = track(c)
        v = np.cumprod(1 + t.returns)
        row("fall", "Below its highest value", 1 - v[-1] / max(v.max(), 1.0), g.fall, PCT)
    return rows


@card("overview", "guard", {"guard": out("Your limits", "pfGuard", name=("Limit", TEXT, "group"), now=("Now", RATIO, "value"), set=("Limit", RATIO, "was"), used=("Used", PCT, "value"), who=("Which", TEXT, "group"))})
def guard(c: Ctx, o: dict) -> Answer:
    a = Answer()
    a.tables["guard"] = sorted(guards(c), key=lambda r: -r["used"])
    return a


@card("overview", "actions", {"actions": out("What to do", "pfActions", what=("What", TEXT, "group"), why=("Why", TEXT, "group"), worth=("Worth", MONEY, "value"), go=("Where", TEXT, "group"))},
      (Opt("same", "One bet above this correlation", 0.9, 0.5, 0.99, 0.01), Opt("risky", "Risk share worth a look", 0.35, 0.1, 0.9, 0.05, kind="share"), Opt("idle", "Idle cash above", 0.1, 0.0, 0.5, 0.01, kind="share")))
def actions(c: Ctx, o: dict) -> Answer:
    b, w = c.book, c.w
    rows: list[dict[str, Any]] = []

    def add(rank, what, why, worth, go):
        rows.append({"what": what, "why": why, "worth": worth, "go": go, "rank": rank})

    for x in guards(c):
        if not x["ok"]:
            say = f"{x['now']:.2f} against {x['set']:.2f}" if x["unit"] == RATIO else f"{x['now']:.1%} against {x['set']:.0%}"
            add(0, f"{x['name']} is over your limit", f"{x['who'] + ', ' if x['who'] else ''}{say}", None, "risk" if x["limit"] in ("vol", "loss", "beta") else "rebalance")
    target, band = b.targets, b.doc.limits.band
    if target is not None:
        off = w - target
        far = np.flatnonzero(np.abs(off) > band)
        if len(far):
            names = sorted(far, key=lambda j: -abs(off[j]))
            say = ", ".join(f"{c.names[j]} {off[j] * 100:+.1f}" for j in names[:3])
            add(1, f"{len(far)} holding{'s are' if len(far) > 1 else ' is'} outside {'their' if len(far) > 1 else 'its'} band", f"{say} points", float(np.abs(off).sum() / 2 * b.value), "rebalance")
    share = risk.shares(c.cov, w)
    k = int(np.argmax(np.where(share > 1.5 * w, share, 0))) if len(share) else 0
    if len(share) > 2 and share[k] > o["risky"] and share[k] > 1.5 * w[k]:
        add(2, f"{c.names[k]} is {share[k]:.0%} of the risk", f"It is {w[k]:.0%} of the money", float(w[k] * b.value), "risk")
    corr = risk.correlation(c.cov)
    pairs = [(corr[i, j], i, j) for i in range(len(w)) for j in range(i) if corr[i, j] > o["same"] and min(abs(w[i]), abs(w[j])) > 0.03]
    if pairs:
        r, i, j = max(pairs)
        add(3, f"{c.names[j]} and {c.names[i]} are one bet", f"Their correlation is {r:.2f}; together they are {w[i] + w[j]:.0%} of the money", float((w[i] + w[j]) * b.value), "risk")
    want = (1 - target.sum()) if target is not None else (b.doc.cash_target or 0)
    if b.cash_weight - want > o["idle"]:
        add(4, f"{b.cash_weight:.0%} sits in cash", f"${b.cash_weight * b.value:,.0f} earns {np.prod(1 + b.cash[-252:]) - 1:.1%} a year" if b.cash.any() else f"${b.cash_weight * b.value:,.0f} is not invested", float((b.cash_weight - want) * b.value), "rebalance")
    if b.cash_weight < -0.001 and (target is None or target.sum() <= 1):
        add(0, "More is invested than there is", f"{-b.cash_weight * b.value:,.0f} is borrowed", float(-b.cash_weight * b.value), "rebalance")
    old = [c.names[j] for j, r in enumerate(b.refs) if panel.kind(r) == "asset" and (b.dates[-1] - panel._bars([r])[r].index[-1]).days > 7]
    if old:
        add(1, f"{', '.join(old[:3])} no longer trades here", "Its last price is used. Check what became of it", None, "edit")
    if target is None and len(w) > 1:
        add(6, "Set a target for each holding", "Then drift and orders can be shown", None, "edit")
    if not b.doc.trades and not b.doc.by_weight:
        add(7, "Add your trades", "Then the returns shown are your own", None, "import")
    a = Answer()
    a.tables["actions"] = [{k: v for k, v in r.items() if k != "rank"} for r in sorted(rows, key=lambda r: (r["rank"], -(r["worth"] or 0)))]
    return a


@card("overview", "changes", {"changes": out("What changed", "pfChanges", name=("Name", TEXT, "group"), money=("Money", MONEY, "value"), move=("Move", PCT, "value"))},
      (Opt("since", "Since", "day", kind="choice", choices=(("day", "Last trading day"), ("week", "A week"), ("month", "A month"), ("visit", "Your last visit"))),))
def changes(c: Ctx, o: dict) -> Answer:
    b = c.book
    seen = store.kv(f"seen:{b.id}") if b.id else None
    n = {"day": 1, "week": 5, "month": 21}.get(o["since"], 1)
    edits: list[str] = []
    if o["since"] == "visit":
        n = max(int((b.dates > pd.Timestamp(seen["day"])).sum()), 0) if seen else 0
    r = np.nan_to_num(b.returns[len(b.returns) - n :]) if n else np.zeros((1, len(b.refs)))
    move = np.prod(1 + r, axis=0) - 1
    now = c.w * b.value
    money = now - now / (1 + move)
    idle = np.prod(1 + b.cash[len(b.cash) - n :]) - 1 if n else 0.0
    bench = float(np.prod(1 + b.benchmark[len(b.benchmark) - n :]) - 1) if n else 0.0
    if o["since"] == "visit" and seen:  # what the market made of the weights seen then; the rest of the change is the reader's
        then = {r: x * (1 + dict(zip(b.refs, move)).get(r, 0.0)) for r, x in seen["weights"].items()}
        whole = sum(then.values()) + (1 - sum(seen["weights"].values())) * (1 + idle)
        have = dict(zip(b.refs, c.w))
        apart = {r: (then.get(r, 0.0) / whole, have.get(r, 0.0)) for r in {*then, *have}}
        edits = [f"{panel.label(r)} from {a_:.0%} to {z:.0%}" for r, (a_, z) in sorted(apart.items(), key=lambda x: -abs(x[1][1] - x[1][0])) if abs(z - a_) > 0.01]
    earned = float(money.sum() + b.cash_weight * b.value * idle / (1 + idle))
    a = Answer()
    a.tables["changes"] = sorted(({"name": x, "money": m, "move": v} for x, m, v in zip(b.names, money, move)), key=lambda q: -abs(q["money"]))
    a.detail = {"money": earned, "move": earned / (b.value - earned) if b.value > earned else 0.0, "benchmark": bench, "benchmark_name": c.benchmark_name, "days": n, "edits": edits[:5], "from": str(b.dates[-n - 1].date()) if n and n < len(b.dates) else str(b.dates[-1].date()), "visit": seen["day"] if seen else None}
    return a


def remember(c: Ctx) -> None:
    """Keep what the reader sees now, so the next visit can say what changed. A second look within hours is the same visit."""
    key = f"seen:{c.book.id}"
    draft = store.kv(f"{key}:next")
    now = {"at": time.time(), "day": str(c.book.dates[-1].date()), "value": c.book.value, "weights": {r: float(x) for r, x in zip(c.book.refs, c.w)}}
    if draft and now["at"] - draft["at"] > VISIT:
        store.kv(key, draft)
    store.kv(f"{key}:next", now)


def strip(c: Ctx) -> list[dict[str, Any]]:
    """The figures above the page."""
    b, paid = c.book, costs(c)
    now, move = np.r_[c.w, b.cash_weight] * b.value, np.r_[last_day(c), b.cash[-1]]
    moved = float((now - now / (1 + move)).sum())
    t = track(c)
    known = np.isfinite(paid)
    if t.own:
        gain = float(t.value[-1] - t.flows.sum())
    elif known.any():
        gain = float((c.w * b.value - paid)[known].sum())
    else:
        gain = None
    rate = own_rate(t) if t.own else None
    return [
        {"key": "value", "label": "Value", "value": b.value, "unit": MONEY}, {"key": "day", "label": "Day", "value": moved, "share": moved / (b.value - moved) if b.value > moved else None, "unit": MONEY},
        {"key": "gain", "label": "Gain", "value": gain, "share": gain / float(paid[known].sum()) if gain is not None and known.any() and paid[known].sum() > 0 and not t.own else None, "unit": MONEY},
        {"key": "yearly", "label": "Return a year" if rate is not None else "Return a year, as held", "value": rate if rate is not None else yearly(t.returns, t.dates), "unit": PCT},
        {"key": "vol", "label": "Volatility", "value": c.volatility, "unit": PCT}, {"key": "fall", "label": "Worst fall", "value": _fall(t.returns), "unit": PCT},
        {"key": "holdings", "label": "Holdings", "value": len(b.refs), "unit": COUNT},
    ]
