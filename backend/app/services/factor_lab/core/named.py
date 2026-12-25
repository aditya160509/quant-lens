"""The risk model for a list of holdings on a day: what Portfolio asks for. It is the reader's own model once they send one over, ours until then."""

from __future__ import annotations

import json
from dataclasses import asdict

import numpy as np
import pandas as pd

from app.services.portfolio_v2.core.data_loader import BACKEND_DATA

from . import risk_model as R

SENT = BACKEND_DATA / "factor_lab" / "model.json"


def spec() -> R.Spec:
    if not SENT.exists():
        return R.Spec()
    said = json.loads(SENT.read_text())
    return R.Spec(**{**said, "styles": tuple(said["styles"])})


def send(s: R.Spec) -> None:
    """Portfolio uses this model from now on. Sending our own model takes the reader's away."""
    if s == R.Spec():
        SENT.unlink(missing_ok=True)
        return
    R.model(s)  # one that cannot be made says why here
    SENT.write_text(json.dumps(asdict(s)))


def ready() -> pd.Timestamp:
    """The first day with a year of factor returns behind it."""
    o = R.model(spec())
    return o.m.dates[min(o.begin + R.YEAR, len(o.m.dates) - 1)]


def by_returns(f: np.ndarray, r: np.ndarray, least: int = 126) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Exposures of what the model has no figures for, from a regression of its returns on the factors' over the same days. A little is taken off so that a short record says little."""
    b, own, known = np.zeros((r.shape[1], f.shape[1])), np.zeros(r.shape[1]), np.zeros(r.shape[1], bool)
    for j in range(r.shape[1]):
        ok = np.isfinite(r[:, j])
        if ok.sum() < least:
            continue
        x, y = f[ok], r[ok, j]
        b[j] = np.linalg.solve(x.T @ x + np.diag(0.02 * (x**2).sum(0) + 1e-12), x.T @ y)
        own[j], known[j] = ((y - x @ b[j]) ** 2).mean(), True
    return b, own, known


def covariance(x: np.ndarray, refs: tuple[str, ...], dates: pd.DatetimeIndex) -> np.ndarray:
    """Daily covariance of holdings as known at the close of the last of `dates`, on which `x` has their returns. A share goes by its own figures; a fund, a strategy or a share held by a rule goes by how its returns moved with the factors."""
    o = R.model(spec())
    m = o.m
    day = int(m.dates.searchsorted(dates[-1], side="right")) - 1
    if day < o.begin + R.YEAR:
        raise ValueError(f"The factor model begins on {ready().date()}")
    fc, a = o.forecasts(np.array([day])), o.change(day)
    b, own = np.zeros((len(refs), len(o.names))), np.zeros(len(refs))
    at = m.dates.get_indexer(dates)
    here = at >= 0
    rest = []
    for j, ref in enumerate(refs):
        i = m.at.get(ref)
        if i is not None and o.ok[a][i] and np.isfinite(fc.own[0][i]):
            same = np.abs(np.asarray(m.r)[at[here][-60:], i] - x[here][-60:, j])
            if np.nanmedian(same) < 1e-3:  # not held by a rule that changes its size
                b[j], own[j] = o.exposures(a, np.array([i]))[0], fc.own[0][i]
                continue
        rest.append(j)
    if rest:
        b[rest], own[rest], known = by_returns(o.f[at[here]], x[here][:, rest])
        if not known.all():
            raise ValueError("The factor model needs half a year of returns of every holding")
    return b @ fc.cov[0] @ b.T + np.diag(own)
