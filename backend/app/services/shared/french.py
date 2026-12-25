"""Daily Fama-French factors and momentum as Ken French publishes them."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

FOLDER = Path(__file__).resolve().parents[3] / "data" / "factors_us"


def _read(path: Path) -> pd.DataFrame:
    """One file: words above the header, dates as eight figures, percent, -99.99 for missing."""
    top = next((i for i, line in enumerate(path.read_text(errors="ignore").splitlines()) if "," in line and any(k in line for k in ("Mkt-RF", "Mom"))), 0)
    t = pd.read_csv(path, skiprows=top)
    t.index = pd.to_datetime(t.pop(t.columns[0]), format="%Y%m%d", errors="coerce")
    return t[t.index.notna()].sort_index().apply(pd.to_numeric, errors="coerce").replace([-99.99, -999.0, -999.99], np.nan) / 100


@lru_cache(maxsize=1)
def _all(stamps: tuple[int, int]) -> pd.DataFrame:
    return _read(FOLDER / "ff5_daily.csv").join(_read(FOLDER / "momentum_daily.csv")[["Mom"]], how="left").dropna(how="all")


def factor_returns() -> pd.DataFrame:
    """The five factors, momentum and the risk-free return, as shares. Raises FileNotFoundError where the files are not here."""
    return _all(tuple((FOLDER / f"{k}_daily.csv").stat().st_mtime_ns for k in ("ff5", "momentum")))
