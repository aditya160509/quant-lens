"""A factor of the reader's own: from a list of factors, a formula or a file of scores, through each step in order, to groups that are traded.

The steps: the names that count, the raw value, missing values, trimming, scaling, several scores into one, leans taken out, smoothing. `build.grouped` does the rest."""

from __future__ import annotations

import re
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from threading import RLock

import numpy as np
import pandas as pd
from numba import njit, prange

from app.services.shared.cores import every_core
from app.services.shared.formula import SignalError
from app.services.studio_v3.core import formula as F

from . import build as B
from . import library
from .build import Built, Recipe
from .market import Market, market, version
from .scores import BETA, Scores, average
from .statements import Statements, ranks, source

MIXES = (("rank", "Average rank"), ("z", "Average standard score"), ("ic", "By how well each has told returns"), ("adds", "By what each adds to the others"), ("steps", "One after the other"))
MONTHS = 12  # changes a score is watched for before its record sets its weight


@dataclass(frozen=True)
class Part:
    """One score: `lib` with a factor's key, `formula` with its text, or `file` with the name it was kept under."""

    kind: str
    what: str
    weight: float = 1.0

    @property
    def name(self) -> str:
        return library.ALL[self.what].name if self.kind == "lib" else "Your scores" if self.kind == "file" else "Your formula"


@dataclass(frozen=True)
class Design:
    parts: tuple[Part, ...]
    recipe: Recipe = field(default_factory=Recipe)
    mix: str = "rank"
    missing: str = "out"  # out, sector, last
    fill_days: int = 63
    trim: str = "none"  # none, share, sd, mad
    trim_share: float = 0.01
    trim_sd: float = 3.0
    scale: str = "rank"  # rank, z, sector_rank, sector_z
    out: str = "none"  # none, sector, industry, beta, size, all
    out_factors: tuple[str, ...] = ()
    how: str = "line"  # line, groups
    smooth: int = 0  # days after which a score counts half
    spread: int = 1  # books that change on other days
    shift: int = 0  # days after the last day of a month that it changes


@dataclass
class Step:
    name: str
    names: float  # how many have a score after it, on the last change
    touched: float  # how many it changed or removed
    said: str


@dataclass
class Made:
    """The factor, its score on each change, and what each step did."""

    built: Built
    score: np.ndarray
    at: np.ndarray
    parts: list[np.ndarray] = field(repr=False)
    weights: np.ndarray | None  # of each part at each change, where the record sets them
    steps: list[Step]
    books: list[Built]


# --- where a score comes from ------------------------------------------------


def parse(text: str) -> tuple[Part, ...]:
    """`mom_12 2, low_vol` as parts. A factor is given by its key or its whole name."""
    by_name = {f.name.lower(): k for k, f in library.ALL.items()}
    out = []
    for piece in filter(None, (p.strip() for p in re.split(r"[;\n]+|,(?!\s*\d+ months)", text))):
        got = re.fullmatch(r"(.+?)(?:\s+(-?\d+(?:\.\d+)?))?", piece)
        name, weight = got[1].strip(), float(got[2] or 1)
        key = name if name in library.ALL else by_name.get(name.lower())
        if key is None:
            raise ValueError(f"No factor called “{name}”")
        out.append(Part("lib", key, weight))
    if len(out) > 12:
        raise ValueError("Give twelve factors at most")
    return tuple(out)


def bars(m: Market) -> dict[str, np.ndarray]:
    """What a formula reads. Closes come from the clean returns, so that a bad print does not reach it."""
    with np.errstate(invalid="ignore", divide="ignore"):
        fix = np.asarray(m.level) / m.close
        base = np.asarray(m.level, float)
        line = np.cumprod(1 + average(m))
        return {"open": m.open * fix, "high": m.high * fix, "low": m.low * fix, "close": base, "volume": np.asarray(m.dollars / m.close, float), "market": np.broadcast_to(line[:, None], base.shape)}


