"""Daily bars of every name of a market side by side, and how much each moved each day.

Markets with other holidays share one calendar: everything runs over the days a name itself traded, so a gap is not a quiet day."""

from __future__ import annotations

import hashlib
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import cached_property
from threading import RLock

import numpy as np
import pandas as pd
from numba import prange

from app.services.factor_lab.core import market
from app.services.shared.cores import every_core
from app.services.shared.grid import kept

from . import files

FAMILIES = {"share": "US shares", "fund": "US funds", "world": "Indices, currencies and commodities", "india": "India", "coin": "Crypto"}
OF = {"fund": "fund", "index": "world", "goods": "world", "money": "world", "india": "india", "coin": "coin"}
GAP2 = 2 * np.log(2) - 1


@every_core
def _tidy(o, h, l, c):
    """Mends what a feed gets wrong: an open that is not there, a high under the close. A day more than 8 times away from the last one is left out, and so are days on which nothing traded. Returns how many days each name lost."""
    t, n = c.shape
    lost = np.zeros(n, np.int64)
    for j in prange(n):
        last, same = np.nan, 0
        for i in range(t):
            x = c[i, j]
            same = same + 1 if x == last and h[i, j] == l[i, j] else 0
            if same >= 3:  # the feed repeats itself: nothing traded
                lost[j] += 1
                o[i, j] = h[i, j] = l[i, j] = c[i, j] = np.nan
                continue
            if not x > 0:
                o[i, j] = h[i, j] = l[i, j] = c[i, j] = np.nan
                continue
            if last > 0 and not 0.125 < x / last < 8:
                lost[j] += 1
                o[i, j] = h[i, j] = l[i, j] = c[i, j] = np.nan
                last = x
                continue
            if not o[i, j] > 0 or not 0.2 < o[i, j] / x < 5:
                o[i, j] = last if last > 0 else x
            top, low = max(o[i, j], x), min(o[i, j], x)
            if not h[i, j] >= top or h[i, j] > 5 * top:
                h[i, j] = top
            if not l[i, j] <= low or l[i, j] < 0.2 * low:
                l[i, j] = low
            last = x
    return lost


@every_core
def _day_variance(o, h, l, c, kind):
    """What each day says about variance on its own. 0 closes, 1 Parkinson, 2 Garman and Klass, 3 Rogers and Satchell; the last three with the gap from the last close added."""
    t, n = c.shape
    out = np.full((n, t), np.nan, np.float32).T
    for j in prange(n):
        last = np.nan
        for i in range(t):
            if not c[i, j] > 0:
                continue
            if last > 0:
                if kind == 0:
                    v = np.log(c[i, j] / last) ** 2
                else:
                    u, d, x, g = np.log(h[i, j] / o[i, j]), np.log(l[i, j] / o[i, j]), np.log(c[i, j] / o[i, j]), np.log(o[i, j] / last)
                    if kind == 1:
                        v = (u - d) ** 2 / (4 * np.log(2))
                    elif kind == 2:
                        v = 0.5 * (u - d) ** 2 - GAP2 * x * x
                    else:
                        v = u * (u - x) + d * (d - x)
                    v = max(v, 0.0) + g * g
                out[i, j] = v
            last = c[i, j]
    return out


@every_core
def _returns(c):
    t, n = c.shape
    out = np.full((n, t), np.nan, np.float32).T
    for j in prange(n):
        last = np.nan
        for i in range(t):
            if c[i, j] > 0:
                if last > 0:
                    out[i, j] = np.log(c[i, j] / last)
                last = c[i, j]
    return out


KINDS = {"range": ("Range and gap", 2), "parkinson": ("Parkinson", 1), "satchell": ("Rogers and Satchell", 3), "close": ("Closing prices", 0)}


