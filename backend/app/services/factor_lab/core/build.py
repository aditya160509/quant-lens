"""From a score to a factor: which names, which groups, what weights, when to trade, what it costs. Scores of a day are traded at a later close, never the same one."""

from __future__ import annotations

import hashlib
import os
import pickle
from collections import OrderedDict
from dataclasses import astuple, dataclass, field, replace
from functools import cached_property, lru_cache
from pathlib import Path
from threading import RLock

import numpy as np
import pandas as pd
from numba import prange

from app.services.shared.cores import every_core

from . import library
from .market import COPIES, WHOLE, Market, market, version, view
from .scores import BETA, Scores
from .statements import Statements, ranks

LEAST = 30  # names with a score before groups are made


@dataclass(frozen=True)
class Recipe:
    """How a factor is built. Every field is something the reader can set."""

    most: int = 0  # only the names that trade most, 0 for all
    dollars: float = 1e6  # least traded a day, on average
    sector: str = ""  # only this sector
    groups: int = 5
    weight: str = "equal"  # equal, rank, traded, score, value
    cap: float = 1.0  # most of a side in one name
    neutral: str = "none"  # none, sector, industry, beta, size, all
    every: str = "month"  # day, week, month, quarter
    delay: int = 1  # days from the score to the trade
    cost: float = 0.0005  # of every dollar traded
    breaks: str = "all"  # whose scores set the edges of the groups: all, the half that trades most (large), or those on the New York Stock Exchange (nyse)


@dataclass
class Built:
    """A factor through time. Group 0 is what the factor sells and the last one what it buys."""

    dates: pd.DatetimeIndex
    returns: np.ndarray  # days by groups
    traded: np.ndarray  # changes by groups: dollars bought and sold for each dollar held
    starts: np.ndarray  # the day each change is traded, as a place in `dates`
    ic: np.ndarray  # rank agreement of each score with the return until the next change
    group: np.ndarray  # changes by names: the group, -1 for none
    score: np.ndarray  # the last scores
    recipe: Recipe
    names: tuple[str, ...] = field(default=(), repr=False)

    @cached_property
    def costs(self) -> np.ndarray:
        """Each day's cost of the groups, as a share."""
        out = np.zeros_like(self.returns)
        at = np.minimum(self.starts + 1, len(out) - 1)
        np.add.at(out, at, self.traded * self.recipe.cost)
        return out

    def side(self, which: str = "both", net: bool = False) -> np.ndarray:
        """Daily returns: `both` buys the top and sells the bottom, `long` is the top against the average of all groups, `short` the average against the bottom."""
        r, c = self.returns, self.costs if net else np.zeros_like(self.returns)
        middle = r.mean(axis=1)
        if which == "long":
            return r[:, -1] - middle - c[:, -1]
        if which == "short":
            return middle - r[:, 0] - c[:, 0]
        return r[:, -1] - r[:, 0] - c[:, -1] - c[:, 0]


@every_core
def _hold(level, start, group, weight, k):
    """Buy each group on its day, let it drift until the next. Returns by day, dollars traded at each change, and what each name made."""
    t, n = level.shape
    p = len(start)
    out = np.zeros((t, k))
    made = np.full((p, n), np.nan)
    drift = np.zeros((p, n))
    for a in prange(p):
        s, e = start[a], start[a + 1] if a + 1 < p else t - 1
        value = np.zeros((e - s + 1, k))
        for j in range(n):
            g = group[a, j]
            base = level[s, j]
            if g < 0 or not np.isfinite(base):
                continue
            x = 1.0
            for i in range(e - s + 1):
                v = level[s + i, j]
                if np.isfinite(v):
                    x = v / base
                value[i, g] += weight[a, j] * x
            made[a, j] = x - 1
            drift[a, j] = weight[a, j] * x
        for g in range(k):
            for i in range(1, e - s + 1):
                if value[i - 1, g] > 0:
                    out[s + i, g] = value[i, g] / value[i - 1, g] - 1
        for j in range(n):
            g = group[a, j]
            if g >= 0 and value[e - s, g] > 0:
                drift[a, j] /= value[e - s, g]
    traded = np.zeros((p, k))
    for a in range(p):
        for j in range(n):
            g, was = group[a, j], group[a - 1, j] if a else -1
            now, had = weight[a, j] if g >= 0 else 0.0, drift[a - 1, j] if a and was >= 0 else 0.0
            if g == was:
                if g >= 0:
                    traded[a, g] += abs(now - had)
            else:
                if g >= 0:
                    traded[a, g] += now
                if was >= 0:
                    traded[a, was] += had
    return out, traded, made


