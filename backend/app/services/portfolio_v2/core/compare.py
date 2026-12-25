"""Mixes tried on years they have not seen. Weights chosen on a day use the days up to it and are traded at the next close."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from itertools import combinations

import numpy as np
import pandas as pd
from numba import njit

from app.services.shared import metrics as M

from .aims import Aim
from .construction import Limits, weights
from .covariance import covariance, expected
from .methods import Extra
from .simulate import Rules, Run, calendar, period_length, simulate


@dataclass(frozen=True)
class Recipe:
    """How weights are chosen from the past."""

    window: int = 756
    estimator: str = "ledoit_wolf"
    half_life: float = 63
    mean: str = "shrunk"
    aversion: float = 5.0
    confidence: float = 0.95
    linkage: str = "ward"
    blend: float = 0.0
    aim: Aim | None = None
    extra: Extra | None = None
    pace: float = 1.0  # how much of the way to the new weights is traded each time


@dataclass
class Walk:
    """One method's weights through time."""

    targets: np.ndarray
    which: np.ndarray
    days: list[int] = field(default_factory=list)  # when each row was chosen
    failed: int = 0


def one(x: np.ndarray, method: str, limits: Limits, recipe: Recipe, cash: float = 0.0, cov: np.ndarray | None = None, own: np.ndarray | None = None, bench: np.ndarray | None = None, extra: Extra | None = None) -> np.ndarray:
    """Weights from complete returns, the last day being today."""
    cov = covariance(x, recipe.estimator, recipe.half_life) if cov is None else cov
    return weights(method, x, cov, expected(x, cov, recipe.mean) - cash, limits, aversion=recipe.aversion, confidence=recipe.confidence, linkage=recipe.linkage, blend=recipe.blend, own=own, aim=recipe.aim, bench=bench, idle=cash, extra=extra or recipe.extra)


def walk(returns: np.ndarray, dates: pd.DatetimeIndex, methods: list[str], limits: Limits, recipe: Recipe, every: str = "quarter", cash: np.ndarray | None = None, first: int | None = None, choose=None, own=None, bench: np.ndarray | None = None) -> dict[str, Walk]:
    """Choose weights again at the end of each period, from the `window` days before. A holding joins once it has a full window. `choose(method, x, limits)` replaces the built-in methods; `own(x, which, day, held)` answers for the method called own."""
    days, n = returns.shape
    first = recipe.window - 1 if first is None else first
    at = [first, *(t for t in np.flatnonzero(calendar(dates, every)) if t > first)] if first < days else []
    seen = np.cumsum(np.isfinite(returns), axis=0)
    out = {m: Walk(np.zeros((len(at), n)), np.full(days, -1)) for m in methods}
    held = {m: np.zeros(n) for m in methods}
    for k, t in enumerate(at):
        a = t - recipe.window + 1
        full = seen[t] - (seen[a - 1] if a > 0 else 0) == recipe.window
        idle = float(cash[a : t + 1].mean()) if cash is not None else 0.0
        x = returns[a : t + 1][:, full]
        cov = covariance(x, recipe.estimator, recipe.half_life) if full.any() else None
        for m in methods:
            w = out[m]
            w.which[t:] = k
            w.days.append(int(t))
            if not full.any():
                continue
            use = limits.pick(full, held[m] if k and limits.turnover is not None else None)
            try:
                got = choose(m, x, use) if choose else one(x, m, use, recipe, idle, cov, own(x, np.flatnonzero(full), t, held[m][full]) if m == "own" else None, None if bench is None else bench[a : t + 1], recipe.extra and recipe.extra.at(slice(a, t + 1), full))
            except ValueError:
                if m == "own":  # its writer needs to see what went wrong
                    raise
                w.failed += 1
                got = held[m][full] if held[m].any() else np.full(full.sum(), limits.net / full.sum())
            w.targets[k, full] = got
            held[m] = w.targets[k]
    return {m: paced(w, recipe.pace) for m, w in out.items()} if recipe.pace < 1 else out


def paced(w: Walk, part: float) -> Walk:
    """The same choices, going only `part` of the way to each new one: what a view that fades and trades that cost money call for (Garleanu and Pedersen 2013). A name that can no longer be held goes at once."""
    t = w.targets.copy()
    for k in range(1, len(t)):
        want = w.targets[k]
        if not np.abs(t[k - 1]).sum() > 0:
            continue
        t[k] = t[k - 1] + part * (want - t[k - 1])
    return replace(w, targets=t)


