"""Skill apart from the market: what a strategy earned beyond holding the same names in the same average size, and whether that could be luck.

A rule that is long half the time in a rising market makes money whatever it does. Every luck test in Validate therefore reads the daily return left after the
equal-weight return of the strategy's own universe is taken out at the strategy's own average exposure to it (its beta)."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats as st

from . import fast

ANN = 252


def universe_return(close: np.ndarray) -> np.ndarray:
    """Daily return of holding every listed name in equal parts, one shorter than `close`."""
    with np.errstate(invalid="ignore", divide="ignore"):
        r = close[1:] / close[:-1] - 1
    ok = np.isfinite(r)
    return np.where(ok, r, 0).sum(1) / np.maximum(ok.sum(1), 1)


def split(daily: np.ndarray, market: np.ndarray) -> tuple[np.ndarray, float]:
    """(skill, beta): the daily return with the market's part taken out, and how much of the market it held on average."""
    m = market - market.mean()
    var = float(m @ m)
    beta = float((daily - daily.mean()) @ m) / var if var > 1e-18 else 0.0
    return daily - beta * market, beta


def sharpe(r: np.ndarray) -> float:
    sd = r.std(ddof=1) if len(r) > 2 else 0.0
    return float(r.mean() / sd * math.sqrt(ANN)) if sd > 1e-12 else 0.0


def curve(r: np.ndarray) -> np.ndarray:
    return np.concatenate([[1.0], np.cumprod(1 + r)])


def p_above_zero(r: np.ndarray, lags: int | None = None) -> tuple[float, float]:
    """(t, one-sided p) that the mean is above zero, with Newey-West errors, so days that move together are not counted as separate evidence."""
    n = len(r)
    if n < 30 or r.std() <= 1e-12:
        return 0.0, 1.0
    x, lags = r - r.mean(), lags or int(4 * (n / 100) ** (2 / 9)) + 1
    var = float(x @ x) / n + 2 * sum((1 - k / (lags + 1)) * float(x[k:] @ x[:-k]) / n for k in range(1, lags + 1))
    if var <= 0:
        return 0.0, 1.0
    t = float(r.mean() / math.sqrt(var / n))
    return t, float(st.t.sf(t, n - 1))


def said(who: str, gain: float, p: float) -> str:
    """The skill in a few words: what is left beyond holding the same names in the same size, and how easily luck explains it."""
    if gain < 0:
        return f"{who} earns {-gain:.1%} a year less than holding the same names in the same size"
    return f"only {gain:.1%} a year is skill, and luck explains that easily" if p > 0.15 else f"{gain:.1%} a year is skill, which could still be luck" if p > 0.05 else f"{gain:.1%} a year is skill, and luck does not explain it"


def _blocks(rng, n: int, runs: int, length: int, days: int | None = None) -> np.ndarray:
    """Stationary bootstrap days: runs of consecutive days of random length (Politis and Romano). `days` long, or as long as the past."""
    days = days or n
    jump = rng.random((runs, days)) < 1 / length
    jump[:, 0] = True
    start = rng.integers(0, n, (runs, days))
    at = np.where(jump, np.arange(days), 0)
    at = np.maximum.accumulate(at, axis=1)
    return (np.take_along_axis(start, at, axis=1) + np.arange(days) - at) % n


def spa(skills: np.ndarray, seed: int, runs: int = 500, length: int = 10) -> float | None:
    """Hansen's test of superior predictive ability: the chance that the best of these settings (days by settings) looks this good when none has skill."""
    n, k = skills.shape
    if n < 100 or k < 2:
        return None
    rng, mean = np.random.default_rng(seed), skills.mean(0)
    boot = np.empty((runs, k))
    for a in range(0, runs, 50):
        for i, row in enumerate(_blocks(rng, n, min(50, runs - a), length)):
            boot[a + i] = skills[row].mean(0)
    omega = boot.std(0) * math.sqrt(n)
    live = omega > 1e-12
    if not live.any():
        return None
    boot, mean, omega = boot[:, live], mean[live], omega[live]
    t = max(0.0, float((math.sqrt(n) * mean / omega).max()))
    centre = np.where(math.sqrt(n) * mean / omega >= -math.sqrt(2 * math.log(math.log(n))), mean, 0.0)  # hopeless settings do not make the test easier
    null = np.maximum(0, math.sqrt(n) * (boot - centre) / omega).max(1)
    return float((1 + (null >= t).sum()) / (runs + 1))


