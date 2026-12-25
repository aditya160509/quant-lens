"""A portfolio with its trades replayed: what it held each day, what came in and went out, and what each holding made.

Prices here are adjusted for splits and dividends, so a past price is lower than the one paid. The price of the day is taken from the trades themselves: the ratio of paid to adjusted, falling to 1 today as dividends are paid. The part of a day's return that ratio gives up is the dividend."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .store import Trade

OUTSIDE = {"deposit": 1.0, "withdraw": -1.0}


@dataclass
class Lot:
    ref: str
    account: str
    bought: pd.Timestamp
    shares: float
    cost: float  # for each share, fees included
    sold: pd.Timestamp | None = None
    price: float | None = None  # received for each share, or today's


@dataclass
class Replay:
    dates: pd.DatetimeIndex
    refs: list[str]
    value: np.ndarray  # after each day, cash included
    cash: np.ndarray
    flows: np.ndarray  # money the reader put in (+) or took out (-) that day
    returns: np.ndarray  # the portfolio's own, flows taken away
    base: np.ndarray  # the money each day's return is measured on
    holdings: np.ndarray  # days by refs, money
    profit: np.ndarray  # days by refs, money: price and dividends
    dividends: np.ndarray  # days by refs, money
    fees: np.ndarray
    taxes: np.ndarray
    shares: np.ndarray  # today
    moves: np.ndarray  # days by refs: each holding's return as this record counts it, with its dividends
    interest: np.ndarray  # on cash, as a return
    open_lots: list[Lot] = field(default_factory=list)
    closed_lots: list[Lot] = field(default_factory=list)
    short_sold: list[str] = field(default_factory=list)  # sold more than was held
    own_cash: bool = False  # deposits were recorded, so cash is tracked
    own_dividends: bool = False


def _ratio(paid: np.ndarray, at: np.ndarray, days: int) -> np.ndarray:
    """Paid over adjusted price for every day: never rising, 1 on the last day, straight lines between the trades."""
    order = np.argsort(at, kind="stable")
    blocks: list[list[float]] = []
    for i in order:
        blocks.append([max(paid[i], 1.0), 1.0])
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            v, n = blocks.pop()
            blocks[-1] = [(blocks[-1][0] * blocks[-1][1] + v * n) / (blocks[-1][1] + n), blocks[-1][1] + n]
    level = np.concatenate([np.full(int(n), v) for v, n in blocks])
    x, first = np.unique(at[order], return_index=True)
    y = level[first]
    if x[-1] < days - 1:
        x, y = np.r_[x, days - 1], np.r_[y, 1.0]
    return np.exp(np.interp(np.arange(days), x, np.log(y)))


def replay(trades: list[Trade], prices: pd.DataFrame) -> Replay:
    """`prices` are total-return prices with a column for every ref traded. The first day is the day before the first trade."""
    if not trades:
        raise ValueError("There are no trades")
    trades = sorted(trades, key=lambda t: (t.date, t.kind == "sell"))
    first = max(int(prices.index.searchsorted(pd.Timestamp(trades[0].date))) - 1, 0)
    p = prices.iloc[first:].ffill()
    days, refs = p.index, list(p.columns)
    n, col = len(days), {r: i for i, r in enumerate(refs)}
    adj = p.to_numpy(float)
    own_cash = any(t.kind == "deposit" for t in trades)
    own_dividends = any(t.kind == "dividend" for t in trades)

    when = np.minimum(days.searchsorted(pd.DatetimeIndex([pd.Timestamp(t.date) for t in trades])), n - 1)
    ratio = np.ones((n, len(refs)))
    for r, j in col.items():
        mine = [(k, t) for k, t in zip(when, trades) if t.ref == r and t.kind in ("buy", "sell", "open") and t.price > 0]
        if mine:
            at = np.array([k for k, _ in mine])
            paid = np.array([t.price / t.split for _, t in mine]) / adj[at, j]
            ratio[:, j] = _ratio(paid[np.isfinite(paid)], at[np.isfinite(paid)], n) if np.isfinite(paid).any() else 1.0
    real = adj * ratio  # the price of the day, in today's shares

    units = np.zeros((n, len(refs)))
    spent = np.zeros((n, len(refs)))  # money put into each holding that day
    moved, outside, fees, taxes, income = (np.zeros(n) for _ in range(5))
    recorded = np.zeros((n, len(refs)))
    open_lots: list[Lot] = []
    closed: list[Lot] = []
    short: list[str] = []
    for k, t in zip(when, trades):
        j = col.get(t.ref)
        shares, price = t.shares * t.split, t.price / t.split
        if t.kind in ("buy", "open") and j is not None:
            units[k, j] += shares
            spent[k, j] += shares * price
            open_lots.append(Lot(t.ref, t.account, pd.Timestamp(t.since or t.date), shares, price + (t.fee / shares if shares else 0) if t.cost is None else t.cost / t.split))
            if t.kind == "open":
                outside[k] += shares * price
                moved[k] += shares * price  # these shares arrive without cash
            moved[k] -= shares * price + t.fee
        elif t.kind == "sell" and j is not None:
            left = shares
            mine = [x for x in open_lots if x.ref == t.ref and x.account == t.account and x.shares > 1e-9] or [x for x in open_lots if x.ref == t.ref and x.shares > 1e-9]
            for x in mine:
                take = min(left, x.shares)
                closed.append(Lot(x.ref, x.account, x.bought, take, x.cost, pd.Timestamp(t.date), price - (t.fee / shares if shares else 0)))
                x.shares -= take
                left -= take
                if left <= 1e-9:
                    break
            if left > 1e-6 * max(shares, 1):
                short.append(t.ref)
                shares -= left
            units[k, j] -= shares
            spent[k, j] -= shares * price
            moved[k] += shares * price - t.fee
        elif t.kind == "dividend":
            if j is not None:
                recorded[k, j] += t.amount
            else:
                income[k] += t.amount
            moved[k] += t.amount
        elif t.kind == "interest":
            income[k] += t.amount
            moved[k] += t.amount
        elif t.kind in ("fee", "tax"):
            (fees if t.kind == "fee" else taxes)[k] += t.amount
            moved[k] -= t.amount
        elif t.kind in OUTSIDE:
            outside[k] += OUTSIDE[t.kind] * t.amount
            moved[k] += OUTSIDE[t.kind] * t.amount
        fees[k] += t.fee if t.kind in ("buy", "sell") else 0
    held = np.cumsum(units, axis=0)
    held[np.abs(held) < 1e-9] = 0
    worth = held * np.nan_to_num(real)
    before = np.vstack([np.zeros(len(refs)), worth[:-1]])
    growth = np.nan_to_num(np.vstack([np.zeros(len(refs)), adj[1:] / adj[:-1] - 1]))
    price_only = np.nan_to_num(np.vstack([np.zeros(len(refs)), real[1:] / real[:-1] - 1]))
    dividends = recorded if own_dividends else before * (growth - price_only)
    # trades are at their own price, the day is valued at the close
    profit = worth - before - spent + dividends
    if not own_dividends:
        moved = moved + dividends.sum(axis=1)
    if own_cash:
        cash = np.cumsum(moved)
        dip = np.minimum(np.minimum.accumulate(cash), 0)  # money that must have come in without being recorded
        extra = -np.diff(np.r_[0.0, dip])
        cash = cash - dip
        flows = outside + extra
    else:  # every purchase was paid from outside and everything received was taken out
        cash = np.zeros(n)
        flows = outside - moved
    value = worth.sum(axis=1) + cash
    made = profit.sum(axis=1) + income - fees - taxes
    base = np.r_[0.0, value[:-1]]
    # money that comes in counts from the start of the day when there was nothing before it
    start = np.where(base > 1e-9, base + np.where(base < np.abs(flows), np.maximum(flows, 0), 0), np.maximum(flows, 0))
    returns = np.where(start > 1e-9, made / np.maximum(start, 1e-9), 0.0)
    last = {r: float(real[-1, j]) for r, j in col.items()}
    moves = price_only + np.divide(recorded, before, out=np.zeros_like(before), where=before > 1e-9) if own_dividends else growth
    kept = np.r_[0.0, cash[:-1]]
    interest = np.divide(income, kept, out=np.zeros(n), where=kept > 1e-9)
    left = [x for x in open_lots if x.shares > 1e-9]
    for x in left:
        x.price = last[x.ref]
    return Replay(days, refs, value, cash, flows, returns, start, worth, profit, dividends, fees, taxes, held[-1], moves, interest, left, closed, sorted(set(short)), own_cash, own_dividends)


def money_weighted(flows: np.ndarray, end: float, days: np.ndarray) -> float | None:
    """The yearly rate at which the money put in would have grown to `end` (XIRR). `days` are calendar days from the first."""
    if end <= 0 or not (flows > 0).any():
        return None
    t = (days[-1] - days) / 365.25
    if t[np.flatnonzero(flows)[0]] < 1 / 12:
        return None

    def gap(rate: float) -> float:
        return float(np.sum(flows * (1 + rate) ** t) - end)

    lo, hi = -0.9999, 10.0
    if gap(lo) > 0 or gap(hi) < 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if gap(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def same_flows(flows: np.ndarray, returns: np.ndarray) -> np.ndarray:
    """The value each day of the same money, put into something else on the same days."""
    growth = np.cumprod(1 + returns)
    return growth * np.cumsum(flows / growth)
