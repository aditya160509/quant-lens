"""Studio's one price source: the Screener loader's parquet rows as (bars x symbols) arrays. Chart, backtest and live all read this."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import polars as pl

from app.services.screener_v2.core import data_loader, performance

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
    g = data_loader.price_grid()
    names, at = g.rows(symbols)
    begin = int(np.searchsorted(g.dates, np.datetime64(pd.Timestamp(start)))) if start else 0
    tables = [np.ascontiguousarray(x) for x in g.take(at, begin, max(g.until(at, end or None), begin))]
    there = np.isfinite(tables[3])
    days, some = there.any(1), there.any(0)
    if not days.any():
        return Panel(pd.DatetimeIndex([]), (), *(np.empty((0, 0)) for _ in FIELDS))
    if not (days.all() and some.all()):
        tables = [x[np.ix_(days, some)] for x in tables]
        there = there[np.ix_(days, some)]
    for x in tables:
        x[~there] = np.nan  # a bar without a usable close is no bar
    return Panel(pd.DatetimeIndex(g.dates[begin : begin + len(days)][days]), tuple(n for n, k in zip(names, some, strict=True) if k), *tables)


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
