"""Regression discontinuity, written from the papers: Calonico, Cattaneo and Titiunik (2014) for the estimate and its ranges, Calonico, Cattaneo and Farrell (2020) for the width, Imbens and Kalyanaraman (2012) for the older width, Cattaneo, Jansson and Ma (2020) for the density."""

from __future__ import annotations

from typing import Any

import numpy as np
from numba import njit
from scipy import stats

from .base import Cannot


def _k(u: np.ndarray) -> np.ndarray:
    return np.maximum(1 - np.abs(u), 0.0)


@njit(cache=True)
def _nearest(x: np.ndarray, y: np.ndarray, most: int = 3) -> np.ndarray:
    """How far each value is from its three nearest neighbours in the score, scaled to be a fair guess of its own noise. `x` is sorted, and ties come in together."""
    n = len(x)
    out = np.empty(n)
    for i in range(n):
        lo, hi, total, count = i, i, 0.0, 0
        while count < min(most, n - 1):
            left = x[i] - x[lo - 1] if lo > 0 else np.inf
            right = x[hi + 1] - x[i] if hi < n - 1 else np.inf
            d = min(left, right)
            while lo > 0 and x[i] - x[lo - 1] <= d:
                lo -= 1
                total += y[lo]
                count += 1
            while hi < n - 1 and x[hi + 1] - x[i] <= d:
                hi += 1
                total += y[hi]
                count += 1
        out[i] = np.sqrt(count / (count + 1)) * (y[i] - total / count)
    return out


def _side(x: np.ndarray, y: np.ndarray, noise: np.ndarray, o: int, nu: int, o_b: int, h_v: float, h_b: float, scale: float) -> tuple[float, float, float]:
    """Spread, bias and the guard against a bias that is close to 0, for one side of the line."""
    w = _k(x / h_v)
    v = w > 0
    r = np.vander(x[v], o + 1, increasing=True)
    inv = np.linalg.pinv(r.T @ (r * w[v, None]))
    q = r * w[v, None]
    spread = (inv @ (q.T * noise[v] ** 2) @ q @ inv)[nu, nu]
    const = h_v**nu * (inv @ (q.T @ (x[v] / h_v) ** (o + 1)))[nu]
    w = _k(x / h_b)
    b = w > 0
    r = np.vander(x[b], o_b + 1, increasing=True)
    q = r * w[b, None]
    inv = np.linalg.pinv(r.T @ q)
    beta = inv @ (q.T @ y[b])
    guard = 3 * const**2 * (inv @ (q.T * noise[b] ** 2) @ q @ inv)[o + 1, o + 1] if scale else 0.0
    much = 2 * (o + 1 - nu)
    return (2 * nu + 1) * h_v ** (2 * nu + 1) * spread, much**0.5 * const * beta[o + 1], much * guard


def widths(xl: np.ndarray, yl: np.ndarray, xr: np.ndarray, yr: np.ndarray) -> tuple[float, float]:
    """The width with the smallest expected error for the estimate, and the one for its bias."""
    x = np.r_[xl, xr]
    nl, nr = _nearest(xl, yl), _nearest(xr, yr)
    start = min(2.576 * min(x.std(ddof=1), stats.iqr(x) / 1.349) * len(x) ** -0.2, np.abs(x).max())
    for side in (xl, xr):  # a first look must hold enough points on both sides
        start = max(start, np.sort(np.abs(side))[min(20, len(side) - 1)] * 1.0001)

    def best(o: int, nu: int, o_b: int, bl: float, br: float, scale: float) -> float:
        vl, sl, rl = _side(xl, yl, nl, o, nu, o_b, start, bl, scale)
        vr, sr, rr = _side(xr, yr, nr, o, nu, o_b, start, br, scale)
        return ((vl + vr) / ((sr - sl) ** 2 + scale * (rl + rr))) ** (1 / (2 * o + 3))

    d = best(3, 3, 4, np.abs(xl).max() * 1.0001, np.abs(xr).max() * 1.0001, 0)
    b = best(2, 2, 3, d, d, 1)
    return best(1, 0, 2, b, b, 1), b


def ik(x: np.ndarray, y: np.ndarray) -> float:
    """The width of Imbens and Kalyanaraman (2012), for a triangular kernel."""
    n, right = len(x), x >= 0
    h = 1.84 * x.std(ddof=1) * n**-0.2
    near = np.abs(x) <= h
    f = near.sum() / (2 * n * h)
    s2 = (y[near & right].var(ddof=1) * (near & right).sum() + y[near & ~right].var(ddof=1) * (near & ~right).sum()) / near.sum()
    med = {s: np.median(x[right == s]) for s in (True, False)}
    mid = (x >= med[False]) & (x <= med[True])
    cubic = np.column_stack([np.ones(mid.sum()), right[mid], x[mid], x[mid] ** 2, x[mid] ** 3])
    third = 6 * np.linalg.lstsq(cubic, y[mid], rcond=None)[0][4]
    bend, guard = {}, 0.0
    for s in (True, False):
        h2 = 3.56 * (s2 / (f * max(third**2, 1e-300))) ** (1 / 7) * (right == s).sum() ** (-1 / 7)
        m = (right == s) & (np.abs(x) <= h2)
        if m.sum() < 5:
            m = right == s
        bend[s] = 2 * np.polyfit(x[m], y[m], 2)[0]
        guard += 2160 * s2 / (m.sum() * min(h2, np.abs(x[m]).max()) ** 4)
    return float(3.4375 * (2 * s2 / (f * ((bend[True] - bend[False]) ** 2 + guard))) ** 0.2 * n**-0.2)


