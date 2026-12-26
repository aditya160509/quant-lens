"""What rules laid over a mix do to it: borrowing with a lender who may call, and cutting after falls."""

from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd
from numba import njit


@njit(cache=True, nogil=True)
def loan(r, idle, times, spread, call, again):
    """An account that borrowed once and lets the loan run: (value after each day with the start first, borrowed share of the assets, days on which the lender sold).

    The lender acts when the own share of the assets falls below `call` and sells until it is back at 1 / `again`. What is left after everything is sold cannot fall below nothing."""
    n = len(r)
    value, share, called = np.empty(n + 1), np.empty(n), np.zeros(n, np.bool_)
    assets, owed = times, times - 1.0
    value[0] = 1.0
    for t in range(n):
        assets *= 1 + r[t]
        owed *= 1 + idle[t] + (spread / 252 if owed > 0 else 0.0)
        own = assets - owed
        if own <= 0:
            value[t + 1 :] = 0.0
            share[t:] = 1.0
            called[t] = True
            return value, share, called
        if owed > 0 and own < call * assets:
            called[t] = True
            assets = own * again
            owed = assets - own
        value[t + 1] = own
        share[t] = owed / assets
    return value, share, called


def kept(r: np.ndarray, idle: np.ndarray, times: float, spread: float, cost: float = 0.0) -> np.ndarray:
    """Daily returns of a mix held at a multiple of the money, put back every day. `cost` is on the money traded to put it back."""
    out = times * r - (times - 1) * idle - max(times - 1, 0) * spread / 252
    if cost:
        out = out - cost * np.abs(times * (times - 1) * r)
    return np.maximum(out, -1.0)


@njit(cache=True, nogil=True)
def _loan_chance(r, idle, days, paths, block, times, spread, call, seed):
    np.random.seed(seed)
    n, calls, halves = len(r), 0, 0
    for _ in range(paths):
        assets, owed, at, hit, half = times, times - 1.0, np.random.randint(n), False, False
        for _ in range(days):
            assets *= 1 + r[at]
            owed *= 1 + idle[at] + spread / 252
            own = assets - owed
            if own < 0.5:
                half = True
            if own < call * assets:
                hit = True
                break
            at = np.random.randint(n) if np.random.random() < 1 / block else (at + 1) % n
        calls += hit
        halves += half
    return calls / paths, halves / paths


def loan_chance(r: np.ndarray, idle: np.ndarray, years: float, times: float, spread: float, call: float, paths: int = 3000, block: float = 21, seed: int = 7) -> tuple[float, float]:
    """Chance of a call within some years, and of having lost half before one, over futures drawn from the past in blocks."""
    return _loan_chance(np.ascontiguousarray(r), np.ascontiguousarray(idle), round(years * 252), paths, block, times, spread, call, seed)


@njit(cache=True, nogil=True)
def cut(r, idle, falls, sizes, back, wait, lag, cost):
    """The mix with its size cut after falls of its own account: (daily returns, size held each day).

    `falls` go up and `sizes` belong to them. A size once cut comes back when the uncut mix has made good the `back` share of the fall it was cut at (0 never uses this) or after `wait` days (0 never). A size decided at a close is held from `lag` closes later."""
    n, k = len(r), len(falls)
    out, held = np.empty(n), np.empty(n)
    v, top, plain, plain_top = 1.0, 1.0, 1.0, 1.0
    size, level, since, low = 1.0, -1, 0, 1.0
    want = np.ones(n + lag + 1)
    for t in range(n):
        new = want[t]
        spent = abs(new - size) * cost
        size = new
        out[t] = size * r[t] + (1 - size) * idle[t] - spent
        held[t] = size
        v *= 1 + out[t]
        top = max(top, v)
        plain *= 1 + r[t]
        plain_top = max(plain_top, plain)
        fall = 1 - v / top
        now = -1
        for j in range(k):
            if fall >= falls[j]:
                now = j
        if now > level:
            level, since, low = now, t, plain
        elif level >= 0:
            low = min(low, plain)
            good = back > 0 and plain >= low + back * (plain_top - low)
            if good or (wait > 0 and t - since >= wait):
                level = -1
                top = v  # a new start: the next fall is counted from here
        want[t + lag + 1] = sizes[level] if level >= 0 else 1.0
    return out, held


def months(value) -> list[int]:
    got = [int(x) for x in re.findall(r"\d+", str(value))]
    if not got or any(not 1 <= m <= 12 for m in got):
        raise ValueError("Give the months as numbers, for example 5, 6, 7")
    return got


def holds(r: dict, price: pd.Series) -> pd.Series:
    """Whether a rule holds at each close, from that close and those before it. Before it can be told, it does not."""
    n, up = r["days"], r["is"] == "above"
    if r["if"] == "month":
        return pd.Series(np.isin(price.index.month, months(r["value"])), index=price.index)
    if r["if"] == "formula":
        from app.services.studio_v3.core import formula

        c = price.to_numpy(float)[:, None]
        try:
            got = formula.evaluate(r["text"], dict.fromkeys(("open", "high", "low", "close"), c) | {"volume": np.full_like(c, np.nan)}, price.index)[:, 0]
        except Exception as e:  # noqa: BLE001 whatever the formula engine says is what its writer needs
            raise ValueError(f"The formula could not be read: {e}") from None
        return pd.Series(np.nan_to_num(np.asarray(got, float)) != 0, index=price.index)
    if r["if"] == "average":
        x, bar = price / price.rolling(n).mean() - 1, r["value"] / 100 * (1 if up else -1)
    elif r["if"] == "return":
        x, bar = price / price.shift(n) - 1, r["value"] / 100
    elif r["if"] == "fall":
        x, bar = 1 - price / (price.rolling(n, min_periods=1).max() if n > 1 else price.cummax()), r["value"] / 100
    else:
        x, bar = price.pct_change(fill_method=None).rolling(n).std() * math.sqrt(252), r["value"] / 100
    return ((x >= bar) if up else (x < bar)) & x.notna()


def failed(rule: str, price: pd.Series) -> bool | None:
    """Whether a formula written as proof that an idea is wrong is true at the last close. None when there is none, or it cannot be read."""
    if not rule.strip():
        return None
    try:
        return bool(holds({"if": "formula", "text": rule, "days": 2, "is": "above", "value": 0}, price.dropna()).iloc[-1])
    except ValueError:
        return None
