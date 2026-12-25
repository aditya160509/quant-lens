"""Scores from prices and volume. Each function answers for every name on given days, using only what was known at that day's close."""

from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit, prange

from .market import Market


def between(m: Market, at: np.ndarray, far: int, near: int = 0) -> np.ndarray:
    """Return from `far` days ago to `near` days ago."""
    out = np.full((len(at), len(m.names)), np.nan)
    ok = at >= far
    out[ok] = m.level[at[ok] - near] / m.level[at[ok] - far] - 1
    out[~np.isfinite(m.level[at])] = np.nan
    return out


MEAN, SD, BETA, OWN, DOWN, COSKEW, SKEW, TOP5, COUNT = range(9)


@njit(cache=True, parallel=True)
def _window(r, m, at, days, least):
    """Figures of each name's last `days` returns against the market's: mean, swing, beta, swing left after the market, beta on the market's bad days, coskewness, skewness, average of the five best days, days counted."""
    p, n = len(at), r.shape[1]
    out = np.full((9, p, n), np.nan)
    for j in prange(n):
        for a in range(p):
            end = at[a] + 1
            lo = end - days
            if lo < 0:
                continue
            k, sx, sm, sxx, smm, sxm = 0, 0.0, 0.0, 0.0, 0.0, 0.0
            for i in range(lo, end):
                x, y = r[i, j], m[i]
                if np.isfinite(x) and np.isfinite(y):
                    k += 1
                    sx += x
                    sm += y
                    sxx += x * x
                    smm += y * y
                    sxm += x * y
            if k < least:
                continue
            mx, mm = sx / k, sm / k
            vx, vm, cxm = sxx / k - mx * mx, smm / k - mm * mm, sxm / k - mx * mm
            if vx <= 1e-14 or vm <= 1e-14:
                continue
            beta = cxm / vm
            own = max(vx - beta * cxm, 0.0)
            c3, s3, dk, dx, dm, dmm, dxm = 0.0, 0.0, 0, 0.0, 0.0, 0.0, 0.0
            top = np.full(5, -9.0)
            for i in range(lo, end):
                x, y = r[i, j], m[i]
                if not (np.isfinite(x) and np.isfinite(y)):
                    continue
                e = (x - mx) - beta * (y - mm)
                c3 += e * (y - mm) ** 2
                s3 += (x - mx) ** 3
                if y < mm:
                    dk += 1
                    dx += x
                    dm += y
                    dmm += y * y
                    dxm += x * y
                if x > top[0]:
                    q = 0
                    while q < 4 and top[q + 1] < x:
                        top[q] = top[q + 1]
                        q += 1
                    top[q] = x
            dv = dmm / dk - (dm / dk) ** 2 if dk > 10 else 0.0
            out[MEAN, a, j], out[SD, a, j], out[BETA, a, j], out[OWN, a, j] = mx, np.sqrt(vx * k / (k - 1)), beta, np.sqrt(own)
            out[DOWN, a, j] = (dxm / dk - dx / dk * dm / dk) / dv if dv > 1e-14 else np.nan
            out[COSKEW, a, j] = c3 / k / (np.sqrt(own) * vm) if own > 1e-14 else np.nan
            out[SKEW, a, j] = s3 / k / vx**1.5
            out[TOP5, a, j] = top.mean()
            out[COUNT, a, j] = k
    return out


@njit(cache=True, parallel=True)
def _peak(level, at, days):
    p, n = len(at), level.shape[1]
    out = np.full((p, n), np.nan)
    for j in prange(n):
        for a in range(p):
            now = level[at[a], j]
            if at[a] < days or not np.isfinite(now) or not np.isfinite(level[at[a] - days, j]):
                continue
            top = 0.0
            for i in range(at[a] - days, at[a] + 1):
                top = max(top, level[i, j])
            out[a, j] = now / top
    return out


@njit(cache=True, parallel=True)
def _left_over(r, m, at, days, far, near):
    """Average return left after the market from `far` to `near` days ago, over its own swing. The market's part is fitted on the last `days`."""
    p, n = len(at), r.shape[1]
    out = np.full((p, n), np.nan)
    for j in prange(n):
        for a in range(p):
            end = at[a] + 1
            if end < days:
                continue
            k, sx, sm, smm, sxm = 0, 0.0, 0.0, 0.0, 0.0
            for i in range(end - days, end):
                if np.isfinite(r[i, j]):
                    k += 1
                    sx += r[i, j]
                    sm += m[i]
                    smm += m[i] * m[i]
                    sxm += r[i, j] * m[i]
            if k < 0.8 * days:
                continue
            v = smm / k - (sm / k) ** 2
            b = (sxm / k - sx / k * sm / k) / v
            c = sx / k - b * sm / k
            q, s, ss = 0, 0.0, 0.0
            for i in range(end - far, end - near):
                if np.isfinite(r[i, j]):
                    e = r[i, j] - c - b * m[i]
                    q += 1
                    s += e
                    ss += e * e
            if q > 100:
                out[a, j] = s / q / np.sqrt(max(ss / q - (s / q) ** 2, 1e-16))
    return out


@njit(cache=True, parallel=True)
def _mean_of(x, at, days, least):
    p, n = len(at), x.shape[1]
    out = np.full((p, n), np.nan)
    for j in prange(n):
        for a in range(p):
            s, k = 0.0, 0
            for i in range(max(at[a] + 1 - days, 0), at[a] + 1):
                if np.isfinite(x[i, j]):
                    s += x[i, j]
                    k += 1
            if k >= least:
                out[a, j] = s / k
    return out


