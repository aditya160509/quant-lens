"""Volatility indices and VIX futures: the curve of maturities, a future of constant age, what rolling earns."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from . import files

SAID = {"VIX": "S&P 500", "VXN": "Nasdaq 100", "RVX": "Russell 2000", "GVZ": "Gold", "OVX": "Oil", "VXEEM": "Emerging markets", "VXTLT": "Long Treasury bonds", "VXAPL": "Apple", "VXAZN": "Amazon", "VXGOG": "Alphabet", "VXGS": "Goldman Sachs", "VXIBM": "IBM", "MOVE": "Bonds, MOVE", "INDIAVIX": "India", "BTC": "Bitcoin", "ETH": "Ether", "VIXEQ": "Average S&P 500 share"}
# what each index is the volatility of, by the name its prices have here
OF = {"VIX": "^GSPC", "VXN": "^NDX", "RVX": "^RUT", "GVZ": "GLD", "OVX": "USO", "VXEEM": "EEM", "VXTLT": "TLT", "VXAPL": "AAPL", "VXAZN": "AMZN", "VXGOG": "GOOGL", "VXGS": "GS", "VXIBM": "IBM", "INDIAVIX": "^NSEI", "BTC": "BTC-USD", "ETH": "ETH-USD"}
AGES = {"VIX1D": 1, "VIX9D": 9, "VIX": 30, "VIX3M": 93, "VIX6M": 184, "VIX1Y": 365}


@lru_cache(maxsize=2)
def _all(stamp: tuple) -> pd.DataFrame:
    t = files.table("cboe").set_index("date")
    if files.path("prices").exists():
        p = files.table("prices")
        for ticker, k in (("^MOVE", "MOVE"), ("^INDIAVIX", "INDIAVIX")):
            t = t.join(p[p["ticker"] == ticker].set_index("date")["close"].astype(float).rename(k), how="outer")
    if files.path("crypto_index").exists():
        t = t.join(files.table("crypto_index").set_index("date"), how="outer")
    return t.sort_index()


def table() -> pd.DataFrame:
    """Every index by day, in points."""
    files.table("cboe")
    return _all(files.stamp("cboe", "prices", "crypto_index"))


def index(key: str) -> pd.Series:
    t = table()
    if key not in t or t[key].notna().sum() < 100:
        raise ValueError(f"The index of {SAID.get(key, key)} is not on this computer")
    s = t[key].dropna()
    return s[s.index.weekday < 5] if key not in ("BTC", "ETH") else s


@lru_cache(maxsize=2)
def _future(stamp: tuple) -> pd.DataFrame:
    t = files.table("futures")
    t = t[(t["expiry"] - t["date"]).dt.days > 0].copy()
    t["days"] = (t["expiry"] - t["date"]).dt.days
    # weekly contracts are left out: one contract a month, the one that ends mid-month
    t = t[t["expiry"].dt.day.between(14, 23)]
    t["month"] = t.sort_values("expiry").groupby("date").cumcount() + 1
    return t.sort_values(["date", "expiry"])


def futures() -> pd.DataFrame:
    """Each VIX future on each day: month 1 is the next to end."""
    files.table("futures")
    return _future(files.stamp("futures"))


@lru_cache(maxsize=2)
def _steady(stamp: tuple) -> pd.DataFrame:
    t = futures()
    w = t[t["month"] <= 8].pivot(index="date", columns="month", values="settle")
    d = t[t["month"] <= 8].pivot(index="date", columns="month", values="days")
    out = pd.DataFrame(index=w.index)
    roll = d[1] <= 6  # investors and funds have moved on by the last week
    first, second = w[1].where(~roll, w[2]), w[2].where(~roll, w[3])
    df, ds = d[1].where(~roll, d[2]), d[2].where(~roll, d[3])
    out["m1"], out["m2"], out["d1"], out["d2"] = first, second, df, ds
    share = ((30 - d[1]) / (d[2] - d[1])).clip(0, 1)
    out["m30"] = w[1] * (1 - share) + w[2] * share
    out["slope"] = second / first - 1
    out["far"] = w[7] / w[4] - 1 if 7 in w else np.nan
    # what one day of holding 30-day futures earns if the curve stays: the price slides from its place on the curve to one day nearer
    out["carry"] = -(w[2] - w[1]) / (d[2] - d[1]) / out["m30"] * 365 / 252
    # the return of holding them, moved a little from month 1 to month 2 each day, as the index behind the large funds does
    c = t.sort_values(["expiry", "date"]).copy()
    c["r"] = c.groupby("expiry")["settle"].pct_change()
    r = c[c["month"] <= 3].pivot(index="date", columns="month", values="r")
    was = share.shift(1)
    turned = d[1] > d[1].shift(1)  # yesterday's second month is today's first
    a = np.where(turned, r.get(1), r[1])
    b = np.where(turned, r[2], r[2])
    out["held"] = np.nan_to_num((1 - was) * np.nan_to_num(a) + was * np.nan_to_num(b))
    return out


def steady() -> pd.DataFrame:
    """By day: the first two contracts, a 30-day future made of them, the slope, and what holding it earns."""
    return _steady(files.stamp("futures"))
