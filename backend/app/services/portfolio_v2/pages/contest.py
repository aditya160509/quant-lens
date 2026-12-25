"""Backtest, continued: money in all at once or spread out, where new money goes, the chance that one portfolio beats another, and several ranked after tax."""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pandas as pd
from numba import njit

from ..core import compare, panel, store
from ..core.simulate import calendar
from .backtest import _S, Test, equal, main, test
from .base import (
    COUNT,
    MONEY,
    PCT,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    out,
)

YEAR = 252


@njit(cache=True, nogil=True)
def _dips(v, c, fall, wait, length):
    """For every first day: what a dollar becomes when it waits in cash for a fall from the highest value since then, and buys on the next day, or after `wait` days at the latest."""
    n = len(v) - length
    out_, days = np.empty(n), np.empty(n)
    for s in range(n):
        top, buy = v[s], wait
        for k in range(1, wait + 1):
            top = max(top, v[s + k])
            if v[s + k] <= top * (1 - fall):
                buy = min(k + 1, wait)
                break
        out_[s] = c[s + buy] / c[s] * v[s + length] / v[s + buy]
        days[s] = buy
    return out_, days


@card("backtest", "spread", {"bt_spread": out("All at once or spread out", "pfSpread", way=("Way", TEXT, "group"), middle=("Middle result", PCT, "value"), low=("1 in 20 worse", PCT, "low"), worst=("Worst", PCT, "low"), wins=("Beats all at once", PCT, "value"), behind=("When it does not, behind by", PCT, "value"), fall=("Deepest loss on the way, middle", PCT, "value"))},
      (Opt("years", "Judged after", 3, 1, 20, 1, unit="years"), Opt("own", "Also over", 9, 1, 60, 1, unit="months"), Opt("dip", "Or waiting for a fall of", 0.1, 0.02, 0.5, 0.01, kind="share"), Opt("wait", "At most", 24, 1, 60, 1, unit="months")))
def spread(c: Ctx, o: dict) -> Answer:
    """Every day of the past as the day the money arrives. What is not yet invested earns cash."""
    a, t = Answer(), test(c)
    v, k = (np.r_[1.0, np.cumprod(1 + x)] for x in (main(c).returns, t.cash))
    length = int(o["years"]) * YEAR
    n = len(v) - length
    if n < 60:
        raise ValueError(f"The past here is too short to judge after {int(o['years'])} years")
    start = np.arange(n)
    path = v[start[:, None] + np.arange(0, length + 1, 5)]
    lump = v[start + length] / v[start]
    deep = lambda w: float(np.median(np.maximum(1 - w.min(axis=1), 0)))
    rows = [("All at once", lump, deep(path / v[start][:, None]))]
    for m in sorted({3, 6, 12, 24, int(o["own"])}):
        if m * 21 >= length:
            continue
        at = np.arange(m) * 21
        got = np.mean([k[start + d] / k[start] * v[start + length] / v[start + d] for d in at], axis=0)
        days = np.arange(0, length + 1, 5)
        worth = np.zeros((n, len(days)))
        for d in at:
            grown = k[start + d] / k[start]
            worth += np.where(days[None] < d, k[start[:, None] + np.minimum(days, d)] / k[start][:, None], grown[:, None] * v[start[:, None] + np.maximum(days, d)] / v[start + d][:, None]) / m
        rows.append((f"Over {m} month{'s' if m > 1 else ''}", got, deep(worth)))
    wait = min(int(o["wait"]) * 21, length - 1)
    got, days = _dips(v, k, o["dip"], wait, length)
    rows.append((f"Waiting for a fall of {o['dip']:.0%}", got, None))
    for name, x, fall in rows:
        won = x > lump
        a.tables.setdefault("bt_spread", []).append({"way": name, "middle": float(np.median(x) - 1), "low": float(np.quantile(x, 0.05) - 1), "worst": float(x.min() - 1), "wins": None if name == "All at once" else float(won.mean()), "behind": None if name == "All at once" or won.all() else float(np.median((lump - x)[~won])), "fall": fall})
    a.detail = {"years": int(o["years"]), "starts": n, "apart": max(1, int(n / length)), "waited": float(np.median(days) / 21), "never": float((days >= wait).mean()), "best": max(a.tables["bt_spread"], key=lambda r: r["middle"])["way"], "from": str(t.dates[0].date())}
    return a


