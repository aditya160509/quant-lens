"""Compiled loops for `ta`. ta.py is also loaded alone in the strategy sandbox with numpy as its only import, so it works without these; the backend puts them in place on import."""

from numba import njit

from . import ta


@njit(cache=True)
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
