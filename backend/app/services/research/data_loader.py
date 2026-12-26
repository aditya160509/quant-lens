"""Research V2 local data access.

Runtime feature calls are read-only. Fetchers under ``fetchers/`` append data
that is absent locally. The master universe parquet is the primary daily OHLCV
source, matching the rest of the V2 modules.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import polars as pl

from app.services.shared.market import by_quotes
from app.services.shared.prices import BACKEND_DATA, FACTORS_DATA, MASTER_FUNDAMENTALS, normalize_symbol

FF5_DAILY = BACKEND_DATA / "factors_us" / "ff5_daily.csv"
MOM_DAILY = BACKEND_DATA / "factors_us" / "momentum_daily.csv"
CATEGORY7_MACRO = FACTORS_DATA / "processed" / "category7_macro_regime.parquet"
PARQUET_CACHE = BACKEND_DATA / "parquet_cache"


def available_symbols() -> tuple[str, ...]:
    return by_quotes()[0]


class UnknownSymbolsError(ValueError):
    """Raised when a researcher names tickers that are not in the local data."""

    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__(f"Unknown tickers (not in local market data): {', '.join(missing[:25])}")

    def __reduce__(self):  # keeps the message intact when raised in a worker process
        return (type(self), (self.missing,))


# Named cross-sectional universes. Cross-sectional tests must not mix markets
# and currencies, so every named universe resolves to US common equities.
US_UNIVERSE_LABELS = {"", "default", "broad", "broad_market", "master", "master_universe", "us", "us_equities"}
GLOBAL_UNIVERSE_LABELS = {"all", "full", "whole", "global"}


@lru_cache(maxsize=1)
def us_equity_symbols() -> tuple[str, ...]:
    """US common equities: in the market file, no exchange suffix, with a sector."""

    sectors = static_sectors()
    return tuple(s for s in available_symbols() if "_" not in s and not s.startswith("^") and s in sectors.index)


def parse_symbols(payload: dict | None, default_limit: int = 500, max_symbols: int = 5000) -> list[str]:
    payload = payload or {}
    from .universes import has_controls, select_symbols

    explicit = payload.get("tickers") or payload.get("symbols")
    if has_controls(payload) and (explicit or str(payload.get("universe") or "").strip().lower() in US_UNIVERSE_LABELS | GLOBAL_UNIVERSE_LABELS | {""}):
        base = [normalize_symbol(x) for x in (explicit if isinstance(explicit, (list, tuple)) else re.split(r"[,;\s]+", str(explicit)) if explicit else []) if str(x).strip()] or None
        return select_symbols(payload, default_limit, max_symbols, base)
    raw = payload.get("tickers") or payload.get("symbols") or payload.get("universe") or payload.get("asset_universe")
    cap = int(payload.get("max_symbols") or payload.get("max_tickers") or default_limit or max_symbols)
    cap = max(1, min(cap, max_symbols))
    label = str(raw or "").strip().lower() if not isinstance(raw, (list, tuple)) else "__list__"
    if raw is None or label in US_UNIVERSE_LABELS:
        return list(us_equity_symbols()[:cap])
    if label in GLOBAL_UNIVERSE_LABELS:
        return list(available_symbols()[:cap])
    if isinstance(raw, str):
        requested = [normalize_symbol(x) for x in re.split(r"[,;\s]+", raw) if x.strip()]
    elif isinstance(raw, Iterable):
        requested = [normalize_symbol(x) for x in raw if str(x).strip()]
    else:
        requested = [normalize_symbol(raw)]
    existing = set(available_symbols())
    missing = [s for s in dict.fromkeys(requested) if s not in existing]
    if missing:
        raise UnknownSymbolsError(missing)
    return list(dict.fromkeys(requested))[:cap]


def _fundamentals_cols(columns: list[str], symbols: Iterable[str] | None = None) -> pd.DataFrame:
    """Selected fundamentals columns (optionally only some tickers), tickers normalized."""

    if not MASTER_FUNDAMENTALS.exists():
        return pd.DataFrame(columns=["ticker"])
    lf = pl.scan_parquet(MASTER_FUNDAMENTALS)
    have = set(lf.collect_schema().names())
    if "ticker" not in have:
        return pd.DataFrame(columns=["ticker"])
    lf = lf.select([c for c in columns if c in have]).with_columns(pl.col("ticker").cast(pl.String).str.strip_chars().str.to_uppercase().str.replace_all(r"[.\-]", "_"))
    if symbols is not None:
        lf = lf.filter(pl.col("ticker").is_in([normalize_symbol(s) for s in symbols]))
    out = lf.drop_nulls(["ticker"]).collect().to_pandas()
    if "reportDate" in out.columns:
        out["reportDate"] = pd.to_datetime(out["reportDate"], errors="coerce")
    return out


@lru_cache(maxsize=1)
def static_sectors() -> pd.Series:
    """Sector per ticker. Sector membership is treated as time-invariant."""

    df = _fundamentals_cols(["ticker", "sector", "reportDate"])
    if df.empty or "sector" not in df.columns:
        return pd.Series(dtype=object)
    out = df.dropna(subset=["sector"]).sort_values("reportDate").groupby("ticker")["sector"].last()
    return out[out.astype(str).str.len() > 0]


# Balance-sheet items are stocks (any report type is valid at its date);
# income-statement items are flows and are only comparable across annual reports.
FLOW_FIELDS = {"Net Income", "Net Income Common Stockholders", "Gross Profit", "Operating Income", "Total Revenue"}


def point_in_time_fundamental(field: str, dates: pd.DatetimeIndex, symbols: Iterable[str], lag_days: int = 90, max_age_days: int = 550) -> pd.DataFrame:
    """Fundamental ``field`` as it was knowable at each date.

    A report dated ``reportDate`` becomes usable ``lag_days`` later (filing lag).
    Values older than ``max_age_days`` are treated as missing rather than carried
    forward indefinitely. Dates before the first report are NaN: no backfill.
    """

    symbols = [normalize_symbol(s) for s in symbols]
    sub = _fundamentals_cols(["ticker", "reportDate", "periodType", field], symbols)
    if sub.empty or field not in sub.columns or "reportDate" not in sub.columns:
        return pd.DataFrame(np.nan, index=dates, columns=symbols)
    sub = sub.dropna(subset=["reportDate", field])
    if field in FLOW_FIELDS and "periodType" in sub.columns:
        sub = sub[sub["periodType"] == "annual"]
    if sub.empty:
        return pd.DataFrame(np.nan, index=dates, columns=symbols)
    sub = sub.assign(available=sub["reportDate"] + pd.Timedelta(days=int(lag_days)), value=pd.to_numeric(sub[field], errors="coerce"))
    sub = sub.sort_values(["ticker", "reportDate"]).drop_duplicates(["ticker", "available"], keep="last")
    wide = sub.pivot_table(index="available", columns="ticker", values="value", aggfunc="last").sort_index()
    grid = wide.index.union(dates)
    values = wide.reindex(grid).ffill(limit=None)
    # Age of the carried value: days since the last row where the ticker had a report.
    stamp = pd.DataFrame(np.where(wide.notna(), wide.index.values[:, None], np.datetime64("NaT")), index=wide.index, columns=wide.columns)
    stamp = stamp.reindex(grid).ffill()
    age = (grid.values[:, None] - stamp.to_numpy(dtype="datetime64[ns]")) / np.timedelta64(1, "D")
    values = values.where(age <= max_age_days).reindex(dates)
    return values.reindex(columns=symbols)


def _parse_ken_french_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["date"])
    text = path.read_text(errors="ignore")
    lines = text.splitlines()
    header_idx = None
    for i, line in enumerate(lines):
        if re.match(r"^\s*,?\s*(Mkt-RF|Mom)\b|^\s*Date\s*,", line):
            header_idx = i
            break
    if header_idx is None:
        return pd.DataFrame(columns=["date"])
    header = [h.strip().replace("-", "_").lower() or "date" for h in lines[header_idx].split(",")]
    rows: list[list[str]] = []
    for line in lines[header_idx + 1:]:
        if not re.match(r"^\s*\d{6,8}\s*,", line):
            continue
        parts = [p.strip() for p in line.split(",")]
        rows.append(parts[: len(header)])
    if not rows:
        return pd.DataFrame(columns=["date"])
    df = pd.DataFrame(rows, columns=header)
    fmt = "%Y%m%d" if df["date"].str.len().max() == 8 else "%Y%m"
    df["date"] = pd.to_datetime(df["date"], format=fmt, errors="coerce")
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
        mom_cols = [c for c in mom.columns if c != "date"]
        mom = mom.rename(columns={mom_cols[0]: "umd"}) if mom_cols else mom
    out = ff.merge(mom, on="date", how="outer") if not ff.empty and not mom.empty else (ff if not ff.empty else mom)
    return out.sort_values("date").drop_duplicates("date")


@lru_cache(maxsize=1)
def load_macro() -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    if CATEGORY7_MACRO.exists():
        df = pd.read_parquet(CATEGORY7_MACRO, engine="pyarrow")
        date_col = "date" if "date" in df.columns else ("Date" if "Date" in df.columns else None)
        if date_col:
            df = df.rename(columns={date_col: "Date"})
            df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
            frames.append(df.dropna(subset=["Date"]))
    for path in sorted(PARQUET_CACHE.glob("macro_*.parquet")):
        try:
            df = pd.read_parquet(path, engine="pyarrow")
        except Exception:  # noqa: BLE001, S112
            continue
        date_col = "date" if "date" in df.columns else ("Date" if "Date" in df.columns else None)
        if not date_col:
            continue
        df = df.rename(columns={date_col: "Date"})
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
        frames.append(df.dropna(subset=["Date"]))
    if not frames:
        return pd.DataFrame(columns=["Date"])
    normalized = []
    for frame in frames:
        cols = ["Date", *[c for c in frame.columns if c != "Date"]]
        normalized.append(frame[cols].set_index("Date"))
    out = pd.concat(normalized, axis=0, sort=False).groupby(level=0).first().sort_index().reset_index()
    return out.drop_duplicates("Date")


