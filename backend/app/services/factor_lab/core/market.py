"""Every name's daily bars as one table, which names count on each day, and their sectors. Read once and kept while the price file is the same."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import OrderedDict
from dataclasses import dataclass
from functools import cached_property, lru_cache
from threading import RLock

import numpy as np
import pandas as pd
import polars as pl
from numba import njit, prange

from app.services.portfolio_v2.core import data_loader
from app.services.portfolio_v2.core.data_loader import BACKEND_DATA, normalize_symbol

FILES = BACKEND_DATA / "factor_files"
COPIES = BACKEND_DATA / "factor_lab" / "market"
FUNDS = frozenset(["SPY", "QQQ", "IWM", "DIA", "TLT", "IEF", "SHY", "GLD", "SLV", "USO", "EEM", "EFA", "VNQ", "HYG", "LQD", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC", "SMH", "VTI", "AGG", "BIL", "MTUM", "VLUE", "QUAL", "SIZE", "USMV", "IWD", "IWF", "IWN", "IWO", "SPLV", "SPHB", "RSP", "VOO", "IVV", "IJR", "IJH", "IJS", "MDY", "VTV", "VUG", "VB", "VBR", "VBK", "VEA", "VWO", "VXUS", "BND", "TIP", "DBC", "GSG", "UUP", "VXX", "SCHD", "VIG", "VYM", "DVY", "SDY", "XBI", "IBB", "KRE", "XOP", "OIH", "GDX", "GDXJ", "ARKK", "SOXX", "IYR", "EWJ", "EWZ", "FXI", "INDA", "MCHI", "VGT", "VHT", "VFH", "VDE", "ACWI", "URTH", "SSO", "SDS", "TQQQ", "SQQQ", "UPRO", "SPXU", "JNK", "EMB", "MUB", "VCIT", "VCSH", "VGIT", "VGLT", "GOVT", "IAU", "PDBC"])
ABROAD = re.compile(r"_(NS|BO|L|T|HK|DE|PA|AS|SW|TO|V|AX|SS|SZ|KS|KQ|TW|SA|MI|MC|ST|HE|OL|CO|BR|LS|VI|IR|NZ|SI|JK|KL|BK|MX|JO|TA|IS|SR|QA|WA|AT|PR|BD|ME)$")
OTHER = re.compile(r"(^\^|_X$|=X$|_F$|=F$|_USD$|USDT?$)")


def kind(ticker: str) -> str:
    """What a name is, from how it is written: share, fund, abroad or other."""
    if ticker in FUNDS:
        return "fund"
    if ABROAD.search(ticker):
        return "abroad"
    return "other" if OTHER.search(ticker) and len(ticker) > 4 else "share"


@lru_cache(maxsize=1)
def _names(path: str, stamp: int) -> dict[str, tuple[str, str]]:
    return {t: (n, s) for t, n, s in pl.read_parquet(path, columns=["ticker", "name", "sector"]).iter_rows()}


def known_names() -> dict[str, tuple[str, str]]:
    path = FILES / "names.parquet"
    return _names(str(path), path.stat().st_mtime_ns) if path.exists() else {}


def sector_of() -> dict[str, str]:
    """The sector of each name: from the fundamentals file, else from the list that comes with the factor files."""
    return {t: s for t, (_, s) in known_names().items()} | data_loader.sectors()


@njit(cache=True, parallel=True)
def _returns(close):
    """Daily returns. A gap of up to five days is bridged by the first price after it; a longer one leaves a hole. A move of more than 8 times is a bad print and leaves one too."""
    t, n = close.shape
    out = np.full((n, t), np.nan, np.float32).T
    for j in prange(n):
        last, at = np.nan, -1
        for i in range(t):
            c = close[i, j]
            if c > 0:
                if at >= 0 and i - at <= 6:
                    r = c / last - 1
                    if -0.875 < r < 7:
                        out[i, j] = r
                last, at = c, i
    return out


@njit(cache=True, parallel=True)
def _level(r, close):
    """A price line rebuilt from the clean returns, so a bad print does not move what comes after it. Holds its last value in a gap of up to five days."""
    t, n = r.shape
    out = np.full((n, t), np.nan).T
    for j in prange(n):
        v, seen = np.nan, -99
        for i in range(t):
            if close[i, j] > 0:
                v = 1.0 if not np.isfinite(v) or i - seen > 6 else v * (1 + (r[i, j] if np.isfinite(r[i, j]) else 0.0))
                seen = i
            if i - seen <= 5:
                out[i, j] = v
    return out


@njit(cache=True, parallel=True)
def _rolling_mean(x, window, least):
    t, n = x.shape
    out = np.full((n, t), np.nan, np.float32).T
    for j in prange(n):
        s, k = 0.0, 0
        for i in range(t):
            if np.isfinite(x[i, j]):
                s += x[i, j]
                k += 1
            if i >= window and np.isfinite(x[i - window, j]):
                s -= x[i - window, j]
                k -= 1
            if k >= least:
                out[i, j] = s / k
    return out


@njit(cache=True, parallel=True)
def _stale(close, days):
    """True where the last `days` closes are the same: the feed repeats itself and the name does not trade."""
    t, n = close.shape
    out = np.zeros((n, t), np.bool_).T
    for j in prange(n):
        run, last = 0, np.nan
        for i in range(t):
            c = close[i, j]
            if np.isfinite(c):
                run = run + 1 if c == last else 1
                last = c
            out[i, j] = run >= days
    return out


@dataclass(frozen=True)
class Market:
    dates: pd.DatetimeIndex
    names: tuple[str, ...]
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    dollars: np.ndarray

    @cached_property
    def r(self) -> np.ndarray:
        return _returns(self.close)

    @cached_property
    def level(self) -> np.ndarray:
        return _level(self.r, self.close)

    @cached_property
    def traded(self) -> np.ndarray:
        """Average dollars traded a day over the last quarter."""
        return _rolling_mean(self.dollars, 63, 20)

    @cached_property
    def stale(self) -> np.ndarray:
        return _stale(self.close, 15)

    @cached_property
    def sectors(self) -> np.ndarray:
        """A number for each name's sector, -1 where it is not known."""
        of = sector_of()
        labels = self.sector_names
        at = {s: i for i, s in enumerate(labels)}
        return np.array([at.get(of.get(n, ""), -1) for n in self.names])

    @cached_property
    def sector_names(self) -> list[str]:
        of = sector_of()
        return sorted({of[n] for n in self.names if n in of})

    @cached_property
    def at(self) -> dict[str, int]:
        return {n: i for i, n in enumerate(self.names)}


