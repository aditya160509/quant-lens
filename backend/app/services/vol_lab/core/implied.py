"""Prices of options turned into volatility, and a smooth smile through them that cannot be arbitraged.

Everything is written against the forward F, as Black did in 1976: k = ln(K / F), and total variance w = volatility squared times years left.
The smile of one maturity is Gatheral's SVI, w(k) = a + b (rho (k - m) + sqrt((k - m)^2 + s^2)), fitted by the way of Zeliade: for each m and s the rest is a straight least squares."""

from __future__ import annotations

import math

import numpy as np
from numba import njit, prange

ROOT2 = math.sqrt(2)
ROOT2PI = math.sqrt(2 * math.pi)


@njit(cache=True)
def cdf(x):
    return 0.5 * math.erfc(-x / ROOT2)


@njit(cache=True)
def black(k, w, call):
    """An option's price in units of the forward, undiscounted. `w` is total variance."""
    x = math.exp(k)
    if w <= 0:
        return max(1 - x, 0.0) if call else max(x - 1, 0.0)
    s = math.sqrt(w)
    d = -k / s + s / 2
    c = cdf(d) - x * cdf(d - s)
    return c if call else c - 1 + x


@njit(cache=True)
def implied_one(price, k, years, call):
    """Volatility that gives this price (in units of the forward). NaN where no volatility does. Newton's steps kept inside a bracket, so it cannot run away."""
    x = math.exp(k)
    low = max(1 - x, 0.0) if call else max(x - 1, 0.0)
    if not (price > low + 1e-9 and price < (1.0 if call else x)) or years <= 0:
        return math.nan
    a, b = 1e-4, 1.0  # square roots of total variance
    while black(k, b * b, call) < price:
        b *= 2
        if b > 32:
            return math.nan
    s = 0.5 * (a + b)
    for _ in range(80):
        miss = black(k, s * s, call) - price
        if miss > 0:
            b = s
        else:
            a = s
        d = -k / s + s / 2
        slope = math.exp(-d * d / 2) / ROOT2PI
        t = s - miss / slope if slope > 1e-14 else -1.0
        t = t if a < t < b else 0.5 * (a + b)
        if abs(t - s) < 1e-13:
            s = t
            break
        s = t
    return s / math.sqrt(years)


@njit(cache=True, parallel=True)
def implied(price, k, years, call):
    out = np.empty(len(price))
    for i in prange(len(price)):
        out[i] = implied_one(price[i], k[i], years[i], call[i])
    return out


@njit(cache=True)
def svi(k, p):
    a, b, rho, m, s = p[0], p[1], p[2], p[3], p[4]
    return a + b * (rho * (k - m) + np.sqrt((k - m) ** 2 + s * s))


@njit(cache=True)
def _inner(k, w, u, m, s):
    """For a given m and s, the best a, b and rho under the bounds that keep variance positive and the wings from being too steep."""
    y = (k - m) / s
    z = np.sqrt(y * y + 1)
    n = np.empty((3, 3))
    v = np.empty(3)
    cols = (np.ones_like(y), y, z)
    for i in range(3):
        v[i] = np.sum(u * cols[i] * w)
        for j in range(3):
            n[i, j] = np.sum(u * cols[i] * cols[j])
    for i in range(3):
        n[i, i] += 1e-12
    g = np.linalg.solve(n, v)
    a, d, c = g[0], g[1], g[2]
    top = 2 * s  # Lee: total variance may not rise faster than 2 for each unit of k, so b (1 + |rho|) <= 2
    if not (0 <= c <= top and abs(d) <= min(c, top - c) and a >= 0):
        # the best point on the bounds: try each on its own and take the least miss
        best = np.inf
        keep = (max(np.sum(u * w) / np.sum(u), 0.0), 0.0, 0.0)
        for f in range(-20, 21):
            r = f / 20 * 0.999
            q = r * y + z  # c (rho y + z)
            sw, sq, sqq, sy, sqy = np.sum(u), np.sum(u * q), np.sum(u * q * q), np.sum(u * w), np.sum(u * q * w)
            det = sw * sqq - sq * sq
            cc = (sw * sqy - sq * sy) / det if det > 1e-18 else 0.0
            cc = min(max(cc, 0.0), top / (1 + abs(r)))
            aa = (sy - cc * sq) / sw
            if aa < 0:
                aa = 0.0
                cc = min(max(sqy / sqq if sqq > 0 else 0.0, 0.0), top / (1 + abs(r)))
            e = np.sum(u * (aa + cc * q - w) ** 2)
            if e < best:
                best = e
                keep = (aa, r * cc, cc)
        a, d, c = keep
    miss = np.sum(u * (a + d * y + c * z - w) ** 2)
    return miss, a, d, c