@njit(cache=True, nogil=True)
def _into(r, target, when, amount, start, how, one, order, cost):
    """Holdings never sold to rebalance: only money coming in or going out moves them. `how`: 0 in the shares of the targets, 1 to what is furthest from its target, 2 one name, 3 a list in order."""
    n, k = r.shape
    h = target * start
    value, off = np.empty(n), np.empty(n)
    for i in range(n):
        for j in range(k):
            h[j] *= 1 + r[i, j]
        if when[i] and amount[i] != 0:
            m = amount[i]
            total = h.sum()
            if m < 0:
                m = -min(-m, total)
            size = abs(m) * (1 - cost) if m > 0 else abs(m)
            sign = 1.0 if m > 0 else -1.0
            if how == 0:
                if sign > 0:
                    h += target / target.sum() * size
                elif total > 0:
                    h -= h / total * size
            elif how == 1:
                left = size
                for _ in range(k):
                    whole = h.sum() + sign * left
                    gap = sign * (target * whole - h)
                    room = 0.0
                    for j in range(k):
                        room += max(gap[j], 0.0)
                    if room <= 1e-12 or left <= 1e-12:
                        break
                    part = min(left / room, 1.0)
                    for j in range(k):
                        h[j] += sign * max(gap[j], 0.0) * part
                    left -= room * part
                if left > 1e-12:
                    h += sign * left * target
            elif sign > 0:
                h[one if how == 2 else order[0]] += size
            else:
                left = size
                for q in range(k):
                    j = one if how == 2 and q == 0 else order[q]
                    take = min(left, h[j])
                    h[j] -= take
                    left -= take
                    if left <= 1e-12:
                        break
        total = h.sum()
        value[i] = total
        off[i] = np.abs(h / total - target).sum() / 2 if total > 1e-9 else 0.0
    return value, off, h


@card("backtest", "into", {"bt_into": out("Where new money goes", "pfInto", way=("Way", TEXT, "group"), end=("At the end", MONEY, "value"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), fall=("Worst fall", PCT, "value"), off=("Off target, on average", PCT, "value"), last=("Largest at the end", TEXT, "group"))},
      (Opt("start", "Start with", 100_000, 0, 1e9, 1000, unit="$"), Opt("monthly", "In each month, or out below zero", 1000, -1e7, 1e7, 100, unit="$"), Opt("one", "One name", "", kind="text"), Opt("order", "Your order", "", kind="text")))
def into(c: Ctx, o: dict) -> Answer:
    """No holding is sold to rebalance here, so the money alone keeps the mix, or lets it go."""
    a, t = Answer(), test(c)
    if t.walk is not None or len(t.targets) > 1 or (t.targets < 0).any():
        raise ValueError("Choose fixed weights without shorts, held once they all trade")
    if not o["monthly"]:
        raise ValueError("Say how much comes in or goes out each month")
    w = t.targets[0] / t.targets[0].sum()
    names = {n.upper(): j for j, n in enumerate(t.book.names)}
    find = lambda text: [names[x] for x in text.upper().replace(",", " ").split() if x in names]
    one = (find(o["one"]) or [int(np.argmax(w))])[0]
    order = list(dict.fromkeys([*find(o["order"]), *np.argsort(-w)]))
    when = calendar(t.dates, "month")
    amount = np.where(when, float(o["monthly"]), 0.0)
    start = max(o["start"], 1.0)
    for k, name in enumerate(("In the shares of the targets", "To what is furthest from its target", f"{'All into' if o['monthly'] > 0 else 'First from'} {t.book.names[one]}", "In your order")):
        if k == 3 and not o["order"].strip():
            continue
        value, off, h = _into(np.ascontiguousarray(t.r), w, when, amount, start, k, one, np.array(order, dtype=np.int64), t.rules.cost)
        before = np.r_[start, value[:-1]]
        made = np.where(before > 1e-9, (value - np.where(when, amount, 0)) / np.maximum(before, 1e-9) - 1, 0.0)
        s = compare.summary(made, t.cash)
        a.tables.setdefault("bt_into", []).append({"way": name, "end": float(value[-1]), "yearly": s["yearly"], "volatility": s["volatility"], "fall": s["fall"], "off": float(off.mean()), "last": f"{t.book.names[int(np.argmax(h))]} {h.max() / max(h.sum(), 1e-9):.0%}"})
    a.detail = {"paid": float(start + amount.sum()), "monthly": o["monthly"], "from": str(t.dates[0].date())}
    return a


