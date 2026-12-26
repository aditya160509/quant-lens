"""How markets and names move together: average correlation, its forecasts, spillovers with ranges, and how odd a day is as a whole."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numba import njit, prange

from app.services.shared.cores import every_core

from .models import fading, mean_of
from .subject import Subject


def together(who: list[Subject], days: int | None = None) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Log returns of several names on the days all of them traded."""
    t = pd.concat([pd.Series(s.close, s.dates, name=i) for i, s in enumerate(who)], axis=1, join="inner").dropna()
    if len(t) < 120:
        raise ValueError("These names share too few days")
    r = np.log(t / t.shift(1)).iloc[1:]
    r = r.iloc[-days:] if days else r
    return pd.DatetimeIndex(r.index), r.to_numpy()


@every_core
def average(r, n):
    """The average correlation of all pairs over the last n days, by day, from the variance of the equal-weighted sum of standardised returns. Names without all n days are left out."""
    t, m = r.shape
    out = np.full(t, np.nan)
    for i in prange(n - 1, t):
        s = np.zeros(n)
        k = 0
        for j in range(m):
            a = 0.0
            b = 0.0
            ok = True
            for q in range(i - n + 1, i + 1):
                x = r[q, j]
                if not np.isfinite(x):
                    ok = False
                    break
                a += x
                b += x * x
            if not ok:
                continue
            mean = a / n
            sd = math.sqrt(max(b / n - mean * mean, 0.0))
            if sd <= 1e-8:
                continue
            k += 1
            for q in range(n):
                s[q] += (r[i - n + 1 + q, j] - mean) / sd
        if k >= 3:
            out[i] = ((s * s).sum() / n - k) / (k * (k - 1))
    return out


def fading_correlation(z: np.ndarray, half: float) -> np.ndarray:
    """Correlation of standardised returns with recent days counted more."""
    w = 0.5 ** (np.arange(len(z))[::-1] / half)
    x = z * np.sqrt(w / w.sum())[:, None]
    c = x.T @ x
    d = np.sqrt(np.diag(c))
    return c / np.outer(d, d)


def shrunk(z: np.ndarray) -> np.ndarray:
    """Ledoit and Wolf's correlation, pulled towards one correlation for all pairs."""
    n, m = z.shape
    x = (z - z.mean(0)) / z.std(0)
    c = x.T @ x / n
    bar = (c.sum() - m) / (m * (m - 1))
    f = np.full((m, m), bar)
    np.fill_diagonal(f, 1)
    pi = ((x**2).T @ (x**2) / n - c**2).sum()
    gamma = ((c - f) ** 2).sum()
    k = min(max(pi / max(gamma, 1e-12) / n, 0), 1)
    return k * f + (1 - k) * c


@njit(cache=True)
def _dcc_run(z, q, a, b):
    """Engle's DCC from standardised returns: goes through the days, returns the last matrix and the quasi likelihood of pairs next to each other (composite, as Engle and others 2019 do for many names)."""
    n, m = z.shape
    c = q.copy()
    loss = 0.0
    for t in range(n):
        for i in range(m - 1):
            rho = c[i, i + 1] / math.sqrt(c[i, i] * c[i + 1, i + 1])
            rho = min(max(rho, -0.999), 0.999)
            u, v = z[t, i], z[t, i + 1]
            loss += math.log(1 - rho * rho) + (u * u + v * v - 2 * rho * u * v) / (1 - rho * rho)
        for i in range(m):
            for j in range(m):
                c[i, j] = (1 - a - b) * q[i, j] + a * z[t, i] * z[t, j] + b * c[i, j]
    return c, loss


def dcc(z: np.ndarray) -> tuple[np.ndarray, float, float]:
    """The correlation DCC says for tomorrow, its long-run part shrunk, and its two numbers."""
    q = shrunk(z)
    best = (np.inf, 0.02, 0.95)
    for a in (0.005, 0.01, 0.02, 0.035, 0.05):
        for b in (0.85, 0.9, 0.94, 0.97, 0.985):
            if a + b < 0.999:
                loss = _dcc_run(z, q, a, b)[1]
                if loss < best[0]:
                    best = (loss, a, b)
    c = _dcc_run(z, q, best[1], best[2])[0]
    d = np.sqrt(np.diag(c))
    return c / np.outer(d, d), best[1], best[2]


def one_factor(z: np.ndarray) -> np.ndarray:
    """Correlation if one common force and noise were all there is."""
    m = z.mean(1)
    b = z.T @ m / (m @ m)
    c = np.outer(b, b) * m.var() / np.outer(z.std(0), z.std(0))
    np.fill_diagonal(c, 1)
    return np.clip(c, -0.99, 1)


# --- spillovers -----------------------------------------------------------------


@njit(cache=True, nogil=True)
def _var(x, p):
    """Least squares of a vector autoregression. Returns the coefficients, stacked by lag, and what is left over."""
    n, k = x.shape
    y = np.ascontiguousarray(x[p:])
    z = np.ones((n - p, 1 + k * p))
    for i in range(p):
        z[:, 1 + i * k : 1 + (i + 1) * k] = x[p - 1 - i : n - 1 - i]
    q = np.ascontiguousarray(z.T)
    b = np.linalg.solve(q @ z + 1e-8 * np.eye(z.shape[1]), q @ y)
    return b, y - z @ np.ascontiguousarray(b)


