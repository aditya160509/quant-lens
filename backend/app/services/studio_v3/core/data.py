"""Studio's one price source: the Screener loader's parquet rows as (bars x symbols) arrays. Chart, backtest and live all read this."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import polars as pl

from app.services.screener_v2.core import performance

FIELDS = ("open", "high", "low", "close", "volume")


@dataclass(frozen=True)
class Panel:
    dates: pd.DatetimeIndex
    symbols: tuple[str, ...]
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray

    def bars(self) -> dict[str, np.ndarray]:
        return {f: getattr(self, f) for f in FIELDS}

    def window(self, lo: int, hi: int) -> Panel:
        return Panel(self.dates[lo:hi], self.symbols, *(getattr(self, f)[lo:hi] for f in FIELDS))


def data_version() -> str:
    from . import own

    return format(performance._market_version(), "x")[-8:] + own.stamp()


@lru_cache(maxsize=4)
def _panel(symbols: tuple[str, ...], start: str | None, end: str | None, version: int) -> Panel:
    raw = performance._subset_frame(symbols, None, ("Ticker", "Date", "Open", "High", "Low", "Close", "Volume"), None)
    if start:
        raw = raw.filter(pl.col("Date") >= pd.Timestamp(start))
    if end:
        raw = raw.filter(pl.col("Date") <= pd.Timestamp(end))
    if not raw.height:
        return Panel(pd.DatetimeIndex([]), (), *(np.empty((0, 0)) for _ in FIELDS))
    # rows are sorted by Ticker then Date: fill each field's matrix by position
    runs = raw["Ticker"].cast(pl.String).rle().struct.unnest()
    stamps = raw["Date"].to_numpy()
    dates = np.unique(stamps)
    rows, cols = np.searchsorted(dates, stamps), np.repeat(np.arange(runs.height), runs["len"].to_numpy())
    out = []
    for field in ("Open", "High", "Low", "Close", "Volume"):
        m = np.full((len(dates), runs.height), np.nan)
        m[rows, cols] = raw[field].cast(pl.Float64).to_numpy()
        out.append(m)
    bad = ~(np.isfinite(out[3]) & (out[3] > 0))  # a bar without a usable close is no bar
    for m in out:
        m[bad] = np.nan
    return Panel(pd.DatetimeIndex(dates), tuple(runs["value"].to_list()), *out)


OWN = "P:"  # a saved portfolio read as a symbol: P: and its name


def own_symbols() -> dict[str, tuple[str, str]]:
    """The saved portfolios as symbols, each with the name of its portfolio and the ref the portfolio engine knows it by."""
    import re

    from app.services.portfolio_v2.core import store

    out: dict[str, tuple[str, str]] = {}
    for p in store.listing():
        if p["holdings"]:
            slug = OWN + (re.sub(r"[^A-Z0-9]+", "_", p["name"].upper()).strip("_") or p["id"].upper())
            while slug in out:
                slug += "_2"
            out[slug] = (p["name"], f"p:{p['id']}")
    return out


def _own(symbols: list[str], start: str | None, end: str | None) -> pd.DataFrame:
    """Closes of the reader's portfolios, at today's weights put back every quarter, and of factors, from 100. Readings of Volatility keep their own level, since a rule asks whether the VIX is above 30."""
    from app.services.factor_lab.core.symbols import MARK
    from app.services.portfolio_v2.core import panel as book

    known, out = own_symbols(), {}
    known |= {OWN + ref[2:].upper(): (name, ref) for name, ref in known.values()}  # also by its id, which a new name does not change
    known |= {s: (s, s) for s in symbols if s.startswith(MARK)}
    for s in symbols:
        if s.startswith("V:"):
            from app.services.vol_lab.core import symbols as readings

            try:
                out[s] = readings.line(s)
            except (ValueError, KeyError):
                continue
        elif s in known:
            try:
                line = book.prices([known[s][1]])[known[s][1]].dropna()
            except (ValueError, KeyError):
                continue
            if len(line):
                out[s] = line / float(line.iloc[0]) * 100
    frame = pd.DataFrame(out)
    return frame.loc[(frame.index >= pd.Timestamp(start or "1900-01-01")) & (frame.index <= pd.Timestamp(end or "2200-01-01"))] if out else frame


def panel(symbols, start: str | None = None, end: str | None = None) -> Panel:
    keys = performance.symbol_key(symbols)
    mine = [k for k in keys if k.startswith((OWN, "F:", "V:"))]
    if not mine:
        return _panel(keys, start, end, performance._market_version())
    rest = _panel(tuple(k for k in keys if k not in mine), start, end, performance._market_version()) if len(mine) < len(keys) else None
    line = _own(mine, start, end)
    if line.empty:
        return rest if rest is not None else Panel(pd.DatetimeIndex([]), (), *(np.empty((0, 0)) for _ in FIELDS))
    dates = line.index if rest is None or not len(rest.dates) else rest.dates.union(line.index)
    close = line.reindex(dates)
    wide = dict.fromkeys(("open", "high", "low", "close"), close) | {"volume": close * np.nan}  # only a close is known, so a trade at the open is one at that day's close
    if rest is not None and len(rest.symbols):
        wide = {f: pd.concat([pd.DataFrame(getattr(rest, f), index=rest.dates, columns=list(rest.symbols)).reindex(dates), wide[f]], axis=1) for f in FIELDS}
    order = sorted(wide["close"].columns)
    return Panel(pd.DatetimeIndex(dates), tuple(order), *(wide[f][order].to_numpy(float) for f in FIELDS))


@lru_cache(maxsize=2)
def most_traded(version: str) -> tuple[str, ...]:
    """Names in the price file by dollars traded over its last year, largest first: the default universe when there is no fundamentals file to rank by."""
    bars = pl.scan_parquet(performance._market_source_path())
    last = bars.select(pl.col("Date").max()).collect().item()
    return tuple(bars.filter(pl.col("Date") > last - pd.Timedelta(days=365)).group_by("Ticker").agg((pl.col("Close") * pl.col("Volume")).sum().alias("traded"))
                 .sort("traded", "Ticker", descending=[True, False]).select(pl.col("Ticker").cast(pl.String)).collect()["Ticker"].to_list())
