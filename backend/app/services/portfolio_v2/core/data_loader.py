"""Prices, sectors and factor returns from the files on this computer. Reading only; nothing is fetched."""

from __future__ import annotations

from functools import lru_cache

import pandas as pd
import polars as pl

from app.services.shared.market import price_grid
from app.services.shared.prices import BACKEND_DATA, MARKET_UNIVERSE, MASTER_FUNDAMENTALS as FUNDAMENTALS, NORMALIZED_TICKER, normalize_symbol, only

FACTORS = BACKEND_DATA / "factors_us" / "ff5_daily.parquet"
MOMENTUM = BACKEND_DATA / "factors_us" / "momentum_daily.parquet"
# later files win over earlier ones where both hold a name
PRICES = (MARKET_UNIVERSE, *(BACKEND_DATA / "canonical" / f"{k}_daily.parquet" for k in ("equity", "fx", "crypto", "futures")))


def source_version() -> tuple:
    """Changes when a price file does; every cache is keyed on it."""
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in PRICES if p.exists())


@lru_cache(maxsize=2)
def _symbols(version: tuple) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    for path, *_ in version:
        g = price_grid() if path == str(MARKET_UNIVERSE) else None
        for ticker, n in zip(g.names, g.quotes().tolist(), strict=True) if g else pl.scan_parquet(path).group_by("Ticker").len().collect().iter_rows():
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
    frames = []
    for path, *_ in version:
        got = pl.scan_parquet(path).filter(only(symbols, path)).with_columns(NORMALIZED_TICKER).select("Ticker", pl.col("Date").cast(pl.Datetime("ns")), pl.col("Close").cast(pl.Float64), pl.col("Volume").cast(pl.Float64)).collect()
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


FACTOR_NAMES = {"mkt_rf": "Market", "smb": "Size (SMB)", "hml": "Value (HML)", "rmw": "Profitability (RMW)", "cma": "Investment (CMA)", "umd": "Momentum (UMD)"}
MACRO_NAMES = {"vixcls": "Volatility index (VIX)", "dgs10": "Ten-year rate", "bamlh0a0hym2": "High-yield spread"}


def factor_returns() -> pd.DataFrame | None:
    """Daily Fama-French factors and momentum as shares, by name, or None where the files are not on this computer. Research reads the files as Ken French gives them; a parquet copy wins."""
    if FACTORS.exists():
        out = pd.read_parquet(FACTORS)
        if MOMENTUM.exists():
            out = out.merge(pd.read_parquet(MOMENTUM), on="date", how="left", validate="one_to_one")
    else:
        from app.services.research_v2.core.data_loader import load_factor_returns

        out = load_factor_returns()
    out = out.rename(columns=lambda c: {"mom": "umd"}.get(c.strip().lower().replace("-", "_"), c.strip().lower().replace("-", "_")))
    return _dated(out, FACTOR_NAMES)


def macro_moves() -> pd.DataFrame | None:
    """Daily changes of the volatility index, the ten-year rate and the high-yield spread, one point as 0.01, or None without the macro file."""
    from app.services.research_v2.core.data_loader import load_macro

    got = _dated(load_macro().rename(columns=str.lower), MACRO_NAMES)
    return None if got is None else got.dropna(how="all").ffill(limit=5).diff() / 100


def _dated(table: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame | None:
    have = {c: n for c, n in names.items() if c in table}
    if table.empty or not have:
        return None
    return table.assign(date=pd.to_datetime(table["date"])).set_index("date").sort_index()[list(have)].rename(columns=have)
