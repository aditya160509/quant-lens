"""Bars of any name or formula at any interval, regular hours or the whole day, as traded or adjusted."""

from __future__ import annotations

import operator
import re
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from threading import RLock
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.services.portfolio_v2.core.data_loader import BACKEND_DATA
from app.services.studio_v3.core.sessions import STEP
from app.services.vol_lab.core import files

from . import names, yahoo

F = ("open", "high", "low", "close", "volume")
DAY = 86_400_000
OWN = BACKEND_DATA / "intraday"  # files of the reader's own: 1m.parquet, 5m.parquet or 60m.parquet with ticker, at, open, high, low, close, volume in the market's time


@dataclass(frozen=True)
class Hours:
    zone: str
    opens: int  # minutes of the day
    closes: int
    first: int
    last: int

    @property
    def always(self) -> bool:
        return self.closes - self.opens >= 1440


US, INDIA, ALWAYS = Hours("America/New_York", 570, 960, 240, 1200), Hours("Asia/Kolkata", 555, 930, 555, 930), Hours("Etc/UTC", 0, 1440, 0, 1440)
ABROAD = {"Europe/London": (480, 990), "Europe/Berlin": (540, 1050), "Europe/Paris": (540, 1050), "Asia/Tokyo": (540, 930), "Asia/Hong_Kong": (570, 960), "Australia/Sydney": (600, 960), "America/Toronto": (570, 960), "Asia/Shanghai": (570, 900), "Asia/Seoul": (540, 930)}


def hours(name: str) -> Hours:
    """When its market is open. Currencies, futures and coins are taken as open all day."""
    if name.endswith((".NS", ".BO")) or name in ("^NSEI", "^NSEBANK", "^BSESN"):
        return INDIA
    a = yahoo.about(name)
    kind = a.get("instrumentType", "")
    if name.endswith("-USD") or kind == "CRYPTOCURRENCY":
        return ALWAYS
    if name.endswith(("=X", "=F")) or kind in ("CURRENCY", "FUTURE"):
        return Hours(a.get("exchangeTimezoneName", "America/New_York"), 0, 1440, 0, 1440)
    zone = a.get("exchangeTimezoneName", US.zone)
    if zone == US.zone:
        return Hours(zone, 570, 960, 570, 960) if name.startswith("^") else US
    o, c = ABROAD.get(zone, (540, 1050))
    return Hours(zone, o, c, o, c)


def parse(tf: str) -> tuple[int, str]:
    """An interval as a count and a unit: m for minutes, D, W, M. 60 is an hour, 3M a quarter."""
    m = re.fullmatch(r"(\d*)([DWM]?)", tf.strip().upper())
    n = int(m[1] or 1) if m else 0
    if not m or not (m[1] or m[2]) or n < 1 or not m[2] and n > 1440 or n > 1440:
        raise ValueError(f"There is no interval {tf}")
    return (n, m[2] or "m") if m[2] or n < 1440 else (1, "D")


# --- a day at a time ----------------------------------------------------------


@lru_cache(maxsize=2)
def _files(stamp: tuple) -> dict[str, tuple[int, int]]:
    t = files.table("prices")
    code = t["ticker"].astype(str).to_numpy()
    cut = np.flatnonzero(np.r_[True, code[1:] != code[:-1]])
    return {code[a]: (int(a), int(b)) for a, b in zip(cut, np.r_[cut[1:], len(code)], strict=True)}


def _ms(d) -> np.ndarray:
    return pd.DatetimeIndex(d).normalize().to_numpy().astype("datetime64[ms]").astype(np.int64)


