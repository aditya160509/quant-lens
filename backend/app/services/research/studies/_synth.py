"""Synthetic control in five kinds. Each is one function from the unit and its donors to what the unit would have done, so the treated unit and every placebo go through the very same one."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numba import njit


@njit(cache=True, nogil=True)
def weights(a: np.ndarray, b: np.ndarray, ridge: float) -> np.ndarray:
    """Shares that are never negative and sum to one, with the smallest |a w - b|^2 + ridge |w|^2. Accelerated projected gradient, stopped when no other mix could do better by more than one part in ten million."""
    n = a.shape[1]
    v = np.ones(n) / np.sqrt(n)
    top = 0.0
    for _ in range(40):
        u = a.T @ (a @ v)
        top = np.sqrt((u * u).sum())
        if top == 0:
            break
        v = u / top
    step = 1 / (1.05 * top + ridge + 1e-300)
    w = np.ones(n) / n
    z, t = w.copy(), 1.0
    scale = (b * b).sum() + 1e-300
    for k in range(20000):
        grad = a.T @ (a @ z - b) + ridge * z
        x = z - step * grad
        s = np.sort(x)[::-1]
        c = np.cumsum(s) - 1
        r = n
        while r > 1 and s[r - 1] * r <= c[r - 1]:
            r -= 1
        new = np.maximum(x - c[r - 1] / r, 0.0)
        if ((z - new) * (new - w)).sum() > 0:  # momentum points the wrong way: start it again
            t = 1.0
        t2 = (1 + np.sqrt(1 + 4 * t * t)) / 2
        z = new + (t - 1) / t2 * (new - w)
        w, t = new, t2
        if k % 25 == 24:
            g = a.T @ (a @ w - b) + ridge * w
            if (g * w).sum() - g.min() < 1e-7 * scale:
                break
    return w


@njit(cache=True, nogil=True)
def _shrink(m: np.ndarray, cut: float) -> np.ndarray:
    """`m` with each of its singular values made smaller by `cut`."""
    val, vec = np.linalg.eigh(m @ m.T)
    s = np.sqrt(np.maximum(val, 0.0))
    keep = np.where(s > cut, (s - cut) / np.maximum(s, 1e-300), 0.0)
    return ((vec * keep) @ vec.T) @ m


@njit(cache=True, nogil=True)
def complete(y: np.ndarray, hidden: int, cut: float, start: np.ndarray, rounds: int) -> tuple:
    """Athey and others (2021): time by unit, the first unit unseen from row `hidden` on. Unit and time parts plus a part of low rank."""
    t, n = y.shape
    low = start.copy()
    unit, time = np.zeros(n), np.zeros(t)
    full = y.copy()
    for _ in range(rounds):
        for r in range(hidden, t):
            full[r, 0] = low[r, 0] + unit[0] + time[r]
        for r in range(t):
            time[r] = (full[r] - low[r] - unit).mean()
        for c in range(n):
            unit[c] = (full[:, c] - low[:, c] - time).mean()
        base = np.empty((t, n))
        for r in range(t):
            for c in range(n):
                base[r, c] = full[r, c] - unit[c] - time[r]
        new = _shrink(base, cut)
        moved = np.abs(new - low).max()
        low = new
        if moved < 1e-5 * (np.abs(y).max() + 1e-300):
            break
    out = np.empty(t)
    for r in range(t):
        out[r] = low[r, 0] + unit[0] + time[r]
    return out, low


def alike(y: np.ndarray, x: np.ndarray, pre: int, most: int = 100) -> np.ndarray:
    """The donors whose path before the start is closest to the unit's. More than a hundred fit anything by accident, and take long."""
    return np.arange(x.shape[1]) if x.shape[1] <= most else np.sort(np.argsort(((x[:pre] - y[:pre, None]) ** 2).sum(0))[:most])


