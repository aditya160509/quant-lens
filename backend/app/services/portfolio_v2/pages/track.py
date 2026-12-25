"""What a portfolio was worth each day. With trades it is their record; without, it is today's holdings as if bought at the close of the first day, and the pages say which."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from ..core import ledger, panel
from ..core.orders import Sale
from ..core.simulate import Rules, simulate
from .base import SPANNED, Ctx

PERIODS = (("1m", "1 month"), ("3m", "3 months"), ("6m", "6 months"), ("ytd", "This year"), ("1y", "1 year"), ("3y", "3 years"), ("5y", "5 years"), ("10y", "10 years"), ("all", "All"))


@dataclass
class Track:
    dates: pd.DatetimeIndex
    value: np.ndarray
    returns: np.ndarray
    flows: np.ndarray
    base: np.ndarray  # the money a day's return is measured on
    profit: np.ndarray  # days by refs, money
    held: np.ndarray  # days by refs, money
    refs: list[str]
    names: list[str]
    groups: list[str]
    benchmark: np.ndarray
    cash: np.ndarray
    replay: ledger.Replay | None = None

    @property
    def own(self) -> bool:
        return self.replay is not None

    def since(self, first: int) -> Track:
        """The record from day `first` on. It opens with the day before, on which what was there counts as money put in."""
        if first <= 0 and self.own:
            return self
        s = slice(max(first - 1, 0), None)
        returns, flows, profit = self.returns[s].copy(), self.flows[s].copy(), self.profit[s].copy()
        returns[0], flows[0], profit[0] = 0.0, self.value[s][0], 0.0
        return Track(self.dates[s], self.value[s], returns, flows, self.base[s], profit, self.held[s], self.refs, self.names, self.groups, self.benchmark[s], self.cash[s], self.replay)

    @property
    def against(self) -> np.ndarray:
        """The benchmark's returns over the same days."""
        r = self.benchmark.copy()
        r[0] = 0.0
        return r


def first_day(dates: pd.DatetimeIndex, period: str) -> int:
    """The first day whose return counts in a period that ends on the last day."""
    end = dates[-1]
    if period == "all":
        return 0
    if period == "ytd":
        start = pd.Timestamp(end.year - 1, 12, 31)
    else:
        n, unit = int(period[:-1]), period[-1]
        start = end - pd.DateOffset(months=n if unit == "m" else 12 * n)
    return int(dates.searchsorted(start, side="right"))


def deflated(t: Track, less: np.ndarray) -> Track:
    """The record with something taken off every day's return, in the money of the last day. Money put in is worth what it would be worth had it earned that."""
    rate = np.where(np.arange(len(less)) == 0, 0.0, less)
    grown = np.cumprod(1 + rate)
    now = grown[-1] / grown  # what a dollar of each day is on the last
    before = now * (1 + rate)
    profit = t.held * now[:, None] - (t.held - t.profit) * before[:, None]
    return replace(t, value=t.value * now, returns=(1 + t.returns) / (1 + rate) - 1, flows=t.flows * now, base=t.base * before, profit=profit, held=t.held * now[:, None], benchmark=(1 + t.benchmark) / (1 + rate) - 1, cash=(1 + t.cash) / (1 + rate) - 1)


def track(c: Ctx) -> Track:
    if "_track" not in c.__dict__:
        got = _recorded(c) if c.book.doc.trades else _as_held(c)
        if any(c.span) and (got.own or c.page not in SPANNED):
            first, last = (pd.Timestamp(x) if x else None for x in c.span)
            stop = len(got.dates) if last is None else int(got.dates.searchsorted(last, side="right"))
            start = 0 if first is None else int(got.dates.searchsorted(first))
            if stop - start < 20:
                raise ValueError("Your trades cover less than 20 days of that period")
            if stop < len(got.dates):
                got = replace(got, **{k: getattr(got, k)[:stop] for k in ("dates", "value", "returns", "flows", "base", "profit", "held", "benchmark", "cash")})
            got = got.since(start) if start > 0 else got
        if less := _less(c, got):
            got = deflated(got, less[0])
        c.__dict__["_track"] = got
    return c.__dict__["_track"]


LESS = (("", "Nothing"), ("cash", "Cash"), ("benchmark", "The benchmark"), ("rate", "A rate of your own"), ("prices", "Prices, from the macro files"))