def changes(dates: pd.DatetimeIndex, every: str) -> np.ndarray:
    """Places of the last trading day of each week, month or quarter, without the one that is still running."""
    if every == "day":
        return np.arange(len(dates) - 1)
    period = dates.to_period({"week": "W-FRI", "month": "M", "quarter": "Q"}[every])
    return np.flatnonzero(period[1:] != period[:-1])


def neutral(x: np.ndarray, how: str, s: Scores) -> np.ndarray:
    """Scores with a lean taken out: each sector or industry ranked by itself, or what a straight line on beta or size explains removed."""
    if how == "none":
        return x
    m, out = s.m, ranks(x)
    if how in ("sector", "industry", "all"):
        inside, kinds = np.full_like(out, np.nan), m.industries if how == "industry" else m.sectors
        for k in range(-1, kinds.max() + 1):
            its = kinds == k
            if its.any():
                inside[:, its] = ranks(x[:, its])
        out = inside
    lean = [ranks(v) for v in ([s.window(252, BETA)] if how == "beta" else [s.dollars()] if how == "size" else [s.window(252, BETA), s.dollars()] if how == "all" else [])]
    if not lean:
        return out
    for a in range(len(out)):
        ok = np.isfinite(out[a]) & np.all([np.isfinite(v[a]) for v in lean], axis=0)
        if ok.sum() > 10:
            z = np.column_stack([np.ones(ok.sum()), *(v[a][ok] for v in lean)])
            left = out[a][ok] - z @ np.linalg.lstsq(z, out[a][ok], rcond=None)[0]
            out[a] = np.nan
            out[a][ok] = left
        else:
            out[a] = np.nan
    return out


def counted(m: Market, at: np.ndarray, r: Recipe) -> np.ndarray:
    """Which names count on each day: they trade, enough of them, and in the sector asked for."""
    traded = m.traded[at]
    ok = np.isfinite(m.level[at]) & ~m.stale[at] & (np.nan_to_num(traded) >= r.dollars)
    if m.price or m.size:  # as they were then, not as they are now
        then = Statements(m, at)
        with np.errstate(invalid="ignore"):
            ok &= (then.paper_price >= m.price) if m.price else True
            ok &= (then.value >= m.size) if m.size else True
    if r.sector:
        if r.sector not in m.sector_names:
            raise ValueError(f"No names are known to be in {r.sector}")
        ok &= m.sectors == m.sector_names.index(r.sector)
    if r.most:
        ok &= (-np.where(ok, traded, -1)).argsort(axis=1, kind="stable").argsort(axis=1, kind="stable") < r.most
    return ok


def edges(x: np.ndarray, traded: np.ndarray, k: int, who: np.ndarray | None = None) -> np.ndarray:
    """Groups whose edges are set by `who`, or by the half of the names that trades most, so that small names do not decide them."""
    out = np.full(x.shape, -1, np.int8)
    for a in range(len(x)):
        ok = np.isfinite(x[a])
        if ok.sum() < k:
            continue
        big = ok & (np.nan_to_num(traded[a]) >= np.median(np.nan_to_num(traded[a][ok])) if who is None else who)
        if big.sum() < k:
            continue
        out[a][ok] = np.searchsorted(np.quantile(x[a][big], np.arange(1, k) / k), x[a][ok], side="right")
    return out


def weigh(group: np.ndarray, place: np.ndarray, traded: np.ndarray, r: Recipe, score: np.ndarray | None = None) -> np.ndarray:
    """What share of its group each name gets."""
    k = r.groups
    if r.weight == "score" and score is not None:  # by how far the score is from the middle one
        with np.errstate(invalid="ignore"):
            place = 0.5 + np.nan_to_num(score - np.nanmedian(np.where(np.isfinite(score).any(1, keepdims=True), score, 0), axis=1, keepdims=True))
    w = np.ones_like(place) if r.weight == "equal" else np.abs(place - 0.5) + 1e-6 if r.weight in ("rank", "score") else np.nan_to_num(traded)
    w = np.where(group >= 0, w, 0.0)
    out = np.zeros_like(w)
    for g in range(k):
        its = group == g
        x = np.where(its, w, 0.0)
        size = x.sum(1, keepdims=True)
        x = np.divide(x, size, out=np.zeros_like(x), where=size > 0)
        for _ in range(20 if r.cap < 1 else 0):  # what is above the cap goes to the others, by their size
            cap = np.maximum(r.cap, 1 / np.maximum(its.sum(1, keepdims=True), 1))
            over = np.where(x > cap, x - cap, 0.0).sum(1, keepdims=True)
            if over.max() < 1e-9:
                break
            x = np.minimum(x, cap)
            room = np.where(its & (x < cap - 1e-12), x, 0.0)
            total = room.sum(1, keepdims=True)
            x += np.divide(room, total, out=np.zeros_like(room), where=total > 0) * over
        out += x
    return out