@card("backtest", "beats", {"bt_beats": out("Chance that it wins", "pfBeats", years=("Years", COUNT, "x"), chance=("Chance it is ahead", PCT, "value"), low=("1 in 20 worse", PCT, "low"), middle=("Middle lead a year", PCT, "value"), high=("1 in 20 better", PCT, "high"))},
      (Opt("other", "Against", "benchmark", kind="text"), Opt("paths", "Futures", 5000, 500, 20000, 500), Opt("block", "Days kept together", 63, 1, 252, 1, unit="days"), Opt("shrink", "Doubt about the past lead", 0.5, 0, 1, 0.05, kind="share")))
def beats(c: Ctx, o: dict) -> Answer:
    """Both are drawn on the same days, so what they share cancels out. `shrink` takes away that part of the lead the past showed, because a past lead is mostly luck."""
    a, t = Answer(), test(c)
    mine = main(c).returns
    if o["other"] == "equal":
        name, theirs = "equal weight", equal(c).returns
    elif o["other"][:2] == "p:" or o["other"] in {q["id"] for q in store.listing()}:
        other = Test(c, panel.book(o["other"].removeprefix("p:")))
        line = pd.Series(other.run().returns, index=other.dates).reindex(t.dates)
        if line.notna().mean() < 0.98:
            raise ValueError(f"{other.book.doc.name} does not cover the same days")
        name, theirs = other.book.doc.name, line.fillna(0).to_numpy()
    else:
        name, theirs = c.benchmark_name, t.bench
    gap = np.log1p(mine) - np.log1p(theirs)
    gap = gap - gap.mean() * o["shrink"]
    n, paths = len(gap), int(o["paths"])
    longest, block = 20 * YEAR, int(o["block"])
    rng = np.random.default_rng(23)
    many = -(-longest // block)
    first = rng.integers(0, n, (paths, many))
    total = np.r_[0.0, np.cumsum(np.r_[gap, gap])]
    each = total[first + block] - total[first] if block <= n else None
    if each is None:
        raise ValueError("The past is shorter than the days kept together")
    run = np.cumsum(each, axis=1)
    for y in (1, 2, 3, 5, 7, 10, 15, 20):
        at = max(1, round(y * YEAR / block)) - 1
        lead = run[:, at]
        yearly = np.expm1(lead / y)
        a.tables.setdefault("bt_beats", []).append({"years": y, "chance": float((lead > 0).mean()), "low": float(np.quantile(yearly, 0.05)), "middle": float(np.median(yearly)), "high": float(np.quantile(yearly, 0.95))})
    sure = next((r["years"] for r in a.tables["bt_beats"] if max(r["chance"], 1 - r["chance"]) >= 0.9), None)
    a.detail = {"name": name, "ten": a.tables["bt_beats"][5]["chance"], "sure": sure, "past": float(np.expm1((np.log1p(mine) - np.log1p(theirs)).mean() * YEAR)), "others": [["benchmark", c.benchmark_name], ["equal", "Equal weight"], *([q["id"], q["name"]] for q in store.listing() if q["id"] != c.book.id.partition("@")[0] and q["holdings"])]}
    return a


@card("backtest", "contest", {"bt_contest": out("Your portfolios ranked", "pfContest", place=("Place", COUNT, "group"), name=("Portfolio", TEXT, "group"), after=("After tax and costs, a year", PCT, "value"), **_S, turnover=("Traded a year", PCT, "value"))},
      (Opt("by", "Ranked by", "after", kind="choice", choices=(("after", "After tax"), ("sharpe", "Sharpe"), ("yearly", "Before tax"), ("fall", "Worst fall"))), Opt("which", "Portfolios", "", kind="text"), Opt("short", "Tax on gains within a year", 0.3, 0, 0.6, 0.01, kind="share"), Opt("long", "Tax on older gains", 0.15, 0, 0.6, 0.01, kind="share")))
def contest(c: Ctx, o: dict) -> Answer:
    """Up to ten over the days they all share, by the rules of this page, all sold and taxed at the end."""
    a = Answer()
    ids = [x for x in o["which"].replace(",", " ").split() if x]
    listed = [q for q in store.listing() if q["holdings"]]
    here = c.book.id.partition("@")[0]
    chosen = [q["id"] for q in listed if q["id"] in ids or q["id"] == here] if ids else [here, *(q["id"] for q in listed if q["id"] != here)][:10]
    runs: dict[str, Test] = {}
    left = []
    for pid in chosen[:10]:
        try:
            runs[pid] = Test(c, panel.book(pid))
        except (ValueError, KeyError) as e:
            left.append(f"{next((q['name'] for q in listed if q['id'] == pid), pid)}: {e.args[0] if e.args else 'cannot run'}")
    if len(runs) < 2:
        raise ValueError("Save another portfolio to rank it against this one" if not left else "; ".join(left))
    days = None
    for t in runs.values():
        days = t.dates if days is None else days.intersection(t.dates)
    if len(days) < 60:
        raise ValueError("These portfolios share less than 60 days")
    for pid, t in runs.items():
        lo, hi = t.dates.searchsorted(days[0]), t.dates.searchsorted(days[-1], side="right")
        t.r, t.which, t.dates, t.cash, t.bench = t.r[lo:hi], t.which[lo:hi], t.dates[lo:hi], t.cash[lo:hi], t.bench[lo:hi]
        plain, taxed = t.run(), t.run(replace(t.rules, tax_short=o["short"], tax_long=o["long"]))
        years = len(t.dates) / YEAR
        end = max(taxed.value[-1] - taxed.owed, 1e-9) / taxed.value[0]
        a.tables.setdefault("bt_contest", []).append({"id": pid, "name": t.book.doc.name, "after": float(end ** (1 / years) - 1), "here": pid == here, **{k: v for k, v in t.stats(plain).items() if k in (*_S, "turnover")}})
    rows = a.tables["bt_contest"]
    rows.sort(key=lambda r: -(r[o["by"]] if r[o["by"]] is not None else -9))
    for i, r in enumerate(rows):
        r["place"] = i + 1
    a.detail = {"from": str(days[0].date()), "to": str(days[-1].date()), "years": len(days) / YEAR, "left": left, "winner": rows[0]["name"], "by": o["by"], "choices": [[q["id"], q["name"]] for q in listed], "chosen": list(runs)}
    return a


def streams(text: str, dates: pd.DatetimeIndex) -> list[dict]:
    """Money in and out as the reader wrote it: how much, whether a sum or a share of the value a year, from when to when, how often, growing or not."""
    try:
        rows = json.loads(text) if text.strip() else []
        got = [{"amount": float(q.get("amount") or 0), "share": q.get("kind") == "share", "every": q.get("every") if q.get("every") in ("month", "quarter", "year", "once") else "month", "grows": float(q.get("grows") or 0), "from": pd.Timestamp(q["from"]) if q.get("from") else dates[0], "to": pd.Timestamp(q["to"]) if q.get("to") else dates[-1]} for q in rows]
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Could not read the streams of money") from None
    if len(got) > 12:
        raise ValueError("At most twelve streams")
    return got


def flow(some: list[dict], dates: pd.DatetimeIndex, value: np.ndarray | None = None) -> np.ndarray:
    """What comes in (+) or goes out (-) on each day. A share needs the value it is a share of."""
    out_ = np.zeros(len(dates))
    for q in some:
        on = (dates >= q["from"]) & (dates <= q["to"])
        if q["every"] == "once":
            when = np.zeros(len(dates), bool)
            if on.any():
                when[int(np.argmax(on))] = True
        else:
            when = calendar(dates, q["every"]) & on
        years = np.maximum((dates - q["from"]).days.to_numpy() // 365, 0)
        if q["share"]:
            per = {"month": 12, "quarter": 4, "year": 1, "once": 1}[q["every"]]
            out_ += np.where(when, q["amount"] / 100 / per * (value if value is not None else 0.0), 0.0)
        else:
            out_ += np.where(when, q["amount"] * (1 + q["grows"]) ** years, 0.0)
    return out_