@njit(cache=True)
def fit_svi(k, w, u):
    """SVI through the points (k, w), each counted by u: a grid for m and s, then a few rounds of closing in. Returns a, b, rho, m, s."""
    out = np.full(5, np.nan)
    if len(k) < 4:
        return out
    lo, hi = k.min(), k.max()
    wide = max(hi - lo, 0.02)
    mc, sc, mr, sr = 0.5 * (lo + hi), math.log(max(0.25 * wide, 0.01)), 0.5 * wide, 2.0
    best = np.inf
    for _ in range(7):
        mb, sb = mc, sc
        for i in range(-6, 7):
            m = min(max(mc + mr * i / 6, lo), hi)  # with its centre outside the strikes a smile is a wing and nothing else
            for j in range(-6, 7):
                q = sc + sr * j / 6
                s = math.exp(q)
                if s < 0.004 or s > 3:
                    continue
                miss, a, d, c = _inner(k, w, u, m, s)
                if miss < best:
                    best = miss
                    mb, sb = m, q
                    b = c / s
                    out[0], out[1], out[2], out[3], out[4] = a, b, (d / c if c > 1e-14 else 0.0), m, s
        mc, sc = mb, sb
        mr *= 0.38
        sr *= 0.38
    return out


@njit(cache=True)
def bends(k, p):
    """Durrleman's g. The smile can be arbitraged where it is below zero."""
    a, b, rho, m, s = p[0], p[1], p[2], p[3], p[4]
    r = np.sqrt((k - m) ** 2 + s * s)
    w = a + b * (rho * (k - m) + r)
    d1 = b * (rho + (k - m) / r)
    d2 = b * s * s / r**3
    return (1 - k * d1 / (2 * w)) ** 2 - d1 * d1 / 4 * (1 / w + 0.25) + d2 / 2


def fitted(k: np.ndarray, vol: np.ndarray, years: float, weight: np.ndarray | None = None) -> np.ndarray:
    """SVI through volatilities. A smile that could be arbitraged, eight steps to each side, is flattened until it cannot."""
    w = vol * vol * years
    u = np.ones_like(k) if weight is None else np.asarray(weight, float) / np.max(weight)
    u = u / np.maximum(4 * w * years, 1e-12)  # misses counted in points of volatility, not of variance
    u = u / u.max()
    p = fit_svi(k.astype(float), w.astype(float), u.astype(float))
    wide = 8 * math.sqrt(float(np.interp(0, k, w)))
    grid = np.linspace(min(-wide, k.min()), max(wide, k.max()), 401)
    for _ in range(12):
        if not np.isfinite(p).all() or bends(grid, p).min() >= -1e-9:
            break
        w = 0.8 * w + 0.2 * np.average(w, weights=u)
        p = fit_svi(k.astype(float), w.astype(float), u.astype(float))
    return p


def smile(k, p, years: float):
    return np.sqrt(np.maximum(svi(np.asarray(k, float), p), 1e-10) / years)


def at_delta(p: np.ndarray, years: float, delta: float, call: bool) -> tuple[float, float]:
    """Where the smile has an option of this delta (0.25 for 25), and the volatility there."""
    grid = np.linspace(-6, 6, 1201) * math.sqrt(max(float(svi(np.zeros(1), p)[0]), 1e-8))
    s = np.sqrt(np.maximum(svi(grid, p), 1e-10))
    d = np.array([cdf(x) for x in (-grid / s + s / 2)])
    d = d if call else 1 - d
    i = int(np.argmin(np.abs(d - delta)))
    return float(grid[i]), float(s[i] / math.sqrt(years))


def density(p: np.ndarray, k: np.ndarray) -> np.ndarray:
    """How likely the market makes each ln(price / forward), per unit of k (Breeden and Litzenberger 1978), from the smile's own slope and bend."""
    w = np.maximum(svi(k, p), 1e-10)
    d2 = -k / np.sqrt(w) - np.sqrt(w) / 2
    return np.maximum(bends(k, p), 0) / np.sqrt(2 * np.pi * w) * np.exp(-d2 * d2 / 2)


