"""Days on which something was due: a company's results, the Fed, inflation, jobs, output, expiry, holidays."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from . import files
from .panel import Panel, panel, version

KINDS = {"earnings": "Company results", "fed": "Fed decision", "inflation": "US inflation", "jobs": "US jobs", "output": "US output", "expiry": "Monthly expiry", "quarter": "Quarterly expiry", "election": "Day after a US election", "holiday": "Day before a holiday", "return": "Day after a holiday"}
AFTER = 16 * 60  # minutes: from here on the market answers the next day
SOON = 400  # rows kept for days that have not come


def step(family: str) -> pd.offsets.BaseOffset:
    """From one trading day to the next. India's holidays are set by the exchange each year, so only its weekends are known ahead."""
    if family == "coin":
        return pd.offsets.Day()
    if family == "india":
        return pd.offsets.BDay()
    from app.services.studio_v3.core.sessions import STEP

    return STEP


def coming(family: str, last: pd.Timestamp, count: int) -> pd.DatetimeIndex:
    """The next trading days."""
    s = step(family)
    return pd.date_range(last + s, periods=count, freq=s)


def _rows(p: Panel, when: pd.Series) -> np.ndarray:
    """The row of the day on which the market first could answer. Days still to come follow the last row, one for each trading day."""
    days = p.dates.to_numpy()
    d = when.dt.normalize().to_numpy()
    late = (when.dt.hour * 60 + when.dt.minute).to_numpy() >= AFTER
    row = np.searchsorted(days, d)
    here = row < len(days)
    row = np.where(here, row + (late & here & (days[np.minimum(row, len(days) - 1)] == d)), row)
    next_ = coming(p.family, p.dates[-1], SOON + 100).to_numpy()
    i = np.searchsorted(next_, d)
    to_come = i + 1 + (late & (next_[np.minimum(i, len(next_) - 1)] == d))
    return np.where(d > days[-1], len(days) - 1 + np.maximum(to_come, 1), row)


@lru_cache(maxsize=2)
def _reports(family: str, stamp: tuple) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    p = panel(family)
    t = files.table("earnings")
    t = t[t["ticker"].isin(p.at)].sort_values(["ticker", "at"])
    # some companies file early figures, such as deliveries, weeks before the results themselves: of two within 45 days the later one is the results
    soon = t.groupby("ticker")["at"].shift(-1) - t["at"]
    t = t[~(soon < pd.Timedelta(days=45))].copy()
    t["col"] = t["ticker"].map(p.at)
    t["row"] = _rows(p, t["at"])
    shape = (len(p.dates), len(p.names))
    hit = np.zeros(shape, np.bool_)
    now = t[(t["row"] < shape[0]) & (t["row"] > 0)]
    hit[now["row"], now["col"]] = True
    # what could be known then: the same quarter's report came about a year ago
    due = _rows(p, t["at"] + pd.Timedelta(days=364))
    t["due"] = due
    want = np.zeros((shape[0] + SOON, shape[1]), np.bool_)
    ok = due < shape[0] + SOON
    want[due[ok], t["col"].to_numpy()[ok]] = True
    return hit, want, t


def reports(family: str) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    """Which days each name's results were answered on, which days they were expected on from the year before, and the list."""
    if family != "share" or not files.path("earnings").exists():
        p = panel(family)
        t = pd.DataFrame({"ticker": [], "at": pd.to_datetime([]), "col": [], "row": [], "due": []})
        return np.zeros((len(p.dates), len(p.names)), np.bool_), np.zeros((len(p.dates) + SOON, len(p.names)), np.bool_), t
    return _reports(family, (version(family), files.stamp("earnings")))


@lru_cache(maxsize=2)
def _next(last: pd.Timestamp, stamp: tuple) -> dict[str, pd.Timestamp]:
    t = reports("share")[2]
    if t.empty:
        return {}
    t = t[["ticker", "at"]].assign(newest=t.groupby("ticker")["at"].transform("last"))
    t = t[t["newest"] >= last - pd.Timedelta(days=200)]
    due = t["at"] + pd.Timedelta(days=364)
    ok = due.dt.normalize() > (t["newest"].dt.normalize() + pd.Timedelta(days=30)).clip(lower=last)
    return due[ok].groupby(t["ticker"][ok]).first().to_dict()


def next_report(name: str) -> pd.Timestamp | None:
    """When a company's next results are likely: a year after the one it gave a year before. An estimate, since companies announce the day themselves."""
    return _next(panel("share").dates[-1], files.stamp("earnings")).get(name)


def known(kind: str) -> pd.DatetimeIndex:
    """Days of one kind, past and to come, as calendar days."""
    if kind in ("fed", "inflation", "jobs", "output"):
        t = files.table("events")
        return pd.DatetimeIndex(t.loc[t["kind"] == kind, "date"])
    days = pd.date_range("1990-01-01", pd.Timestamp.today() + pd.Timedelta(days=370), freq="D")
    third = days[(days.weekday == 4) & (days.day >= 15) & (days.day <= 21)]
    if kind == "expiry":
        return third
    if kind == "quarter":
        return third[third.month % 3 == 0]
    if kind == "election":  # held on the first Tuesday after a Monday of November in even years; the market answers the next day
        return days[(days.month == 11) & (days.weekday == 2) & (days.day >= 3) & (days.day <= 9) & (days.year % 2 == 0)]
    raise ValueError(f"There are no days of the kind {kind}")


def around_holidays(p: Panel, after: bool) -> np.ndarray:
    """Rows of trading days with a market holiday right after them, or right before."""
    d = p.dates.to_numpy().astype("datetime64[D]")
    gap = np.busday_count(d[:-1], d[1:]) > 1
    return np.flatnonzero(gap) + after


def rows(p: Panel, kind: str) -> np.ndarray:
    """The rows of this market on which a kind of day fell."""
    if kind in ("holiday", "return"):
        return around_holidays(p, kind == "return")
    want = known(kind)
    r = np.searchsorted(p.dates.to_numpy(), want.to_numpy())
    ok = r < len(p.dates)
    r, want = r[ok], want[ok]
    return np.unique(r[(p.dates[r] - want).days <= (4 if kind in ("expiry", "quarter") else 0)])