@dataclass(frozen=True)
class Panel:
    family: str
    dates: pd.DatetimeIndex
    names: tuple[str, ...]
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    dollars: np.ndarray
    lost: np.ndarray
    said: dict[str, str] = field(default_factory=dict)
    currency: dict[str, str] = field(default_factory=dict)

    @property
    def per_year(self) -> int:
        return 365 if self.family == "coin" else 252

    @cached_property
    def at(self) -> dict[str, int]:
        return {n: i for i, n in enumerate(self.names)}

    @cached_property
    def r(self) -> np.ndarray:
        return _returns(self.close)

    @cached_property
    def v(self) -> np.ndarray:
        """The day's variance as every page measures it unless the reader asks otherwise."""
        return _day_variance(self.open, self.high, self.low, self.close, 2)

    def variance(self, kind: str) -> np.ndarray:
        return self.v if kind == "range" else _day_variance(self.open, self.high, self.low, self.close, KINDS[kind][1])

    def label(self, name: str) -> str:
        said = self.said.get(name)
        return said if said and (self.family != "fund" or len(said) <= 26) else market.label(name)


_KEPT: OrderedDict[str, tuple[tuple, Panel]] = OrderedDict()
_LOCK = RLock()


def version(family: str) -> tuple:
    return market.version() if family == "share" else files.stamp("prices")


def _shares() -> Panel:
    m = market.market()

    def make() -> dict[str, np.ndarray]:
        x = {k: np.array(getattr(m, k), np.float64, order="F") for k in ("open", "high", "low", "close")}
        return x | {"lost": _tidy(*x.values())}

    # Nothing here goes by the reader's view, unless one is set: then it is worked out anew and not kept.
    got = kept(files.KEPT / f"prices-{hashlib.sha256(repr(market.version()).encode()).hexdigest()[:16]}", make) if market.view() == market.WHOLE else make()
    known = market.known_names()
    return Panel("share", m.dates, m.names, *(got[k] for k in ("open", "high", "low", "close")), m.dollars, got["lost"], {n: known[n][0] for n in m.names if n in known})


def _others(family: str) -> Panel:
    t = files.table("prices")
    t = t[t["family"].isin([k for k, v in OF.items() if v == family])]
    t = t[t["date"] >= "1990-01-01"]
    if family != "coin":
        t = t[t["date"].dt.weekday < 5]
    grid = {k: t.pivot(index="date", columns="ticker", values=k) for k in ("open", "high", "low", "close", "volume")}
    c = grid["close"].dropna(axis=1, how="all")
    o, h, l, close = (np.array(grid[k][c.columns], np.float64, order="F") for k in ("open", "high", "low", "close"))
    lost = _tidy(o, h, l, close)
    one = t.drop_duplicates("ticker").set_index("ticker")
    return Panel(family, pd.DatetimeIndex(c.index), tuple(map(str, c.columns)), o, h, l, close, np.asfortranarray(np.nan_to_num(grid["volume"][c.columns].to_numpy(float)) * close), lost, one["name"].astype(str).to_dict(), one["currency"].astype(str).to_dict())


def panel(family: str) -> Panel:
    now = version(family)
    with _LOCK:
        if family not in _KEPT or _KEPT[family][0] != now:
            _KEPT[family] = (now, _shares() if family == "share" else _others(family))
        return _KEPT[family][1]


def alias(text: str) -> str:
    return re.sub(r"[^A-Z0-9^=]", "", text.upper())


_WHERE: dict[tuple, dict[str, tuple[str, str]]] = {}


def everywhere() -> dict[str, tuple[str, str]]:
    """Every name that can be opened: the way it is typed to its market and its own spelling."""
    key = tuple(version(f) for f in FAMILIES)
    if key not in _WHERE:
        out: dict[str, tuple[str, str]] = {}
        for f in FAMILIES:
            try:
                p = panel(f)
            except ValueError:
                continue
            for n in p.names:
                out.setdefault(alias(n), (f, n))
                if f == "india" and n.endswith(".NS"):
                    out.setdefault(alias(n[:-3]), (f, n))
        for short, full in {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "SPX": "^GSPC", "BTC": "BTC-USD", "ETH": "ETH-USD", "VIX": "^VIX", "GOLD": "GC=F", "OIL": "CL=F", "NDX": "^NDX", "RUT": "^RUT"}.items():
            if alias(full) in out:
                out.setdefault(alias(short), out[alias(full)])
        _WHERE.clear()
        _WHERE[key] = out
    return _WHERE[key]


def find(text: str) -> tuple[Panel, int]:
    """The market and the place in it of a name as the reader typed it."""
    got = everywhere().get(alias(text))
    if got is None:
        raise ValueError(f"There are no prices of {text.strip().upper() or 'that name'} here")
    p = panel(got[0])
    return p, p.at[got[1]]
