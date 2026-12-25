"""A mix run through time: holdings drift, a rule says when to trade back, and trades, fees, borrowing and tax are paid as they fall due.

Order of a day: holdings earn the day's return, money comes in or goes out, orders decided `lag` closes ago fill at this close, then the rules look at the new weights. So nothing trades on a price it could not have seen."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from numba import njit

EVERY = {"never": "Never", "day": "Every day", "week": "Every week", "month": "Every month", "quarter": "Every quarter", "half": "Twice a year", "year": "Every year"}
LOTS = {"fifo": "Oldest first", "highest": "Highest cost first", "least_tax": "Least tax first"}
_DAYS = {"day": 1, "week": 5, "month": 21, "quarter": 63, "half": 126, "year": 252}
_MAX_LOTS = 300


@dataclass(frozen=True)
class Rules:
    every: str = "quarter"
    band: float = 0.0  # trade when a weight is this far from its target; 0 is off
    relative: bool = False  # the band is a share of the target, not points
    to_edge: bool = False  # trade back to the edge of the band, not to the target
    lag: int = 1
    cost: float = 0.0005  # share of the money traded
    borrow: float = 0.015  # a year, above the cash rate
    short_fee: float = 0.003  # a year
    fee: float = 0.0  # a year, on everything
    tax_short: float = 0.0
    tax_long: float = 0.0
    lots: str = "highest"
    offset: int = 0  # days the calendar is moved by

    def __post_init__(self) -> None:
        if self.every not in EVERY:
            raise ValueError(f"Rebalancing is one of {', '.join(EVERY)}")
        if self.lots not in LOTS:
            raise ValueError(f"Lots are sold {', '.join(LOTS)}")


@dataclass
class Run:
    value: np.ndarray  # after each day, the start first
    returns: np.ndarray  # of the mix itself, money in and out taken away
    weights: np.ndarray  # after the day's trades
    profit: np.ndarray  # money each holding made that day
    traded: np.ndarray  # money bought plus sold
    cost: np.ndarray
    tax: np.ndarray
    fills: np.ndarray = field(repr=False)  # days on which the rule traded
    owed: float = 0.0  # tax due if everything were sold on the last day


def period_length(every: str) -> int:
    return _DAYS[every]


def calendar(dates: pd.DatetimeIndex, every: str, offset: int = 0) -> np.ndarray:
    """True on the last trading day of each period, moved later by `offset` days."""
    n = len(dates)
    if every == "never":
        return np.zeros(n, bool)
    if every == "day":
        return np.ones(n, bool)
    if every == "week":
        key = (dates.to_numpy().astype("datetime64[D]").astype(np.int64) + 3) // 7
    else:
        months = np.asarray(dates.year * 12 + dates.month - 1)
        key = months // {"month": 1, "quarter": 3, "half": 6, "year": 12}[every]
    ends = np.flatnonzero(np.r_[np.diff(key) != 0, False]) + offset
    out = np.zeros(n, bool)
    out[ends[ends < n]] = True
    return out


@njit(cache=True, nogil=True)
def _sell(units, cost, day, i, price, today, amount, method, rate_short, rate_long):
    """Sell `amount` of money of holding i from its lots. Returns the gain on lots held a year or less, and on older ones."""
    short, long_ = 0.0, 0.0
    left = amount / price
    m = units.shape[1]
    while left > 1e-12:
        pick, best = -1, np.inf
        for k in range(m):
            if units[i, k] <= 0:
                continue
            if method == 0:
                score = day[i, k]
            elif method == 1:
                score = -cost[i, k]
            else:
                rate = rate_long if today - day[i, k] > 365 else rate_short
                score = (price - cost[i, k]) * rate
            if score < best:
                best, pick = score, k
        if pick < 0:
            break
        take = min(left, units[i, pick])
        gain = take * (price - cost[i, pick])
        if today - day[i, pick] > 365:
            long_ += gain
        else:
            short += gain
        units[i, pick] -= take
        if units[i, pick] < 1e-12:
            units[i, pick] = 0.0
        left -= take
    return short, long_


@njit(cache=True, nogil=True)
def _buy(units, cost, day, i, price, today, amount):
    m = units.shape[1]
    free, old1, old2 = -1, -1, -1
    for k in range(m):
        if units[i, k] <= 0:
            free = k
            break
        if old1 < 0 or day[i, k] < day[i, old1]:
            old2, old1 = old1, k
        elif old2 < 0 or day[i, k] < day[i, old2]:
            old2 = k
    if free < 0:  # full: join the two oldest at their average cost
        total = units[i, old1] + units[i, old2]
        cost[i, old1] = (units[i, old1] * cost[i, old1] + units[i, old2] * cost[i, old2]) / total
        units[i, old1], day[i, old1] = total, day[i, old2]
        free = old2
    units[i, free], cost[i, free], day[i, free] = amount / price, price, today


@njit(cache=True, nogil=True)
def _tax_due(short, long_, rate_short, rate_long):
    """Tax on a year's net gains, and the losses left to carry on. Losses of one kind first meet gains of the other."""
    if short < 0 < long_:
        used = min(-short, long_)
        short, long_ = short + used, long_ - used
    elif long_ < 0 < short:
        used = min(-long_, short)
        short, long_ = short - used, long_ + used
    return max(short, 0) * rate_short + max(long_, 0) * rate_long, min(short, 0), min(long_, 0)