@njit(cache=True)
def strip(k, price, call):
    """Variance to the maturity from every out-of-the-money option together, as Cboe works out the VIX: twice the sum of price over strike squared times the gap between strikes. In units of the forward."""
    n = len(k)
    x = np.exp(k)
    t = 0.0
    for i in range(n):
        gap = x[1] - x[0] if i == 0 else x[n - 1] - x[n - 2] if i == n - 1 else (x[i + 1] - x[i - 1]) / 2
        t += gap / (x[i] * x[i]) * price[i]
    near = 0  # the strike at or under the forward
    for i in range(n):
        if x[i] <= 1:
            near = i
    return 2 * t - (1 / x[near] - 1) ** 2


def free(k: np.ndarray, vol: np.ndarray, years: float) -> float:
    """Volatility to the maturity from the whole smile, no model of the price. `k` sorted, out of the money on both sides."""
    w = vol * vol * years
    price = np.array([black(a, b, a > 0) for a, b in zip(k, w, strict=True)])
    v = strip(k, price, k > 0) / years
    return math.sqrt(v) if v > 0 else math.nan


@njit(cache=True)
def ssvi(k, theta, rho, eta, gamma):
    """Gatheral and Jacquier's surface: every maturity from its middle variance theta and three numbers for all."""
    phi = eta / (theta**gamma * (1 + theta) ** (1 - gamma))
    return theta / 2 * (1 + rho * phi * k + np.sqrt((phi * k + rho) ** 2 + 1 - rho * rho))


@njit(cache=True)
def _miss(k, w, u, theta, rho, eta, gamma):
    t = 0.0
    for i in range(len(k)):
        phi = eta / (theta[i] ** gamma * (1 + theta[i]) ** (1 - gamma))
        v = theta[i] / 2 * (1 + rho * phi * k[i] + math.sqrt((phi * k[i] + rho) ** 2 + 1 - rho * rho))
        t += u[i] * (v - w[i]) ** 2
    return t


@njit(cache=True)
def fit_ssvi(k, w, u, theta):
    """One surface through every maturity that cannot be arbitraged: rho, eta and gamma, with eta (1 + |rho|) <= 2 and gamma in (0, 1/2] as their theorem asks."""
    best, r0, e0, g0 = np.inf, 0.0, 0.7, 0.35
    rr, er, gr = 0.95, 0.7, 0.3
    for _ in range(8):
        r1, e1, g1 = r0, e0, g0
        for i in range(-5, 6):
            rho = r0 + rr * i / 5
            if abs(rho) > 0.97:
                continue
            for j in range(-5, 6):
                eta = e0 + er * j / 5
                if eta <= 0.01 or eta * (1 + abs(rho)) > 2:
                    continue
                for h in range(-3, 4):
                    gamma = g0 + gr * h / 3
                    if gamma < 0.02 or gamma > 0.5:
                        continue
                    e = _miss(k, w, u, theta, rho, eta, gamma)
                    if e < best:
                        best = e
                        r1, e1, g1 = rho, eta, gamma
        r0, e0, g0 = r1, e1, g1
        rr *= 0.45
        er *= 0.45
        gr *= 0.45
    return r0, e0, g0


GREEKS = ("delta", "gamma", "vega", "theta", "rho", "vanna", "volga")


def greeks(spot: float, strike: float, years: float, vol: float, rate: float, carry: float, call: bool) -> dict[str, float]:
    """Price and sensitivities of a European option. Vega, vanna and volga are for one point of volatility, theta for one day, rho for one point of interest."""
    s = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - carry) * years) / s + s / 2
    d2, q, r = d1 - s, math.exp(-carry * years), math.exp(-rate * years)
    pdf, side = math.exp(-d1 * d1 / 2) / ROOT2PI, 1 if call else -1
    price = side * (spot * q * cdf(side * d1) - strike * r * cdf(side * d2))
    vega = spot * q * pdf * math.sqrt(years)
    return {
        "price": price, "delta": side * q * cdf(side * d1), "gamma": q * pdf / (spot * s), "vega": vega / 100,
        "theta": (-spot * q * pdf * vol / (2 * math.sqrt(years)) - side * rate * strike * r * cdf(side * d2) + side * carry * spot * q * cdf(side * d1)) / 365,
        "rho": side * strike * years * r * cdf(side * d2) / 100, "vanna": -q * pdf * d2 / vol / 100, "volga": vega * d1 * d2 / vol / 1e4,
    }
