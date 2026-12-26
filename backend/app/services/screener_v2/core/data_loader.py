"""Screener V2 local data access.

Runtime feature calls are read-only. Fetchers under ``fetchers/`` are
append-only operator helpers for datasets that are not present locally.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import polars as pl
import pyarrow.parquet as pq

from app.services.shared.grid import Grid, grid
from app.services.shared.prices import BACKEND_DATA, FACTORS_DATA, MARKET_UNIVERSE, MASTER_FUNDAMENTALS, NORMALIZED_TICKER, normalize_symbol, only, written

from .performance import (
    _path_version,
    cached_fundamental_history,
)

CATEGORY7_MACRO = FACTORS_DATA / "processed" / "category7_macro_regime.parquet"
FX_DAILY = BACKEND_DATA / "canonical" / "fx_daily.parquet"
FF5_DAILY = BACKEND_DATA / "factors_us" / "ff5_daily.csv"
MOM_DAILY = BACKEND_DATA / "factors_us" / "momentum_daily.csv"
MARKET_CACHE_DIR = BACKEND_DATA / "screener_v2" / "market_cache"


AS_OF = ContextVar("screener_as_of", default=None)


@contextmanager
def as_of_context(value):
    date = pd.Timestamp(value) if value else None
    if date is not None and date.tzinfo is not None:
        raise ValueError("as_of_date must be an unzoned calendar date")
    if date is not None and pd.isna(date):
        raise ValueError("Invalid as_of_date")
    token = AS_OF.set(date)
    try:
        yield
    finally:
        AS_OF.reset(token)


def eligible_reports(frame, date=None):
    cutoff = pd.Timestamp(date) if date is not None else AS_OF.get()
    if frame.empty or cutoff is None:
        return frame
    if "reportDate" not in frame:
        raise ValueError("Fundamentals lack reportDate")
    dates = pd.to_datetime(frame.reportDate, errors="coerce")
    return frame[(dates + pd.Timedelta(days=90) <= cutoff) & (dates + pd.Timedelta(days=640) >= cutoff)]


def _read_parquet(path: Path, columns: list[str] | None = None) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=columns or [])
    scan = pl.scan_parquet(str(path))
    return (scan.select(columns) if columns else scan).collect().to_pandas()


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


def _standardize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=OHLCV_COLUMNS)
    out = df.rename(columns={c: str(c).strip().title() for c in df.columns})
    del df
    if "Datetime" in out.columns and "Date" not in out.columns:
        out = out.rename(columns={"Datetime": "Date"})
    if not {"Ticker", "Date", "Close"}.issubset(out.columns):
        raise ValueError("Market data requires Ticker, Date and source Close columns")
    for col in OHLCV_COLUMNS[2:]:
        out[col] = pd.to_numeric(out[col], errors="coerce").astype(float) if col in out.columns else np.nan
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.tz_localize(None)
    tickers = out["Ticker"].astype(object).where(out["Ticker"].isna(), out["Ticker"].astype(str))
    frame, integrity = _standardize_frame(pl.from_pandas(out[OHLCV_COLUMNS].assign(Ticker=tickers)))
    result = frame.to_pandas()
    result.attrs["source_integrity"] = integrity
    return result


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


def latest_market_date():
    return pd.Timestamp(load_market_frame().lazy().select(pl.col("Date").max()).collect().item())


@lru_cache(maxsize=1)
def _available_symbols_versioned(version: int, fundamentals_version: int) -> tuple[str, ...]:
    fundamentals = load_fundamentals()
    if "ticker" not in fundamentals:
        raise FileNotFoundError("Equity universe requires a local fundamentals ticker inventory")
    equities = set(fundamentals.ticker)
    anomalies = _market_anomalies_versioned(_path_version(MARKET_UNIVERSE))[0]
    usable = (pl.col("Close").is_not_null() & pl.col("Close").is_not_nan()).sum().alias("n")
    counts = _market_derived("close_counts", version, lambda: dict(load_market_frame().lazy().group_by("Ticker").agg(usable).collect().iter_rows()))
    # Normalize after counting: a few thousand strings instead of ten million.
    by_name = pl.DataFrame({"Ticker": list(counts), "n": list(counts.values())}, schema={"Ticker": pl.String, "n": pl.Int64}).with_columns(NORMALIZED_TICKER)
    clean = by_name.filter(~pl.col("Ticker").is_in(anomalies["Ticker"].unique().to_list())).group_by("Ticker").agg(pl.col("n").sum())
    observed = pl.concat([clean, anomalies.group_by("Ticker").agg(usable).cast({"n": pl.Int64})])
    pairs = sorted((t, int(n)) for t, n in observed.iter_rows() if t in equities)
    counts = pd.Series(dict(pairs), dtype="int64").sort_values(ascending=False)
    return tuple(str(x) for x in counts[counts > 0].index)


def available_symbols() -> tuple[str, ...]:
    return _available_symbols_versioned(_path_version(MARKET_UNIVERSE), _path_version(MASTER_FUNDAMENTALS))


class UnknownSymbolsError(ValueError):
    """Explicit symbols must all belong to the local price universe."""

    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__(f"Unknown or unsupported tickers (not in the local equity universe): {', '.join(missing)}")


_ALL_SYMBOLS: ContextVar[tuple[str, ...]] = ContextVar("screener_all_symbols", default=())


@lru_cache(maxsize=8)
def _liquidity_rank(version: int, as_of) -> dict[str, int]:
    from .currency import instrument_specs, usd_rates
    frame = load_market_frame()
    if as_of is not None:
        frame = frame.filter(pl.col("Date") <= pd.Timestamp(as_of))
    last = frame.select(pl.col("Date").max()).collect().item()
    if last is None:
        return {}
    # Per-ticker window: one stray late-dated ticker must not empty everyone else's window.
    rows = (frame.with_columns(NORMALIZED_TICKER.alias("_t"))
            .filter(pl.col("Date") >= pl.col("Date").max().over("_t") - pl.duration(days=45))
            .group_by("_t").agg((pl.col("Close") * pl.col("Volume")).median().alias("_dv")).collect())
    traded = dict(zip(rows["_t"].to_list(), rows["_dv"].to_list(), strict=True))
    known = [t for t in traded if t in set(_ALL_SYMBOLS.get())]
    specs = instrument_specs(known)
    currencies = sorted({specs[t].get("quote_currency") for t in known if specs[t].get("quote_currency")})
    # Ranking only: the latest FX within two weeks, so a holiday does not push a whole market last.
    dates = pd.date_range(pd.Timestamp(last) - pd.Timedelta(days=14), pd.Timestamp(last))
    rates = usd_rates(currencies, dates)
    latest = {c: rates[c].dropna().iloc[-1] for c in currencies if c in rates and rates[c].notna().any()}
    usd = {t: float(traded[t] or 0) * latest.get(specs[t].get("quote_currency"), 0.0) for t in known}
    return {t: i for i, t in enumerate(sorted(usd, key=lambda t: (-usd[t], t)))}


# Dual listings: the first suffix is the primary venue when a name trades on both.
DUAL_LISTINGS = {"BO": "NS"}


def primary_listings(symbols: list[str]) -> list[str]:
    """Drop the secondary venue of a dual-listed name, such as BSE when the NSE line exists."""
    have = set(symbols)
    return [s for s in symbols if not ("_" in s and (alt := DUAL_LISTINGS.get(s.rsplit("_", 1)[1])) and f"{s.rsplit('_', 1)[0]}_{alt}" in have)]


def _by_basis(universe: list[str], basis: str) -> list[str]:
    """Universe order for the top-N cut: liquidity (default), market cap or data coverage."""
    if basis not in {"liquidity", "market_cap", "coverage"}:
        raise ValueError("rank_by must be liquidity, market_cap or coverage")
    # Market cap and coverage come from the latest panel, so a point-in-time run keeps liquidity to avoid look-ahead.
    if basis == "liquidity" or AS_OF.get() is not None:
        return _by_liquidity(universe)
    from .lookup import panel
    from .screener import data_coverage
    p = panel()
    score = p.set_index("ticker")["market_cap"] if basis == "market_cap" else data_coverage(p).set_axis(p["ticker"])
    score = score.reindex(universe)
    liquid = {s: i for i, s in enumerate(_by_liquidity(universe))}
    return sorted(universe, key=lambda s: (-(score.get(s) if pd.notna(score.get(s)) else -1e300), liquid[s]))


def _by_liquidity(universe: list[str]) -> list[str]:
    token = _ALL_SYMBOLS.set(tuple(universe))
    try:
        rank = _liquidity_rank(_path_version(MARKET_UNIVERSE), AS_OF.get())
    finally:
        _ALL_SYMBOLS.reset(token)
    return sorted(universe, key=lambda s: (rank.get(s, len(rank)), s))


def parse_symbols(payload: dict | None, default_limit: int = 500, max_symbols: int = 1000) -> list[str]:
    payload = payload or {}
    raw = next((payload[key] for key in ["tickers", "symbols", "universe"] if key in payload and payload[key] is not None), None)
    if isinstance(raw, dict):
        raise ValueError("Tickers must be a string or list, not an object")  # noqa: TRY004
    if isinstance(raw, (list, tuple)) and not raw:
        raise ValueError("Explicit ticker list is empty")
    if payload.get("universe_id"):
        if raw:
            raise ValueError("Use either universe_id or explicit universe/tickers")
        from .state import get_universe
        raw = get_universe(str(payload["universe_id"]))
    universe = list(available_symbols())
    label = str(raw or "").strip().lower()
    if label in {"sp500", "s&p 500"}:
        raise ValueError("S&P 500 membership data is unavailable; use master or explicit tickers")
    if raw is None or label in {"", "default"}:
        requested = universe[:default_limit]
    elif label in {"all", "full", "master", "master_universe", "market_universe", "whole"}:
        requested = _by_basis(universe, str(payload.get("rank_by") or "liquidity"))
        if payload.get("primary_only"):
            requested = primary_listings(requested)
    elif isinstance(raw, str):
        requested = [normalize_symbol(x) for x in re.split(r"[,;\s]+", raw) if x.strip()]
    elif isinstance(raw, Iterable):
        requested = [normalize_symbol(x) for x in raw if str(x).strip()]
    else:
        requested = [normalize_symbol(raw)]
    requested = list(dict.fromkeys(requested))
    universe_set = set(universe)
    missing = [symbol for symbol in requested if symbol not in universe_set]
    if missing:
        raise UnknownSymbolsError(missing)
    cap = int(payload.get("max_symbols") or payload.get("max_tickers") or max_symbols)
    if not 1 <= cap <= max_symbols:
        raise ValueError(f"max_symbols must be between 1 and {max_symbols}")
    if label not in {"", "default", "all", "full", "master", "master_universe", "market_universe", "whole"} and len(requested) > cap:
        raise ValueError(f"Explicit universe exceeds max_symbols={cap}; raise the cap instead of dropping tickers")
    return requested[:cap]


def _slice(symbols: Iterable[str], lookback_days: int | None, fields: Iterable[str]) -> tuple[Grid, list[str], int, list[np.ndarray]]:
    """The names the file holds, the first day, and a day-by-name table of each field up to the active date."""
    g = price_grid()
    names, at = g.rows(sorted({normalize_symbol(s) for s in symbols if str(s).strip()}))
    stop = g.until(at, AS_OF.get())
    begin = g.since(stop, 2 * int(lookback_days) if lookback_days else None)
    return g, names, begin, g.take(at, begin, stop, fields)


def ohlcv_for_symbols(symbols: Iterable[str], lookback_days: int | None = None) -> pd.DataFrame:
    g, names, begin, tables = _slice(symbols, lookback_days, OHLCV_COLUMNS[2:])
    there = ~np.isnan(tables[3]).T  # a name at a time, its days in order
    name, day = np.nonzero(there)
    out = {"Ticker": pd.array(np.array(names, dtype=object)[name], dtype=object), "Date": g.dates[begin + day]}
    return pd.DataFrame(out | {f: x.T[there] for f, x in zip(OHLCV_COLUMNS[2:], tables, strict=True)}, columns=OHLCV_COLUMNS)


def _matrix(symbols: Iterable[str], lookback_days: int, field: str) -> pd.DataFrame:
    g, names, begin, (x,) = _slice(symbols, lookback_days, [field])
    there = ~np.isnan(x)
    days, some = there.any(1), there.any(0)
    if not days.any():
        return pd.DataFrame()
    x = x if days.all() and some.all() else x[np.ix_(days, some)]
    return pd.DataFrame(x, index=pd.DatetimeIndex(g.dates[begin : begin + len(days)][days], name="Date"), columns=pd.Index([n for n, k in zip(names, some, strict=True) if k], name="Ticker"))


def last_observation_dates(tickers: Iterable[str]) -> pd.Series:
    """Each ticker's last quote date at the active cutoff."""
    g, tickers = price_grid(), list(dict.fromkeys(tickers))
    names, at = g.rows(tickers)
    day = g.last(at, len(g.dates) if AS_OF.get() is None else int(np.searchsorted(g.dates, np.datetime64(pd.Timestamp(AS_OF.get())), side="right")))
    return pd.Series(np.where(day >= 0, g.dates[day], np.datetime64("NaT")), index=names, dtype="datetime64[us]").reindex(tickers)