def formula(text: str, m: Market, at: np.ndarray) -> np.ndarray:
    try:
        x = F.evaluate(text, bars(m), m.dates)
    except SignalError as e:
        raise ValueError(f"The formula: {e}") from e
    x = np.asarray(x, float)[at]
    if not np.isfinite(x).any():
        raise ValueError("The formula gives no number on any day")
    some = x[np.isfinite(x).any(1)]
    if (np.nanmax(some, 1) == np.nanmin(some, 1)).all():
        raise ValueError("The formula gives every name the same number, so there is nothing to rank")
    return np.where(np.isfinite(x) & np.isfinite(m.level[at]), x, np.nan)


def filed(table: pd.DataFrame, m: Market, at: np.ndarray, stale: int = 400) -> np.ndarray:
    """Scores from a file, each used from its own date until the next one, for `stale` days at most."""
    out = np.full((len(at), len(m.names)), np.nan)
    days = m.dates[at].to_numpy()
    for name, its in table.groupby("name", sort=False):
        j = m.at.get(name)
        if j is None:
            continue
        when = its["date"].to_numpy("datetime64[ns]")
        k = np.searchsorted(when, days.astype("datetime64[ns]"), side="right") - 1
        ok = (k >= 0) & (days - when[np.maximum(k, 0)] <= np.timedelta64(stale, "D"))
        out[ok, j] = its["score"].to_numpy(float)[k[ok]]
    return np.where(np.isfinite(m.level[at]), out, np.nan)


def raw(p: Part, m: Market, at: np.ndarray, s: Scores, f: Statements, files: Callable[[str], pd.DataFrame]) -> np.ndarray:
    with np.errstate(all="ignore"):
        x = library.ALL[p.what].make(s, f) if p.kind == "lib" else formula(p.what, m, at) if p.kind == "formula" else filed(files(p.what), m, at)
    return np.where(np.isfinite(x), x, np.nan)


# --- the steps ---------------------------------------------------------------


def _middle(x: np.ndarray) -> np.ndarray:
    """The middle of each row; a row with nothing in it has none."""
    out = np.full(len(x), np.nan)
    some = np.isfinite(x).any(1)
    out[some] = np.nanmedian(x[some], axis=1)
    return out[:, None]


def fill(x: np.ndarray, ok: np.ndarray, how: str, days: np.ndarray, most: int, sectors: np.ndarray) -> np.ndarray:
    """Scores of names that count and have none: the middle of the name's sector, or the last one known within so many trading days."""
    x = np.where(ok, x, np.nan) if how != "last" else x.copy()
    if how == "sector":
        for k in np.unique(sectors[sectors >= 0]):
            its = sectors == k
            x[:, its] = np.where(np.isnan(x[:, its]) & ok[:, its], _middle(x[:, its]), x[:, its])
    elif how == "last":
        last, when = np.full(x.shape[1], np.nan), np.full(x.shape[1], -(10**9))
        for a in range(len(x)):
            here = np.isfinite(x[a])
            last, when = np.where(here, x[a], last), np.where(here, days[a], when)
            x[a] = np.where(here, x[a], np.where(days[a] - when <= most, last, np.nan))
        x = np.where(ok, x, np.nan)
    return x


def trimmed(x: np.ndarray, d: Design) -> np.ndarray:
    """Scores pulled in to a line: the outer share, or so many standard or middle distances from the centre."""
    if d.trim == "none":
        return x
    out = x.copy()
    some = np.isfinite(x).sum(1) > 2
    y = x[some]
    if d.trim == "share":
        lo, hi = np.nanquantile(y, [d.trim_share, 1 - d.trim_share], axis=1)
    else:
        mid = np.nanmean(y, 1) if d.trim == "sd" else np.nanmedian(y, 1)
        wide = np.nanstd(y, 1) if d.trim == "sd" else 1.4826 * np.nanmedian(np.abs(y - mid[:, None]), 1)  # 1.4826 makes the two the same for a bell curve
        wide = np.where(wide > 0, wide, np.inf)
        lo, hi = mid - d.trim_sd * wide, mid + d.trim_sd * wide
    out[some] = np.clip(y, lo[:, None], hi[:, None])
    return out


