"""How much every name will move over the next days, from nothing but the days before.

One regression for all names of a market together, on logs of variance (Corsi 2009, with the market's own loudness added): yesterday, the last week and month,
the name's level over its whole past, how loud the market is, and whether the last week fell. It is solved again every day from all days whose outcome is known by then.

Days on which a company's results were answered are not like other days. Their extra is taken out before the regression and put back only where the next results are due,
which is a year after the ones of a year ago. On unseen days of 1,500 shares this took a sixth off the error a week ahead."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from dataclasses import dataclass, field
from functools import cached_property
from threading import RLock

import numpy as np
import pandas as pd
from numba import njit, prange

from . import dates, files
from .panel import Panel, panel, version

HORIZONS = (1, 5, 21, 63, 126)
SAID = {1: "Next day", 5: "Next week", 21: "Next month", 63: "Next 3 months", 126: "Next 6 months"}
K = 9
INPUTS = ("Always", "Last day", "Last week", "Last month", "Its own past", "Market this week", "Market today", "Falls this week", "Last half year")
FIRST = 500  # days before the first forecast
OLDEST = 60  # days a name needs before it has a level of its own


@njit(cache=True, parallel=True)
def _features(v, r, report):
    """The inputs that belong to one name, on the days it traded; the last axis is the input. Also how many usual days a day of results adds, as far as was known, and the variance without that."""
    t, n = v.shape
    x = np.full((t, n, K), np.nan, np.float32)
    adds = np.full((n, t), np.nan, np.float32).T
    plain = np.full((n, t), np.nan, np.float32).T
    for j in prange(n):
        ring = np.zeros(126)
        fell = np.zeros(5)
        s5 = s21 = s126 = total = down = 0.0
        k = 0
        more, seen = 24.0, 8.0  # starts from three usual days, as if seen eight times
        for i in range(t):
            a = v[i, j]
            if not a >= 0:
                continue
            level = total / k if k else a
            a = max(a, 0.02 * level, 1e-9)  # a day without a move is not a day without risk
            a = min(a, 400 * level) if k > 20 else a
            if report[i, j] and k > 60:
                usual = s21 / 21
                more += min(a / usual, 60.0) - 1
                seen += 1
                a = min(a, usual)
            adds[i, j] = max(more / seen, 0.0)
            plain[i, j] = a
            total += a
            at = k % 126
            s126 += a - ring[at]
            s21 += a - (ring[(k - 21) % 126] if k >= 21 else 0.0)
            s5 += a - (ring[(k - 5) % 126] if k >= 5 else 0.0)
            ring[at] = a
            f = min(r[i, j], 0.0)
            down += f - fell[k % 5]
            fell[k % 5] = f
            k += 1
            if k < 21:
                continue
            home = total / k
            x[i, j, 0] = 1.0
            x[i, j, 1] = math.log(a)
            x[i, j, 2] = math.log(max(s5 / 5, 1e-9))
            x[i, j, 3] = math.log(max(s21 / 21, 1e-9))
            x[i, j, 4] = math.log(home)
            x[i, j, 7] = -down / math.sqrt(home * 5)
            x[i, j, 8] = math.log(max(s126 / min(k, 126), 1e-9))
    return x, adds, plain


@njit(cache=True, parallel=True)
def _market(x):
    """How loud names are against their own past on average, by day, put beside each name."""
    t, n, _ = x.shape
    for i in prange(t):
        a = b = 0.0
        c = 0
        for j in range(n):
            if x[i, j, 0] == 1:
                a += x[i, j, 2] - x[i, j, 4]
                b += x[i, j, 1] - x[i, j, 4]
                c += 1
        if c:
            for j in range(n):
                if x[i, j, 0] == 1:
                    x[i, j, 5] = a / c
                    x[i, j, 6] = b / c


@njit(cache=True, parallel=True)
def ahead(v, h):
    """Average variance over the name's next h trading days, and on which row the last of them is."""
    t, n = v.shape
    y = np.full((t, n), np.nan, np.float32)
    done = np.full((t, n), t, np.int32)
    for j in prange(n):
        days = np.flatnonzero(v[:, j] >= 0)
        s = 0.0
        for q in range(len(days) - 1, -1, -1):
            if q + h < len(days):
                s = 0.0 if q + h == len(days) - 1 else s
                if q + h == len(days) - 1:
                    for z in range(q + 1, q + h + 1):
                        s += v[days[z], j]
                else:
                    s += v[days[q + 1], j] - v[days[q + 1 + h], j]
                y[days[q], j] = max(s / h, 1e-9)
                done[days[q], j] = days[q + h]
    return y, done