def _ic(place: np.ndarray, made: np.ndarray) -> np.ndarray:
    ok = np.isfinite(place) & np.isfinite(made)
    a, b = ranks(np.where(ok, place, np.nan)), ranks(np.where(ok, made, np.nan))
    a, b = np.where(ok, a - 0.5, 0), np.where(ok, b - 0.5, 0)
    n = ok.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n >= LEAST, (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1)), np.nan)


def grouped(score: np.ndarray, m: Market, at: np.ndarray, r: Recipe, s: Scores | None = None, value: np.ndarray | None = None) -> Built:
    """Groups made of a score on each day of `at`, and what they returned. `value` is each name's market value then, for weights by value."""
    s = s or Scores(m, at)
    kept = ("counted", r.most, r.dollars, r.sector)
    if kept not in s._kept:
        s._kept[kept] = counted(m, at, r)
    ok = s._kept[kept]
    x = neutral(np.where(ok & np.isfinite(score), score, np.nan), r.neutral, s)
    place = ranks(x)
    enough = np.isfinite(place).sum(1) >= max(LEAST, 3 * r.groups)
    if not enough.any():
        raise ValueError(f"Fewer than {max(LEAST, 3 * r.groups)} names have this score")
    first = int(np.argmax(enough))
    place, at, x = place[first:], at[first:], x[first:]
    start = at + r.delay
    live = start < len(m.dates) - 1
    group = np.where(np.isfinite(place) & np.isfinite(m.level[np.minimum(start, len(m.dates) - 1)]), np.minimum((np.nan_to_num(place) * r.groups).astype(int), r.groups - 1), -1).astype(np.int8)
    if r.breaks != "all":
        group = np.where(group >= 0, edges(x, m.traded[at], r.groups, m.nyse if r.breaks == "nyse" else None), -1).astype(np.int8)
    weight = weigh(group, np.nan_to_num(place, nan=0.5), m.traded[at] if value is None else value[first:], r, x)
    returns, traded, made = _hold(m.level, start[live], group[live], weight[live], r.groups)
    begin = int(start[0])
    ic = _ic(place[live], made)
    if live.any() and start[live][-1] + 5 > len(m.dates) - 1:
        ic[-1] = np.nan  # the last one has hardly begun
    return Built(m.dates[begin:], returns[begin:], traded, start[live] - begin, ic, group, x[-1], r, m.names)


@every_core
def _ends(place, traded, made, k, how):
    """Only what the bought and the sold group made from one change to the next, and what was traded, without the days between."""
    p, n = place.shape
    gap, cost = np.zeros(p), np.zeros(p)
    held = np.zeros((p, n))
    drift = np.zeros((p, n))
    for a in prange(p):
        for side in (0, k - 1):
            size, got = 0.0, 0.0
            for j in range(n):
                if np.isfinite(place[a, j]) and np.isfinite(made[a, j]) and min(int(place[a, j] * k), k - 1) == side:
                    held[a, j] = 1.0 if how == 0 else abs(place[a, j] - 0.5) + 1e-6 if how == 1 else (traded[a, j] if traded[a, j] > 0 else 0.0)
                    size += held[a, j]
            for j in range(n):
                if held[a, j] > 0 and min(int(place[a, j] * k), k - 1) == side:
                    held[a, j] /= size
                    got += held[a, j] * made[a, j]
            for j in range(n):
                if held[a, j] > 0 and min(int(place[a, j] * k), k - 1) == side:
                    held[a, j] *= 1.0 if side else -1.0
                    drift[a, j] = held[a, j] * (1 + made[a, j]) / (1 + got)
            gap[a] += got if side else -got
    for a in range(p):
        for j in range(n):
            cost[a] += abs(held[a, j] - (drift[a - 1, j] if a else 0.0))
    return gap, cost


