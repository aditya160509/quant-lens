"""What the strategies and portfolios inside a portfolio hold and trade, name by name.

A strategy's holdings are rebuilt from its trades: held from the day it buys to the day before it sells. Everything is a share of the money, and a member's share of the portfolio is today's, on every day."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit

from . import data_loader, panel, store


@dataclass
class Inside:
    ref: str
    name: str
    dates: pd.DatetimeIndex
    symbols: list[str]
    held: np.ndarray  # days by symbols, share of the member's own money, negative when short
    flow: np.ndarray  # days by symbols, bought (+) and sold (-), share of its money the day before
    trades: int
    size: float  # an average trade, share of its money
    volume: float  # median dollars traded a day in the names it trades, by trade


@njit(cache=True, nogil=True)
def _rebuild(at, side, first, last, open_, bought, sold, shares, close, equity):
    days, names = close.shape
    held, flow = np.zeros((days, names)), np.zeros((days, names))
    for k in range(len(at)):
        j, a, b = at[k], first[k], last[k]
        for t in range(a, b + (1 if open_[k] else 0)):
            if np.isfinite(close[t, j]):
                held[t, j] += side[k] * shares[k] * close[t, j] / equity[t]
        flow[a, j] += side[k] * shares[k] * bought[k] / equity[max(a - 1, 0)]
        if not open_[k]:
            flow[b, j] -= side[k] * shares[k] * sold[k] / equity[max(b - 1, 0)]
    return held, flow


def strategy(ref: str) -> Inside:
    from app.services.studio_v3.core import engine as E

    prep, run, _ = panel.strategy_run(ref)
    bars, t = prep.panel, run.trades
    used, at = np.unique(t[:, E.T_SYM].astype(int), return_inverse=True)
    close = bars.close[:, used]
    first = t[:, E.T_ENTRY_BAR].astype(int)
    held, flow = _rebuild(at.astype(np.int64), t[:, E.T_DIR], first, t[:, E.T_EXIT_BAR].astype(int), t[:, E.T_REASON] == E.R_OPEN, t[:, E.T_ENTRY_PX], t[:, E.T_EXIT_PX], t[:, E.T_SHARES], close, run.equity)
    dollars = pd.DataFrame(close * bars.volume[:, used]).rolling(20, min_periods=5).median().to_numpy()
    seen = dollars[first, at] if len(t) else np.array([])
    seen = seen[np.isfinite(seen) & (seen > 0)]
    size = float((t[:, E.T_SHARES] * t[:, E.T_ENTRY_PX] / run.equity[np.maximum(first - 1, 0)]).mean()) if len(t) else 0.0
    return Inside(ref, panel.label(ref), bars.dates, [data_loader.normalize_symbol(bars.symbols[j]) for j in used], held, flow, len(t), size, float(np.median(seen)) if len(seen) else float("nan"))


def scaled(one: Inside, h: store.Holding, returns: np.ndarray) -> Inside:
    """The same strategy with the portfolio's own start day and volatility target for it."""
    if not (h.start or h.vol):
        return one
    k = panel.sleeve_size(returns, one.dates, h)[:, None]
    return Inside(one.ref, one.name, one.dates, one.symbols, one.held * k, one.flow * k, one.trades, one.size * float(k[-1, 0]), one.volume)


def members(book: panel.Book) -> list[tuple[float, Inside]]:
    """The strategies held directly, each with its share of the portfolio."""
    own = {h.ref: h for h in book.doc.holdings if not h.off}
    out = []
    for r, w in zip(book.refs, book.weights):
        if panel.kind(r) == "strategy":
            one = strategy(r)
            raw = panel.prices([r])[r].reindex(one.dates).pct_change(fill_method=None).to_numpy()
            out.append((float(w), scaled(one, own[r], raw)))
    return out


def names(book: panel.Book, depth: int = 0) -> list[dict]:
    """Every name held on the last day, straight or through a strategy or another portfolio: which way, how much of this portfolio, and through what."""
    rows: list[dict] = []
    through = {one.ref: one for _, one in members(book)}
    for r, w, n in zip(book.refs, book.weights, book.names):
        if panel.kind(r) == "asset":
            rows.append({"symbol": r, "through": "", "weight": float(w)})
        elif panel.kind(r) == "strategy":
            one = through[r]
            rows += [{"symbol": s, "through": n, "weight": float(w * x)} for s, x in zip(one.symbols, one.held[-1]) if abs(x) > 1e-9]
        elif panel.kind(r) == "portfolio" and depth < 5:
            rows += [{"symbol": x["symbol"], "through": n, "weight": w * x["weight"]} for x in names(panel.book(r[2:]), depth + 1)]
    return rows


