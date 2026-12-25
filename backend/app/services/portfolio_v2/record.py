"""The record of trades kept right: what is wrong in it with a way to mend each, and what companies and brokers do to shares after they are bought."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from .core import importer, ledger, panel, store
from .core.store import Portfolio, Trade

FAR = 0.2  # a price this far from the day's is worth a look


def _id() -> str:
    return uuid.uuid4().hex[:16]


def _name(doc: Portfolio) -> None:
    """Every row can be told from the others, a row without a name by its place."""
    for i, t in enumerate(doc.trades):
        t.id = t.id or f"row {i}"


def problems(pid: str) -> list[dict[str, Any]]:
    """What does not add up in the trades, the most serious first. `fix` is what `mend` takes to put it right; without one, the reader has to look."""
    doc = Portfolio(**store.get(pid))
    if not doc.trades:
        return []
    out: list[dict[str, Any]] = []

    def add(rank: int, what: str, why: str, fix: dict[str, Any] | None = None, say: str = "", ids: list[str] | None = None) -> None:
        out.append({"rank": rank, "what": what, "why": why, "fix": fix, "say": say, "trades": ids or []})

    _name(doc)
    name = lambda r: panel.label(r)
    same = Counter((t.date, t.kind, t.ref, round(t.shares, 6), round(t.price, 6), round(t.amount, 2), t.account) for t in doc.trades)
    for key, n in same.items():
        if n > 1:
            ids = [t.id for t in doc.trades if (t.date, t.kind, t.ref, round(t.shares, 6), round(t.price, 6), round(t.amount, 2), t.account) == key]
            add(1, f"{n} rows are the same", f"{key[0]}, {key[1]} {f'{key[3]:g} {name(key[2])}' if key[2] else f'${key[5]:,.0f}'}", {"do": "remove", "ids": ids[1:]}, "Keep one", ids)
    refs = list(dict.fromkeys(t.ref for t in doc.trades if t.ref))
    p = panel.prices(refs) if refs else pd.DataFrame()
    today = p.index[-1].date() if len(p) else date.today()
    have: dict[tuple[str, str], float] = {}
    for t in sorted(doc.trades, key=lambda t: (t.date, t.kind == "sell")):
        if t.date > today + timedelta(days=5):
            add(0, f"A trade is dated {t.date}", f"{t.kind} {name(t.ref)}, after the last day with prices", None, ids=[t.id])
        if t.kind in ("buy", "sell", "open") and t.ref:
            key, n = (t.ref, t.account), t.shares * t.split
            if t.kind == "sell":
                short = n - have.get(key, 0.0)
                if short > 1e-6 * max(n, 1):
                    add(0, f"More {name(t.ref)} is sold than was held", f"{t.date}: {n:g} sold, {max(have.get(key, 0.0), 0):g} held{f' in {t.account}' if t.account else ''}", {"do": "open", "ref": t.ref, "account": t.account, "shares": short, "date": str(t.date)}, f"Add {short:g} held before", [t.id])
                    have[key] = have.get(key, 0.0) + short
            have[key] = have.get(key, 0.0) + (n if t.kind != "sell" else -n)
            line = p[t.ref]
            i = int(line.index.searchsorted(pd.Timestamp(t.date)))
            first = line.first_valid_index()
            if first is not None and pd.Timestamp(t.date) < first - pd.Timedelta(days=5):
                add(3, f"{name(t.ref)} has no prices when it was bought", f"Bought {t.date}, prices from {first.date()}. Its value before then is not known", None, ids=[t.id])
            elif i < len(line) and np.isfinite(line.iloc[i]) and t.price > 0:
                years = (line.index[-1] - pd.Timestamp(t.date)).days / 365.25
                ratio, close = t.price / t.split, float(line.iloc[i])
                hint = importer.split_hint(t.price, close, years)
                if abs(hint / t.split - 1) > 0.01 and hint != 1.0:
                    add(1, f"{name(t.ref)} has split since {t.date}", f"Paid {t.price:.2f}, which is {close:.2f} in today's shares: about {hint:g} now for each then", {"do": "split", "ids": [t.id], "ratio": hint}, f"Count {hint:g} for each", [t.id])
                elif ratio < close * (1 - FAR) or ratio > close * np.exp(0.045 * years) * (1 + FAR):
                    add(2, f"The price of {name(t.ref)} on {t.date} is far from the market's", f"{t.price:.2f} against about {close:.2f}", {"do": "price", "ids": [t.id], "price": round(close * t.split, 4)}, "Use the market's", [t.id])
            if i < len(line) and line.index[min(i, len(line) - 1)].date() != t.date and t.date.weekday() >= 5:
                add(4, f"{t.date} is a weekend", f"{t.kind} {name(t.ref)}", {"do": "date", "ids": [t.id], "date": str(line.index[i].date())}, f"Move to {line.index[i].date()}", [t.id])
    if any(t.kind == "deposit" for t in doc.trades) and refs:
        got = ledger.replay(doc.trades, p)
        need = np.flatnonzero((got.flows > 0.005) & ~np.isin(got.dates, pd.DatetimeIndex([pd.Timestamp(t.date) for t in doc.trades if t.kind in ("deposit", "open")])))
        if len(need):
            total, k = float(got.flows[need].sum()), int(need[0])
            add(2, "Cash falls below zero", f"First on {got.dates[k].date()}, by ${got.flows[k]:,.0f}. In all ${total:,.0f} must have come in without being recorded", {"do": "deposits", "rows": [[str(got.dates[j].date()), round(float(got.flows[j]), 2)] for j in need]}, "Record it as money put in")
    held = {(h.ref, h.account): h.shares or 0.0 for h in doc.holdings if h.shares is not None}
    for key in {**held, **have}:
        a, b = held.get(key, 0.0), have.get(key, 0.0)
        if abs(a - b) > 1e-6 * max(abs(a), abs(b), 1) and abs(a - b) > 1e-6:
            add(2, f"The trades leave {b:g} {name(key[0])}, and you hold {a:g}", key[1] or "The holdings were changed without a trade", {"do": "holdings"}, "Trust the trades")
    return sorted(out, key=lambda q: q["rank"])


def mend(pid: str, fix: dict[str, Any]) -> dict[str, Any]:
    from .service import from_trades

    doc = Portfolio(**store.get(pid))
    ids, do = set(fix.get("ids") or []), fix.get("do")
    _name(doc)
    mine = [t for t in doc.trades if t.id in ids]
    if do in ("remove", "split", "price", "date") and not mine:
        raise ValueError("That trade is not there any more")
    if do == "remove":
        doc.trades = [t for t in doc.trades if t.id not in ids]
    elif do == "split":
        for t in mine:
            t.split = float(fix["ratio"])
    elif do == "price":
        for t in mine:
            t.price = float(fix["price"])
            t.amount = t.price * t.shares
    elif do == "date":
        for t in mine:
            t.date = date.fromisoformat(fix["date"])
    elif do == "open":
        day = date.fromisoformat(fix["date"])
        first = min([t.date for t in doc.trades if t.ref == fix["ref"]] + [day])
        line = panel.prices([fix["ref"]])[fix["ref"]].ffill().bfill()
        price = float(line.iloc[min(int(line.index.searchsorted(pd.Timestamp(first))), len(line) - 1)])
        doc.trades.append(Trade(id=_id(), date=first, kind="open", ref=fix["ref"], account=fix.get("account", ""), shares=float(fix["shares"]), price=price, amount=price * float(fix["shares"])))
    elif do == "deposits":
        doc.trades += [Trade(id=_id(), date=date.fromisoformat(d), kind="deposit", amount=float(x)) for d, x in fix["rows"]]
    elif do != "holdings":
        raise ValueError("That is not a way to mend a record")
    return store.save(pid, from_trades(doc))


ACTIONS = ("split", "merge", "spin", "move")


def happened(pid: str, kind: str, ref: str, day: date, *, ratio: float = 1.0, into: str = "", cash: float = 0.0, part: float = 0.0, account: str = "", to: str = "", shares: float = 0.0) -> dict[str, Any]:
    """What was done to shares already held, with their cost and the day they were bought kept.

    split: `ratio` shares for each. merge: each becomes `ratio` of `into` and `cash`. spin: `ratio` of `into` for each, taking `part` of the cost with it. move: `shares` (0 for all) from `account` to `to`."""
    from .service import from_trades

    doc = Portfolio(**store.get(pid))
    if not doc.trades:
        raise ValueError("This needs a record of trades")
    if kind not in ACTIONS:
        raise ValueError(f"It is one of {', '.join(ACTIONS)}")
    before = [t for t in doc.trades if t.ref == ref and t.date <= day and t.kind in ("buy", "sell", "open")]
    if not before:
        raise ValueError(f"No {panel.label(ref)} was held by {day}")
    if kind in ("split", "merge", "spin") and not ratio > 0:
        raise ValueError("Give how many shares there are now for each one then")
    if kind in ("merge", "spin") and into not in panel.known():
        raise ValueError(f"No prices for {into or 'the new company'}")
    lots = ledger.replay([t for t in doc.trades if t.date <= day], panel.prices(list(dict.fromkeys(t.ref for t in doc.trades if t.ref)))).open_lots
    held = [x for x in lots if x.ref == ref]
    count = sum(x.shares for x in held)
    if kind == "split":
        for t in before:
            t.split *= ratio
    elif kind == "merge":
        for t in before:
            t.ref, t.split = into, t.split * ratio
        if cash > 0 and count > 0:
            doc.trades.append(Trade(id=_id(), date=day, kind="dividend", ref=into, amount=round(cash * count, 2)))
    elif kind == "spin":
        if not 0 <= part < 1:
            raise ValueError("The part of the cost that goes with the new company is from 0 to 100%")
        line = panel.prices([into])[into].ffill().bfill()
        price = float(line.iloc[min(int(line.index.searchsorted(pd.Timestamp(day))), len(line) - 1)])
        for x in held:
            n = x.shares * ratio
            doc.trades.append(Trade(id=_id(), date=day, kind="open", ref=into, account=x.account, shares=n, price=price, amount=n * price, cost=x.cost * part / ratio, since=x.bought.date()))
        for t in before:
            if t.kind in ("buy", "open"):
                paid = t.cost if t.cost is not None else t.price + (t.fee / t.shares if t.shares else 0)
                t.cost = paid * (1 - part)
    else:
        mine = sum(x.shares for x in held if x.account == account)
        if mine <= 0:
            raise ValueError(f"No {panel.label(ref)} is in {account or 'that account'}")
        if to == account:
            raise ValueError("Give another account to move them to")
        share = min(shares / mine, 1.0) if shares else 1.0
        rest: list[Trade] = []
        for t in [t for t in before if t.account == account]:
            if share < 1:
                rest.append(t.model_copy(update={"id": _id(), "shares": t.shares * (1 - share), "amount": t.amount * (1 - share), "fee": t.fee * (1 - share)}))
                t.shares, t.amount, t.fee = t.shares * share, t.amount * share, t.fee * share
            t.account = to
        doc.trades += rest
    doc.trades.sort(key=lambda t: t.date)
    return store.save(pid, from_trades(doc))
