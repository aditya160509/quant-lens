"""Company figures as they were known on a day. From the first filings kept by the SEC where they were downloaded, else from the fundamentals file with 90 days added to the end of each period."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from numba import prange

from app.services.portfolio_v2.core.data_loader import FUNDAMENTALS, normalize_symbol
from app.services.shared.cores import every_core

from .market import FILES, Market

FILED = FILES / "statements.parquet"
QUOTED = FILES / "actions.parquet"
LAG = 90  # days after a period ends before a figure without a filing date is used
FIELDS = {  # what each figure is called in the fundamentals file, best first
    "equity": ("Common Stock Equity", "Stockholders Equity"), "assets": ("Total Assets",), "net_income": ("Net Income", "Net Income Common Stockholders"), "revenue": ("Total Revenue", "Operating Revenue"),
    "gross_profit": ("Gross Profit",), "op_income": ("Operating Income", "EBIT"), "op_cash": ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"), "debt": ("Total Debt",), "shares": ("Ordinary Shares Number", "Share Issued"),
}


def split_by(who: pd.Series, when: pd.Series) -> np.ndarray:
    """How many of today's shares one share of that day has become."""
    out = np.ones(len(who))
    if not QUOTED.exists():
        return out
    t = pd.read_parquet(QUOTED, columns=["ticker", "date", "split"], filters=[("split", "!=", 1)])
    t = t[(t["split"] > 0) & t["split"].notna()].sort_values(["ticker", "date"])
    rows = pd.Series(np.arange(len(who))).groupby(who.to_numpy()).indices
    for name, its in t.groupby("ticker"):
        if name in rows:
            total = np.r_[1.0, np.cumprod(its["split"].to_numpy(float))]
            out[rows[name]] = total[-1] / total[np.searchsorted(its["date"].to_numpy(), when.to_numpy()[rows[name]], side="right")]
    return out


def todays(t: pd.DataFrame) -> pd.Series:
    """Share counts in today's shares, as every price here is, so that a split changes neither a company's value nor its count.

    Files made by an older download hold counts with the splits already taken out, newer ones the counts as filed. The counts tell which: across a split a filed count steps by the split, one already put right does not."""
    if not QUOTED.exists():
        return t["shares"]
    s = pd.read_parquet(QUOTED, columns=["ticker", "date", "split"], filters=[("split", "!=", 1)])
    s = s[(s["split"] >= 1.8) | ((s["split"] <= 0.55) & (s["split"] > 0))].astype({"date": "datetime64[ns]"}).sort_values("date")
    held = t.loc[t["shares"] > 0, ["ticker", "known", "shares"]].astype({"known": "datetime64[ns]"}).sort_values("known")
    near = {"left_on": "date", "right_on": "known", "by": "ticker", "tolerance": pd.Timedelta(days=200)}
    before = pd.merge_asof(s, held, **near)["shares"].to_numpy()
    after = pd.merge_asof(s.assign(date=s["date"] + pd.Timedelta(days=20)), held, direction="forward", **near)["shares"].to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        step = np.log(after / before) / np.log(s["split"].to_numpy(float))
    step = step[np.isfinite(step)]
    return t["shares"] if len(step) and np.median(step) < 0.5 else t["shares"] * split_by(t["ticker"], t["known"])


def honest(shares: pd.Series, who: pd.Series) -> pd.Series:
    """Counts, with splits already taken out, without those filed in the wrong unit. No company here has under half a million. A step of about a thousand times, or a million, starts another unit, and the one a company filed most often in is kept. One that is five times off its neighbours goes too."""
    x = np.log(shares.where(shares >= 5e5))
    seen = x.dropna()
    step = seen.groupby(who).diff().fillna(0)
    size = (step / np.log(1000)).round()
    unit = size.where((step - size * np.log(1000)).abs() < np.log(4), 0).groupby(who).cumsum()
    x = seen.where(unit == unit.groupby(who).transform(lambda u: u.mode().iloc[0])).reindex(shares.index)
    near = x.groupby(who).transform(lambda v: v.rolling(5, center=True, min_periods=1).median())
    return shares.where((x - near).abs() < np.log(5))