def run(returns: np.ndarray, dates: pd.DatetimeIndex, w: Walk, rules: Rules, cash: np.ndarray | None = None) -> Run:
    return simulate(np.nan_to_num(returns), w.targets, dates, rules, which=w.which, cash=cash)


def summary(r: np.ndarray, cash: np.ndarray | None = None) -> dict[str, float | None]:
    """The figures every table of mixes shows. The Sharpe ratio is above cash."""
    if len(r) < 2:
        return dict.fromkeys(("yearly", "volatility", "sharpe", "sortino", "fall", "calmar", "worst_year"))
    value = np.r_[1.0, np.cumprod(1 + r)]
    years = len(r) / 252
    over = r - (0 if cash is None else cash)
    down = math.sqrt(np.mean(np.minimum(over, 0) ** 2)) * math.sqrt(252)
    fall = M.max_drawdown(value)
    yearly = value[-1] ** (1 / years) - 1 if value[-1] > 0 else -1.0
    sharpe = M.sharpe(over)
    span = min(252, len(r))
    return {
        "yearly": float(yearly), "volatility": float(r.std(ddof=1) * math.sqrt(252)), "sharpe": sharpe if math.isfinite(sharpe) else None,
        "sortino": float(over.mean() * 252 / down) if down > 1e-12 else None, "fall": fall, "calmar": float(yearly / -fall) if fall < -1e-9 else None,
        "worst_year": float((value[span:] / value[:-span] - 1).min()) if len(value) > span else None,
    }


def summaries(x: np.ndarray, cash: np.ndarray) -> dict[str, np.ndarray]:
    """The main figures of many mixes at once, a column of daily returns for each."""
    value = np.cumprod(1 + x, axis=0)
    over = x - cash[:, None]
    return {
        "yearly": np.maximum(value[-1], 0) ** (252 / len(x)) - 1, "volatility": x.std(axis=0, ddof=1) * math.sqrt(252),
        "sharpe": over.mean(axis=0) / over.std(axis=0, ddof=1) * math.sqrt(252), "fall": (value / np.maximum(np.maximum.accumulate(value, axis=0), 1.0)).min(axis=0) - 1,
    }


def timing_luck(returns: np.ndarray, dates: pd.DatetimeIndex, w: np.ndarray, rules: Rules, cash: np.ndarray | None = None) -> np.ndarray:
    """The yearly return for each possible rebalance day of the period (Hoffstein, Faber and Braun 2020)."""
    from dataclasses import replace

    n = period_length(rules.every)
    return np.array([summary(simulate(returns, w, dates, replace(rules, offset=k), cash=cash).returns)["yearly"] for k in range(n)], float)


def start_end(r: np.ndarray, dates: pd.DatetimeIndex) -> list[dict]:
    """The yearly return from the start of each calendar year to the end of each later one."""
    year = np.asarray(dates.year)
    log = np.log1p(np.maximum(r, -0.999999))
    years = [int(y) for y in np.unique(year)]
    total = {y: float(log[year == y].sum()) for y in years}
    size = {y: int((year == y).sum()) / 252 for y in years}
    out = []
    for i, a in enumerate(years):
        s = n = 0.0
        for b in years[i:]:
            s, n = s + total[b], n + size[b]
            out.append({"from": a, "to": b, "yearly": math.exp(s / max(n, 0.5)) - 1})
    return out


@njit(cache=True, nogil=True)
def _worst_fall(x, w):
    v, top, low = 1.0, 1.0, 0.0
    for t in range(x.shape[0]):
        s = 0.0
        for j in range(len(w)):
            s += x[t, w[j]]
        v *= 1 + s / len(w)
        top = max(top, v)
        low = min(low, v / top - 1)
    return low


@njit(cache=True, nogil=True)
def _score(mean, cov, combos, most_corr, corr):
    out = np.empty(len(combos))
    k = combos.shape[1]
    for i in range(len(combos)):
        c = combos[i]
        m, v, ok = 0.0, 0.0, True
        for a in range(k):
            m += mean[c[a]]
            for b in range(k):
                v += cov[c[a], c[b]]
                if a != b and corr[c[a], c[b]] > most_corr:
                    ok = False
        out[i] = m / np.sqrt(v) if ok and v > 0 else -np.inf
    return out


MOST_MIXES = 200_000