@njit(cache=True, nogil=True)
def _kernel(r, cash_rate, targets, which, scheduled, year_end, serial, flows, start, band, relative, to_edge, lag, cost, borrow, short_fee, fee, rate_short, rate_long, lots):
    days, n = r.shape
    value = np.empty(days + 1)
    returns = np.zeros(days)
    weights = np.zeros((days, n))
    profit = np.zeros((days, n))
    traded, paid, taxed = np.zeros(days), np.zeros(days), np.zeros(days)
    fills = np.zeros(days, np.bool_)
    taxes = rate_short > 0 or rate_long > 0
    size = _MAX_LOTS if taxes else 1
    units, lot_cost, lot_day = np.zeros((n, size)), np.zeros((n, size)), np.zeros((n, size))
    price = np.ones(n)
    gain_short, gain_long = 0.0, 0.0
    h, want, aim = np.zeros(n), np.zeros(n), np.zeros(n)
    cash = start
    value[0] = start
    due, full = -1, True  # the day an order fills, and whether it goes all the way to the target
    if which[0] >= 0:
        due = 0  # the first purchase is made at the start, before the first return
    for t in range(-1, days):
        flow, tax = 0.0, 0.0
        if t >= 0:
            before = value[t]
            for i in range(n):
                profit[t, i] = h[i] * r[t, i]
                h[i] += profit[t, i]
                price[i] *= 1 + r[t, i]
                if h[i] < 0:
                    cash += h[i] * short_fee / 252
            cash += cash * (cash_rate[t] if cash >= 0 else cash_rate[t] + borrow / 252)
            cash -= (h.sum() + cash) * fee / 252
            flow = flows[t]
            if taxes and year_end[t]:
                tax, gain_short, gain_long = _tax_due(gain_short, gain_long, rate_short, rate_long)
            cash += flow - tax
        now = h.sum() + cash
        k = which[max(t, 0)]
        fill = (t == -1 and due == 0) or (t >= 0 and due == t)
        spent = 0.0
        if now > 0 and k >= 0 and (fill or flow != 0 or tax != 0):
            target = targets[k]
            if fill and full:
                aim[:] = target
            elif fill:  # back to the edge of the band, the rest shared by the room each name has
                gap = 0.0
                for i in range(n):
                    width = band * abs(target[i]) if relative else band
                    w = h[i] / now
                    aim[i] = min(max(w, target[i] - width), target[i] + width)
                    gap += w - aim[i]
                room = 0.0
                for i in range(n):
                    width = band * abs(target[i]) if relative else band
                    room += (target[i] + width - aim[i]) if gap > 0 else (aim[i] - target[i] + width)
                if room > 0:
                    for i in range(n):
                        width = band * abs(target[i]) if relative else band
                        part = (target[i] + width - aim[i]) if gap > 0 else (aim[i] - target[i] + width)
                        aim[i] += gap * min(part / room, 1.0)
            after = now
            if fill:
                for _ in range(30):  # the cost comes out of what is being invested
                    spent = 0.0
                    for i in range(n):
                        spent += abs(aim[i] * after - h[i]) * cost
                    new = now - spent
                    if abs(new - after) < 1e-12 * now:
                        after = new
                        break
                    after = new
                for i in range(n):
                    want[i] = aim[i] * after
            else:  # new money goes to what is furthest below its target, money out comes from what is furthest above
                move = flow - tax
                total = 0.0
                for i in range(n):
                    d = target[i] * now - h[i]
                    want[i] = d if d * move > 0 else 0.0
                    total += want[i]
                scale = min(move * target.sum() / total, 1.0) if total != 0 else 0.0
                for i in range(n):
                    want[i] = h[i] + want[i] * scale
                    spent += abs(want[i] - h[i]) * cost
            for i in range(n):
                move = want[i] - h[i]
                if move == 0:
                    continue
                if t >= 0:
                    traded[t] += abs(move)
                if taxes:
                    today = serial[max(t, 0)]
                    if move < 0 and h[i] > 0:
                        a, b = _sell(units, lot_cost, lot_day, i, price[i], today, min(-move, h[i]), lots, rate_short, rate_long)
                        gain_short += a
                        gain_long += b
                    elif move > 0 and want[i] > 0:
                        _buy(units, lot_cost, lot_day, i, price[i], today, min(move, want[i]))
                cash -= move
                h[i] = want[i]
            cash -= spent
        end = h.sum() + cash
        if t < 0:
            value[0] = end
            due = -1
            continue
        paid[t], taxed[t], fills[t] = spent, tax, fill
        if end <= 0:
            value[t + 1 :] = 0.0
            returns[t] = -1.0
            break
        value[t + 1] = end
        returns[t] = (end - flow) / before - 1
        for i in range(n):
            weights[t, i] = h[i] / end
        k = which[t]
        if due <= t and k >= 0:
            go = scheduled[t] or (t > 0 and which[t - 1] != k)
            full = go or not to_edge
            if not go and band > 0:
                for i in range(n):
                    width = band * abs(targets[k, i]) if relative else band
                    if abs(weights[t, i] - targets[k, i]) > width + 1e-12:
                        go = True
                        break
            if go:
                due = t + lag if lag > 0 else t + 1
    owed = 0.0
    if taxes:
        for i in range(n):
            if h[i] > 0:
                a, b = _sell(units, lot_cost, lot_day, i, price[i], serial[-1], h[i], lots, rate_short, rate_long)
                gain_short += a
                gain_long += b
        owed = _tax_due(gain_short, gain_long, rate_short, rate_long)[0]
    return value, returns, weights, profit, traded, paid, taxed, fills, owed