@njit(cache=True, parallel=True)
def _spread(high, low, close):
    """The bid and ask spread that high and low prices of two days imply (Corwin and Schultz 2012), below zero taken as none."""
    t, n = high.shape
    out = np.full((n, t), np.nan, np.float32).T
    k = 3 - 2 * np.sqrt(2.0)
    for j in prange(n):
        for i in range(1, t):
            h1, l1, h0, l0, c0 = high[i, j], low[i, j], high[i - 1, j], low[i - 1, j], close[i - 1, j]
            if not (h1 > 0 and l1 > 0 and h0 > 0 and l0 > 0 and c0 > 0):
                continue
            gap = max(0.0, l1 - c0) or min(0.0, h1 - c0)  # a move overnight is not part of the spread
            h1, l1 = h1 - gap, l1 - gap
            if l1 <= 0:
                continue
            b = np.log(h0 / l0) ** 2 + np.log(h1 / l1) ** 2
            g = np.log(max(h0, h1) / min(l0, l1)) ** 2
            a = (np.sqrt(2 * b) - np.sqrt(b)) / k - np.sqrt(g / k)
            out[i, j] = max(2 * (np.exp(a) - 1) / (1 + np.exp(a)), 0.0)
    return out


def average(m: Market) -> np.ndarray:
    """The market as these names make it: the plain average of their returns each day."""
    ok = np.isfinite(m.r)
    return np.where(ok, m.r, 0).sum(axis=1, dtype=float) / np.maximum(ok.sum(axis=1), 1)


class Scores:
    """Scores on the days `at`. Windows that several factors need are worked out once."""

    def __init__(self, m: Market, at: np.ndarray):
        self.m, self.at, self._kept = m, np.asarray(at, np.int64), {}
        self.market = average(m)

    def window(self, days: int, which: int) -> np.ndarray:
        if days not in self._kept:
            self._kept[days] = _window(self.m.r, self.market, self.at, days, max(int(days * 0.6), 12))
        return self._kept[days][which]

    def past(self, far: int, near: int = 0) -> np.ndarray:
        return between(self.m, self.at, far, near)

    def sector_past(self, days: int = 126) -> np.ndarray:
        """The average return of a name's sector."""
        own, out = self.past(days), np.full((len(self.at), len(self.m.names)), np.nan)
        for s in range(len(self.m.sector_names)):
            its = self.m.sectors == s
            if its.sum() >= 3:
                with np.errstate(invalid="ignore"):
                    ok = np.isfinite(own[:, its])
                    out[:, its] = np.where(ok, (np.where(ok, own[:, its], 0).sum(1) / np.maximum(ok.sum(1), 1))[:, None], np.nan)
        return out

    def peak(self, days: int = 252) -> np.ndarray:
        return _peak(self.m.level, self.at, days)

    def left_over(self) -> np.ndarray:
        return _left_over(self.m.r, self.market, self.at, 756, 252, 21)

    def same_month(self, first: int = 2, last: int = 5) -> np.ndarray:
        """Average return of the coming month in earlier years."""
        got = []
        for k in range(first, last + 1):
            x = np.full((len(self.at), len(self.m.names)), np.nan)
            ok = self.at >= 252 * k
            x[ok] = self.m.level[self.at[ok] - 252 * k + 21] / self.m.level[self.at[ok] - 252 * k] - 1
            got.append(x)
        x = np.stack(got)
        n = np.isfinite(x).sum(0)
        return np.where(n >= 3, np.where(np.isfinite(x), x, 0).sum(0) / np.maximum(n, 1), np.nan)

    def with_line(self, line: pd.Series, days: int = 252) -> np.ndarray:
        """How much each name moves with a line of daily returns once the market is out of both."""
        y, r = line.reindex(self.m.dates).to_numpy(float), np.asarray(self.m.r)
        out = np.full((len(self.at), r.shape[1]), np.nan)
        for a, d in enumerate(self.at):
            s = slice(max(d + 1 - days, 0), d + 1)
            ok = np.isfinite(y[s])
            if ok.sum() < 0.5 * days:
                continue
            x = r[s][ok]
            b = np.linalg.pinv(np.column_stack([np.ones(ok.sum()), self.market[s][ok], y[s][ok]]))[2] @ np.nan_to_num(x)
            out[a] = np.where(np.isfinite(x).mean(0) >= 0.8, b, np.nan)
        return out

    def dollars(self, days: int = 126) -> np.ndarray:
        x = _mean_of(self.m.dollars, self.at, days, days // 2)
        return np.log(np.where(x > 0, x, np.nan))

    def illiquid(self, days: int = 252) -> np.ndarray:
        """How far the price moves for each million dollars traded."""
        with np.errstate(divide="ignore", invalid="ignore"):
            x = np.where(self.m.dollars > 0, np.abs(self.m.r) / self.m.dollars * 1e6, np.nan).astype(np.float32)
            return np.log(_mean_of(x, self.at, days, days // 2) + 1e-12)

    def spread(self, days: int = 21) -> np.ndarray:
        return _mean_of(_spread(self.m.high, self.m.low, self.m.close), self.at, days, 12)

    def uneven(self, days: int = 252) -> np.ndarray:
        """How uneven the trading is: its swing over its average."""
        x = np.where(self.m.dollars > 0, self.m.dollars, np.nan).astype(np.float64)
        mean = _mean_of(x, self.at, days, days // 2)
        with np.errstate(invalid="ignore"):
            return np.sqrt(np.maximum(_mean_of(x * x, self.at, days, days // 2) - mean**2, 0)) / mean

    def overnight(self, days: int = 21) -> np.ndarray:
        """Return made while the market was shut, a day on average."""
        x = np.full_like(self.m.r, np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            x[1:] = self.m.open[1:] / self.m.close[:-1] - 1
        x[~np.isfinite(self.m.r) | (np.abs(x) > 1)] = np.nan
        return _mean_of(x, self.at, days, 12)