def sessions(calendar: str, count: int) -> np.ndarray:
    """The last `count` days on which this name traded, as places in the store."""
    g = price_grid()
    _, at = g.rows([normalize_symbol(calendar)])
    return np.flatnonzero(~np.isnan(g.fields["Close"][at[0], : g.until(at, AS_OF.get())]))[-int(count) :] if len(at) else np.empty(0, dtype=np.intp)


def default_as_of(payload):
    """Default to the selected observed session calendar, not another asset's newer quote."""
    symbol = normalize_symbol(payload.get('calendar_ticker') or 'SPY')
    day = sessions(symbol, 1)
    if not len(day):
        raise ValueError(f'Calendar instrument {symbol} has no observed dates')
    return str(price_grid().dates[day[0]].astype("datetime64[D]"))


def _session_matrix(frame, lookback_days):
    from .currency import CONFIG
    calendar = CONFIG.get().get('calendar_ticker')
    if calendar:
        dates = pd.DatetimeIndex(price_grid().dates[sessions(calendar, lookback_days)], name="Date")
        return (frame if frame.index.equals(dates) else frame.reindex(dates)).dropna(axis=1, how="all")
    # Per ticker, never the union calendar: another symbol's extra dates must not shorten this window.
    return frame.where(frame.notna().iloc[::-1].cumsum().iloc[::-1] <= int(lookback_days)).dropna(how="all")