@dataclass
class Search:
    picks: np.ndarray  # best mixes first, one row each
    before: np.ndarray  # Sharpe ratio on the part they were chosen on
    after: np.ndarray  # and on the part they were not
    fall_before: np.ndarray
    fall_after: np.ndarray
    tried: int
    complete: bool  # every possible mix was looked at
    any_before: np.ndarray  # a random sample of all mixes, to see whether the past said anything
    any_after: np.ndarray


def best_mix(x: np.ndarray, size: int, split: float = 0.6, most_corr: float = 1.0, most_fall: float = 1.0, keep: int = 20, seed: int = 7) -> Search:
    """Equal-weight mixes of `size` names, ranked by Sharpe ratio on the first `split` of the days within the limits, then shown on the rest."""
    days, n = x.shape
    cut = int(days * split)
    first, rest = np.ascontiguousarray(x[:cut]), np.ascontiguousarray(x[cut:])
    if size > n:
        raise ValueError(f"Pick at least {size} names to choose from")
    rng = np.random.default_rng(seed)
    complete = math.comb(n, size) <= MOST_MIXES
    if complete:
        combos = np.array(list(combinations(range(n), size)), np.int64)
    else:
        combos = np.sort(np.argpartition(rng.random((MOST_MIXES // 2, n)), size, axis=1)[:, :size], axis=1).astype(np.int64)
    root = math.sqrt(252)
    mean, cov, corr = first.mean(axis=0), np.cov(first, rowvar=False), np.corrcoef(first, rowvar=False)
    score = _score(mean, cov, combos, most_corr, corr)
    tried = len(combos)
    if not complete:  # improve the best by swapping one name at a time
        for _ in range(12):
            top = combos[np.argsort(-score)[:60]]
            more = np.array([np.sort(np.r_[np.delete(c, j), k]) for c in top for j in range(size) for k in range(n) if k not in c], np.int64)
            merged = np.unique(np.vstack([combos[np.argsort(-score)[:2000]], more]), axis=0)
            new = _score(mean, cov, merged, most_corr, corr)
            tried += len(more)
            done = new.max() <= score.max() + 1e-15
            combos, score = np.vstack([combos[:20_000], merged]), np.r_[score[:20_000], new]
            combos, at = np.unique(combos, axis=0, return_index=True)
            score = score[at]
            if done:
                break
    order = np.argsort(-score)
    picks = []
    for i in order[: 200 * keep]:
        if not math.isfinite(score[i]) or len(picks) == keep:
            break
        if most_fall >= 1 or _worst_fall(first, combos[i]) >= -most_fall:
            picks.append(i)
    if not picks:
        raise ValueError("No mix meets these limits. Loosen the fall, the correlation or the number.")
    chosen = combos[picks]
    mean2, cov2 = rest.mean(axis=0), np.cov(rest, rowvar=False)
    free = np.ones_like(corr)
    sample = combos[rng.choice(len(combos), min(len(combos), 4000), replace=False)] if complete else np.sort(np.argpartition(rng.random((4000, n)), size, axis=1)[:, :size], axis=1).astype(np.int64)
    return Search(
        chosen, score[picks] * root, _score(mean2, cov2, chosen, 1.0, free) * root, np.array([_worst_fall(first, c) for c in chosen]), np.array([_worst_fall(rest, c) for c in chosen]), tried, complete,
        _score(mean, cov, sample, 1.0, free) * root, _score(mean2, cov2, sample, 1.0, free) * root,
    )


def bet_size(r: np.ndarray, cash: np.ndarray, borrow: float, draws: int = 400) -> dict:
    """Yearly growth against the share of the money in the mix, over resampled pasts too. Above 1 is borrowed."""
    from .evidence import resample

    f = np.linspace(0, 12, 241)
    cost = np.maximum(f - 1, 0) * borrow / 252

    each = np.log(np.maximum(1 + r[:, None] * f + cash[:, None] * (1 - f) - cost, 1e-9)) * 252
    base = each.mean(axis=0)
    drawn = np.array([np.bincount(i, minlength=len(r)) for i in resample(len(r), draws)]) / len(r)  # how often each day was drawn
    many = drawn @ each
    best = f[many.argmax(axis=1)]
    return {"size": f, "growth": base, "low": np.quantile(many, 0.1, axis=0), "high": np.quantile(many, 0.9, axis=0), "best": float(f[base.argmax()]), "best_low": float(np.quantile(best, 0.1)), "best_high": float(np.quantile(best, 0.9))}