def spread(book: panel.Book, days: pd.DatetimeIndex, group: list[tuple[float, Inside]]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Holdings of the whole portfolio by day and name, those held straight included, and what each member trades (members by days by names)."""
    straight = [(r, w) for r, w in zip(book.refs, book.weights) if panel.kind(r) == "asset"]
    symbols = sorted({s for _, one in group for s in one.symbols} | {r for r, _ in straight})
    col = {s: i for i, s in enumerate(symbols)}
    held, flows = np.zeros((len(days), len(symbols))), np.zeros((len(group), len(days), len(symbols)))
    for k, (w, one) in enumerate(group):
        row = one.dates.get_indexer(days)
        ok = row >= 0
        cols = np.array([col[s] for s in one.symbols], int)
        if len(cols):
            held[np.ix_(ok, cols)] += w * one.held[row[ok]]
            flows[np.ix_([k], ok, cols)] = w * one.flow[row[ok]]
    for r, w in straight:
        held[:, col[r]] += w
    return held, flows, symbols


def cancels(flows: np.ndarray) -> tuple[float, float]:
    """Money traded a day by the members apart, and with opposite trades in one name on one day taken away. Both as shares of the portfolio, summed over the days."""
    return float(np.abs(flows).sum()), float(np.abs(flows.sum(axis=0)).sum())


def pair(a: np.ndarray, b: np.ndarray) -> float:
    """The share of two members' trading that meets the other's opposite trade."""
    whole = np.abs(a).sum() + np.abs(b).sum()
    return float(2 * np.minimum(np.abs(a), np.abs(b))[a * b < 0].sum() / whole) if whole else 0.0


def alike(a: np.ndarray, b: np.ndarray) -> float:
    """The share of the smaller member's holdings that the other holds too, the same way, on the days both hold something."""
    both = (np.abs(a).sum(axis=1) > 1e-9) & (np.abs(b).sum(axis=1) > 1e-9)
    if not both.any():
        return 0.0
    x, y = a[both], b[both]
    same = np.where(x * y > 0, np.minimum(np.abs(x), np.abs(y)), 0).sum(axis=1)
    return float((same / np.minimum(np.abs(x).sum(axis=1), np.abs(y).sum(axis=1))).mean())


def held_back(held: np.ndarray, one: float | None = None, gross: float | None = None, net: float | None = None) -> np.ndarray:
    """How much of the portfolio to keep on each day so that no name, the longs plus shorts, or the longs less shorts, is above its limit. Known at the close before."""
    keep = np.ones(len(held))
    for most, now in ((one, np.abs(held).max(axis=1, initial=0)), (gross, np.abs(held).sum(axis=1)), (net, np.abs(held.sum(axis=1)))):
        if most:
            keep = np.minimum(keep, most / np.maximum(now, 1e-12))
    return np.r_[1.0, np.minimum(keep, 1.0)[:-1]]


def next_orders(book: panel.Book) -> list[dict]:
    """What each strategy does at the next open, from its signals at the last close: names it leaves, and names it takes with the money of its free places. Sized to its share of the portfolio."""
    from app.services.studio_v3.core import compile as rules

    out = []
    for w, one in members(book):
        prep, _, spec = panel.strategy_run(one.ref)
        sig, close = rules.signals(spec, prep.sig_bars, one.dates), prep.panel.close[-1]
        name = [data_loader.normalize_symbol(s) for s in prep.panel.symbols]
        money, held = w * book.value, dict(zip(one.symbols, one.held[-1]))
        now = np.array([held.get(s, 0.0) for s in name])
        leave = (now != 0) & np.where(now > 0, sig.exits[-1] & 1, sig.exits[-1] & 2).astype(bool) & np.isfinite(close)
        places = max(int(spec.sizing.max_positions or 1), 1)
        want = np.flatnonzero((sig.entries[-1] != 0) & (now == 0) & np.isfinite(close) & (np.nan_to_num(close) > 0))
        if sig.score is not None:
            want = want[np.argsort(-np.nan_to_num(sig.score[-1][want], nan=-np.inf), kind="stable")]
        free = max(places - int((now != 0).sum()) + int(leave.sum()), 0)
        for j in np.flatnonzero(leave):
            out.append({"symbol": name[j], "through": one.name, "shares": -now[j] * money / close[j], "price": float(close[j])})
        for j in want[:free]:
            out.append({"symbol": name[j], "through": one.name, "shares": float(np.sign(sig.entries[-1, j])) * money / places / close[j], "price": float(close[j])})
    return out


def netted(orders: list[dict]) -> tuple[list[dict], float]:
    """One order for each name, in whole shares, and the share of the trading that opposite orders took away."""
    by: dict[str, dict] = {}
    for o in orders:
        r = by.setdefault(o["symbol"], {"symbol": o["symbol"], "shares": 0.0, "price": o["price"], "_by": []})
        r["shares"] += o["shares"]
        r["_by"].append(f"{o['through']} {o['shares']:+.0f}")
    whole = sum(abs(o["shares"]) * o["price"] for o in orders)
    left = sum(abs(r["shares"]) * r["price"] for r in by.values())
    rows = [{"symbol": r["symbol"], "side": "Buy" if r["shares"] > 0 else "Sell", "shares": abs(round(r["shares"])), "price": r["price"], "money": abs(round(r["shares"])) * r["price"], "through": ", ".join(r["_by"])} for r in by.values() if abs(round(r["shares"])) > 0]
    return sorted(rows, key=lambda r: -r["money"]), 1 - left / whole if whole else 0.0
