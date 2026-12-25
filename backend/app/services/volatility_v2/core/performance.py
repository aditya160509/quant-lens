"""Performance primitives for Volatility V2.

The module is intentionally dependency-light. If numba is unavailable, the
public wrappers still work with NumPy fallbacks so feature execution does not
break in constrained environments.
"""

from __future__ import annotations

import math
import os

os.environ.setdefault("NUMBA_CACHE_DIR", "/tmp/numba_cache_vol_v2")

import numpy as np

try:
    from scipy.linalg import solve_triangular
except ImportError:  # pragma: no cover
    solve_triangular = None

try:  # pragma: no cover - exercised only when numba is installed.
    from numba import njit, prange
except ImportError:  # pragma: no cover
    njit = None
    prange = range


def _identity_decorator(*_args, **_kwargs):
    def wrap(fn):
        return fn

    return wrap


_jit = njit(cache=True, fastmath=False) if njit else _identity_decorator()


@_jit
def newey_west_lrv_jit(x: np.ndarray, bandwidth: int) -> float:
    n = len(x)
    if n < 2:
        return 0.0
    mu = 0.0
    for i in range(n):
        mu += x[i]
    mu /= n
    gamma0 = 0.0
    for i in range(n):
        v = x[i] - mu
        gamma0 += v * v
    gamma0 /= n
    lrv = gamma0
    max_lag = min(bandwidth, n - 1)
    for lag in range(1, max_lag + 1):
        cov = 0.0
        for t in range(lag, n):
            cov += (x[t] - mu) * (x[t - lag] - mu)
        cov /= n
        weight = 1.0 - lag / (bandwidth + 1.0)
        lrv += 2.0 * weight * cov
    return max(lrv, 0.0)


@_jit
def sjm_viterbi(dist: np.ndarray, jump_penalty: float) -> np.ndarray:
    t_len, k_len = dist.shape
    cost = np.empty((t_len, k_len), dtype=np.float64)
    back = np.zeros((t_len, k_len), dtype=np.int64)
    for k in range(k_len):
        cost[0, k] = dist[0, k]
    for t in range(1, t_len):
        for k in range(k_len):
            best_cost = 1e300
            best_prev = 0
            for j in range(k_len):
                pen = jump_penalty * np.float64(j != k)
                val = cost[t - 1, j] + pen
                if val < best_cost:
                    best_cost = val
                    best_prev = j
            cost[t, k] = dist[t, k] + best_cost
            back[t, k] = best_prev
    path = np.empty(t_len, dtype=np.int64)
    best = 0
    best_cost = cost[t_len - 1, 0]
    for k in range(1, k_len):
        if cost[t_len - 1, k] < best_cost:
            best_cost = cost[t_len - 1, k]
            best = k
    path[t_len - 1] = best
    for t in range(t_len - 2, -1, -1):
        path[t] = back[t + 1, path[t + 1]]
    return path


@_jit
def rolling_rank_pct_last_jit(arr: np.ndarray, window: int) -> np.ndarray:
    n = len(arr)
    out = np.empty(n, dtype=np.float64)
    for i in range(n):
        out[i] = np.nan
    for i in range(window - 1, n):
        last = arr[i]
        if math.isnan(last) or math.isinf(last):
            continue
        count = 0
        rank = 0
        for j in range(i - window + 1, i + 1):
            v = arr[j]
            if math.isnan(v) or math.isinf(v):
                continue
            count += 1
            if v <= last:
                rank += 1
        if count > 0:
            out[i] = rank / count * 100.0
    return out


@_jit
def dcc_neg_ll_jit(z: np.ndarray, qbar: np.ndarray, a: float, b: float) -> float:
    n_t, n = z.shape
    q = qbar.copy()
    ll = 0.0
    one_minus = 1.0 - a - b
    for t in range(1, n_t):
        for i in range(n):
            for j in range(n):
                q[i, j] = one_minus * qbar[i, j] + a * z[t - 1, i] * z[t - 1, j] + b * q[i, j]
        d = np.empty(n, dtype=np.float64)
        for i in range(n):
            d[i] = math.sqrt(max(q[i, i], 1e-12))
        rmat = np.empty((n, n), dtype=np.float64)
        for i in range(n):
            for j in range(n):
                rmat[i, j] = q[i, j] / (d[i] * d[j])
        sign, logdet = np.linalg.slogdet(rmat)
        if sign <= 0:
            return 1e9
        inv = np.linalg.inv(rmat)
        quad = 0.0
        for i in range(n):
            tmp = 0.0
            for j in range(n):
                tmp += inv[i, j] * z[t, j]
            quad += z[t, i] * tmp
        ll += logdet + quad
    return 0.5 * ll


def build_var_design_matrix(arr: np.ndarray, p: int) -> tuple[np.ndarray, np.ndarray]:
    arr = np.ascontiguousarray(arr, dtype=float)
    idx = np.arange(p, len(arr))
    lag_stack = np.hstack([arr[idx - lag] for lag in range(1, p + 1)])
    return np.column_stack([np.ones(len(idx)), lag_stack]), arr[p:]