def random_splits(skills: np.ndarray, seed: int, runs: int = 500, share: float = 0.3, blocks: int = 20, purge: int = 5) -> dict | None:
    """The unseen part drawn at random many times (V-15) and each fifth in turn (V-16): the best setting on the rest is scored on what was held back."""
    n = len(skills)
    if n < blocks * 20:
        return None
    parts = [p[purge:-purge] for p in np.array_split(np.arange(n), blocks)]  # days next to a cut are left out on both sides
    size, one, two = np.array([len(p) for p in parts], float), np.array([skills[p].sum(0) for p in parts]), np.array([(skills[p] ** 2).sum(0) for p in parts])

    def ratio(pick):
        m = size[pick].sum()
        mean = one[pick].sum(0) / m
        sd = np.sqrt(np.maximum(two[pick].sum(0) / m - mean**2, 0))
        return np.where(sd > 1e-12, mean / np.where(sd > 1e-12, sd, 1), 0) * math.sqrt(ANN)

    rng, held = np.random.default_rng(seed), max(1, round(blocks * share))
    rows = []
    for _ in range(runs):
        out = np.zeros(blocks, bool)
        out[rng.permutation(blocks)[:held]] = True
        rows.append(float(ratio(out)[int(np.argmax(ratio(~out)))]))
    folds = []
    for i, f in enumerate(np.array_split(np.arange(blocks), 5)):
        out = np.zeros(blocks, bool)
        out[f] = True
        w = int(np.argmax(ratio(~out)))
        folds.append({"fold": i + 1, "seen": float(ratio(~out)[w]), "unseen": float(ratio(out)[w])})
    return {"unseen": rows, "above_zero": float(np.mean(np.array(rows) > 0)), "folds": folds}


def concentration(skill: np.ndarray, years: np.ndarray, pnl: np.ndarray, names: np.ndarray, symbols, days: tuple[int, ...] = (5, 10), others: int = 1) -> list[dict]:
    """How much of the result hangs on a few days, years or names: the share of the total left without them."""
    def row(kind: str, without: str, left: float, of: float, unit: str) -> dict:
        return {"kind": kind, "without": without, "left": left, "of": of, "kept": left / of if of > 0 else None, "unit": unit}

    total, best = float(skill.sum()), np.sort(skill)[::-1]
    rows = [row("days", f"the best {n} days", float(total - best[:n].sum()), total, "return") for n in days]
    by = {int(y): float(skill[years == y].sum()) for y in np.unique(years)}
    if len(by) > others:
        top = sorted(by, key=by.get, reverse=True)[:others]
        rows.append(row("years", ", ".join(str(y) for y in sorted(top)), total - sum(by[y] for y in top), total, "return"))
    each = {int(i): float(pnl[names == i].sum()) for i in np.unique(names)}
    if len(each) > others:
        top = sorted(each, key=each.get, reverse=True)[:others]
        rows.append(row("names", ", ".join(symbols[i] for i in top), float(pnl.sum()) - sum(each[i] for i in top), float(pnl.sum()), "money"))
    return rows


def fading(skill: np.ndarray, dates, cut: float = 0.5) -> dict | None:
    """Skill by year, and whether the later part is weaker than the earlier one by more than chance."""
    n = len(skill)
    if n < 500:
        return None
    a, b = skill[: int(n * cut)], skill[int(n * cut):]
    gap = a.mean() - b.mean()
    t = float(gap / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
    year = dates[1:].year.to_numpy()
    return {"first": sharpe(a), "second": sharpe(b), "p": float(st.norm.sf(t)), "cut": str(dates[int(n * cut)].date()), "years": [{"year": int(y), "skill": float(skill[year == y].sum())} for y in np.unique(year)]}


def reordered(bars, order: np.ndarray, clustered: bool = False, decay: float = 0.94):
    """Prices rebuilt from whole days taken in another order (or drawn again): each day keeps its own gap, range and volume."""
    c = np.ascontiguousarray(bars["close"], dtype=float)
    moves = np.vstack([np.full((1, c.shape[1]), np.nan), np.diff(np.log(c), axis=0)])
    fields = [k for k in ("open", "high", "low", "volume") if k in bars]
    close, rest = fast.reorder(c, moves, np.stack([np.asarray(bars[k], float) for k in fields]), np.array([k == "volume" for k in fields]), order.astype(np.int64), clustered, decay)
    out = {**bars, "close": close, **dict(zip(fields, rest, strict=True))}
    if "market" in bars:  # the market line moves with the same days
        m = bars["market"]
        lm = np.nan_to_num(np.vstack([np.zeros((1, m.shape[1])), np.diff(np.log(m), axis=0)]))
        out["market"] = np.vstack([m[:1], m[:1] * np.exp(np.cumsum(lm[np.resize(order, len(m) - 1)], axis=0))])
    return bars.like(out)


def shuffle(n: int, rng, length: int = 1) -> np.ndarray:
    """Another order for the `n` moves of a history: day by day, or in runs of `length` days."""
    if length < 2:
        return 1 + rng.permutation(n)
    parts = np.array_split(np.arange(n), max(2, round(n / length)))
    return 1 + np.concatenate([parts[i] for i in rng.permutation(len(parts))])


def shuffled(bars, rng, length: int = 1):
    """The same days in random order: same drift, same ranges, names still move together, no pattern in time. In runs of `length` days, patterns shorter than a run stay."""
    return reordered(bars, shuffle(len(bars["close"]) - 1, rng, length))


def redrawn(bars, rng, length: int = 60):
    """Another past made of runs of real days (block bootstrap), so patterns shorter than a run survive."""
    return reordered(bars, 1 + _blocks(rng, len(bars["close"]) - 1, 1, length)[0])


def clustered(bars, rng):
    """Another past in which calm and wild spells come in a new order: days drawn one by one, divided by their usual volatility, then given volatility that feeds on itself (a GARCH process with RiskMetrics weights)."""
    n = len(bars["close"]) - 1
    return reordered(bars, 1 + rng.integers(0, n, n), clustered=True)