def faults(t: pd.DataFrame) -> list[tuple[str, np.ndarray, tuple[str, ...]]]:
    """What cannot be right in the filed figures, which rows, and the fields that are left out there. `t` is sorted by name and day."""
    def jumps(field: str) -> np.ndarray:  # filed in thousands or millions as if in dollars: thirty times off its neighbours
        x = t[field].where(t[field] > 0)
        near = x.groupby(t["ticker"]).transform(lambda v: v.rolling(5, center=True, min_periods=3).median())
        with np.errstate(divide="ignore", invalid="ignore"):
            return (np.abs(np.log(x / near)) > np.log(30)).to_numpy()

    return [
        ("Shares in the wrong unit", (t["shares"].notna() & honest(todays(t), t["ticker"]).isna()).to_numpy(), ("shares",)),
        ("Assets in the wrong unit", jumps("assets"), ("assets",)),
        ("Sales in the wrong unit", jumps("revenue"), ("revenue",)),
        ("Sales below zero", (t["revenue"] < 0).to_numpy(), ("revenue",)),
        ("Equity above assets", (t["equity"] > t["assets"] * 1.01).to_numpy(), ("equity", "assets")),
        ("Gross profit above sales", ((t["gross_profit"] > t["revenue"] * 1.01) & (t["revenue"] > 0)).to_numpy(), ("gross_profit", "revenue")),
    ]


def _filed(path: str) -> pd.DataFrame:
    return pd.read_parquet(path).sort_values(["ticker", "known", "end"]).reset_index(drop=True)


@lru_cache(maxsize=1)
def _failed(path: str, stamp: int) -> list[dict]:
    t = _filed(path)
    out = [{"name": t["ticker"].iat[i], "end": str(t["end"].iat[i].date()), "what": f.replace("_", " ").capitalize(), "value": float(t[f].iat[i]), "why": why} for why, its, fields in faults(t) for i in np.flatnonzero(its) for f in fields[:1]]
    return sorted(out, key=lambda x: x["end"], reverse=True)


def failed() -> list[dict]:
    """The filed figures that are left out, the newest first."""
    return _failed(str(FILED), FILED.stat().st_mtime_ns) if FILED.exists() else []


@lru_cache(maxsize=1)
def _table(path: str, stamp: int) -> pd.DataFrame:
    if path == str(FILED):
        t = _filed(path)
        for _, its, fields in faults(t):
            t.loc[its, list(fields)] = np.nan
        t["shares"] = todays(t)
        t["shares"] = t.groupby("ticker")["shares"].ffill()  # a company that files on without a count, as those with several kinds of shares do for years, keeps the last one it gave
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


@every_core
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
        """A figure for every name on every day asked, in the money of the statement. Older than 18 months counts as not known, and so does that of a company not listed yet: it would take a place in the ranks."""
        if (field, back) not in self._kept:
            t = table()
            order = {n: j for j, n in enumerate(self.m.names)}
            j = t["ticker"].map(order)
            t = t[j.notna()].assign(j=j[j.notna()].astype(int)).sort_values(["j", "known", "end"])
            n = len(self.m.names)
            first, last = np.searchsorted(t["j"].to_numpy(), np.arange(n)), np.searchsorted(t["j"].to_numpy(), np.arange(n), side="right")
            day = lambda x: x.to_numpy().astype("datetime64[D]").astype(np.int64)
            got = _as_of(day(t["known"]), day(t["end"]), t[field].to_numpy(float), first, last, day(self.m.dates[self.at].to_series()), 548, back)
            self._kept[field, back] = np.where(np.isfinite(np.asarray(self.m.level)[self.at]), got, np.nan)
        return self._kept[field, back]

    @property
    def value(self) -> np.ndarray:
        """Market value: shares last reported times the price that was quoted. Both are in today's shares, with every split taken out. Our prices have later dividends taken off too, so the quoted price is that of the last month's end moved by our own returns since. Without the file of quoted prices ours are used as they are, which makes past values of dividend payers too small."""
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

    @property
    def paper_price(self) -> np.ndarray:
        """The price as the papers printed it that day, before any split since."""
        n = len(self.m.names)
        who, when = pd.Series(np.tile(np.array(self.m.names, object), len(self.at))), pd.Series(np.repeat(self.m.dates[self.at].to_numpy(), n))
        return self.price * split_by(who, when).reshape(len(self.at), n)

    @property
    def paid(self) -> np.ndarray:
        """Dividends of the past year as a share of the price: what holding returned beyond the price itself."""
        far = np.maximum(self.at - 252, 0)
        level = np.asarray(self.m.level)
        with np.errstate(invalid="ignore", divide="ignore"):
            got = level[self.at] / level[far] / (self.price / Statements(self.m, far).price) - 1
        return np.where((self.at >= 252)[:, None] & (got > -0.005) & (got < 0.4), np.maximum(got, 0), np.nan)  # further out is a spin-off or a bad print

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


@every_core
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