def standard(x: np.ndarray) -> np.ndarray:
    n = np.isfinite(x).sum(1, keepdims=True)
    y = np.where(np.isfinite(x), x, 0)
    mean = y.sum(1, keepdims=True) / np.maximum(n, 1)
    sd = np.sqrt(np.where(np.isfinite(x), (x - mean) ** 2, 0).sum(1, keepdims=True) / np.maximum(n, 1))
    return np.where(sd > 1e-15, (x - mean) / np.where(sd > 1e-15, sd, 1), np.where(np.isfinite(x), 0.0, np.nan))


def scaled(x: np.ndarray, how: str, sectors: np.ndarray) -> np.ndarray:
    one = (lambda v: ranks(v) - 0.5) if how.endswith("rank") else standard
    if not how.startswith("sector"):
        return one(x)
    out = np.full_like(x, np.nan)
    for k in np.unique(sectors):
        out[:, sectors == k] = one(x[:, sectors == k])
    return out


def record_weights(parts: list[np.ndarray], m: Market, at: np.ndarray, delay: int, adds: bool) -> np.ndarray:
    """A weight for each part at each change from its rank agreement so far. The period before last is the latest that had ended when the score was made."""
    made = B.between(m, at, delay)
    ic = np.column_stack([B._ic(p, made) for p in parts])
    out = np.full(ic.shape, 1 / len(parts))
    for a in range(len(ic)):
        past = ic[: max(a - 1, 0)]
        past = past[np.isfinite(past).all(1)]
        if len(past) < MONTHS:
            continue
        mean = past.mean(0)
        if adds:  # the mix with the highest average agreement for its swing (Qian and Hua 2004)
            cov = np.cov(past.T).reshape(len(mean), -1)
            mean = np.linalg.solve(cov + 0.1 * np.trace(cov) / len(mean) * np.eye(len(mean)), mean)
        w = np.maximum(mean, 0)
        if w.sum() > 0:
            out[a] = w / w.sum()
    return out


def together(parts: list[np.ndarray], given: np.ndarray, d: Design, m: Market, at: np.ndarray) -> tuple[np.ndarray, np.ndarray | None]:
    """Several scaled scores as one. A name with some of them missing is judged on those it has."""
    if len(parts) == 1:
        return parts[0] * (1 if given[0] >= 0 else -1), None
    signed = [p * (1 if g >= 0 else -1) for p, g in zip(parts, given, strict=True)]
    if d.mix == "steps":  # better or worse half on the first, then again inside each half on the next
        out, part = np.zeros_like(parts[0]), np.zeros(parts[0].shape, int)
        for i, p in enumerate(signed):
            last = i == len(signed) - 1
            place = np.full(p.shape, np.nan)
            for g in range(2**i):
                here = ranks(np.where(part == g, p, np.nan))
                place = np.where(part == g, here, place)
            out = out + (place if last else np.where(np.isfinite(place), (place >= 0.5) * 1.0, np.nan)) / 2**i
            part = part * 2 + np.nan_to_num(place >= 0.5).astype(int)
        return out, None
    weights = np.tile(np.abs(given) / np.abs(given).sum(), (len(at), 1)) if d.mix in ("rank", "z") else record_weights(signed, m, at, d.recipe.delay, d.mix == "adds")
    x, have = np.stack(signed), np.isfinite(np.stack(signed))
    w = weights.T[:, :, None]
    size = (have * w).sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(size > 0.499, (np.where(have, x, 0) * w).sum(0) / size, np.nan), (weights if d.mix in ("ic", "adds") else None)


