"""The downloaded files, read once and kept while they are the same."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from threading import RLock

import pandas as pd

from app.services.portfolio_v2.core.data_loader import BACKEND_DATA

HOME = BACKEND_DATA / "volatility_files"
KEPT = BACKEND_DATA / "volatility_lab"  # what is worked out from them
SOURCES = {"cboe": "Cboe indices", "futures": "Cboe futures", "prices": "Yahoo daily prices", "bars": "Yahoo intraday prices", "events": "Federal Reserve, St. Louis Fed", "earnings": "SEC filings", "news": "News indices", "india": "NSE options", "crypto": "Deribit"}
_LOCK = RLock()


def path(name: str) -> Path:
    return HOME / f"{name}.parquet"


def stamp(*names: str) -> tuple:
    return tuple((p.stat().st_mtime_ns, p.stat().st_size) if (p := path(n)).exists() else 0 for n in names)


@lru_cache(maxsize=12)
def _read(name: str, at: tuple) -> pd.DataFrame:
    return pd.read_parquet(path(name))


def table(name: str) -> pd.DataFrame:
    """A file as it is. Do not write into it."""
    if not path(name).exists():
        source = "bars" if name.startswith("bars") else name.split("_")[0]
        raise ValueError(f"{SOURCES.get(source, name)} are not on this computer. Run scripts/volatility_files.py {source} to download them")
    with _LOCK:
        return _read(name, stamp(name))


def log() -> dict[str, dict[str, str]]:
    p = HOME / "log.json"
    return json.loads(p.read_text()) if p.exists() else {}
