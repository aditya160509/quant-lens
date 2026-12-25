"""Factors nobody named: what moves a set of names together, found from their returns alone (principal components of their correlations)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .market import Market


@dataclass(frozen=True)
class Model:
    """The strongest first. `loads` are the correlations of each name with each factor; `moves` the daily returns of each, at a swing of one."""

    value: np.ndarray  # strength: how many names' worth of movement each holds
    vector: np.ndarray
    x: np.ndarray  # returns at equal swings, days by names
    swing: np.ndarray  # daily standard deviation of each name

    @property
    def loads(self) -> np.ndarray:
        return self.vector * np.sqrt(np.maximum(self.value, 0))

    @property
    def moves(self) -> np.ndarray:
        return self.x @ self.vector / np.sqrt(np.maximum(self.value, 1e-12))

    def left(self, k: int) -> np.ndarray:
        """What the first k do not explain, at equal swings."""
        v = self.vector[:, :k]
        return self.x - self.x @ v @ v.T


def whole(m: Market, names: np.ndarray, days: int, end: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Returns of the names that traded on nearly every one of the days, and which those are. A missing day counts as no move."""
    end = len(m.dates) if end is None else end
    r = np.asarray(m.r)[max(end - days, 0) : end][:, names]
    ok = np.isfinite(r).mean(0) >= 0.98
    return np.nan_to_num(r[:, ok]).astype(float), names[ok]


def fit(r: np.ndarray) -> Model:
    sd = r.std(0)
    keep = np.where(sd > 1e-9, sd, 1.0)
    x = (r - r.mean(0)) / keep
    value, vector = _strongest(x)
    side = np.where(vector.sum(0) < 0, -1.0, 1.0)  # the same side up from one run to the next
    return Model(value, vector * side, x, sd)