_KEPT: OrderedDict[tuple, Market] = OrderedDict()
_LOCK = RLock()


def _load(version: tuple, which: str) -> Market:
    name = pl.col("Ticker").cast(pl.String).str.to_uppercase().str.replace_all(r"[.\-]", "_")
    path = version[0][0]
    every = [normalize_symbol(t) for t in pl.scan_parquet(path).select(pl.col("Ticker").cast(pl.String).unique()).collect()["Ticker"]]
    rated = data_loader.sectors()
    wanted = sorted({t for t in every if (kind(t) == which if which != "share" else kind(t) == "share" and (not rated or t in rated))})
    if not wanted:
        raise ValueError(f"There are no prices of a {which} on this computer")
    raw = pl.scan_parquet(path).with_columns(name.alias("Ticker")).filter(pl.col("Ticker").is_in(wanted)).select("Ticker", pl.col("Date").cast(pl.Datetime("ns")), *(pl.col(c).cast(pl.Float64) for c in ("Open", "High", "Low", "Close", "Volume"))).filter(pl.col("Close") > 0).sort("Ticker", "Date").unique(["Ticker", "Date"], keep="last", maintain_order=True).collect()
    runs = raw["Ticker"].rle().struct.unnest()
    stamps = raw["Date"].to_numpy()
    days, count = np.unique(stamps, return_counts=True)
    # days on which few names trade are other markets' or a holiday's
    alive = np.zeros(len(days) + 1)
    ends = np.cumsum(runs["len"].to_numpy())
    for a, b in zip(ends - runs["len"].to_numpy(), ends, strict=True):
        alive[np.searchsorted(days, stamps[a])] += 1
        alive[np.searchsorted(days, stamps[b - 1]) + 1] -= 1
    keep = count >= 0.5 * np.cumsum(alive)[:-1]
    days = days[keep]
    row, col = np.searchsorted(days, stamps), np.repeat(np.arange(runs.height), runs["len"].to_numpy())
    good = (row < len(days)) & (days[np.minimum(row, len(days) - 1)] == stamps)
    grid = {}
    for c in ("Open", "High", "Low", "Close", "Volume"):
        m = np.full((len(days), runs.height), np.nan, np.float32, order="F")  # by name, as every loop runs
        m[row[good], col[good]] = raw[c].to_numpy()[good]
        grid[c] = m
    return Market(pd.DatetimeIndex(days), tuple(runs["value"].to_list()), grid["Open"], grid["High"], grid["Low"], grid["Close"], grid["Close"] * grid["Volume"])


def _kept(version: tuple, which: str) -> Market:
    """The matrices as they were last worked out, from a copy on disk that opens at once. A changed price file makes a new copy and takes the old one away."""
    ours = version == data_loader.source_version()
    names = FILES / "names.parquet"
    stamp = hashlib.sha256(repr((version, which, "2", names.stat().st_mtime_ns if names.exists() else 0, data_loader.FUNDAMENTALS.stat().st_mtime_ns if data_loader.FUNDAMENTALS.exists() else 0)).encode()).hexdigest()[:16]
    folder = COPIES / f"{which}-{stamp}"
    parts = ("open", "high", "low", "close", "dollars")
    if ours and (folder / "names.json").exists():
        try:
            said = json.loads((folder / "names.json").read_text())
            return Market(pd.DatetimeIndex(np.load(folder / "dates.npy")), tuple(said), *(np.load(folder / f"{p}.npy") for p in parts))
        except (OSError, ValueError):
            pass  # a copy cut short: made again below
    m = _load(version, which)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        np.save(folder / "dates.npy", m.dates.to_numpy())
        for p in parts:
            np.save(folder / f"{p}.npy", getattr(m, p))
        (folder / "names.json").write_text(json.dumps(m.names))  # last: its presence says the copy is whole
        for old in COPIES.glob(f"{which}-*"):
            if old != folder:
                shutil.rmtree(old, ignore_errors=True)
    except OSError:
        pass  # no room for a copy: the prices are read again next time
    return m


def market(which: str = "share") -> Market:
    """All shares listed in the US, or all funds."""
    version = data_loader.source_version()
    if not version:
        raise ValueError("There are no prices on this computer yet")
    with _LOCK:
        key = (version, which)
        if key not in _KEPT:
            _KEPT[key] = _kept(version, which)
            while len(_KEPT) > 2:
                _KEPT.popitem(last=False)
        _KEPT.move_to_end(key)
        return _KEPT[key]


def version() -> tuple:
    names = FILES / "names.parquet"
    return (*data_loader.source_version(), names.stat().st_mtime_ns if names.exists() else 0, data_loader.FUNDAMENTALS.stat().st_mtime_ns if data_loader.FUNDAMENTALS.exists() else 0)


def label(name: str) -> str:
    return name.replace("_", "-")
