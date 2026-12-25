"""Ways from what is held to what is wanted: at once, over months, with new money only, or within a yearly limit on gains. Prices stand still, so what differs is only the tax, the time and how far the mix strays on the way."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, timedelta

import numpy as np

from .orders import Sale, sell_lots


@dataclass
class Route:
    name: str
    tax: float = 0.0
    cost: float = 0.0
    gains: float = 0.0
    months: int | None = None  # until it is there; None when it never is
    off: list[float] = field(default_factory=list)  # share of the money in the wrong place after each month
    stray: list[float] = field(default_factory=list)  # yearly volatility of the gap to the plan
    weights: list[np.ndarray] = field(default_factory=list)
    taxes: list[float] = field(default_factory=list)  # by year


def _due(short: float, long: float, rate_short: float, rate_long: float) -> tuple[float, float, float]:
    """(tax for a year, short and long losses carried on)."""
    if short < 0 < long or long < 0 < short:
        both = short + long
        short, long = (0.0, both) if (both > 0) == (long > 0) else (both, 0.0)
    return max(short, 0) * rate_short + max(long, 0) * rate_long, min(short, 0.0), min(long, 0.0)


def follow(
    name: str, lots: list[Sale], held: np.ndarray, cash: float, target: np.ndarray, refs: list[str], cov: np.ndarray, today: date, *,
    months: int, over: int = 1, money: float = 0.0, sell: bool = True, gains: float | None = None, near: float = 0.01,
    rate_short: float = 0.3, rate_long: float = 0.15, cost: float = 0.0005, method: str = "least_tax",
) -> Route:  # fmt: skip
    """One route, month by month. `held` is money in each ref; `over` spreads the sales; `gains` is the most that may be realised in a calendar year; `money` comes in each month."""
    out, h, idle = Route(name), held.astype(float).copy(), float(cash)
    left = [replace(x) for x in lots]
    short = long = 0.0
    year = today.year
    for m in range(months + 1):
        day = today + timedelta(days=round(m * 30.4375))
        if day.year != year:
            tax, short, long = _due(short, long, rate_short, rate_long)
            out.tax += tax
            idle -= tax
            out.taxes.append(tax)
            year = day.year
        if m:
            idle += money
        total = h.sum() + idle
        want = target * total
        extra = np.maximum(h - want, 0)
        if sell and extra.sum() > 0:
            part = 1.0 if m + 1 >= over else 1 / (over - m)
            for j in np.argsort(-extra):
                amount = extra[j] * part
                if amount < 1e-6 * total:
                    continue
                mine = [x for x in left if x.ref == refs[j]]
                if gains is not None:
                    amount = min(amount, _within(mine, amount, day, max(gains - max(short, 0) - max(long, 0), 0.0), rate_short, rate_long))
                    if amount < 1e-6 * total:
                        continue
                price = mine[0].price if mine else 1.0
                got = sell_lots(mine, {refs[j]: amount / price}, day, method, rate_short, rate_long)
                taken = sum(x.shares for x in got.sales) * price
                if mine and taken <= 0:
                    continue
                short, long = short + got.short, long + got.long
                out.gains += max(got.short, 0) + max(got.long, 0)
                _take(left, got.sales)
                h[j] -= amount
                idle += amount * (1 - cost)
                out.cost += amount * cost
        # what there is to spend goes to what is furthest below its share
        spend = idle - (1 - target.sum()) * (h.sum() + idle)
        lack = np.maximum(target * (h.sum() + idle) - h, 0)
        if spend > 0 and lack.sum() > 0:
            buy = lack * min(spend / lack.sum(), 1.0)
            h += buy * (1 - cost)
            idle -= buy.sum()
            out.cost += buy.sum() * cost
            for j in np.flatnonzero(buy > 0):  # bought today at today's price, so with no gain
                price = next((x.price for x in lots if x.ref == refs[j]), 1.0)
                left.append(Sale(refs[j], "", buy[j] * (1 - cost) / price, price, price, day))
        w = h / max(h.sum() + idle, 1e-9)
        gap = w - target
        out.weights.append(w)
        out.off.append(float(np.abs(gap).sum() / 2))
        out.stray.append(float(np.sqrt(max(gap @ cov @ gap, 0) * 252)))
        if out.months is None and out.off[-1] <= near:
            out.months = m
    tax, *_ = _due(short, long, rate_short, rate_long)
    out.tax += tax
    out.taxes.append(tax)
    return out


def _within(lots: list[Sale], amount: float, day: date, room: float, rate_short: float, rate_long: float) -> float:
    """How much money of one holding may be sold before its gains pass `room`, the cheapest lots first."""
    rate = lambda x: rate_long if (d := x.held(day)) is not None and d > 365 else rate_short
    sold = 0.0
    for x in sorted(lots, key=lambda x: (x.price - (x.cost if x.cost is not None else 0)) * rate(x)):
        part = min(x.shares * x.price, amount - sold)
        gain = (x.price - (x.cost if x.cost is not None else 0)) / x.price  # of each dollar sold
        if gain > 0:
            part = min(part, room / gain)
            room -= part * gain
        sold += part
        if sold >= amount - 1e-9 or room <= 1e-9:
            break
    return sold


def _take(left: list[Sale], sales: list[Sale]) -> None:
    for s in sales:
        for x in left:
            if x.ref == s.ref and x.cost == s.cost and x.bought == s.bought and x.account == s.account and x.shares >= s.shares - 1e-9:
                x.shares -= s.shares
                break
    left[:] = [x for x in left if x.shares > 1e-9]