def between(m: Market, at: np.ndarray, delay: int) -> np.ndarray:
    """What each name made from one change to the next."""
    start = np.minimum(at + delay, len(m.dates) - 1)
    end = np.r_[start[1:], len(m.dates) - 1]
    with np.errstate(invalid="ignore"):
        made = np.asarray(m.level)[end] / np.asarray(m.level)[start] - 1
    alive = np.isfinite(m.level[start])
    return np.where(alive & ~np.isfinite(made), 0.0, made)  # stopped on the way: counted as flat, as cash would be


def quick(place: np.ndarray, made: np.ndarray, traded: np.ndarray, groups: int, weight: str) -> tuple[np.ndarray, np.ndarray]:
    """What a factor made between changes and what it traded, for judging many ways to build one."""
    return _ends(place, traded, made, groups, ("equal", "rank", "traded").index(weight))


_BUILT: OrderedDict[tuple, Built] = OrderedDict()
_LOCK = RLock()


@lru_cache(maxsize=4)
def _made(v: tuple, every: str, at: bytes) -> tuple[Scores, dict[str, np.ndarray]]:
    m, days = market(), np.frombuffer(at, np.int64)
    return Scores(m, days), {"_figures": Statements(m, days)}


def _scores(v: tuple, m: Market, every: str, at: np.ndarray):
    """Scores on the days of one calendar, worked out once: how names are grouped, weighted and traded does not change them."""
    s, kept = _made(v, every, at.astype(np.int64).tobytes())
    if s.m is not m:  # the prices were read again under the same name
        _made.cache_clear()
        s, kept = _made(v, every, at.astype(np.int64).tobytes())

    def raw(k: str) -> np.ndarray:
        if k not in kept:
            with np.errstate(all="ignore"):
                kept[k] = library.ALL[k].make(s, kept["_figures"])
        return kept[k]

    return s, raw


@lru_cache(maxsize=1)
def _code() -> bytes:
    """Changes with any line that a kept factor depends on."""
    return b"".join(p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")))


def _copy(v: tuple) -> Path:
    """Where the factors built the usual way are kept between runs. New prices, figures or code make a new copy."""
    return COPIES.parent / "usual" / f"{hashlib.sha256(repr(v).encode() + _code()).hexdigest()[:16]}.pkl"


def _open(v: tuple) -> dict[str, Built | ValueError]:
    try:
        return pickle.loads(_copy(v).read_bytes())  # written by this app alone, in its own folder
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError):
        return {}


def _save(v: tuple, got: dict[str, Built | ValueError]) -> None:
    path = _copy(v)
    part = path.with_suffix(f".{os.getpid()}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(pickle.dumps(got, protocol=5))
        part.replace(path)  # whole or not at all
        for old in path.parent.glob("*.pkl"):
            if old != path:
                old.unlink(missing_ok=True)
    except OSError:
        part.unlink(missing_ok=True)  # no room for a copy: built again next time


def build(keys: list[str], r: Recipe) -> dict[str, Built]:
    """Several factors by one recipe. What they share is worked out once, and each is kept. Those built the usual way are also kept on disk."""
    m, v = market(), version()
    with _LOCK:
        missing = [k for k in keys if (v, k, astuple(r)) not in _BUILT]
        usual = r == Recipe() and view() == WHOLE and len(missing) > 1
        if usual:
            _BUILT.update({(v, k, astuple(r)): b for k, b in _open(v).items()})
            missing = [k for k in keys if (v, k, astuple(r)) not in _BUILT]
        if missing:
            at = changes(m.dates, r.every)
            at = at[at >= max(60, m.begin)]
            s, raw = _scores(v, m, r.every, at)
            for k in missing:
                try:
                    got = grouped(raw(k), m, at, r, s)
                except ValueError as why:
                    got = why
                _BUILT[v, k, astuple(r)] = got
            if usual:
                _save(v, {k: _BUILT[v, k, astuple(r)] for k in library.ALL if (v, k, astuple(r)) in _BUILT})
            while len(_BUILT) > 600:
                _BUILT.popitem(last=False)
        return {k: _BUILT[v, k, astuple(r)] for k in keys if isinstance(_BUILT[v, k, astuple(r)], Built)}


def one(key: str, r: Recipe) -> Built:
    if key not in library.ALL:
        raise KeyError(f"No factor called {key}")
    got = build([key], r)
    if key not in got:
        raise _BUILT[version(), key, astuple(r)]
    return got[key]


__all__ = ["Built", "Recipe", "build", "changes", "counted", "grouped", "neutral", "one", "replace"]