def close_matrix(symbols: Iterable[str], lookback_days: int = 756, field: str = "Close") -> pd.DataFrame:
    reach = int(lookback_days) if AS_OF.get() is not None else int(lookback_days) + 260
    return _session_matrix(_matrix(symbols, reach, field), lookback_days)


def volume_matrix(symbols: Iterable[str], lookback_days: int = 756) -> pd.DataFrame:
    return close_matrix(symbols, lookback_days, "Volume")


# Every fundamentals column a Screener module reads by name; the other 311 stay on disk.
FUNDAMENTAL_COLUMNS = (
    "ticker", "reportDate", "periodType", "sector", "industry", "currency", "marketCap", "trailingPE", "forwardPE",
    "priceToBook", "dividendYield", "debtToEquity", "returnOnEquity", "grossMargins", "currentRatio", "EBITDA", "EBIT",
    "Interest Expense", "Interest Expense Non Operating", "Diluted Average Shares", "Basic Average Shares", "Diluted EPS",
    "Basic EPS", "Net Income", "Pretax Income", "Operating Income", "Gross Profit", "Total Revenue", "Ordinary Shares Number",
    "Total Debt", "Common Stock Equity", "Total Equity Gross Minority Interest", "Minority Interest", "Stockholders Equity",
    "Retained Earnings", "Total Liabilities Net Minority Interest", "Long Term Debt", "Current Liabilities", "Total Assets",
    "Net PPE", "Current Assets", "Cash And Cash Equivalents", "Free Cash Flow", "Repurchase Of Capital Stock",
    "Issuance Of Capital Stock", "Cash Dividends Paid", "Common Stock Dividend Paid", "Dividend Paid Cfo",
    "Operating Cash Flow", "Inventory", "Tax Provision", "Preferred Stock", "Preferred Stock Equity",
)


