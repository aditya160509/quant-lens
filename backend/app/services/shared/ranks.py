"""Ranks and rank correlation, compiled."""

import numpy as np
from numba import njit


@njit(cache=True, nogil=True)
def average_ranks(x: np.ndarray) -> np.ndarray:
    """1 for the smallest; equal values share their mean rank. No empty values."""
    n = len(x)
    order = np.argsort(x)
    out = np.empty(n)
    a = 0
    while a < n:
        b = a + 1
        while b < n and x[order[b]] == x[order[a]]:
            b += 1
        for k in range(a, b):
            out[order[k]] = 0.5 * (a + b + 1)
        a = b
    return out


@njit(cache=True, nogil=True)
def spearman(x: np.ndarray, y: np.ndarray) -> float:
    """Rank correlation of the pairs where both are known; nothing with fewer than 4 or where one side never changes."""
    both = np.isfinite(x) & np.isfinite(y)
    if both.sum() < 4:
        return np.nan
    a, b = average_ranks(x[both]), average_ranks(y[both])
    a -= a.mean()
    b -= b.mean()
    size = np.sqrt((a * a).sum()) * np.sqrt((b * b).sum())
    return (a * b).sum() / size if size > 1e-12 else np.nan


@njit(cache=True, nogil=True)
def spearman_by(x: np.ndarray, y: np.ndarray, begins: np.ndarray) -> np.ndarray:
    """The rank correlation of each column of x with y, within each run of rows from one of `begins` to the next."""
    out = np.full((len(begins) - 1, x.shape[1]), np.nan)
    for g in range(len(begins) - 1):
        a, b = begins[g], begins[g + 1]
        for j in range(x.shape[1]):
            out[g, j] = spearman(x[a:b, j], y[a:b])
    return out
