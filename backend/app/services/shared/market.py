"""The one cleaned view of the price file that every lab reads: names spelled one way, copies removed, unusable closes blank."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import polars as pl
import pyarrow.parquet as pq

from .grid import FIELDS, Grid, grid
from .prices import BACKEND_DATA, MARKET_UNIVERSE, NORMALIZED_TICKER, normalize_symbol, only, written

MARKET_CACHE_DIR = BACKEND_DATA / "screener_v2" / "market_cache"


def _path_version(path: Path | None) -> int:
    if path is None:
        return 0
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


OHLCV_COLUMNS = ["Ticker", "Date", "Open", "High", "Low", "Close", "Volume"]
_CLOSE = pl.col("Close")
BAD_CLOSE = _CLOSE.is_not_null() & _CLOSE.is_not_nan() & ((_CLOSE <= 0) | _CLOSE.is_infinite())


def _standardize_frame(frame: pl.DataFrame) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Sort by ticker and date, resolve aliases and blank unusable closes; expects typed Ticker, Date and Close."""
    if frame["Date"].null_count() or frame["Ticker"].null_count():
        raise ValueError("Market data contains missing/invalid dates or tickers")
    frame = frame.with_columns(NORMALIZED_TICKER).sort(["Ticker", "Date"], maintain_order=True)
    if frame["Ticker"].eq("").any():
        raise ValueError("Market data requires nonempty tickers")
    duplicated = frame.select(pl.struct("Ticker", "Date").is_duplicated().alias("dup"))["dup"]
    alias_count = 0
    if duplicated.any():
        # pandas treats NaN as equal to NaN, which is the rule identical aliases must follow.
        aliases = frame.filter(duplicated).to_pandas().drop_duplicates()
        if aliases.duplicated(["Ticker", "Date"]).any():
            raise ValueError("Conflicting observed quotes after ticker normalization")
        before = frame.height
        frame = frame.unique(["Ticker", "Date"], keep="first", maintain_order=True)
        alias_count = before - frame.height
    unsupported = frame.filter(BAD_CLOSE)
    if unsupported.height:
        frame = frame.with_columns(pl.when(BAD_CLOSE).then(None).otherwise(pl.col(c)).alias(c) for c in OHLCV_COLUMNS[2:] if c in frame.columns)
    return frame, {
        "identical_alias_rows_removed": alias_count,
        "unsupported_nonpositive_or_nonfinite_close_rows": unsupported.height,
        "unsupported_quote_symbols": sorted(unsupported["Ticker"].unique().to_list()),
        "policy": "Identical aliases deduplicated; conflicting aliases rejected. Nonpositive/nonfinite closes are unavailable for percentage-return analytics; no replacement prices.",
    }


def _market_derived(name: str, version: int, compute):
    """A JSON result of a whole-file pass, kept on disk per market-file version so normal runs skip the pass."""
    path = MARKET_CACHE_DIR / f"{name}_{version}.json"
    if path.exists():
        return json.loads(path.read_text())
    value = compute()
    if version == _path_version(MARKET_UNIVERSE):  # never persist results for other sources
        MARKET_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(value))
        os.replace(temporary, path)
        for stale in MARKET_CACHE_DIR.glob(f"{name}_*.json"):
            if stale != path:
                stale.unlink(missing_ok=True)
    return value


def load_market_frame() -> pl.LazyFrame:
    """A lazy scan of the raw market file; callers filter it, then standardize what they collect."""
    if not MARKET_UNIVERSE.exists():
        raise FileNotFoundError(f"Required market dataset is missing: {MARKET_UNIVERSE}")
    return pl.scan_parquet(str(MARKET_UNIVERSE)).select(OHLCV_COLUMNS)


