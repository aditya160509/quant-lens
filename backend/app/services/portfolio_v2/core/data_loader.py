"""Prices, sectors and factor returns from the files on this computer. Reading only; nothing is fetched."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
import polars as pl

ROOT = Path(__file__).resolve().parents[5]
BACKEND_DATA = ROOT / "backend" / "data"
MARKET_UNIVERSE = BACKEND_DATA / "market_universe.parquet"
FUNDAMENTALS = BACKEND_DATA / "fundamentals" / "master_fundamentals.parquet"
FACTORS = BACKEND_DATA / "factors_us" / "ff5_daily.parquet"
MOMENTUM = BACKEND_DATA / "factors_us" / "momentum_daily.parquet"
# later files win over earlier ones where both hold a name
PRICES = (MARKET_UNIVERSE, *(BACKEND_DATA / "canonical" / f"{k}_daily.parquet" for k in ("equity", "fx", "crypto", "futures")))


@lru_cache(maxsize=8192)
def normalize_symbol(symbol: Any) -> str:
    return str(symbol).strip().upper().replace(".", "_").replace("-", "_")


def source_version() -> tuple:
    """Changes when a price file does; every cache is keyed on it."""
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in PRICES if p.exists())


@lru_cache(maxsize=2)
def _symbols(version: tuple) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    for path, *_ in version:
        for ticker, n in pl.scan_parquet(path).group_by("Ticker").len().collect().iter_rows():
            key = normalize_symbol(ticker)
            counts[key] = max(counts.get(key, 0), n)
    return tuple(sorted(counts, key=lambda s: (-counts[s], s)))


def available_symbols() -> list[str]:
    """Every name with prices, the longest history first."""
    version = source_version()
    if not version:
        raise ValueError("There are no prices on this computer yet")
    return list(_symbols(version))


def bars(symbols: tuple[str, ...], version: tuple) -> pd.DataFrame:
    """Date, close and volume of these names, one row a day."""
    name = pl.col("Ticker").cast(pl.String).str.to_uppercase().str.replace_all(r"[.\-]", "_")
    frames = []
    for path, *_ in version:
        got = pl.scan_parquet(path).with_columns(name.alias("Ticker")).filter(pl.col("Ticker").is_in(list(symbols))).select("Ticker", pl.col("Date").cast(pl.Datetime("ns")), pl.col("Close").cast(pl.Float64), pl.col("Volume").cast(pl.Float64)).collect()
        if got.height:
            frames.append(got.to_pandas())
    if not frames:
        return pd.DataFrame(columns=["Ticker", "Date", "Close", "Volume"])
    return pd.concat(frames, ignore_index=True).drop_duplicates(["Ticker", "Date"], keep="last").sort_values(["Ticker", "Date"])


@lru_cache(maxsize=1)
def _sectors(version: tuple) -> dict[str, str]:
    m = pl.read_parquet(version[0], columns=["ticker", "sector"]).drop_nulls()
    return {normalize_symbol(t): s for t, s in m.iter_rows() if s}


def sectors() -> dict[str, str]:
    """The sector of each name, empty where the file is not on this computer."""
    return _sectors((str(FUNDAMENTALS), FUNDAMENTALS.stat().st_mtime_ns)) if FUNDAMENTALS.exists() else {}


def factor_returns() -> pd.DataFrame | None:
    """Daily Fama-French factors and momentum as shares, or None where the files are not on this computer."""
    if not FACTORS.exists():
        return None
    out = pd.read_parquet(FACTORS).rename(columns={"mkt-rf": "mkt_rf"})
    if MOMENTUM.exists():
        out = out.merge(pd.read_parquet(MOMENTUM), on="date", how="left", validate="one_to_one")
    out["date"] = pd.to_datetime(out["date"])
    return out.set_index("date").sort_index()