def classic(y: np.ndarray, x: np.ndarray, pre: int) -> np.ndarray:
    return x @ weights(x[:pre], y[:pre], 0.0)


def level(y: np.ndarray, x: np.ndarray, pre: int) -> np.ndarray:
    """Classic, on what is left after each unit's own average before the start (Ferman and Pinto 2021)."""
    x, m = x - x[:pre].mean(0), y[:pre].mean()
    return m + x @ weights(x[:pre], y[:pre] - m, 0.0)


def _ridge(y: np.ndarray, x: np.ndarray, pre: int, grid: np.ndarray, w: np.ndarray) -> np.ndarray:
    mid = x.mean(1, keepdims=True)
    c = x - mid
    val, vec = np.linalg.eigh(c[:pre] @ c[:pre].T)
    miss = vec.T @ (y[:pre] - x[:pre] @ w)
    return (x @ w)[:, None] + c @ (c[:pre].T @ (vec @ (miss[:, None] / (np.maximum(val, 0)[:, None] + grid * max(val[-1], 1e-300)))))


def ridge(y: np.ndarray, x: np.ndarray, pre: int) -> np.ndarray:
    """Classic, with what it still misses before the start corrected by a ridge line (Ben-Michael, Feller and Rothstein 2021). How much is chosen on the last quarter of the time before."""
    grid = np.logspace(-6, 2, 17)
    cut = pre - max(1, pre // 4)
    tried = _ridge(y[:pre], x[:pre], cut, grid, weights(x[:cut], y[:cut], 0.0))
    best = grid[[int(np.argmin(((tried[cut:] - y[cut:pre, None]) ** 2).mean(0)))]]
    return _ridge(y, x, pre, best, weights(x[:pre], y[:pre], 0.0))[:, 0]


def did(y: np.ndarray, x: np.ndarray, pre: int) -> np.ndarray:
    """Synthetic difference in differences (Arkhangelsky and others 2021): weights on donors and on earlier times, both with a free level."""
    post = len(y) - pre
    noise = np.diff(x[:pre], axis=0).std() if pre > 1 else 0.0
    a, b = x[:pre] - x[:pre].mean(0), y[:pre] - y[:pre].mean()
    w = weights(a, b, post**0.5 * noise**2 * pre)
    q, late = x[:pre].T, x[pre:].mean(0)
    early = weights(q - q.mean(0), late - late.mean(), 1e-12 * noise**2 * x.shape[1])
    synth = x @ w
    return synth + early @ (y[:pre] - synth[:pre])


KINDS: dict[str, tuple[str, Callable]] = {"classic": ("Classic", classic), "level": ("With a free level", level), "ridge": ("Ridge-corrected", ridge), "did": ("Synthetic difference in differences", did)}


def completer(x: np.ndarray, pre: int) -> Callable:
    """Matrix completion for these donors. How much to shrink is chosen once, on donors whose last quarter before the start is hidden, so it cannot favour the treated unit."""
    x = np.ascontiguousarray(x[:, :100])
    top = np.linalg.norm(x - x.mean(0) - x.mean(1, keepdims=True) + x.mean(), 2)
    cut, zero = pre - max(1, pre // 4), np.zeros_like(x)
    some = np.linspace(0, x.shape[1] - 1, min(8, x.shape[1])).astype(int)
    best, least = top / 10, np.inf
    for share in (0.5, 0.2, 0.1, 0.05, 0.02, 0.01):
        miss = 0.0
        for j in some:
            order = np.r_[j, np.delete(np.arange(x.shape[1]), j)]
            got, _ = complete(np.ascontiguousarray(x[:pre, order]), cut, share * top, zero[:pre], 60)
            miss += ((got[cut:] - x[cut:pre, j]) ** 2).mean()
        if miss < least:
            best, least = share * top, miss
    return lambda y, x, pre: complete(np.column_stack([y, x]), pre, best, np.zeros((len(y), x.shape[1] + 1)), 200)[0]