def _flagged_market_tickers() -> list[str]:
    # One row group at a time with dictionary tickers: only integer keys outlive each group.
    source = pq.ParquetFile(MARKET_UNIVERSE, read_dictionary=["Ticker"])
    codes: dict[str, int] = {}
    keys = np.empty(source.metadata.num_rows, dtype="int64")
    flagged: set[str] = set()
    position = 0
    for group in range(source.num_row_groups):
        for batch in source.read_row_group(group, columns=["Ticker", "Date", "Close"], use_threads=False).to_batches():
            tickers, dates, close = batch.columns
            if tickers.null_count or dates.null_count:
                raise ValueError("Market data contains missing/invalid dates or tickers")
            names = [normalize_symbol(name) for name in tickers.dictionary.to_pylist()]
            mapped = np.array([codes.setdefault(name, len(codes)) for name in names], dtype="int64")
            rows = mapped[tickers.indices.to_numpy(zero_copy_only=False)]
            days = dates.cast("timestamp[s]", safe=False).to_numpy(zero_copy_only=False).astype("int64") // 86_400
            keys[position:position + len(rows)] = rows * 100_000 + days + 50_000
            position += len(rows)
            values = close.to_numpy(zero_copy_only=False)
            flagged.update(names[i] for i in np.unique(tickers.indices.to_numpy(zero_copy_only=False)[(values <= 0) | np.isinf(values)]))
    # Sorting integers costs a fraction of hashing 10M structs; a collision only flags a ticker for the exact check below.
    keys.sort()
    repeated = {int(code) for code in np.unique(keys[1:][keys[1:] == keys[:-1]] // 100_000)}
    del keys
    flagged.update(name for name, code in codes.items() if code in repeated or name == "")
    return sorted(flagged)


@lru_cache(maxsize=1)
def _market_anomalies_versioned(version: int) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Standardized rows of tickers with aliases or unusable closes, so the clean majority never needs a full load."""
    if not MARKET_UNIVERSE.exists():
        raise FileNotFoundError(f"Required market dataset is missing: {MARKET_UNIVERSE}")
    flagged = _market_derived("flagged_tickers", version, _flagged_market_tickers)
    scan = pl.scan_parquet(str(MARKET_UNIVERSE)).select(OHLCV_COLUMNS)
    return _standardize_frame(scan.filter(only(flagged)).collect())


def market_source_integrity() -> dict[str, Any]:
    return _market_anomalies_versioned(_path_version(MARKET_UNIVERSE))[1]


def price_grid() -> Grid:
    """The price file, cleaned as every reader of it expects, as tables."""
    def read(names: list[str]) -> pl.DataFrame:
        return _standardize_frame(load_market_frame().filter(only(names)).collect())[0]

    market_source_integrity()  # a corrupt file must fail even when the names asked for are clean
    return grid(_path_version(MARKET_UNIVERSE), lambda: sorted(n for n in written() if n), lambda: load_market_frame().select(pl.col("Date").unique().sort()).collect()["Date"].to_numpy(), read)


def by_quotes(until: object = None) -> tuple[tuple[str, ...], int]:
    """Every name quoted by then, the most quotes first, and all quotes together."""
    if not MARKET_UNIVERSE.exists():
        return (), 0
    g = price_grid()
    n = g.quotes(None if until is None else int(np.searchsorted(g.dates, np.datetime64(pd.Timestamp(until)), side="right")))
    return tuple(g.names[i] for i in np.lexsort((np.arange(len(n)), -n)) if n[i]), int(n.sum())


def cut(symbols: Iterable[str], days: int | None = None, until: object = None, fields: Sequence[str] = FIELDS) -> tuple[Grid, list[str], int, list[np.ndarray]]:
    """The names the file holds, the first day, and a day-by-name table of each field: up to `until`, and no more than `days` calendar days before the last quote of any of them."""
    g = price_grid()
    names, at = g.rows(sorted({normalize_symbol(s) for s in symbols if str(s).strip()}))
    stop = g.until(at, until)
    begin = g.since(stop, days)
    return g, names, begin, g.take(at, begin, stop, fields)


def matrix(symbols: Iterable[str], field: str, days: int | None = None, until: object = None) -> pd.DataFrame:
    """Dates by names, without the dates or the names that have nothing."""
    g, names, begin, (x,) = cut(symbols, days, until, [field])
    there = ~np.isnan(x)
    kept, some = there.any(1), there.any(0)
    if not kept.any():
        return pd.DataFrame()
    x = x if kept.all() and some.all() else x[np.ix_(kept, some)]
    return pd.DataFrame(x, index=pd.DatetimeIndex(g.dates[begin : begin + len(kept)][kept], name="Date"), columns=pd.Index([n for n, k in zip(names, some, strict=True) if k], name="Ticker"))


def bars(symbols: Iterable[str], days: int | None = None, until: object = None) -> pd.DataFrame:
    """One row for each name and day it was quoted, sorted by both."""
    g, names, begin, tables = cut(symbols, days, until)
    there = ~np.isnan(tables[3]).T  # a name at a time, its days in order
    name, day = np.nonzero(there)
    out = {"Ticker": pd.array(np.array(names, dtype=object)[name], dtype=object), "Date": g.dates[begin + day]}
    return pd.DataFrame(out | {f: x.T[there] for f, x in zip(FIELDS, tables, strict=True)}, columns=OHLCV_COLUMNS)
