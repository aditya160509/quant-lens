"""How the holdings move together, and what they are expected to return. Every estimate is per day and uses only the rows it is given."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from sklearn.covariance import OAS, LedoitWolf

ESTIMATORS = {
    "ledoit_wolf": "Shrunk (Ledoit-Wolf)",
    "oas": "Shrunk (OAS)",
    "sample": "Sample",
    "ewma": "Recent days weigh more",
    "constant_correlation": "One correlation for all",
    "gerber": "Gerber (ignores small moves)",
    "factors": "Factor model",
    "factors_half": "Factor model and shrunk, half each",
}
BY_FACTORS = ("factors", "factors_half")
MEANS = {"shrunk": "Past average, shrunk", "sample": "Past average", "implied": "Implied by the weights held", "views": "Implied, mixed with your views", "own": "Your own"}


def decay_weights(n: int, half_life: float) -> np.ndarray:
    w = 0.5 ** (np.arange(n - 1, -1, -1) / half_life)
    return w / w.sum()


def covariance(x: np.ndarray, method: str = "ledoit_wolf", half_life: float = 63, refs: Sequence[str] = (), dates: pd.DatetimeIndex | None = None) -> np.ndarray:
    """Daily covariance of complete returns (days by names). Always symmetric and positive definite, so every solver can use it. The factor model also needs to know which names and days these are; a column without a name goes by its returns."""
    if method not in ESTIMATORS:
        raise ValueError(f"Covariance is one of {', '.join(ESTIMATORS)}")
    if len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("Covariance needs two or more complete days")
    if method in BY_FACTORS:
        from app.services.factor_lab.core import named

        if len(refs) != x.shape[1] or dates is None:
            raise ValueError("The factor model needs to know which names and days these are")
        cov = named.covariance(x, tuple(refs), dates)
        if method == "factors_half":
            cov = (cov + LedoitWolf(store_precision=False).fit(x).covariance_) / 2
    elif method == "ledoit_wolf":
        cov = LedoitWolf(store_precision=False).fit(x).covariance_
    elif method == "oas":
        cov = OAS(store_precision=False).fit(x).covariance_
    elif method == "ewma":
        w = decay_weights(len(x), half_life)
        d = x - w @ x
        cov = (d * w[:, None]).T @ d
    else:
        cov = np.atleast_2d(np.cov(x, rowvar=False))
        if method == "constant_correlation" and len(cov) > 1:
            sd = np.sqrt(np.diag(cov))
            corr = cov / np.outer(sd, sd)
            mean = (corr.sum() - len(corr)) / (len(corr) * (len(corr) - 1))
            cov = np.outer(sd, sd) * mean + np.diag(sd**2 * (1 - mean))
        elif method == "gerber":
            cov = _gerber(x, np.sqrt(np.diag(cov)))
    return positive_definite(cov)


def _gerber(x: np.ndarray, sd: np.ndarray, threshold: float = 0.5) -> np.ndarray:
    """Gerber, Markowitz, Ernst, Miao, Javid and Sargen (2022): counts days on which both moved by half a standard deviation or more."""
    up, down = (x >= threshold * sd).astype(float), (x <= -threshold * sd).astype(float)
    flat = 1 - up - down
    both = len(x) - flat.T @ flat
    corr = np.where(both > 0, (up.T @ up + down.T @ down - up.T @ down - down.T @ up) / np.where(both > 0, both, 1), 0)
    np.fill_diagonal(corr, 1)
    return corr * np.outer(sd, sd)


def positive_definite(cov: np.ndarray, floor: float = 1e-8) -> np.ndarray:
    """Lift eigenvalues below `floor` times the average variance; the diagonal is kept."""
    cov = (cov + cov.T) / 2
    low = max(floor * np.trace(cov) / len(cov), 1e-14)
    try:  # it has a root once `low` is taken off only when every eigenvalue is above that, and a root is quick to find
        np.linalg.cholesky(cov - low * np.eye(len(cov)))
        return cov
    except np.linalg.LinAlgError:
        values, vectors = np.linalg.eigh(cov)
    if values[0] >= low:
        return cov
    fixed = (vectors * np.maximum(values, low)) @ vectors.T
    scale = np.sqrt(np.maximum(np.diag(cov), low) / np.diag(fixed))
    return fixed * np.outer(scale, scale)


def expected(x: np.ndarray, cov: np.ndarray, method: str = "shrunk") -> np.ndarray:
    """Expected daily return of each name. `shrunk` pulls the averages towards that of the minimum-variance mix (Jorion 1986)."""
    mean = x.mean(axis=0)
    if method == "sample" or len(mean) < 3:
        return mean
    if method != "shrunk":
        raise ValueError("Expected returns come from past averages, shrunk or not")
    t, n = x.shape
    inv = np.linalg.solve(cov, np.column_stack([np.ones(n), mean]))
    target = inv[:, 0] @ mean / inv[:, 0].sum()
    gap = mean - target
    distance = gap @ (inv[:, 1] - inv[:, 0] * target)
    shrink = (n + 2) / ((n + 2) + t * distance)
    return (1 - shrink) * mean + shrink * target


def implied(cov: np.ndarray, weights: np.ndarray, sharpe: float = 0.4) -> np.ndarray:
    """The daily returns above cash that make `weights` the best mix, scaled so that the mix has the given yearly Sharpe ratio."""
    sigma = np.sqrt(weights @ cov @ weights)
    return cov @ weights * (sharpe / np.sqrt(252)) / sigma


def black_litterman(cov: np.ndarray, prior: np.ndarray, pick: np.ndarray, views: np.ndarray, confidence: np.ndarray, tau: float = 0.05) -> np.ndarray:
    """Returns after mixing the prior with views. A confidence of 1 makes a view hold exactly and 0 ignores it (Idzorek's omega)."""
    c = np.clip(confidence, 1e-6, 1 - 1e-9)
    spread = pick @ (tau * cov) @ pick.T
    omega = np.diag((1 - c) / c * np.diag(spread))
    return prior + tau * cov @ pick.T @ np.linalg.solve(spread + omega, views - pick @ prior)