def daily(name: str, adjusted: bool = True) -> pd.DataFrame:
    """Daily bars, adjusted for splits and dividends unless asked for as traded, which still counts splits."""
    if name.startswith(names.LINES):
        from app.services.studio_v3.core import data

        p = data.panel([name])
        if not len(p.dates) or not len(p.symbols):
            raise ValueError(f"There is no line called {name}")
        t = pd.DataFrame({"time": _ms(p.dates), **{f: getattr(p, f)[:, 0] for f in F}})
        return t[np.isfinite(t["close"])].fillna({"volume": 0}).reset_index(drop=True)
    s = names.ours(name)
    if adjusted and s:
        from app.services.studio_v3.core import data

        p = data.panel([s])
        t = pd.DataFrame({"time": _ms(p.dates), **{f: getattr(p, f)[:, 0] for f in F}})
        return _newer(name, t[np.isfinite(t["close"])].fillna({"volume": 0}).reset_index(drop=True))
    if adjusted and name in names.world():
        a, b = _files(files.stamp("prices"))[name]
        t = files.table("prices").iloc[a:b]
        return _newer(name, pd.DataFrame({"time": _ms(t["date"]), **{f: t[f].to_numpy(np.float64) for f in F}}).fillna({"volume": 0}))
    t = yahoo.bars(name, "1d")
    if t is None or t.empty:
        raise ValueError(f"There are no prices of {name}")
    out = t[["time", *F]].copy()
    if adjusted:
        k = (t["adjusted"] / t["close"]).to_numpy()
        for f in F[:4]:
            out[f] *= k
    return out.fillna({"volume": 0}).reset_index(drop=True)


def _newer(name: str, t: pd.DataFrame) -> pd.DataFrame:
    """The days since the price file ends, joined on at its last close."""
    if t.empty or time.time() * 1000 - t["time"].iloc[-1] < 4 * DAY:
        return t
    y = yahoo.bars(name, "1d")
    if y is None or (m := y[y["time"] == t["time"].iloc[-1]]).empty:
        return t
    k = t["close"].iloc[-1] / m["adjusted"].iloc[0]
    new = y[y["time"] > t["time"].iloc[-1]]
    more = new[["time", *F]].copy()
    for f in F[:4]:
        more[f] *= new["adjusted"] / new["close"] * k
    return pd.concat([t, more.fillna({"volume": 0})], ignore_index=True)


