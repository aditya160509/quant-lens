"""Exposure held at a steady risk, tested with costs and a day's delay, and the losses and lows that a position can meet."""

from __future__ import annotations

import math

import numpy as np
from numba import njit, prange

from app.services.shared.cores import every_core


@njit(cache=True)
def exposures(vol, target, most, band, every):
    """What to hold each evening: target over forecast, up to `most`, changed on every n-th day and only when it is off by more than `band` of itself."""
    n = len(vol)
    w = np.zeros(n)
    now = 0.0
    for i in range(n):
        if vol[i] > 0 and (i % every == 0 or now == 0):
            want = min(target / vol[i], most)
            if now == 0 or abs(want - now) > band * now:
                now = want
        w[i] = now
    return w


def ran(w: np.ndarray, r: np.ndarray, cash: np.ndarray, cost: float) -> tuple[np.ndarray, float]:
    """Daily returns of an exposure decided one evening and traded at the next one's close, so no trade is made at the price that called for it; the rest in cash, borrowed at the cash rate, and how often the whole is traded in a year. The exposure drifts with the price between changes."""
    held = np.r_[w[0], w[:-2]]
    out = held * r[1:] + (1 - held) * cash[1:]
    drift = np.r_[held[0], held[1:]]
    was = np.r_[0.0, held[:-1] * (1 + r[1:-1]) / (1 + out[:-1])]
    trade = np.abs(drift - was)
    trade[0] = 0
    return np.r_[0.0, out - trade * cost], float(trade.sum() / len(out) * 252)


def figures(r: np.ndarray, cash: np.ndarray, per_year: int = 252) -> dict[str, float]:
    x = r - cash
    w = np.cumprod(1 + r)
    m = r[len(r) % 21 :].reshape(-1, 21).sum(1)
    q = np.sort(m)
    k = max(int(0.05 * len(q)), 1)
    v = np.sqrt(np.array([x[max(0, i - 62) : i + 1].var() for i in range(62, len(x), 21)]) * per_year)
    return {"ret": float(w[-1] ** (per_year / len(r)) - 1), "vol": float(x.std() * math.sqrt(per_year)), "sharpe": float(x.mean() / x.std() * math.sqrt(per_year)) if x.std() > 0 else math.nan, "fall": float((w / np.maximum.accumulate(w) - 1).min()), "bad": float(q[:k].mean()), "good": float(q[-k:].mean()), "wobble": float(v.std())}


def tail(z: np.ndarray, share: float) -> tuple[float, float]:
    """The loss passed with chance `share`, and the average loss beyond it, in steps, for losses z > 0 is bad. A Pareto tail fitted by probability-weighted moments to the worst tenth, where there are enough days (McNeil and Frey 2000)."""
    x = np.sort(z)[::-1]
    n = len(x)
    k = int(0.1 * n)
    if n < 500 or share >= 0.1:
        q = float(np.quantile(z, 1 - share))
        return q, float(z[z >= q].mean())
    u = x[k]
    y = np.sort(x[:k] - u)
    b0 = y.mean()
    b1 = float((y * (1 - (np.arange(1, k + 1) - 0.35) / k)).mean())
    xi = 2 - b0 / (b0 - 2 * b1)
    beta = 2 * b0 * b1 / (b0 - 2 * b1)
    xi = min(max(xi, -0.4), 0.8)
    q = u + beta / xi * ((share * n / k) ** (-xi) - 1) if abs(xi) > 1e-6 else u - beta * math.log(share * n / k)
    return float(q), float((q + beta - xi * u) / (1 - xi))


@every_core
def futures(z, path, draws, seed):
    """Drawn futures: days taken at random from past steps, each in the size forecast for that day ahead. Returns the end and the lowest point of each, in logs."""
    h = len(path)
    end, low = np.empty(draws), np.empty(draws)
    for d in prange(draws):
        np.random.seed(seed + d)
        s, m = 0.0, 0.0
        scale = 1.0
        for i in range(h):
            x = z[np.random.randint(len(z))]
            s += x * math.sqrt(path[i]) * scale
            scale = math.sqrt(max(0.94 * scale * scale + 0.06 * x * x * scale * scale, 0.05))  # loud days make the next ones louder
            m = min(m, s)
        end[d], low[d] = s, m
    return end, low