def taken_out(x: np.ndarray, d: Design, s: Scores, f: Statements, ok: np.ndarray) -> np.ndarray:
    """Scores without a lean on sector, beta, size or other factors: what a straight line does not explain, or the distance from the average of names alike."""
    lines = []
    if d.out in ("beta", "all"):
        lines.append(s.window(252, BETA))
    if d.out in ("size", "all"):
        lines.append(s.dollars())
    lines += [library.ALL[k].make(s, f) for k in d.out_factors]
    sector = d.out in ("sector", "all")
    if not lines and not sector:
        return x
    lean = [np.nan_to_num(ranks(np.where(ok & np.isfinite(v), v, np.nan)) - 0.5) for v in lines]  # one that is not known counts as in the middle
    labels = s.m.sectors
    if d.how == "groups":
        out = x.copy()
        for _ in range(3 if sector + len(lean) > 1 else 1):  # taking out one puts a little of another back
            cuts = ([np.broadcast_to(labels, x.shape)] if sector else []) + [np.minimum(((v + 0.5) * 5).astype(int), 4) for v in lean]
            for cut in cuts:
                for g in np.unique(cut):
                    its = np.where(cut == g, out, np.nan)
                    n = np.isfinite(its).sum(1, keepdims=True)
                    out = np.where(cut == g, out - np.where(np.isfinite(its), its, 0).sum(1, keepdims=True) / np.maximum(n, 1), out)
        return out
    kinds = [labels == k for k in np.unique(labels)] if sector else [np.ones(x.shape[1], bool)]
    out = np.full_like(x, np.nan)
    for a in range(len(x)):
        its = np.isfinite(x[a])
        z = np.column_stack([k[its] for k in kinds if k[its].any()] + [v[a][its] for v in lean]).astype(float) if its.any() else np.empty((0, 1))
        if its.sum() > 2 * z.shape[1] + 5:
            out[a][its] = x[a][its] - z @ np.linalg.lstsq(z, x[a][its], rcond=None)[0]
    return out


@njit(cache=True)
def _smooth(x, gap, half):
    out = np.full_like(x, np.nan)
    for j in range(x.shape[1]):
        v = np.nan
        for a in range(len(x)):
            if not np.isfinite(x[a, j]):
                v = np.nan
                continue
            keep = 0.5 ** (gap[a] / half)
            v = x[a, j] if not np.isfinite(v) else keep * v + (1 - keep) * x[a, j]
            out[a, j] = v
    return out


def smoothed(x: np.ndarray, at: np.ndarray, half: int) -> np.ndarray:
    """Each score mixed with the ones before it, which count half after `half` trading days."""
    return x if not half else _smooth(np.ascontiguousarray(x, float), np.diff(at, prepend=at[0]).astype(float), float(half))


# --- all of it ---------------------------------------------------------------

SAID = {"share": "The outer {share:.1%} of names on each side pulled in", "sd": "Pulled in to {sd:g} standard deviations", "mad": "Pulled in to {sd:g} middle distances"}
SCALES = {"rank": "Rank among all names", "z": "Standard score among all names", "sector_rank": "Rank inside its sector", "sector_z": "Standard score inside its sector"}
OUTS = {"none": "Nothing", "sector": "Sector", "beta": "Beta", "size": "Dollars traded", "all": "Sector, beta and dollars traded"}


