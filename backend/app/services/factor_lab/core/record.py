"""Figures of a line of returns, with how sure they are."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from app.services.shared import metrics as M


def error(r: np.ndarray, lags: int | None = None) -> float:
    """Standard error of the average that allows for days that hang together (Newey and West 1987)."""
    n = len(r)
    if n < 3:
        return math.nan
    e = r - r.mean()
    k = min(int(4 * (n / 100) ** (2 / 9)) if lags is None else lags, n - 1)
    v = e @ e / n
    for i in range(1, k + 1):
        v += 2 * (1 - i / (k + 1)) * (e[i:] @ e[:-i]) / n
    return math.sqrt(max(v, 0) / n)


def figures(r: np.ndarray, per_year: float = 252) -> dict[str, float | None]:
    """Average return a year with a 90% range, swing, Sharpe ratio with its range, worst fall, chance that the average is luck."""
    r = r[np.isfinite(r)]
    if len(r) < 0.5 * per_year:
        return dict.fromkeys(("yearly", "low", "high", "volatility", "sharpe", "sharpe_low", "sharpe_high", "fall", "wait", "luck")) | {"years": len(r) / per_year}
    mean, sd, se = r.mean(), r.std(ddof=1), error(r)
    sharpe = mean / sd * math.sqrt(per_year) if sd > 0 else None
    wide = 1.645 * se * per_year
    value = np.r_[1.0, np.cumprod(1 + r)]
    top = np.maximum.accumulate(value)
    highs = np.r_[np.flatnonzero(value >= top - 1e-12), len(value)]
    longest = int(np.diff(highs).max()) - 1  # days between one high and the next
    return {
        "yearly": mean * per_year, "low": mean * per_year - wide, "high": mean * per_year + wide, "volatility": sd * math.sqrt(per_year), "sharpe": sharpe,
        "sharpe_low": sharpe - wide / (sd * math.sqrt(per_year)) if sharpe is not None else None, "sharpe_high": sharpe + wide / (sd * math.sqrt(per_year)) if sharpe is not None else None,
        "fall": float((value / top - 1).min()), "wait": longest / per_year, "luck": float(stats.norm.sf(mean / se)) if se > 0 else None, "years": len(r) / per_year,
    }


def monthly(r: np.ndarray, dates: pd.DatetimeIndex) -> pd.Series:
    """Daily returns as months, dated at the month's end."""
    s = pd.Series(np.where(np.isfinite(r), r, 0), index=dates)
    return (1 + s).groupby(dates.to_period("M")).prod().sub(1).set_axis(dates.to_period("M").unique().to_timestamp("M").normalize())


@dataclass(frozen=True)
class Place:
    """Where the latest return over some days stands among all earlier ones of the same length."""

    now: float
    worse: int  # how many were lower
    better: int
    of: int
    z: float
    since: str | None  # when it was last this far out

    @property
    def share(self) -> float:
        return self.worse / self.of if self.of else math.nan


def place(r: np.ndarray, dates: pd.DatetimeIndex, days: int, last: int | None = None) -> Place | None:
    """The return over the last `days` against every earlier window of that length, or those of the `last` days."""
    if len(r) < days * 3 + 60:
        return None
    line = np.log1p(np.maximum(r, -0.99))
    total = np.concatenate([[0.0], np.cumsum(line)])
    windows = np.expm1(total[days:] - total[:-days])
    now, past = windows[-1], windows[:-days]  # earlier windows that do not share a day with this one
    if last:
        past = past[-last:]
    sd = past.std()
    far = np.flatnonzero(past <= now) if now < np.median(past) else np.flatnonzero(past >= now)
    ends = dates[days - 1 :][:-days]
    ends = ends[-last:] if last else ends
    return Place(float(now), int((past < now).sum()), int((past > now).sum()), len(past), float((now - past.mean()) / sd) if sd > 0 else 0.0, str(ends[far[-1]].date()) if len(far) else None)


def rising(groups: np.ndarray, draws: int = 1000, block: float = 21, seed: int = 7) -> tuple[bool, float]:
    """Whether average returns rise from group to group, and the chance of the smallest step being this large when some step is not up (Patton and Timmermann 2010)."""
    from app.services.portfolio_v2.core.evidence import _means

    steps = np.diff(groups, axis=1)
    mean = steps.mean(axis=0)
    boot = _means(np.ascontiguousarray(steps), draws, block, seed) - mean
    return bool((mean > 0).all()), float((boot.min(axis=1) >= mean.min()).mean())


def deflated(r: np.ndarray, tries: int, spread: float = 0.5, per_year: float = 252) -> float | None:
    """Chance that the Sharpe ratio is above what the best of `tries` worthless factors would show, whose yearly Sharpe ratios differ by `spread`."""
    r = r[np.isfinite(r)]
    if len(r) < 60:
        return None
    if tries < 2:
        return M.psr(r, ann=per_year)
    e = 0.5772156649
    bar = spread * ((1 - e) * stats.norm.ppf(1 - 1 / tries) + e * stats.norm.ppf(1 - 1 / (tries * math.e)))
    return M.psr(r, benchmark_sharpe=bar, ann=per_year)
