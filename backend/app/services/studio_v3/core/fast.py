"""Compiled loops for `ta`. ta.py is also loaded alone in the strategy sandbox with numpy as its only import, so it works without these; the backend puts them in place on import."""

import numpy as np
from numba import njit

from . import ta


@njit(cache=True, nogil=True)
def _smooth_rows(out, v, seed, alpha):
    rows, cols = v.shape
    for j in range(cols):
        if seed[j] >= rows:
            continue
        last = out[seed[j], j]
        for t in range(seed[j] + 1, rows):
            x = v[t, j]
            if x - x == 0:  # finite
                last = last + alpha * (x - last)
            out[t, j] = last


ta.smooth_rows = _smooth_rows


@njit(cache=True, nogil=True)
def rolling_mean(x, n):
    """Mean of the last n rows of each column, missing while any of them is; running sums with the rounding error carried (as pandas does), exact where the window is constant."""
    rows, cols = x.shape
    out = np.full((rows, cols), np.nan)
    for j in range(cols):
        total = lost = 0.0
        holes = same = 0
        for t in range(rows):
            v = x[t, j]
            same = same + 1 if t and v == x[t - 1, j] else 1
            for sign, w in ((1.0, v), (-1.0, x[t - n, j] if t >= n else np.nan)):
                if not np.isfinite(w):
                    holes += int(sign) if sign > 0 or t >= n else 0
                    continue
                y = sign * w - lost
                s = total + y
                lost = (s - total) - y
                total = s
            if t >= n - 1 and holes == 0:
                out[t, j] = v if same >= n else total / n
    return out


@njit(cache=True, nogil=True)
def reorder(close, moves, fields, is_volume, order, clustered, decay):
    """Each column's days taken in `order` (only days it was listed, repeated if too few): new closes and the day's other fields with them."""
    rows, cols = close.shape
    new, rest = np.full((rows, cols), np.nan), np.full(fields.shape, np.nan)
    for j in range(cols):
        here = np.flatnonzero(np.isfinite(moves[:, j]))
        n = len(here)
        if n == 0:
            new[:, j] = close[:, j]
            continue
        src, k = np.empty(n, np.int64), 0
        for d in order:
            if k < n and np.isfinite(moves[d, j]):
                src[k] = d
                k += 1
        for i in range(k, n):
            src[i] = src[i % k] if k else here[i]
        step = np.empty(n)
        for i in range(n):
            step[i] = moves[src[i], j]
        if clustered:
            drift, base = 0.0, 0.0
            for d in here:
                drift += moves[d, j] / n
            for d in here:
                base += (moves[d, j] - drift) ** 2 / n
            if base > 0:
                z = (step - drift) / np.sqrt(base)
                z = z / max(1.0, np.mean(z**4) / 3) ** 0.25
                z = np.minimum(np.maximum(z, -6.0), 6.0)
                z /= z.std() or 1.0
                var = base
                for i in range(n):
                    r = np.sqrt(var) * z[i]
                    step[i] = drift + r
                    var = 0.02 * base + 0.98 * (decay * var + (1 - decay) * r * r)
        first = here[0] - 1
        level = close[first, j]
        new[first, j], rest[:, first, j] = level, fields[:, first, j]
        up = 0.0
        for i in range(n):
            up += step[i]
            at = level * np.exp(up)
            new[here[i], j] = at
            for f in range(len(fields)):
                rest[f, here[i], j] = fields[f, src[i], j] if is_volume[f] else at * fields[f, src[i], j] / close[src[i], j]
    return new, rest