@njit(cache=True, parallel=True)
def _sums(x, y):
    """The day's part of the normal equations."""
    t, n, k = x.shape
    a = np.zeros((t, k, k))
    b = np.zeros((t, k))
    for i in prange(t):
        for j in range(n):
            if x[i, j, 0] == 1 and y[i, j] > 0:
                q = math.log(y[i, j])
                if y[i, j] < 0.02 * math.exp(x[i, j, 4]):
                    q = math.log(0.02) + x[i, j, 4]
                for p in range(k):
                    b[i, p] += x[i, j, p] * q
                    for m in range(p, k):
                        a[i, p, m] += x[i, j, p] * x[i, j, m]
    return a, b


@njit(cache=True)
def _solve(a, b, lag, first):
    """The regression as it stood on each day: only days whose outcome was over by then."""
    t, k = b.shape
    out = np.full((t, k), np.nan)
    sa, sb = np.zeros((k, k)), np.zeros(k)
    for i in range(t):
        g = i - lag
        if g >= 0:
            sa += a[g]
            sb += b[g]
        if i >= first and sa[0, 0] > 50 * k:
            m = sa.copy()
            for p in range(k):
                for q in range(p):
                    m[p, q] = m[q, p]
                m[p, p] += 1e-4 * sa[0, 0]
            out[i] = np.linalg.solve(m, sb)
    return out


@njit(cache=True, parallel=True)
def _say(x, beta):
    t, n, k = x.shape
    out = np.full((n, t), np.nan, np.float32).T
    for i in prange(t):
        if np.isnan(beta[i, 0]):
            continue
        for j in range(n):
            if x[i, j, 0] == 1:
                s = 0.0
                for p in range(k):
                    s += beta[i, p] * x[i, j, p]
                out[i, j] = math.exp(min(max(s, -20.0), 3.0))
    return out


@njit(cache=True, parallel=True)
def _ratio(f, y):
    """By day, the average of outcome over forecast. Very large ones are counted as 20."""
    t, n = f.shape
    out = np.full(t, np.nan)
    for i in prange(t):
        s, c = 0.0, 0
        for j in range(n):
            if f[i, j] > 0 and y[i, j] > 0:
                s += min(y[i, j] / f[i, j], 20.0)
                c += 1
        if c:
            out[i] = s / c
    return out


def level_up(f: np.ndarray, y: np.ndarray, lag: int, days: int = 750) -> np.ndarray:
    """What the forecasts are raised by, since the middle of a log is not its average: the average of outcome over forecast in the past `days` whose outcome was known."""
    q = _ratio(f, y)
    good = np.nan_to_num(q)
    seen = np.isfinite(q).astype(float)
    a, b = np.r_[0, np.cumsum(good)], np.r_[0, np.cumsum(seen)]
    i = np.arange(len(q))
    hi, lo = np.clip(i - lag + 1, 0, None), np.clip(i - lag + 1 - days, 0, None)
    n = b[hi] - b[lo]
    return np.where(n >= 60, (a[hi] - a[lo]) / np.maximum(n, 1), 1.15)


@njit(cache=True, parallel=True)
def due_in(want, traded, h):
    """How many results are due in each name's next h trading days, counting rows."""
    t, n = traded.shape
    out = np.zeros((t, n), np.int8)
    for j in prange(n):
        c = 0
        for q in range(1, h + 1):
            c += want[q, j]
        for i in range(t):
            out[i, j] = c
            c += (want[i + 1 + h, j] if i + 1 + h < len(want) else 0) - want[i + 1, j]
    return out


@dataclass(frozen=True)
class Forecasts:
    """The forecast variance of a day for every name on every day, by horizon, and the regressions behind them."""

    panel: Panel
    said: dict[int, np.ndarray]
    beta: dict[int, np.ndarray]
    adds: np.ndarray  # usual days that a day of results is worth
    _likely: dict[int, np.ndarray] = field(default_factory=dict, compare=False)

    def vol(self, h: int) -> np.ndarray:
        return np.sqrt(self.said[h] * self.panel.per_year)

    def likely(self, h: int) -> np.ndarray:
        """The likely volatility a year of each name over the next h days, from its last day: the middle of what followed such forecasts of it."""
        if h not in self._likely:
            from .board import reaches
            from .models import SHARES, begins

            f = self.said[h]
            q = reaches(f, ahead(self.panel.v, h)[0], h, SHARES[2:3], begins(h)[0][2:3], begins(h)[1])[0]
            j = np.arange(f.shape[1])
            i = np.maximum(self.last, 0)
            self._likely[h] = np.where(self.last >= 0, np.sqrt(f[i, j] * np.exp(q[i, j]) * self.panel.per_year), np.nan)
        return self._likely[h]

    @cached_property
    def last(self) -> np.ndarray:
        """The last row on which each name has a forecast, -1 for none."""
        good = np.isfinite(self.said[21])
        return np.where(good.any(0), good.shape[0] - 1 - good[::-1].argmax(0), -1)


