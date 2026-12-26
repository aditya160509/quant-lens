"""The price file every lab reads: where it is, how names are spelled, and how to read a few of them without reading all."""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

import polars as pl

pl.Config.set_engine_affinity("streaming")  # reads files a piece at a time: half the time and an eighth of the memory over all the prices

ROOT = Path(__file__).resolve().parents[4]
BACKEND_DATA = ROOT / "backend" / "data"
FACTORS_DATA = ROOT / "factors" / "data"
MARKET_UNIVERSE = BACKEND_DATA / "market_universe.parquet"
MASTER_FUNDAMENTALS = BACKEND_DATA / "fundamentals" / "master_fundamentals.parquet"


@lru_cache(maxsize=8192)
def normalize_symbol(symbol: Any) -> str:
    return str(symbol).strip().upper().replace(".", "_").replace("-", "_")


NORMALIZED_TICKER = pl.col("Ticker").cast(pl.String).str.strip_chars().str.to_uppercase().str.replace_all(r"[.\-]", "_")


@lru_cache(maxsize=8)
def _written(path: str, stamp: int) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name in pl.scan_parquet(path).select(pl.col("Ticker").cast(pl.String).unique()).collect()["Ticker"].drop_nulls():
        out.setdefault(normalize_symbol(name), []).append(name)
    return out


def written(path: str | Path = MARKET_UNIVERSE) -> dict[str, list[str]]:
    """Every name in a price file, with the ways the file spells it."""
    return _written(str(path), Path(path).stat().st_mtime_ns)


def only(symbols: Iterable[str], path: str | Path = MARKET_UNIVERSE) -> pl.Expr:
    """The rows of these normalized names. Asked for as the file spells them: it is sorted by name, so only the parts that hold them are opened."""
    have = written(path)
    return pl.col("Ticker").is_in([name for s in symbols for name in have.get(s, ())])
