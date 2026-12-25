"""Is it better, or luck? Resampled histories and the tests built on them. All of them keep days in blocks, because markets have memory."""

from __future__ import annotations

import math

import numpy as np
from numba import njit
from scipy import stats

from app.services.shared import metrics as M


@njit(cache=True, nogil=True)
def _blocks(days, draws, length, block, seed):
    """Stationary bootstrap (Politis and Romano 1994): blocks of random length, `block` days on average, wrapping round the end."""
    np.random.seed(seed)
    out = np.empty((draws, length), np.int64)
    for i in range(draws):
        at = np.random.randint(days)
        for t in range(length):
            out[i, t] = at
            at = np.random.randint(days) if np.random.random() < 1 / block else (at + 1) % days
    return out


def resample(days: int, draws: int, length: int | None = None, block: float = 21, seed: int = 7) -> np.ndarray:
    return _blocks(days, draws, length or days, max(block, 1.0), seed)


@njit(cache=True, nogil=True)
def _means(x, draws, block, seed):
    """The mean of each column in each resampled history, without keeping the histories."""
    np.random.seed(seed)
    days, k = x.shape
    out = np.zeros((draws, k))
    for i in range(draws):
        at = np.random.randint(days)
        for _ in range(days):
            for j in range(k):
                out[i, j] += x[at, j]
            at = np.random.randint(days) if np.random.random() < 1 / block else (at + 1) % days
    return out / days


def best_by_luck(excess: np.ndarray, draws: int = 1000, block: float = 21, seed: int = 7) -> tuple[float, np.ndarray]:
    """Chance that the best of several methods beats the benchmark by this much when none is better (Hansen 2005, the consistent form), and the same for each alone.

    `excess` has a column of daily returns above the benchmark for each method."""
    x = excess[:, np.ptp(excess, axis=0) > 0]
    if not x.shape[1] or len(x) < 60:
        return 1.0, np.ones(excess.shape[1])
    t = len(x)
    mean = x.mean(axis=0)
    boot = _means(x, draws, block, seed)
    spread = np.sqrt(((boot - mean) ** 2).mean(axis=0) * t)
    spread = np.maximum(spread, 1e-15)
    score = math.sqrt(t) * mean / spread
    keep = np.where(score >= -math.sqrt(2 * math.log(math.log(t))), mean, 0.0)  # clearly worse methods do not raise the bar
    chance = math.sqrt(t) * (boot - keep) / spread
    p_best = float((np.maximum(chance.max(axis=1), 0) >= max(score.max(), 0)).mean()) if score.max() > 0 else 1.0
    alone = np.ones(excess.shape[1])
    alone[np.ptp(excess, axis=0) > 0] = (math.sqrt(t) * (boot - mean) / spread >= score).mean(axis=0)
    return p_best, alone


def at_same_risk(r: np.ndarray, base: np.ndarray, cash: np.ndarray) -> np.ndarray:
    """Daily returns above `base` once `r` holds as much more or less cash as makes it equally volatile. Its mean is above zero exactly when its Sharpe ratio is the higher one."""
    over, than = r - cash, base - cash
    spread = over.std()
    return over * (than.std() / spread if spread > 0 else 1.0) - than


def years_needed(excess: np.ndarray, confidence: float = 0.95) -> float | None:
    """Years of record after which an edge of this size would stand out from chance."""
    ratio = M.sharpe(excess)
    if not math.isfinite(ratio) or ratio <= 0:
        return None
    return float((stats.norm.ppf(confidence) / ratio) ** 2)


def deflated(sharpe_daily: float, returns: np.ndarray, tried: list[float]) -> float | None:
    """Chance that the Sharpe ratio is above what the best of all mixes tried would show by luck (Bailey and Lopez de Prado 2014)."""
    n = len(tried)
    if n < 2:
        return M.psr(returns)
    spread = float(np.std(tried, ddof=1))
    e = 0.5772156649
    bar = spread * ((1 - e) * stats.norm.ppf(1 - 1 / n) + e * stats.norm.ppf(1 - 1 / (n * math.e)))
    return M.psr(returns, benchmark_sharpe=bar * math.sqrt(252))


@njit(cache=True, nogil=True)
def _falls(r, paths, length, block, seed):
    np.random.seed(seed)
    days = len(r)
    fall, end = np.empty(paths), np.empty(paths)
    for i in range(paths):
        v, top, low = 1.0, 1.0, 0.0
        at = np.random.randint(days)
        for _ in range(length):
            v *= 1 + r[at]
            top = max(top, v)
            low = min(low, v / top - 1)
            at = np.random.randint(days) if np.random.random() < 1 / block else (at + 1) % days
        fall[i], end[i] = low, v
    return fall, end


def falls(r: np.ndarray, years: float, paths: int = 5000, block: float = 21, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """The deepest fall and the final value of many futures drawn from the past."""
    return _falls(np.ascontiguousarray(r), paths, max(round(years * 252), 1), block, seed)
