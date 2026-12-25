"""Small tools that several pages share: ranks against the past, runs of days, autocorrelation, half-lives, breaks."""

from __future__ import annotations

import math

import numpy as np
from numba import njit


@njit(cache=True)
def place(x, window, least):
    """The share of the past `window` values, today's left out, that were lower than today's. 0 for the whole past."""
    n = len(x)
    out = np.full(n, np.nan)
    for i in range(n):
        if not np.isfinite(x[i]):
            continue
        a = max(0, i - window) if window else 0
        c, m = 0.0, 0
        for j in range(a, i):
            if np.isfinite(x[j]):
                m += 1
                c += 1.0 if x[j] < x[i] else (0.5 if x[j] == x[i] else 0.0)
        if m >= least:
            out[i] = c / m
    return out


def rank_now(x: np.ndarray, window: int = 0) -> float:
    """Where the last value stands among those before it."""
    x = x[np.isfinite(x)]
    if len(x) < 60:
        return math.nan
    past = x[-window - 1 : -1] if window else x[:-1]
    return float((past < x[-1]).mean() + 0.5 * (past == x[-1]).mean())


def spells(on: np.ndarray, join: int = 5) -> list[tuple[int, int]]:
    """Runs of true days, first and last. Runs less than `join` days apart are one."""
    its = np.flatnonzero(on)
    if not len(its):
        return []
    cut = np.flatnonzero(np.diff(its) > join)
    return list(zip(its[np.r_[0, cut + 1]].tolist(), its[np.r_[cut, len(its) - 1]].tolist(), strict=True))


def hangs(x: np.ndarray, lags: int) -> np.ndarray:
    """Autocorrelation at 1 to `lags`."""
    x = x - x.mean()
    v = float(x @ x)
    return np.array([float(x[k:] @ x[:-k]) / v for k in range(1, lags + 1)]) if v else np.zeros(lags)


def breaks(x: np.ndarray, least: int, cost: float) -> list[int]:
    """Where the average level changed: the line cut in two wherever that saves more than `cost`, then each part again."""
    c, c2 = np.r_[0, np.cumsum(x)], np.r_[0, np.cumsum(x * x)]

    def loss(a: int, b: int) -> float:
        return c2[b] - c2[a] - (c[b] - c[a]) ** 2 / (b - a)

    out: list[int] = []

    def split(a: int, b: int) -> None:
        if b - a < 2 * least:
            return
        its = np.arange(a + least, b - least + 1)
        left = c2[its] - c2[a] - (c[its] - c[a]) ** 2 / (its - a)
        right = c2[b] - c2[its] - (c[b] - c[its]) ** 2 / (b - its)
        k = int(np.argmin(left + right))
        if loss(a, b) - (left[k] + right[k]) > cost:
            split(a, int(its[k]))
            out.append(int(its[k]))
            split(int(its[k]), b)

    split(0, len(x))
    return out


def spread_of_mean(x: np.ndarray, length: int, draws: int = 400, seed: int = 3, fn=np.mean) -> tuple[float, float]:
    """A 90% range of a figure of days that hang together, from days drawn in runs."""
    rng = np.random.default_rng(seed)
    n = len(x)
    if n < 8:
        return math.nan, math.nan
    k = math.ceil(n / length)
    starts = rng.integers(0, n, (draws, k))
    its = (starts[:, :, None] + np.arange(length)).reshape(draws, -1)[:, :n] % n
    got = np.array([fn(x[i]) for i in its])
    return float(np.quantile(got, 0.05)), float(np.quantile(got, 0.95))
