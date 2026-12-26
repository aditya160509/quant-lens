"""Validation statistics shared by every lab."""
import math
from itertools import combinations

import numpy as np
from scipy import stats


def cscv_pbo(returns, partitions=8):
    matrix = np.asarray(returns, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] < 2 or not np.isfinite(matrix).all():
        raise ValueError("CSCV requires a complete time-by-strategy return matrix with at least two strategies")
    if partitions < 4 or partitions > 12 or partitions % 2 or matrix.shape[0] < partitions * 2:
        raise ValueError("CSCV partitions must be even, 4 to 12, with at least two observations per partition")
    blocks = np.array_split(np.arange(len(matrix)), partitions)
    logits = []
    for train_blocks in combinations(range(partitions), partitions // 2):
        train = np.concatenate([blocks[i] for i in train_blocks])
        test = np.concatenate([blocks[i] for i in range(partitions) if i not in train_blocks])
        sd_train, sd_test = matrix[train].std(0, ddof=1), matrix[test].std(0, ddof=1)
        if np.any(sd_train <= 1e-12) or np.any(sd_test <= 1e-12):
            raise ValueError("CSCV Sharpe is undefined for constant strategy returns")
        insample = matrix[train].mean(0) / sd_train
        outsample = matrix[test].mean(0) / sd_test
        winner = int(np.argmax(insample))
        relative_rank = stats.rankdata(outsample, method="average")[winner] / (matrix.shape[1] + 1)
        logits.append(math.log(relative_rank / (1 - relative_rank)))
    return {"pbo": float(np.mean(np.asarray(logits) <= 0)), "combinations": len(logits), "logits": logits}


def luckiest_sharpe(tries: int, spread: float) -> float:
    """The best Sharpe ratio expected of `tries` worthless ideas whose ratios differ by `spread` (Bailey and Lopez de Prado 2014)."""
    return float(spread * ((1 - np.euler_gamma) * stats.norm.ppf(1 - 1 / tries) + np.euler_gamma * stats.norm.ppf(1 - 1 / (tries * math.e))))


def deflated_sharpe_hurdle(n_trials: int, sharpe_variance: float) -> float | None:
    if n_trials < 2 or not np.isfinite(sharpe_variance) or sharpe_variance < 0:
        return None
    return luckiest_sharpe(n_trials, math.sqrt(sharpe_variance))


def haircut_t(t_stat: float, n_trials: int) -> dict:
    """Harvey-Liu Bonferroni haircut: fraction of the observed statistic lost after adjusting for N trials."""
    t = abs(float(t_stat))
    if t == 0 or n_trials < 1:
        return {"adjusted": 0.0, "haircut": None}
    p_adj = min(1.0, n_trials * 2 * (1 - stats.norm.cdf(t)))
    adj = float(stats.norm.ppf(1 - p_adj / 2)) if p_adj < 1 else 0.0
    return {"adjusted": adj, "haircut": float(1 - adj / t)}


def pbo_or_none(returns, parts: int = 8, least: int = 2) -> float | None:
    """The chance that the best of these was picked by luck, or nothing with fewer than `least` columns, too few days, or a constant one."""
    m = np.asarray(returns, dtype=float)
    if m.ndim != 2 or m.shape[1] < least or m.shape[0] < parts * 2:
        return None
    try:
        return cscv_pbo(m, parts)["pbo"]
    except ValueError:
        return None


def deflated_sharpe_probability(returns, trials, trial_sharpe_variance):
    values = np.asarray(returns, dtype=float)
    if len(values) < 3 or not np.isfinite(values).all() or values.std(ddof=1) <= 1e-12:
        raise ValueError("DSR requires at least three finite nonconstant returns")
    if trials < 1 or trial_sharpe_variance < 0 or not math.isfinite(trial_sharpe_variance):
        raise ValueError("Invalid trial count or trial Sharpe variance")
    sr = values.mean() / values.std(ddof=1)
    expected = luckiest_sharpe(trials, math.sqrt(trial_sharpe_variance)) if trials > 1 else 0.0
    skew = stats.skew(values, bias=False)
    kurtosis = stats.kurtosis(values, fisher=False, bias=False)
    variance = (1 - skew * sr + (kurtosis - 1) * sr * sr / 4) / (len(values) - 1)
    if variance <= 0:
        raise ValueError("DSR variance is nonpositive")
    return float(stats.norm.cdf((sr - expected) / math.sqrt(variance)))