@lru_cache(maxsize=1)
def _load_fundamentals_versioned(version: int) -> pd.DataFrame:
    if not MASTER_FUNDAMENTALS.exists():
        return pd.DataFrame(columns=["ticker"])
    columns = [c for c in FUNDAMENTAL_COLUMNS if c in pq.read_schema(MASTER_FUNDAMENTALS).names]
    return _normalize_fundamentals(pd.read_parquet(MASTER_FUNDAMENTALS, columns=columns, engine="pyarrow"))


def _normalize_fundamentals(df: pd.DataFrame) -> pd.DataFrame:
    if "ticker" not in df.columns:
        return pd.DataFrame(columns=["ticker"])
    out = df
    out["ticker"] = out["ticker"].map(normalize_symbol)
    if "reportDate" in out.columns:
        out["reportDate"] = pd.to_datetime(out["reportDate"], errors="coerce").astype("datetime64[us]")  # merge_asof needs one resolution
    return out.dropna(subset=["ticker"])


def load_fundamentals() -> pd.DataFrame:
    return _load_fundamentals_versioned(_path_version(MASTER_FUNDAMENTALS))


def fundamental_history(symbol: str, all_columns: bool = False) -> pd.DataFrame:
    if all_columns:  # the statements page lists every reported line, so it alone reads the whole file
        full = _normalize_fundamentals(pd.read_parquet(MASTER_FUNDAMENTALS, engine="pyarrow")) if MASTER_FUNDAMENTALS.exists() else pd.DataFrame(columns=["ticker"])
        frame = full[full.ticker.eq(normalize_symbol(symbol))].sort_values("reportDate")
    else:
        frame = cached_fundamental_history(normalize_symbol(symbol)).copy(deep=False)
    cutoff = AS_OF.get()
    if cutoff is not None and not frame.empty:
        frame = frame[pd.to_datetime(frame.reportDate) + pd.Timedelta(days=90) <= cutoff]
    return frame