def lag_of(h: int, family: str) -> int:
    """Rows after which an outcome of h trading days is surely over: other markets have other holidays."""
    return h if family in ("share", "coin", "fund") else math.ceil(h * 1.12) + 3


def make(p: Panel) -> Forecasts:
    hit, want, _ = dates.reports(p.family)
    x, adds, plain = _features(p.v, p.r, hit)
    _market(x)
    said, beta = {}, {}
    for h in HORIZONS:
        lag = lag_of(h, p.family)
        y, done = ahead(p.v, h)
        late = done > (np.arange(len(p.dates)) + lag)[:, None]  # a name that stopped for a while: its outcome came later, so it is left out
        y[late] = np.nan
        z, _ = ahead(plain, h)
        z[late] = np.nan
        a, b = _sums(x, z)
        beta[h] = _solve(a, b, lag, min(FIRST, len(p.dates) // 3))
        f = _say(x, beta[h])
        if hit.any():
            f *= 1 + adds * due_in(want, f, h) / h
        said[h] = (f * level_up(f, y, lag)[:, None]).astype(np.float32)
    return Forecasts(p, said, beta, adds)


_DONE: dict[str, tuple[tuple, Forecasts]] = {}
_LOCK = RLock()


def forecasts(family: str) -> Forecasts:
    """Made once for a price file and kept on disk, so that a page opens at once."""
    now = (version(family), files.stamp("earnings") if family == "share" else 0)
    with _LOCK:
        if family in _DONE and _DONE[family][0] == now:
            return _DONE[family][1]
        p = panel(family)
        code = hashlib.sha256(repr((now, files.stamp("earnings") if family == "share" else 0, "4", HORIZONS)).encode()).hexdigest()[:16]
        home = files.KEPT / f"forecast-{family}-{code}"
        try:
            json.loads((home / "whole.json").read_text())
            got = Forecasts(p, {h: np.load(home / f"said{h}.npy") for h in HORIZONS}, {h: np.load(home / f"beta{h}.npy") for h in HORIZONS}, np.load(home / "adds.npy"))
        except (OSError, ValueError):
            got = make(p)
            try:
                home.mkdir(parents=True, exist_ok=True)
                for h in HORIZONS:
                    np.save(home / f"said{h}.npy", got.said[h])
                    np.save(home / f"beta{h}.npy", got.beta[h])
                np.save(home / "adds.npy", got.adds)
                (home / "whole.json").write_text(json.dumps(len(p.names)))
                for old in files.KEPT.glob(f"forecast-{family}-*"):
                    if old != home:
                        shutil.rmtree(old, ignore_errors=True)
                write_down(got)
            except OSError:
                pass  # no room for a copy: worked out again next time
        _DONE[family] = (now, got)
        return got


def record_path(family: str):
    return files.KEPT / f"record-{family}.parquet"


def written(family: str) -> pd.DataFrame | None:
    """Every forecast that was written down on its day."""
    path = record_path(family)
    return pd.read_parquet(path) if path.exists() else None


def write_down(f: Forecasts) -> None:
    """Adds today's forecasts to the record. A day that is there is never written again."""
    p, day = f.panel, f.panel.dates[-1]
    old = written(p.family)
    if old is not None and len(old) and old["date"].max() >= day:
        return
    from .board import reaches
    from .models import SHARES, begins

    rows = []
    for h in HORIZONS:
        q = reaches(f.said[h], ahead(p.v, h)[0], h, SHARES[[0, 4]], begins(h)[0][[0, 4]], begins(h)[1])[:, -1]
        now = f.said[h][-1]
        its = np.flatnonzero(now > 0)
        rows.append(pd.DataFrame({"date": day, "h": h, "name": [p.names[j] for j in its], "said": now[its], "lo": now[its] * np.exp(q[0, its]), "hi": now[its] * np.exp(q[1, its])}))
    t = pd.concat([x for x in (old, *rows) if x is not None])
    path = record_path(p.family)
    draft = path.with_suffix(".tmp")
    t.to_parquet(draft, index=False)
    draft.replace(path)


def qlike(f, y):
    """Patton's loss for variance: zero when right, larger for too low than for too high."""
    q = y / f
    return q - np.log(q) - 1
