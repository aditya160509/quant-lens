"""What a mix would do in trouble: past crises on today's weights, the reader's own shocks, and what it takes to lose a given amount."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .risk import YEAR, correlation, tail

CRISES = [  # from the market's high to its low
    ("Dot-com crash", "2000-03-24", "2002-10-09"),
    ("Financial crisis", "2007-10-09", "2009-03-09"),
    ("Spring 2010", "2010-04-23", "2010-07-02"),
    ("Debt crisis 2011", "2011-07-22", "2011-10-03"),
    ("Bond sell-off 2013", "2013-05-21", "2013-06-24"),
    ("China 2015", "2015-08-10", "2015-08-25"),
    ("Early 2016", "2015-12-01", "2016-02-11"),
    ("February 2018", "2018-01-26", "2018-02-08"),
    ("End of 2018", "2018-09-20", "2018-12-24"),
    ("Covid", "2020-02-19", "2020-03-23"),
    ("Inflation 2022", "2022-01-03", "2022-10-12"),
    ("Banks 2023", "2023-02-02", "2023-03-13"),
    ("August 2024", "2024-07-16", "2024-08-05"),
    ("Tariffs 2025", "2025-02-19", "2025-04-08"),
]


def crisis(returns: np.ndarray, gap: np.ndarray, dates: pd.DatetimeIndex, w: np.ndarray, cash: np.ndarray, start: str, end: str) -> dict | None:
    """The mix bought at the first close and held to the last one. None when the prices here do not cover it."""
    rows = np.flatnonzero((dates > pd.Timestamp(start)) & (dates <= pd.Timestamp(end)))
    if not len(rows) or dates[0] > pd.Timestamp(start) + pd.Timedelta(days=7):
        return None
    grown = np.cumprod(1 + returns[rows], axis=0) - 1
    idle = np.cumprod(1 + cash[rows]) - 1
    path = grown @ w + idle * (1 - w.sum())
    held = np.abs(w).sum()
    estimated = float(np.abs(w)[gap[rows].any(axis=0)].sum() / held) if held else 0.0
    return {"rows": rows, "path": path, "each": grown[-1] * w, "moves": grown[-1], "end": float(path[-1]), "worst": float(min(path.min(), 0)), "estimated": estimated}


def shock(cov: np.ndarray, known: dict[int, float], follow: bool = True) -> np.ndarray:
    """The move of everything when some moves are given. With `follow` the rest moves as it usually does with them; without, it stands still."""
    out = np.zeros(len(cov))
    at = np.array(sorted(known), int)
    given = np.array([known[i] for i in at])
    if follow and len(at):
        out = cov[:, at] @ np.linalg.solve(cov[np.ix_(at, at)] + np.eye(len(at)) * 1e-12, given)
    out[at] = given
    return np.maximum(out, -1.0)


def likeliest(cov: np.ndarray, w: np.ndarray, loss: float, days: int = 21) -> tuple[np.ndarray, float]:
    """The most likely set of moves over `days` that loses `loss`, and how many standard deviations of the mix it is."""
    cov = cov * days
    var = w @ cov @ w
    return -loss * (cov @ w) / var, loss / math.sqrt(var)


def how_often(r: np.ndarray, loss: float, days: int) -> tuple[int, int]:
    """In how many of the past stretches of `days` the mix lost that much, counting each stretch apart from the last, and how many stretches there were."""
    log = np.log1p(r)
    total = np.convolve(log, np.ones(days), "valid")
    hits, t = 0, 0
    bar = math.log1p(-min(loss, 0.999999))
    while t < len(total):
        if total[t] <= bar:
            hits, t = hits + 1, t + days
        else:
            t += 1
    return hits, len(r) // days


def jump(cov: np.ndarray, level: float) -> np.ndarray:
    """Covariance after correlations move so that their average is `level`. Moving every pair part of the way to 1, or to 0, keeps it a possible world."""
    c = correlation(cov)
    n = len(c)
    if n < 2:
        return cov
    mean = (c.sum() - n) / (n * (n - 1))
    goal = np.ones((n, n)) if level >= mean else np.eye(n)
    k = (level - mean) / (1 - mean) if level >= mean else (mean - level) / max(mean, 1e-9)
    c = c + min(max(k, 0), 1) * (goal - c)
    sd = np.sqrt(np.diag(cov))
    return c * np.outer(sd, sd)


SPANS = [("Day", 1), ("Week", 5), ("Month", 21), ("Quarter", 63), ("Year", 252)]


def worst_spans(r: np.ndarray, dates: pd.DatetimeIndex) -> list[dict]:
    """The worst day, week, month, quarter and year of a return series, with their days."""
    growth = np.r_[1.0, np.cumprod(1 + r)]
    out = []
    for name, n in SPANS:
        if len(r) < n:
            continue
        move = growth[n:] / growth[:-n] - 1
        k = int(np.argmin(move))
        out.append({"span": name, "return": float(move[k]), "from": str(dates[max(k - 1, 0)].date()), "to": str(dates[k + n - 1].date()), "usual_bad": float(np.quantile(move, 0.05))})
    return out


def hedge(r: np.ndarray, funds: dict[str, np.ndarray], cash: np.ndarray, most: float = 0.3, confidence: float = 0.95) -> list[dict]:
    """Takes each fund at the size that cut the average bad day most on the first half of the past, and shows the second half with and without it.

    A fund that is bought takes the place of an even part of what is held. One that is sold short is added on top and its money earns the cash rate."""
    half = len(r) // 2
    out = []
    sizes = np.linspace(-most, most, 61)
    for name, f in funds.items():
        ok = np.isfinite(f)
        if ok[:half].mean() < 0.9 or ok[half:].mean() < 0.99:
            continue
        f = np.nan_to_num(f)
        instead, on_top = f - r, f - cash
        first = [tail(r[:half] + h * (instead if h > 0 else on_top)[:half], confidence)[1] for h in sizes]
        h = float(sizes[int(np.argmin(first))])
        seen, base = (r + h * (instead if h > 0 else on_top))[half:], r[half:]

        def fall(x):
            v = np.cumprod(1 + x)
            return float((v / np.maximum.accumulate(np.r_[1.0, v])[1:] - 1).min())

        out.append({"fund": name, "size": h, "cut_before": 1 - min(first) / tail(r[:half], confidence)[1], "cut_after": 1 - tail(seen, confidence)[1] / tail(base, confidence)[1],
                    "return_change": float((seen.mean() - base.mean()) * 252), "fall_without": fall(base), "fall_with": fall(seen), "vol_without": float(base.std() * YEAR), "vol_with": float(seen.std() * YEAR)})
    return sorted(out, key=lambda x: -x["cut_after"])


def futures(result: float, sd: float, days: int, swings: float = 1.0, back: float = 0.0, back_days: int = 0, paths: int = 4000, seed: int = 7) -> np.ndarray:
    """Values of a mix, from 1, on the way to a scenario: `result` is the average end after `days`, `sd` its usual daily swing, `swings` how many times as wild it gets.

    Then a `back` share of the fall is won back over `back_days` at the usual swing. Days have fat tails (Student t, 5 degrees of freedom)."""
    rng = np.random.default_rng(seed)
    end = 1 + max(result, -0.9999)
    after = end + back * (1 - end)
    drift = np.r_[np.full(days, end ** (1 / days) - 1), np.full(back_days, (after / end) ** (1 / max(back_days, 1)) - 1)]
    size = np.r_[np.full(days, sd * swings), np.full(back_days, sd)]
    noise = rng.standard_t(5, (paths // 2, days + back_days)) * np.sqrt(3 / 5)
    moves = drift + np.vstack([noise, -noise]) * size  # each draw and its mirror, so that the average is the scenario itself
    return np.column_stack([np.ones(len(moves)), np.cumprod(1 + np.maximum(moves, -0.95), axis=1)])


def falls_of(r: np.ndarray, dates: pd.DatetimeIndex, size: float) -> list[tuple[str, str, float]]:
    """Every fall of at least `size` from a high to the low before the next high: (day of the high, day of the low, depth)."""
    v = np.r_[1.0, np.cumprod(1 + np.nan_to_num(r))]
    days = [dates[0], *dates]
    out, top, low = [], 0, 0
    for t in range(1, len(v)):
        if v[t] >= v[top]:
            if v[low] / v[top] - 1 <= -size:
                out.append((str(days[top].date()), str(days[low].date()), float(v[low] / v[top] - 1)))
            top = low = t
        elif v[t] < v[low]:
            low = t
    if v[low] / v[top] - 1 <= -size:
        out.append((str(days[top].date()), str(days[low].date()), float(v[low] / v[top] - 1)))
    return out