@lru_cache(maxsize=1)
def _load_macro_versioned(version: int) -> pd.DataFrame:
    if CATEGORY7_MACRO.exists():
        df = pd.read_parquet(CATEGORY7_MACRO, engine="pyarrow")
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
        return df.dropna(subset=["date"]).sort_values("date")
    return pd.DataFrame(columns=["date"])


def load_macro() -> pd.DataFrame:
    frame = _load_macro_versioned(_path_version(CATEGORY7_MACRO))
    cutoff = AS_OF.get()
    return frame.loc[frame.date <= cutoff] if cutoff is not None else frame.copy(deep=False)


@lru_cache(maxsize=1)
def _load_fx_versioned(version: int) -> pd.DataFrame:
    if not FX_DAILY.exists():
        raise FileNotFoundError(f"Required FX dataset is missing: {FX_DAILY}")
    return _standardize_ohlcv(_read_parquet(FX_DAILY))


def load_fx() -> pd.DataFrame:
    """Observed canonical FX quotes, bounded by the active research date."""
    frame = _load_fx_versioned(_path_version(FX_DAILY))
    cutoff = AS_OF.get()
    return frame.loc[frame.Date <= cutoff] if cutoff is not None else frame.copy(deep=False)


def _parse_ken_french_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    text = path.read_text(errors="ignore")
    lines = text.splitlines()
    header_idx = None
    for i, line in enumerate(lines):
        if re.match(r"^\s*,?\s*Mkt-RF|^\s*Date\s*,", line):
            header_idx = i
            break
    if header_idx is None:
        return pd.DataFrame()
    rows = []
    header = [h.strip().replace("-", "_").lower() or "date" for h in lines[header_idx].split(",")]
    for line in lines[header_idx + 1:]:
        if not re.match(r"^\s*\d{8}\s*,", line):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < len(header):
            continue
        rows.append(parts[: len(header)])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=header)
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d", errors="coerce")
    for col in df.columns:
        if col != "date":
            df[col] = pd.to_numeric(df[col], errors="coerce") / 100.0
    return df.dropna(subset=["date"]).sort_values("date")


@lru_cache(maxsize=1)
def load_factor_returns() -> pd.DataFrame:
    ff = _parse_ken_french_csv(FF5_DAILY)
    mom = _parse_ken_french_csv(MOM_DAILY)
    if ff.empty and mom.empty:
        return pd.DataFrame(columns=["date"])
    if not mom.empty:
        value_cols = [c for c in mom.columns if c != "date"]
        if value_cols:
            mom = mom.rename(columns={value_cols[0]: "mom"})
    if ff.empty:
        return mom
    if mom.empty:
        return ff
    return ff.merge(mom[["date", "mom"]], on="date", how="left")


UPLOADS_DIR = BACKEND_DATA / 'screener_v2' / 'uploads'


def store_universe_upload(raw: bytes, filename: str | None = None) -> dict:
    """Validate before writing, using a generated id rather than client paths."""
    import csv
    import json
    from io import StringIO
    from uuid import uuid4

    from .state import save_universe
    if len(raw) > 2_000_000:
        raise ValueError('Universe CSV exceeds 2 MB')
    try:
        reader = csv.reader(StringIO(raw.decode('utf-8-sig')), strict=True)
        symbols = [row[0].strip() for row in reader if row and row[0].strip() and row[0].strip().lower() not in {'ticker', 'tickers', 'symbol', 'symbols'}]
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError('Invalid UTF-8 universe CSV') from exc
    if not symbols or len(symbols) > 5000:
        raise ValueError('Universe CSV must contain 1-5000 ticker rows')
    symbols = parse_symbols({'tickers': symbols})
    upload_id = uuid4().hex
    name = Path(filename or 'Uploaded universe').name[:200] or 'Uploaded universe'
    # Only a generated UUID can determine a write path.
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOADS_DIR / f'{upload_id}.json'
    with path.open('x') as handle:
        json.dump({'symbols': symbols, 'name': name}, handle, allow_nan=False)
    universe = save_universe(upload_id, name, symbols)
    return {'upload_id': upload_id, **universe}