def _end(x: np.ndarray, y: np.ndarray, h: float, b: float) -> tuple[float, float, float, float, int]:
    """One side at the line: plain and bias-corrected values, and their variances."""
    wh, wb = _k(x / h), _k(x / b)
    m = (wh > 0) | (wb > 0)
    x, y, wh, wb = x[m], y[m], wh[m], wb[m]
    p, q = np.vander(x, 2, increasing=True), np.vander(x, 3, increasing=True)
    ip, iq = np.linalg.pinv(p.T @ (p * wh[:, None])), np.linalg.pinv(q.T @ (q * wb[:, None]))
    plain = (ip @ (p * wh[:, None]).T)[0]
    curve = (iq @ (q * wb[:, None]).T)[2]  # weights that give half the second slope
    fixed = plain - (plain @ x**2) * curve
    # noise from the curve, each row's miss scaled up by its own pull (HC3): neighbours give 8 false alarms in 100 where a side is thin, this 6
    hat = np.einsum("ij,jk,ik->i", q, iq, q) * wb
    noise = np.where(wb > 0, (y - q @ (iq @ (q.T @ (wb * y)))) / np.maximum(1 - hat, 0.05), 0.0)
    return plain @ y, fixed @ y, (plain**2 * noise**2).sum(), (fixed**2 * noise**2).sum(), int((wh > 0).sum())


def jump(x: np.ndarray, y: np.ndarray, h: float | None = None, b: float | None = None, enough: int = 10) -> dict[str, Any]:
    """The jump in y where x passes 0, by lines on each side, with ranges that allow for the bend the lines miss. Uses the best width when none is given."""
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    cut = np.searchsorted(x, 0.0)
    xl, yl, xr, yr = x[:cut], y[:cut], x[cut:], y[cut:]
    if len(xl) < 20 or len(xr) < 20:
        raise Cannot(f"There are {len(xl)} rows below the line and {len(xr)} at or above it. Each side needs 20 or more")
    if y.std() == 0:
        raise Cannot("Every row has the same outcome")
    if h is None:
        h, b = widths(xl, yl, xr, yr)
    b = max(b or h, 1e-300)
    left, right = _end(xl, yl, h, b), _end(xr, yr, h, b)
    if min(left[4], right[4]) < enough:
        raise Cannot(f"Within {h:.3g} of the line there are {left[4]} rows below and {right[4]} above. That is too few for a line")
    fixed, se = right[1] - left[1], (left[3] + right[3]) ** 0.5
    return {"est": float(right[0] - left[0]), "se_plain": float((left[2] + right[2]) ** 0.5), "fixed": float(fixed), "se": float(se), "lo": float(fixed - 1.959964 * se), "hi": float(fixed + 1.959964 * se), "p": float(2 * stats.norm.sf(abs(fixed / se))), "h": float(h), "b": float(b), "left": left[4], "right": right[4], "at_left": float(left[0]), "at_right": float(right[0])}


def density(x: np.ndarray) -> dict[str, float] | None:
    """Are there more rows just past the line than just short of it? The slope of the running share of rows, by curves on each side, with ranges from each row's pull (Cattaneo, Jansson and Ma 2020)."""
    n = len(x)
    x = np.sort(x)
    cut = np.searchsorted(x, 0.0)
    share = (np.arange(n) + 1) / n
    out = []
    for side in (np.arange(cut), np.arange(cut, n)):
        if len(side) < 50:
            return None
        v = x[side]
        h = max(3 * min(v.std(ddof=1), stats.iqr(v) / 1.349) * len(v) ** (-1 / 9), np.sort(np.abs(v))[min(40, len(v) - 1)])
        w = _k(v / h)
        m = w > 0
        r = np.vander(v[m] / h, 4, increasing=True)
        pull = (np.linalg.pinv(r.T @ (r * w[m, None])) @ (r * w[m, None]).T)[1] / h  # weights of the slope at the line
        at = side[m]
        slope = pull @ share[at]
        after = np.zeros(n)  # each row lifts the share of every row at or after it
        after[at] = pull
        mine = np.cumsum(after[::-1])[::-1] / n
        out.append((slope, n / (n - 1) * ((mine - mine.mean()) ** 2).sum()))
    (left, vl), (right, vr) = out
    t = (right - left) / (vl + vr) ** 0.5
    return {"left": float(left), "right": float(right), "t": float(t), "p": float(2 * stats.norm.sf(abs(t)))}


def bins(x: np.ndarray, y: np.ndarray, count: int = 20) -> list[dict[str, Any]]:
    """Averages in groups of about equal size on each side."""
    out = []
    for name, m in (("Below", x < 0), ("Above", x >= 0)):
        order = np.argsort(x[m])
        for part in np.array_split(order, min(count, m.sum() // 5)):
            out.append({"x": float(x[m][part].mean()), "y": float(y[m][part].mean()), "group": name})
    return out
