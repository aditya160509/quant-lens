"""What a page is about: one name, or a mix written as `0.6 SPY + 0.4 TLT` or `AAPL - MSFT`, on the days it traded."""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import cached_property
from threading import Lock

import numpy as np
import pandas as pd

from app.services.factor_lab.core import market

from . import dates as days_of
from . import forecast, models
from .panel import KINDS, Panel, _day_variance, find

PART = re.compile(r"\s*([+-])?\s*(\d*\.?\d+%?)?\s*\*?\s*([A-Za-z^][A-Za-z0-9^=._-]*)")


@dataclass(frozen=True)
class Subject:
    name: str
    label: str
    family: str
    per_year: int
    currency: str
    dates: pd.DatetimeIndex
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    panel: Panel | None
    col: int
    rows: np.ndarray  # its days as rows of the panel
    lost: int = 0
    _bands: dict[int, np.ndarray] = field(default_factory=dict, compare=False)

    @property
    def mixed(self) -> bool:
        return self.panel is None

    @cached_property
    def r(self) -> np.ndarray:
        """Log returns; the first is zero."""
        return np.r_[0.0, np.diff(np.log(self.close))]

    @cached_property
    def gap(self) -> np.ndarray:
        """From the last close to the open."""
        return np.r_[0.0, np.log(self.open[1:] / self.close[:-1])]

    def variance(self, kind: str = "range") -> np.ndarray:
        """Each day's variance. A mix has no high and low of its own, so its closes are used."""
        k = 0 if self.mixed else KINDS[kind][1]
        v = _day_variance(*(np.asfortranarray(x[:, None]) for x in (self.open, self.high, self.low, self.close)), k)[:, 0].astype(float)
        v[0] = v[1:22].mean()
        return np.maximum(v, 1e-9)

    @cached_property
    def v(self) -> np.ndarray:
        return self.variance()

    @cached_property
    def said(self) -> dict[int, np.ndarray]:
        """Our forecast of a day's variance over the next h days, on each of its days."""
        if self.mixed:
            out = {}
            for h in forecast.HORIZONS:
                y = models.outcome(self.v, h)
                out[h] = models.level(models.regress(models.har_inputs(models.fading(self.v, 3), self.r, self.gap, "har"), y, h), y, h)
            return out
        f = forecast.forecasts(self.panel.family)
        return {h: f.said[h][self.rows, self.col].astype(float) for h in forecast.HORIZONS}

    @cached_property
    def reports(self) -> np.ndarray:
        """Which of its days answered the company's results."""
        return np.zeros(len(self.dates), bool) if self.mixed else days_of.reports(self.panel.family)[0][self.rows, self.col]

    @cached_property
    def sector(self) -> str:
        return "" if self.mixed or self.family != "share" else market.sector_of().get(self.name, "")

    def outcome(self, h: int) -> np.ndarray:
        return models.outcome(self.v, h)

    def rolling(self, n: int, kind: str = "range") -> np.ndarray:
        """Volatility a year over the last n days."""
        return np.sqrt(models.mean_of(self.variance(kind), n) * self.per_year)

    def bands(self, h: int) -> np.ndarray:
        """Low, low quarter, middle, high quarter and high of a day's variance over the next h days, on each day."""
        if h not in self._bands:
            self._bands[h] = models.bands(self.said[h], self.outcome(h), h)
        return self._bands[h]

    def likely(self, h: int) -> float:
        """The likely volatility a year over the next h days."""
        return float(np.sqrt(self.bands(h)[-1, 2] * self.per_year))


_KEPT: OrderedDict[tuple, Subject] = OrderedDict()
_LOCK = Lock()


def parse(text: str) -> list[tuple[float, str]]:
    """The weights and names of a mix. One name alone has weight 1."""
    out, at = [], 0
    text = text.strip()
    while at < len(text):
        m = PART.match(text, at)
        if not m or (out and not m[1]):
            raise ValueError("Write one name, or a mix such as 0.6 SPY + 0.4 TLT")
        w = float(m[2].rstrip("%")) / (100 if m[2].endswith("%") else 1) if m[2] else 1.0
        out.append((-w if m[1] == "-" else w, m[3]))
        at = m.end()
    if not out or len(out) > 40:
        raise ValueError("Give a name to look at")
    return out


def _single(text: str) -> Subject:
    p, j = find(text)
    rows = np.flatnonzero(p.close[:, j] > 0)
    if len(rows) < 60:
        raise ValueError(f"{p.label(p.names[j])} has only {len(rows)} days of prices")
    o, h, l, c = (x[rows, j].astype(float) for x in (p.open, p.high, p.low, p.close))
    return Subject(p.names[j], p.label(p.names[j]), p.family, p.per_year, p.currency.get(p.names[j], "USD"), p.dates[rows], o, h, l, c, p, j, rows, int(p.lost[j]))


def _mix(parts: list[tuple[float, str]], text: str) -> Subject:
    legs = [(w, _single(n)) for w, n in parts]
    t = pd.concat([pd.Series(np.exp(s.r) - 1, s.dates, name=i) for i, (_, s) in enumerate(legs)], axis=1, join="inner").iloc[1:]
    if len(t) < 60:
        raise ValueError("These names share fewer than 60 days")
    r = t.to_numpy() @ np.array([w for w, _ in legs])
    close = np.r_[1.0, np.cumprod(1 + np.maximum(r, -0.99))]
    dates = pd.DatetimeIndex([t.index[0] - pd.Timedelta(days=1), *t.index])
    last = np.r_[close[0], close[:-1]]
    said = " ".join(f"{'-' if w < 0 else '+' if i else ''}{'' if abs(w) == 1 else f' {abs(w):g}'} {s.name}" for i, (w, s) in enumerate(legs)).strip()
    return Subject(text, said, "mix", max(s.per_year for _, s in legs) if all(s.family == "coin" for _, s in legs) else 252, legs[0][1].currency, dates, last, np.maximum(last, close), np.minimum(last, close), close, None, -1, np.arange(len(close)))


def subject(text: str) -> Subject:
    from .panel import FAMILIES, version

    text = (text or "SPY").strip()[:400]
    key = (text.upper(), *(version(f) for f in FAMILIES))
    with _LOCK:
        if key in _KEPT:
            _KEPT.move_to_end(key)
            return _KEPT[key]
    try:
        got = _single(text)
    except ValueError:
        parts = parse(text)
        if len(parts) == 1 and parts[0][0] == 1:
            raise
        got = _mix(parts, text)
    with _LOCK:
        _KEPT[key] = got
        while len(_KEPT) > 64:
            _KEPT.popitem(last=False)
    return got