def _strongest(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    t, n = x.shape
    if n <= t:
        value, vector = np.linalg.eigh(x.T @ x / t)
        return value[::-1], vector[:, ::-1]
    value, day = np.linalg.eigh(x @ x.T / t)  # fewer days than names: the same factors from the smaller table
    value, day = value[::-1][: t - 1], day[:, ::-1][:, : t - 1]
    vector = x.T @ day / np.sqrt(np.maximum(value, 1e-12) * t)
    return value, vector


def textbook(days: int, names: int) -> float:
    """The strongest factor pure noise would show if every day were equally wild (Marchenko and Pastur 1967)."""
    return (1 + math.sqrt(names / days)) ** 2


def fair(x: np.ndarray, draws: int = 40, seed: int = 7, sure: float = 0.95) -> float:
    """The strongest factor noise would show with each name's own calm and wild days kept: every return keeps its size and day and gets a random sign, which leaves the swings and removes every link."""
    rng = np.random.default_rng(seed)
    small = x if x.shape[0] >= x.shape[1] else x.T
    top = []
    for _ in range(draws):
        y = small * rng.choice((-1.0, 1.0), small.shape)
        top.append(np.linalg.eigvalsh(y.T @ y / x.shape[0])[-1])
    return float(np.quantile(top, sure))


@dataclass(frozen=True)
class Counts:
    fair: int
    textbook: int
    bai_ng: int
    ratio: int
    line: float  # the fair line once the market is out
    book: float


def count(m: Model, draws: int = 40) -> Counts:
    """How many factors there are, by four rules. The fair rule takes the strongest out first, since it would drown the rest."""
    t, n = m.x.shape
    line0, rest = fair(m.x, draws), m.left(1)
    line = fair(rest, draws)
    many = min(n, t) // 2
    value = np.maximum(m.value, 0)
    if value[0] <= line0:
        real = 0
    else:
        below = np.flatnonzero(value[1:] <= line)
        real = 1 + (int(below[0]) if len(below) else len(value) - 1)
    book = textbook(t, n)
    most = min(20, many)
    left = np.array([value[k:].sum() / n for k in range(most + 1)])
    pay = (n + t) / (n * t) * math.log(min(n, t))
    bai_ng = int(np.argmin(np.log(np.maximum(left, 1e-12)) + np.arange(most + 1) * pay))
    ratio = int(np.argmax(value[:most] / np.maximum(value[1 : most + 1], 1e-12)) + 1)
    return Counts(real, int((value > book).sum()), bai_ng, ratio, line, book)


def repeated(r: np.ndarray, m: Model, k: int, draws: int = 60, block: int = 21, seed: int = 11) -> np.ndarray:
    """How often each of the first k comes back when the days are drawn again in blocks: the share of draws in which some factor among the first k + 3 has nearly the same names (0.8 or more)."""
    rng, (t, _) = np.random.default_rng(seed), r.shape
    came = np.zeros(k)
    for _ in range(draws):
        start = rng.integers(0, t, t // block + 1)
        at = ((start[:, None] + np.arange(block)) % t).ravel()[:t]
        v = fit(r[at]).vector[:, : k + 3]
        came += np.abs(m.vector[:, :k].T @ v).max(1) >= 0.8
    return came / draws


def least_risk(r: np.ndarray, k: int | None, m: Model | None = None) -> np.ndarray:
    """Weights of the mix with the least risk when names are linked only through the first k factors. None: every link, shrunk (Ledoit and Wolf)."""
    if k is None:
        from sklearn.covariance import LedoitWolf

        cov = LedoitWolf().fit(r).covariance_
    else:
        m = m or fit(r)
        b = m.vector[:, :k] * np.sqrt(np.maximum(m.value[:k], 0))
        c = b @ b.T
        np.fill_diagonal(c, 1.0)
        cov = c * np.outer(m.swing, m.swing)
    w = np.linalg.solve(cov + np.eye(len(cov)) * 1e-10, np.ones(len(cov)))
    return w / w.sum()


def angle(a: np.ndarray, b: np.ndarray) -> float:
    """How far two sets of factors are turned from each other, 0 for the same and 1 for nothing in common."""
    s = np.clip(np.linalg.svd(a.T @ b, compute_uv=False), 0, 1)
    return float(np.sqrt(np.mean(1 - s**2)))


@dataclass(frozen=True)
class Stretch:
    """How far each name has drifted from what its factors explain, and how fast such drifts have closed."""

    score: np.ndarray  # distance in its own usual swings: below zero is cheap against its factors
    half: np.ndarray  # days to come half way back
    gap: np.ndarray  # return from here back to its middle
    explained: np.ndarray
    beta: np.ndarray


def stretch(r: np.ndarray, f: np.ndarray) -> Stretch:
    """After Avellaneda and Lee (2010): the running sum of what each name did beyond its factors over the days given, taken as something that is pulled back to a middle."""
    t = len(r)
    z = np.column_stack([np.ones(t), f])
    b, *_ = np.linalg.lstsq(z, r, rcond=None)
    e = r - z @ b
    x = np.cumsum(e, 0)
    was, now = x[:-1], x[1:]
    mw, mn = was.mean(0), now.mean(0)
    var = ((was - mw) ** 2).mean(0)
    pull = ((was - mw) * (now - mn)).mean(0) / np.where(var > 0, var, np.nan)
    a = mn - pull * mw
    step = now - a - pull * was
    ok = (pull > 0) & (pull < 1)
    pull = np.where(ok, pull, np.nan)
    middle, usual = a / (1 - pull), np.sqrt(step.var(0) / (1 - pull**2))
    middle = middle - np.nanmean(middle)
    with np.errstate(divide="ignore", invalid="ignore"):
        return Stretch((x[-1] - middle) / usual, -math.log(2) / np.log(pull), middle - x[-1], 1 - e.var(0) / np.where(r.var(0) > 0, r.var(0), np.nan), b[1:])


@dataclass(frozen=True)
class Traded:
    at: np.ndarray  # days, as places in the returns
    returns: np.ndarray  # after costs
    gross: np.ndarray
    held: np.ndarray  # how many names


def trade(r: np.ndarray, k: int, begin: int, window: int = 252, fit_days: int = 60, enter: float = 1.25, leave: float = 0.5, cost: float = 0.0005, slowest: float = 30.0) -> Traded:
    """All stretched names traded together on days not yet seen. Factors come from the window before each month, distances from the 60 days before each close, and what they say is traded a close later. Each position is hedged with the factors; the books are kept at one dollar in all."""
    t, n = r.shape
    place, held = np.zeros(n), np.zeros(n)
    out, gross, many, days = [], [], [], []
    v = None
    for d in range(max(begin, window), t - 1):
        if v is None or (d - max(begin, window)) % 21 == 0:
            m = fit(r[d - window + 1 : d + 1])
            v = m.vector[:, :k] / np.where(m.swing > 1e-9, m.swing, np.inf)[:, None]
            v = v / np.abs(v).sum(0)
        f = r[d - fit_days + 1 : d + 1] @ v
        s = stretch(r[d - fit_days + 1 : d + 1], f)
        live = np.isfinite(s.score) & (s.half < slowest)
        place = np.where((place == 0) & live & (s.score < -enter), 1.0, np.where((place == 0) & live & (s.score > enter), -1.0, place))
        place = np.where((place > 0) & (~np.isfinite(s.score) | (s.score > -leave)), 0.0, np.where((place < 0) & (~np.isfinite(s.score) | (s.score < leave)), 0.0, place))
        own = place / max((place != 0).sum(), 1)
        want = own - v @ (s.beta @ own)  # the names, and against them the factors' own baskets
        size = np.abs(want).sum()
        want = want / size if size > 0 else want
        if held.any() or size > 0:
            made = float(held @ r[d + 1])  # what was decided the day before, traded at this close, earns from here
            paid = float(np.abs(want - held).sum()) * cost
        else:
            made = paid = 0.0
        out.append(made - paid)
        gross.append(made)
        many.append(int((held != 0).sum() and (place != 0).sum()))
        days.append(d + 1)
        held = want
    return Traded(np.array(days), np.array(out), np.array(gross), np.array(many))