def _longer(t: pd.DataFrame, n: int, unit: str) -> pd.DataFrame:
    """Days joined into weeks from Monday, months or runs of days. Each is dated at its first possible day."""
    d = t["time"].to_numpy()
    if unit == "D":
        key = np.arange(len(d))[::-1] // n  # counted back from the last day, so that the last bar is full
        key = key.max() - key if len(key) else key
        begins = None
    elif unit == "W":
        key = (d // DAY + 3) // (7 * n)
        begins = (key * 7 * n - 3) * DAY
    else:
        m = pd.DatetimeIndex(d.astype("datetime64[ms]"))
        key = (m.year * 12 + m.month - 1).to_numpy() // n
        begins = np.array([np.datetime64(f"{k * n // 12}-{k * n % 12 + 1:02d}", "ms").astype(np.int64) for k in key]) if len(key) < 1 else (key * n - 1970 * 12).astype("datetime64[M]").astype("datetime64[ms]").astype(np.int64)
    return _join(t, key, begins)


def _join(t: pd.DataFrame, key: np.ndarray, begins: np.ndarray | None = None) -> pd.DataFrame:
    if not len(t):
        return t
    cut = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    last = np.r_[cut[1:], len(key)] - 1
    x = {f: t[f].to_numpy() for f in F}
    return pd.DataFrame({"time": (begins if begins is not None else t["time"].to_numpy())[cut], "open": x["open"][cut], "high": np.maximum.reduceat(x["high"], cut), "low": np.minimum.reduceat(x["low"], cut), "close": x["close"][last], "volume": np.add.reduceat(x["volume"], cut)})


# --- within the day -----------------------------------------------------------


@lru_cache(maxsize=6)
def _file_of(path: str, stamp: int) -> tuple[pd.DataFrame, dict[str, tuple[int, int]]]:
    t = pd.read_parquet(path).sort_values(["ticker", "at"])
    code = t["ticker"].astype(str).to_numpy()
    cut = np.flatnonzero(np.r_[True, code[1:] != code[:-1]])
    return t, {code[a]: (int(a), int(b)) for a, b in zip(cut, np.r_[cut[1:], len(code)], strict=True)}


def _held(name: str, size: str) -> list[pd.DataFrame]:
    """Bars within the day that are already on this computer: the reader's own files, then those of the volatility lab."""
    out = []
    for p in (OWN / f"{size}.parquet", files.path(f"bars_{size}")):
        if p.exists():
            t, where = _file_of(str(p), p.stat().st_mtime_ns)
            for s in (name, name.replace("-", "_"), name.replace("-", ".")):
                if s in where:
                    a, b = where[s]
                    g = t.iloc[a:b]
                    at = pd.DatetimeIndex(g["at"])
                    at = at if at.tz else at.tz_localize(hours(name).zone, ambiguous="NaT", nonexistent="NaT")
                    k = pd.DataFrame({"time": at.tz_convert("UTC").tz_localize(None).to_numpy().astype("datetime64[ms]").astype(np.int64), **{f: g[f].to_numpy(np.float64) for f in F}})
                    out.append(k[at.notna()])
                    break
    return out


_DAYS: OrderedDict[tuple, pd.DataFrame] = OrderedDict()
_LOCK = RLock()


def within(name: str, size: str) -> pd.DataFrame:
    """Every bar of 1, 5 or 60 minutes held, with the minute and the day of its market."""
    y = yahoo.bars(name, size)
    key = (name, size, len(y) if y is not None else 0, float(y["close"].iloc[-1]) if y is not None and len(y) else 0.0)
    with _LOCK:
        if key in _DAYS:
            _DAYS.move_to_end(key)
            return _DAYS[key]
    have = _held(name, size)
    if y is not None and len(y):
        have = [h[h["time"] < y["time"].iloc[0]] for h in have] + [y[["time", *F]]]
    if not have:
        raise ValueError(f"There are no prices within the day of {name}")
    t = pd.concat(have, ignore_index=True).drop_duplicates("time", keep="last").sort_values("time", ignore_index=True)
    local = pd.DatetimeIndex(t["time"].to_numpy().astype("datetime64[ms]"), tz="UTC").tz_convert(hours(name).zone)
    t["minute"], t["day"] = (local.hour * 60 + local.minute).to_numpy(), _ms(local.tz_localize(None)) // DAY
    t = t.fillna({"volume": 0}).dropna(subset=["open", "high", "low"], ignore_index=True)
    with _LOCK:
        _DAYS[key] = t
        while len(_DAYS) > 24:
            _DAYS.popitem(last=False)
    return t


@lru_cache(maxsize=4)
def _short_days(year: int) -> frozenset[int]:
    """Days on which New York closes at 13:00: the day after Thanksgiving, Christmas Eve and 3 July, when the market is open."""
    d = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq=STEP)
    thanks = pd.date_range(f"{year}-11-01", f"{year}-11-30", freq="W-THU")[3] + pd.Timedelta(days=1)
    want = {thanks, pd.Timestamp(year, 12, 24), pd.Timestamp(year, 7, 3)}
    if pd.Timestamp(year, 7, 4).weekday() >= 5:
        want.discard(pd.Timestamp(year, 7, 3))
    return frozenset(int(x.value // (DAY * 1_000_000)) for x in d if x in want)


def closes_on(h: Hours, day: np.ndarray) -> np.ndarray:
    out = np.full(len(day), h.closes)
    if h.zone == US.zone and not h.always:
        for y in np.unique(day.astype("datetime64[D]").astype("datetime64[Y]").astype(int) + 1970):
            out[np.isin(day, list(_short_days(int(y))))] = 780
    return out


def minutes(name: str, n: int, session: str = "regular") -> pd.DataFrame:
    """Bars of n minutes. They are counted from the opening, and the hours before and after it are kept apart."""
    if n % 60:
        return _cut(name, within(name, "5m" if n % 5 == 0 else "1m"), n, session)
    long, near = within(name, "60m"), None
    try:
        near = within(name, "5m")  # hours are missing here and there; bars of five minutes hold the last two months whole
    except ValueError:
        return _cut(name, long, n, session)
    first = near["day"].iloc[0] + 1
    return pd.concat([_cut(name, long[long["day"] < first], n, session), _cut(name, near[near["day"] >= first], n, session)], ignore_index=True)


def _cut(name: str, t: pd.DataFrame, n: int, session: str) -> pd.DataFrame:
    h = hours(name)
    m, d = t["minute"].to_numpy(), t["day"].to_numpy()
    if h.always:
        return _join(t, d * 10_000 + m // n, t["time"].to_numpy() - m % n * 60_000)
    end = closes_on(h, d)
    part = np.where(m < h.opens, 0, np.where(m < end, 1, 2))
    if session == "regular":
        ok = part == 1
    else:
        ok = (m >= h.first) & (m < h.last)
    from_ = np.where(part == 0, h.first, np.where(part == 1, h.opens, end))
    key = d * 10_000 + part * 2_000 + (m - from_) // n
    return _join(t[ok], key[ok], t["time"].to_numpy()[ok] - ((m - from_) % n)[ok] * 60_000)


# --- formulas -----------------------------------------------------------------

SIGNS: dict[str, tuple[int, Callable]] = {"+": (1, operator.add), "-": (1, operator.sub), "*": (2, operator.mul), "/": (2, operator.truediv)}


def _worked(parts: list[names.Term], of: Callable[[str], pd.DataFrame]) -> pd.DataFrame:
    """A formula over bars: each of open, high, low and close is worked out by itself, on the bars all names share."""
    held = {t.text: of(t.text).set_index("time") for t in parts if t.kind == "name"}
    if not held:
        raise ValueError("The formula has no name in it")
    at = None
    for t in held.values():
        at = t.index if at is None else at.intersection(t.index)
    x = {k: t.loc[at, list(F[:4])].to_numpy() for k, t in held.items()}
    out: list = []
    signs: list[str] = []

    def turn() -> None:
        b, a = out.pop(), out.pop()
        with np.errstate(all="ignore"):
            out.append(SIGNS[signs.pop()][1](a, b))

    try:
        for t in parts:
            if t.kind == "number":
                out.append(float(t.text))
            elif t.kind == "name":
                out.append(x[t.text])
            elif t.text == "(":
                signs.append("(")
            elif t.text == ")":
                while signs[-1] != "(":
                    turn()
                signs.pop()
            else:
                while signs and signs[-1] != "(" and SIGNS[signs[-1]][0] >= SIGNS[t.text][0]:
                    turn()
                signs.append(t.text)
        while signs:
            turn()
        (v,) = out
    except (IndexError, KeyError, ValueError) as e:
        raise ValueError("This formula could not be read") from e
    ok = np.isfinite(v).all(1)
    v = v[ok]
    return pd.DataFrame({"time": np.asarray(at)[ok], "open": v[:, 0], "high": v.max(1), "low": v.min(1), "close": v[:, 3], "volume": 0.0})


# --- what the chart asks for --------------------------------------------------


def of(name: str, tf: str, session: str = "regular", adjusted: bool = True) -> pd.DataFrame:
    n, unit = parse(tf)
    if unit == "m":
        if name.startswith(names.LINES):
            raise ValueError("daily only")
        return minutes(name, n, session)
    t = daily(name, adjusted)
    return t if (n, unit) == (1, "D") else _longer(t, n, unit)


def get(symbol: str, tf: str, session: str = "regular", adjusted: bool = True, start: int | None = None, end: int | None = None, limit: int | None = None) -> pd.DataFrame:
    parts = names.terms(symbol)
    one = len(parts) == 1 and parts[0].kind == "name"
    t = of(parts[0].text, tf, session, adjusted) if one else _worked(parts, lambda s: of(s, tf, session, adjusted))
    at = t["time"].to_numpy()
    b = int(np.searchsorted(at, end, "right")) if end else len(at)
    a = int(np.searchsorted(at, start, "left")) if start else 0
    if limit:
        a = max(a, b - limit)
    return t.iloc[a:b]


def windows(name: str, start: int, end: int, session: str = "regular") -> list[list[int]]:
    """When the market was or will be open, in UTC milliseconds."""
    h = hours(name)
    if h.always:
        return []
    zone = ZoneInfo(h.zone)
    a, b = (pd.Timestamp(x, unit="ms", tz="UTC").tz_convert(zone).tz_localize(None).normalize() for x in (start, min(end, start + 800 * DAY)))
    days = pd.date_range(a, b, freq=STEP if h.zone == US.zone else "B")
    ends = closes_on(h, _ms(days) // DAY) if session == "regular" else np.full(len(days), h.last)
    first = h.opens if session == "regular" else h.first
    out = []
    for d, e in zip(days, ends, strict=True):
        x, y = ((d + pd.Timedelta(minutes=int(k))).tz_localize(zone) for k in (first, e))
        out.append([int(x.value // 1_000_000), int(y.value // 1_000_000)])
    return out