def simulate(
    returns: np.ndarray,
    targets: np.ndarray,
    dates: pd.DatetimeIndex,
    rules: Rules | None = None,
    *,
    which: np.ndarray | None = None,
    cash: np.ndarray | None = None,
    flows: np.ndarray | None = None,
    start: float = 1.0,
) -> Run:
    """Run `targets` over `returns` (days by holdings). One row of targets is held throughout; with several, `which` names the row in force after each day, -1 for none."""
    rules = rules or Rules()
    r = np.ascontiguousarray(returns, dtype=np.float64)
    if not np.isfinite(r).all():
        raise ValueError("Every holding needs a return on every day")
    days = len(r)
    targets = np.ascontiguousarray(np.atleast_2d(targets), dtype=np.float64)
    which = np.zeros(days, np.int64) if which is None else np.asarray(which, np.int64)
    year = np.asarray(dates.year)
    out = _kernel(
        r, np.zeros(days) if cash is None else np.asarray(cash, float), targets, which, calendar(dates, rules.every, rules.offset),
        np.r_[np.diff(year) != 0, True], dates.to_numpy().astype("datetime64[D]").astype(np.int64).astype(float),
        np.zeros(days) if flows is None else np.asarray(flows, float), float(start), float(rules.band), rules.relative, rules.to_edge,
        max(int(rules.lag), 0), float(rules.cost), float(rules.borrow), float(rules.short_fee), float(rules.fee),
        float(rules.tax_short), float(rules.tax_long), list(LOTS).index(rules.lots),
    )
    return Run(*out)