def _less(c: Ctx, t: Track) -> tuple[np.ndarray] | None:
    """What the reader wants taken off every return, as a daily rate."""
    what = c.p.get("less") or ""
    if what == "cash":
        return (t.cash,)
    if what == "benchmark":
        return (t.benchmark,)
    if what == "rate":
        return (np.full(len(t.dates), (1 + c.p["less_rate"]) ** (1 / 252) - 1),)
    if what == "prices":
        level = panel.price_level(t.dates)
        return (np.r_[0.0, level[1:] / level[:-1] - 1],)
    return None


def _group_of(c: Ctx, refs: list[str]) -> list[str]:
    by = {h.ref: h.group for h in c.book.doc.holdings}
    return [by.get(r, "") for r in refs]


def _recorded(c: Ctx) -> Track:
    refs = list(dict.fromkeys(t.ref for t in c.book.doc.trades if t.ref))
    p = panel.prices(refs or c.book.refs)
    if c.payload.get("as_of"):
        p = p[p.index <= pd.Timestamp(str(c.payload["as_of"]))]
    got = ledger.replay(c.book.doc.trades, p)
    at = c.book.dates.get_indexer(got.dates)
    bench, cash = (np.where(at >= 0, x[np.maximum(at, 0)], 0.0) for x in (c.book.benchmark, c.book.cash))
    return Track(got.dates, got.value, got.returns, got.flows, got.base, got.profit, got.holdings, got.refs, [panel.label(r) for r in got.refs], _group_of(c, got.refs), bench, cash, got)


def _as_held(c: Ctx) -> Track:
    b = c.book
    r, _ = b.complete(slice(c.start, None))
    dates, cash, bench = b.dates[c.start :], b.cash[c.start :], b.benchmark[c.start :]
    if b.doc.by_weight:
        run = simulate(r, b.weights, dates, Rules(cost=0), cash=cash)
        scale = b.value / run.value[-1]
        value, held, profit, returns = run.value[1:] * scale, run.weights * run.value[1:, None] * scale, run.profit * scale, run.returns
        base = run.value[:-1] * scale
    else:
        back = np.cumprod(1 + r[::-1], axis=0)[::-1]
        now = b.weights * b.value
        held = now / np.vstack([back[1:], np.ones(len(b.refs))])
        before = now / back
        grown = np.cumprod((1 + cash)[::-1])[::-1]
        idle = b.cash_weight * b.value / np.r_[grown, 1.0]
        profit = held - before
        value, base = held.sum(axis=1) + idle[1:], before.sum(axis=1) + idle[:-1]
        returns = value / base - 1
    return Track(dates, value, returns, np.zeros(len(dates)), base, profit, held, b.refs, b.names, b.groups, bench, cash).since(0)


def open_lots(c: Ctx) -> list[Sale]:
    """What is held, lot by lot at the last price: from the trades, or one lot a holding with no buy date."""
    t, at = track(c), dict(zip(c.book.refs, c.book.prices.ffill().iloc[-1].to_numpy(float), strict=True))
    if t.replay is not None:
        return [Sale(x.ref, x.account, x.shares, at[x.ref], x.cost, x.bought.date()) for x in t.replay.open_lots if x.ref in at]
    return [Sale(h.ref, h.account, h.shares, at[h.ref], h.cost, None) for h in c.book.doc.holdings if not h.off and h.shares and h.shares > 0]


def unrecorded(c: Ctx, t: Track) -> float:
    """Cash held today that the trades say nothing about, so the record is worth that much less than the portfolio."""
    cash = c.book.doc.cash
    return float(cash) if t.replay and not t.replay.own_cash and abs(cash) > 0.005 * c.book.value else 0.0


def added(t: Track) -> np.ndarray:
    """What each holding added to the return of the whole stretch. With what cash and fees did, the parts add up to it exactly."""
    before = np.r_[1.0, np.cumprod(1 + t.returns)[:-1]]
    with np.errstate(divide="ignore", invalid="ignore"):
        part = np.where(t.base[:, None] > 1e-9, t.profit / t.base[:, None], 0.0)
    return part * before[:, None]


def yearly(r: np.ndarray, dates: pd.DatetimeIndex) -> float | None:
    """Return a year, or None for less than a year, where it would only be a blown-up guess."""
    total = float(np.prod(1 + r))
    years = (dates[-1] - dates[0]).days / 365.25
    return total ** (1 / years) - 1 if years >= 0.97 and total > 0 else None


def own_rate(t: Track) -> float | None:
    """The yearly return on the reader's own deposits, for the days in `t`."""
    days = (t.dates - t.dates[0]).days.to_numpy().astype(float)
    return ledger.money_weighted(t.flows, float(t.value[-1]), days) if len(days) > 30 else None
