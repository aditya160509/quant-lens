"""Company figures as they were known on a day. From the first filings kept by the SEC where they were downloaded, else from the fundamentals file with 90 days added to the end of each period."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from numba import njit, prange

from app.services.portfolio_v2.core.data_loader import FUNDAMENTALS, normalize_symbol

from .market import FILES, Market

FILED = FILES / "statements.parquet"
QUOTED = FILES / "actions.parquet"
LAG = 90  # days after a period ends before a figure without a filing date is used
FIELDS = {  # what each figure is called in the fundamentals file, best first
    "equity": ("Common Stock Equity", "Stockholders Equity"), "assets": ("Total Assets",), "net_income": ("Net Income", "Net Income Common Stockholders"), "revenue": ("Total Revenue", "Operating Revenue"),
    "gross_profit": ("Gross Profit",), "op_income": ("Operating Income", "EBIT"), "op_cash": ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"), "debt": ("Total Debt",), "shares": ("Ordinary Shares Number", "Share Issued"),
}


def honest(shares: pd.Series, who: pd.Series) -> pd.Series:
    """Counts without those filed in the wrong unit: more than thirty times off the company's own middle, or five times off its neighbours, is taken as not known."""
    middle = shares.groupby(who).transform("median")
    near = shares.groupby(who).transform(lambda x: x.rolling(5, center=True, min_periods=1).median())
    with np.errstate(divide="ignore", invalid="ignore"):
        off, step = np.abs(np.log(shares / middle)), np.abs(np.log(shares / near))
    return shares.where((off < np.log(30)) & (step < np.log(5)))


@lru_cache(maxsize=1)
def _table(path: str, stamp: int) -> pd.DataFrame:
    if path == str(FILED):
        t = pd.read_parquet(path)
        t["shares"] = honest(t["shares"], t["ticker"])
    else:
        raw = pd.read_parquet(path)
        if "periodType" in raw:
            raw = raw[raw["periodType"].eq("12M")]
        t = pd.DataFrame({"ticker": raw["ticker"].map(normalize_symbol), "end": pd.to_datetime(raw["reportDate"], errors="coerce")})
        t["known"] = t["end"] + pd.Timedelta(days=LAG)
        for name, columns in FIELDS.items():
            have = [pd.to_numeric(raw[c], errors="coerce") for c in columns if c in raw]
            got = have[0] if have else pd.Series(np.nan, index=raw.index)
            for more in have[1:]:
                got = got.fillna(more)
            t[name] = got
    return t.dropna(subset=["known", "end"]).drop_duplicates(["ticker", "end", "known"], keep="last").sort_values(["ticker", "known", "end"]).reset_index(drop=True)


@lru_cache(maxsize=1)
def _quoted(path: str, stamp: int) -> pd.DataFrame:
    t = pd.read_parquet(path)
    return t[t["split"].eq(1)].pivot_table(index="date", columns="ticker", values="close", aggfunc="last").sort_index()


def quoted() -> pd.DataFrame | None:
    """Prices at the end of each month as they were quoted, by the first day of the month."""
    return _quoted(str(QUOTED), QUOTED.stat().st_mtime_ns) if QUOTED.exists() else None


def source() -> str | None:
    """Where company figures come from on this machine: 'filed', 'file' or nothing."""
    return "filed" if FILED.exists() else "file" if FUNDAMENTALS.exists() else None


def table() -> pd.DataFrame:
    path = FILED if FILED.exists() else FUNDAMENTALS
    if not path.exists():
        raise ValueError("Company figures are not on this computer yet. Run scripts/factor_files.py statements")
    return _table(str(path), path.stat().st_mtime_ns)


@njit(cache=True, parallel=True)
def _as_of(known, end, value, first, last, days, oldest, back):
    """For each name and day, the figure of the newest period known by then, or of the period a year (`back`) before it."""
    n, p = len(first), len(days)
    out = np.full((p, n), np.nan)
    for j in prange(n):
        for a in range(p):
            best, at = -1, -(1 << 62)
            for i in range(first[j], last[j]):
                if known[i] <= days[a] and end[i] >= at and np.isfinite(value[i]):
                    best, at = i, end[i]
            if best < 0 or days[a] - at > oldest:
                continue
            if not back:
                out[a, j] = value[best]
                continue
            near, gap = -1, 45
            for i in range(first[j], last[j]):
                off = abs(at - end[i] - 365)
                if known[i] <= days[a] and off <= gap and np.isfinite(value[i]):
                    near, gap = i, off
            if near >= 0:
                out[a, j] = value[near]
    return out


