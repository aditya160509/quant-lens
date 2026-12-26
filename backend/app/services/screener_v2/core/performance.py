"""Performance helpers for Screener V2.

This module centralizes the hot-path caches used by the feature layer.  The
feature functions stay deterministic and read-only; the caches only memoize
pure transformations of local parquet-backed datasets for the current Python
process.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from app.services.shared.prices import normalize_symbol


def symbol_key(symbols: Iterable[str]) -> tuple[str, ...]:
    """Return an order-independent, hashable, de-duplicated symbol key."""
    seen: set[str] = set()
    for symbol in symbols or []:
        text = normalize_symbol(symbol)
        if text:
            seen.add(text)
    return tuple(sorted(seen))


def _lookback_key(lookback_days: int | None, floor: int = 1) -> int:
    try:
        value = int(lookback_days or floor)
    except (TypeError, ValueError):
        value = floor
    return max(floor, value)


def _path_version(path: Path | None) -> int:
    if path is None:
        return 0
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def _market_source_path() -> Path | None:
    from . import data_loader

    if data_loader.MARKET_UNIVERSE.exists():
        return data_loader.MARKET_UNIVERSE
    return None


def _market_version() -> int:
    return _path_version(_market_source_path())


def _fundamentals_version() -> int:
    from . import data_loader

    return _path_version(data_loader.MASTER_FUNDAMENTALS)


@lru_cache(maxsize=1)
def _fundamentals_frame(version: int) -> pd.DataFrame:
    from . import data_loader

    return data_loader.load_fundamentals()


@lru_cache(maxsize=1)
def _fundamentals_positions(version: int) -> dict[str, np.ndarray]:
    return _fundamentals_frame(version).groupby("ticker", sort=False).indices


def _fundamental_history_versioned(symbol: str, version: int = 0) -> pd.DataFrame:
    """One ticker's rows, sliced on demand: holding 512 per-ticker frames cost more than the slice."""
    normalized = normalize_symbol(symbol)
    df = _fundamentals_frame(version)
    if df.empty:
        return pd.DataFrame()
    out = df.iloc[_fundamentals_positions(version).get(normalized, np.empty(0, dtype=np.intp))]
    if "reportDate" in out.columns:
        out = out.sort_values("reportDate")
    return out


def cached_fundamental_history(symbol: str) -> pd.DataFrame:
    normalized = normalize_symbol(symbol)
    return _fundamental_history_versioned(normalized, _fundamentals_version())