def prepare(d: Design, m: Market, at: np.ndarray, files: Callable[[str], pd.DataFrame], s: Scores | None = None) -> tuple[np.ndarray, list[np.ndarray], np.ndarray | None, list[Step]]:
    """The score that is grouped, with the number of names left after each step."""
    s, f = s or Scores(m, at), Statements(m, at)
    ok = B.counted(m, at, d.recipe)
    steps = [Step("Names", int(ok[-1].sum()), int(np.isfinite(m.level[at[-1]]).sum() - ok[-1].sum()), "Trade enough and have a price")]
    parts, counts = [], []
    how = {"rank": "rank", "z": "z"}.get(d.mix, "rank") if len(d.parts) > 1 else d.scale
    if len(d.parts) > 1 and d.scale.startswith("sector"):
        how = f"sector_{how}"
    with np.errstate(all="ignore"):
        for p in d.parts:
            x = raw(p, m, at, s, f, files)
            have = np.isfinite(x) & ok
            y = fill(x, ok, d.missing, at, d.fill_days, m.sectors)
            z = trimmed(y, d)
            counts.append((have[-1].sum(), (np.isfinite(y) & ~have)[-1].sum(), (np.isfinite(z) & (np.abs(z - y) > 1e-12))[-1].sum()))
            parts.append(scaled(z, how, m.sectors))
        given = np.array([p.weight for p in d.parts], float)
        if not np.abs(given).sum():
            raise ValueError("The weights add up to nothing")
        x, weights = together(parts, given, d, m, at)
        steps.append(Step("Raw value", int(min(c[0] for c in counts)), int(max(ok[-1].sum() - c[0] for c in counts)), "Have a number" if len(parts) == 1 else "Have a number for each score"))
        steps.append(Step("Missing", int(np.isfinite(parts[0][-1]).sum()) if len(parts) == 1 else int(np.isfinite(x[-1]).sum()), int(sum(c[1] for c in counts)), {"out": "Left out", "sector": "Filled with the middle of the sector", "last": f"Filled with the last one known, {d.fill_days} days at most"}[d.missing]))
        steps.append(Step("Trimming", int(np.isfinite(x[-1]).sum()), int(sum(c[2] for c in counts)), "None" if d.trim == "none" else SAID[d.trim].format(share=d.trim_share, sd=d.trim_sd)))
        steps.append(Step("Scaling", int(np.isfinite(x[-1]).sum()), 0, SCALES[how]))
        if len(parts) > 1:
            steps.append(Step("Together", int(np.isfinite(x[-1]).sum()), 0, dict(MIXES)[d.mix]))
        before = x
        x = taken_out(x, d, s, f, ok)
        steps.append(Step("Taken out", int(np.isfinite(x[-1]).sum()), int((np.isfinite(before[-1]) & ~np.isfinite(x[-1])).sum()), ", ".join([OUTS[d.out], *(library.ALL[k].name for k in d.out_factors)]) if d.out != "none" or not d.out_factors else ", ".join(library.ALL[k].name for k in d.out_factors)))
        x = smoothed(x, at, d.smooth)
        if d.smooth:
            steps.append(Step("Smoothing", int(np.isfinite(x[-1]).sum()), 0, f"A score counts half after {d.smooth} days"))
    return x, parts, weights, steps


def sizes(r: Recipe, m: Market, at: np.ndarray) -> np.ndarray | None:
    """Market value on each day, where the weights go by it."""
    if r.weight != "value":
        return None
    if source() is None:
        raise ValueError("Weights by value need company figures, which are not on this computer yet")
    return np.asarray(Statements(m, at).value, float)


def _one(d: Design, m: Market, shift: int, files) -> tuple[Built, np.ndarray, np.ndarray, list[np.ndarray], np.ndarray | None, list[Step]]:
    at = B.changes(m.dates, d.recipe.every) + shift
    at = at[(at >= max(60, m.begin)) & (at < len(m.dates))]
    if not len(at):
        raise ValueError("There are too few days of prices")
    s = Scores(m, at)
    x, parts, weights, steps = prepare(d, m, at, files, s)
    with np.errstate(all="ignore"):
        return B.grouped(x, m, at, replace(d.recipe, neutral="none"), s, sizes(d.recipe, m, at)), x, at, parts, weights, steps


