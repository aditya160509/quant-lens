"""How the strategies of a set are weighted when Validate tests them together. The solver is the Portfolio module's own."""

from __future__ import annotations

import numpy as np

from app.services.portfolio_v2.core import construction
from app.services.portfolio_v2.core.covariance import covariance

from . import store
from .spec import Strategy

_SHRUNK = {"min_variance_shrunk": "min_variance", "mean_variance_shrunk": "max_sharpe"}
METHODS = ("equal", "inverse_vol", "min_variance", "risk_parity", "hrp", "max_sharpe", "max_diversification", *_SHRUNK)


def weights(r: np.ndarray, method: str, most: float = 1.0) -> np.ndarray:
    """Long-only weights that sum to 1, none above `most`, from daily returns with a column for each strategy."""
    cov = covariance(r, "ledoit_wolf" if method in _SHRUNK else "sample")
    return construction.weights(_SHRUNK.get(method, method), r, cov, r.mean(axis=0), construction.Limits.free(r.shape[1], most))


def capped(w: np.ndarray, most: float) -> np.ndarray:
    """The reader's own weights, or the closest ones with none above `most`."""
    limits = construction.Limits.free(len(w), most)
    return construction.quad(np.eye(len(w)), w, limits, w) if limits.broken(w) else w


def rolling(r: np.ndarray, method: str, every: int = 63, lookback: int = 252) -> np.ndarray:
    """Daily returns with weights chosen every `every` days from the `lookback` before, used from the next day; equal weights until there is enough past."""
    held = np.full(r.shape, 1 / r.shape[1])
    for t in range(lookback, len(r), every):
        held[t + 1 :] = weights(r[t - lookback : t], method)
    return (r * held).sum(axis=1)


def members_from(ids: list[str]) -> list[tuple[str, int, Strategy]]:
    out = []
    for sid in ids:
        s = store.get(sid)
        out.append((sid, s["version"], Strategy(**s["spec"])))
    return out