@njit(cache=True)
def _shares(b, sigma, k, p, h):
    """Who explains whose surprises h days ahead (Pesaran and Shin 1998; Diebold and Yilmaz 2012): row i is what moves i."""
    a = np.zeros((p, k, k))
    for i in range(p):
        a[i] = np.ascontiguousarray(b[1 + i * k : 1 + (i + 1) * k].T)
    psi = np.zeros((h, k, k))
    psi[0] = np.eye(k)
    for s in range(1, h):
        for i in range(min(s, p)):
            psi[s] += psi[s - 1 - i] @ a[i]
    top, low = np.zeros((k, k)), np.zeros(k)
    for s in range(h):
        g = psi[s] @ sigma
        for i in range(k):
            for j in range(k):
                top[i, j] += g[i, j] ** 2 / sigma[j, j]
        q = g @ np.ascontiguousarray(psi[s].T)
        for i in range(k):
            low[i] += q[i, i]
    for i in range(k):
        for j in range(k):
            top[i, j] /= low[i]
        top[i] /= top[i].sum()
    return top


@every_core
def _again(b, e, x0, n, p, h, draws, seed):
    """The same figures from histories made with the fitted model and its own surprises in another order."""
    k = e.shape[1]
    b = np.ascontiguousarray(b)
    out = np.empty((draws, k, k))
    for d in prange(draws):
        np.random.seed(seed + d)
        x = np.empty((n, k))
        x[:p] = x0
        for t in range(p, n):
            v = b[0].copy()
            for i in range(p):
                v += x[t - 1 - i] @ np.ascontiguousarray(b[1 + i * k : 1 + (i + 1) * k])
            x[t] = v + e[np.random.randint(len(e))]
        bb, ee = _var(x, p)
        out[d] = _shares(bb, np.ascontiguousarray(ee.T) @ ee / len(ee), k, p, h)
    return out


def spillover(x: np.ndarray, p: int = 2, h: int = 10, draws: int = 200) -> dict[str, np.ndarray | float]:
    """Shares of each line's surprises that come from each other line, with the bias of the estimate taken out and a 90% range. Bias: what the same method finds on average in histories made from its own answer, less that answer."""
    b, e = _var(x, p)
    k = x.shape[1]
    s = _shares(b, e.T @ e / len(e), k, p, h)
    got = _again(b, e - e.mean(0), x[:p], len(x), p, h, draws, 11)
    total = lambda m: 1 - np.trace(m, axis1=-2, axis2=-1) / k
    t, all_ = float(total(s)), total(got)
    bias = float(all_.mean() - t)
    fixed = np.clip(2 * s - got.mean(0), 0, 1)
    lo, hi = np.quantile(got, 0.05, axis=0), np.quantile(got, 0.95, axis=0)
    # what unlinked lines would show: each line put in its own order in time
    rng = np.random.default_rng(5)
    none = []
    for _ in range(40):
        y = np.column_stack([np.roll(x[:, j], rng.integers(60, len(x) - 60)) for j in range(k)])
        bb, ee = _var(y, p)
        none.append(_shares(bb, ee.T @ ee / len(ee), k, p, h))
    return {"shares": fixed, "low": 2 * s - hi, "high": 2 * s - lo, "chance": np.quantile(none, 0.95, axis=0), "total": t - bias, "total_low": float(2 * t - np.quantile(all_, 0.95)), "total_high": float(2 * t - np.quantile(all_, 0.05)), "raw": t, "none": float(np.mean([total(m) for m in none]))}


def vol_lines(who: list[Subject], days: int) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """Logs of volatility side by side, each the average of three days so one odd print does not carry it."""
    t = pd.concat([pd.Series(np.log(np.maximum(mean_of(s.v, 3), 1e-9)), s.dates, name=i) for i, s in enumerate(who)], axis=1, join="inner").dropna().iloc[-days:]
    if len(t) < 200:
        raise ValueError("These names share too few days")
    return pd.DatetimeIndex(t.index), t.to_numpy()


def turbulence(r: np.ndarray, half: int = 250) -> np.ndarray:
    """Kritzman and Li's: how far the day's set of returns lies from what is usual for their sizes and links, 1 on an average day. The usual is known from the days before."""
    n, m = r.shape
    out = np.full(n, np.nan)
    for i in range(500, n):
        if (i - 500) % 21 == 0:
            z = r[max(0, i - 4 * half) : i]
            c = np.cov(z.T)
            inv = np.linalg.pinv(0.9 * c + 0.1 * np.diag(np.diag(c)))
            mu = z.mean(0)
        d = r[i] - mu
        out[i] = d @ inv @ d / m
    return out


def standard(who: list[Subject], dates: pd.DatetimeIndex) -> np.ndarray:
    """Each name's returns in steps of what was forecast for the day."""
    cols = []
    for s in who:
        f = np.sqrt(np.r_[np.nan, s.said[1][:-1]])
        cols.append(pd.Series(s.r / np.where(np.isfinite(f), f, np.sqrt(fading(s.v, 20))), s.dates).reindex(dates).to_numpy())
    return np.column_stack(cols)