class Statements:
    def __init__(self, m: Market, at: np.ndarray):
        self.m, self.at, self._kept = m, at, {}

    def __call__(self, field: str, back: bool = False) -> np.ndarray:
        """A figure for every name on every day asked, in the money of the statement. Older than 18 months counts as not known."""
        if (field, back) not in self._kept:
            t = table()
            order = {n: j for j, n in enumerate(self.m.names)}
            j = t["ticker"].map(order)
            t = t[j.notna()].assign(j=j[j.notna()].astype(int)).sort_values(["j", "known", "end"])
            n = len(self.m.names)
            first, last = np.searchsorted(t["j"].to_numpy(), np.arange(n)), np.searchsorted(t["j"].to_numpy(), np.arange(n), side="right")
            day = lambda x: x.to_numpy().astype("datetime64[D]").astype(np.int64)
            self._kept[field, back] = _as_of(day(t["known"]), day(t["end"]), t[field].to_numpy(float), first, last, day(self.m.dates[self.at].to_series()), 548, back)
        return self._kept[field, back]

    @property
    def value(self) -> np.ndarray:
        """Market value: shares last reported times the price that was quoted. Our prices have later dividends taken off, so the quoted price is that of the last month's end moved by our own returns since. Without the file of quoted prices ours are used as they are, which makes past values of dividend payers too small."""
        shares = self("shares")
        with np.errstate(invalid="ignore"):
            v = shares * self.price
        return np.where(v > 0, v, np.nan)

    @property
    def price(self) -> np.ndarray:
        now = np.asarray(self.m.close)[self.at].astype(float)
        if (t := quoted()) is None:
            return now
        t = t.reindex(columns=list(self.m.names))
        month = np.searchsorted(t.index.to_numpy(), self.m.dates[self.at].to_period("M").to_timestamp().to_numpy()) - 1  # the month before
        end = np.searchsorted(self.m.dates.to_numpy(), self.m.dates[self.at].to_period("M").to_timestamp().to_numpy()) - 1  # its last day of trading
        ok = (month >= 0) & (end >= 0)
        out = now.copy()
        level = np.asarray(self.m.level)
        with np.errstate(invalid="ignore", divide="ignore"):
            exact = t.to_numpy()[np.maximum(month, 0)] * level[self.at] / level[np.maximum(end, 0)]
        use = ok[:, None] & np.isfinite(exact)
        out[use] = exact[use]
        return out

    def positive(self, field: str) -> np.ndarray:
        x = self(field)
        return np.where(x > 0, x, np.nan)

    def growth(self, field: str) -> np.ndarray:
        was = self(field, True)
        return self(field) / np.where(was > 0, was, np.nan) - 1

    def together(self, *keys: str) -> np.ndarray:
        """The average rank of several factors, for names that have at least half of them."""
        from .library import ALL

        parts = np.stack([ranks(ALL[k].make(None, self)) for k in keys])
        n = np.isfinite(parts).sum(0)
        return np.where(n * 2 >= len(keys), np.where(np.isfinite(parts), parts, 0).sum(0) / np.maximum(n, 1), np.nan)


@njit(cache=True, parallel=True)
def _ranks(x):
    p, n = x.shape
    out = np.full((p, n), np.nan)
    for a in prange(p):
        at = np.flatnonzero(np.isfinite(x[a]))
        k = len(at)
        if not k:
            continue
        v = x[a][at]
        order = np.argsort(v)
        i = 0
        while i < k:
            j = i
            while j + 1 < k and v[order[j + 1]] == v[order[i]]:
                j += 1
            for q in range(i, j + 1):  # equal scores share a place
                out[a, at[order[q]]] = ((i + j) / 2 + 0.5) / k
            i = j + 1
    return out


def ranks(x: np.ndarray) -> np.ndarray:
    """Each row as places from 0 to 1, the highest score near 1. What is not known stays so."""
    return _ranks(np.ascontiguousarray(x, float))
