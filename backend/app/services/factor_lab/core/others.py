"""Not only shares: funds, rates, currencies, commodities and crypto in one table shaped like the market's, for finding what moves them together."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from . import market
from .market import FILES

FUNDS = {"SPY": "Shares", "EFA": "Shares", "EEM": "Shares", "IWM": "Shares", "QQQ": "Shares", "XLE": "Shares", "XLF": "Shares", "XLU": "Shares", "VNQ": "Property", "TLT": "Bonds", "IEF": "Bonds", "SHY": "Bonds", "LQD": "Credit", "HYG": "Credit", "GLD": "Metals", "SLV": "Metals"}
SERIES = {  # FRED: name, kind, and whether it is a price or a yield
    "dgs2": ("2-year yield down", "Rates", "yield"), "dgs10": ("10-year yield down", "Rates", "yield"), "dgs30": ("30-year yield down", "Rates", "yield"), "bamlh0a0hym2": ("High-yield spread down", "Credit", "yield"),
    "dcoilwtico": ("WTI oil", "Energy", "price"), "dcoilbrenteu": ("Brent oil", "Energy", "price"), "dhhngsp": ("Natural gas", "Energy", "price"),
    "dexuseu": ("EURUSD", "Currencies", "price"), "dexusuk": ("GBPUSD", "Currencies", "price"), "dexusal": ("AUDUSD", "Currencies", "price"), "dexusnz": ("NZDUSD", "Currencies", "price"), "dexjpus": ("USDJPY", "Currencies", "price"), "dexszus": ("USDCHF", "Currencies", "price"), "dexcaus": ("USDCAD", "Currencies", "price"), "dexsdus": ("USDSEK", "Currencies", "price"), "dexnous": ("USDNOK", "Currencies", "price"),
    "dexmxus": ("USDMXN", "Currencies", "price"), "dexbzus": ("USDBRL", "Currencies", "price"), "dexsfus": ("USDZAR", "Currencies", "price"), "dexinus": ("USDINR", "Currencies", "price"), "dexkous": ("USDKRW", "Currencies", "price"), "dexchus": ("USDCNY", "Currencies", "price"), "dexsius": ("USDSGD", "Currencies", "price"),
    "cbbtcusd": ("Bitcoin", "Crypto", "price"), "cbethusd": ("Ether", "Crypto", "price"),
}
WANTED = ("USDTRY", "USDCNH", "USDPLN", "USDHUF", "Copper", "Wheat", "Corn")  # asked for and in no file here
RAW = ("_F", "=F")  # how the price file marks a future whose contracts are joined as they come


@dataclass(frozen=True)
class Table:
    """The parts of a market that the hidden factors read."""

    dates: pd.DatetimeIndex
    names: tuple[str, ...]
    r: np.ndarray
    sectors: np.ndarray
    sector_names: list[str]
    missing: tuple[str, ...] = ()
    raw: tuple[str, ...] = ()


@lru_cache(maxsize=2)
def _table(version: tuple, stamp: int) -> Table:
    parts: dict[str, tuple[str, pd.Series]] = {}
    m = market.market("fund")
    days = m.dates
    for k, kind in FUNDS.items():
        if k in m.at:
            parts[k] = (kind, pd.Series(np.asarray(m.r)[:, m.at[k]].astype(float), days))
    raw = []
    try:
        o = market.market("other")
        for j, k in enumerate(o.names):
            future = k.endswith(RAW)
            name = f"{k} raw future" if future else k
            raw += [name] if future else []
            parts[name] = ("Futures" if future else "Crypto" if "USD" in k and not k.endswith("_X") else "Currencies", pd.Series(np.asarray(o.r)[:, j].astype(float), o.dates).reindex(days))
    except ValueError:
        pass  # the price file has none
    path = FILES / "assets.parquet"
    if path.exists():
        t = pd.read_parquet(path).set_index("date").sort_index()
        end = t.apply(pd.Series.last_valid_index).min()  # some are published a week late: the table ends where all have figures
        t = t.reindex(t.index.union(days)).ffill(limit=5).reindex(days)
        for k, (name, kind, what) in SERIES.items():
            if k in t:
                x = t[k]
                parts[name] = (kind, (-x.diff() / 100 if what == "yield" else (x / x.shift() - 1).clip(-1, 1)))
        days = days[days <= end]
    if len(parts) < 8:
        raise ValueError("Fewer than eight of them are on this computer. Run scripts/factor_files.py assets")
    kinds = sorted({k for k, _ in parts.values()})
    held = {k.split(" raw")[0] for k in parts}
    return Table(days, tuple(parts), np.column_stack([s.reindex(days).to_numpy() for _, s in parts.values()]), np.array([kinds.index(k) for k, _ in parts.values()]), kinds, tuple(x for x in (*WANTED, *(n for n, *_ in SERIES.values())) if x not in held), tuple(raw))


def table() -> Table:
    path = FILES / "assets.parquet"
    return _table(market.version(), path.stat().st_mtime_ns if path.exists() else 0)