def average_of(books: list[Built]) -> Built:
    """Equal money in books that change on different days, from the day all of them have begun."""
    first = books[0]
    start = max(b.dates[0] for b in books)
    r = np.mean([b.returns[b.dates.searchsorted(start) :] for b in books], axis=0)
    cost = np.mean([b.costs[b.dates.searchsorted(start) :] for b in books], axis=0)
    out = replace(first, dates=first.dates[first.dates.searchsorted(start) :], returns=r)
    cut = len(first.dates) - len(out.dates)
    keep = first.starts >= cut
    out.starts, out.traded, out.ic, out.group = first.starts[keep] - cut, first.traded[keep], first.ic[keep], np.vstack([first.group[: len(first.starts)][keep], first.group[len(first.starts) :]])
    out.__dict__["costs"] = cost
    return out


STEP = {"day": 1, "week": 5, "month": 21, "quarter": 63}


def shifts(every: str, count: int) -> list[int]:
    """Days to wait after the usual change, spread evenly until the next."""
    return sorted({round(i * STEP[every] / count) for i in range(max(count, 1))})


_MADE: OrderedDict[tuple, Made | ValueError] = OrderedDict()
_LOCK = RLock()


def no_files(name: str) -> pd.DataFrame:
    raise ValueError("That file of scores is not kept here any more")


def make(d: Design, files: Callable[[str], pd.DataFrame] = no_files) -> Made:
    """The factor as designed, kept while the prices are the same."""
    if not d.parts:
        raise ValueError("Pick a factor, write a formula or bring your scores")
    m, key = market(), (version(), d)
    with _LOCK:
        if key not in _MADE:
            try:
                got = [_one(d, m, d.shift + k, files) for k in shifts(d.recipe.every, d.spread)]
                books = [g[0] for g in got]
                _MADE[key] = Made(books[0] if len(books) == 1 else average_of(books), got[0][1], got[0][2], got[0][3], got[0][4], got[0][5], books)
            except ValueError as why:
                _MADE[key] = why
            while len(_MADE) > 60:
                _MADE.popitem(last=False)
        _MADE.move_to_end(key)
        if isinstance(_MADE[key], ValueError):
            raise _MADE[key]
        return _MADE[key]


# --- against chance ----------------------------------------------------------


@every_core
def _shuffled(group, made, swap, top):
    """What the two sides make when each name stands in another's place all the way through, so that the trading stays the same."""
    draws, (p, n) = len(swap), group.shape
    out = np.zeros((draws, p))
    for q in prange(draws):
        for a in range(p):
            up, down, nu, nd = 0.0, 0.0, 0, 0
            for j in range(n):
                r = made[a, j]
                if not np.isfinite(r) or group[a, j] < 0:
                    continue
                g = group[a, swap[q, j]]
                if g == top:
                    up += r
                    nu += 1
                elif g == 0:
                    down += r
                    nd += 1
            if nu and nd:
                out[q, a] = up / nu - down / nd
    return out


def by_chance(group: np.ndarray, made: np.ndarray, top: int, draws: int = 1000, blocks: np.ndarray | None = None, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """The factor with equal weights from change to change, and the same for factors that pick names at random and trade as much. With `blocks`, names swap only inside their own."""
    rng, n = np.random.default_rng(seed), group.shape[1]
    swap = np.tile(np.arange(n), (draws, 1))
    ever = (group >= 0).sum(0)
    long = np.where(ever > 0, np.where(ever >= np.median(ever[ever > 0]), 2, 1), 0)  # names there half the time swap among themselves
    mark = long if blocks is None else long + 3 * (blocks - blocks.min())
    for k in np.unique(mark):
        its = np.flatnonzero(mark == k)
        swap[:, its] = its[rng.permuted(np.tile(np.arange(len(its)), (draws, 1)), axis=1)]
    g = group.astype(np.int64)
    return _shuffled(g, made, np.arange(n)[None], top)[0], _shuffled(g, made, swap, top)
