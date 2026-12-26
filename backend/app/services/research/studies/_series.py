"""The working parts of the Time series page: getting a series, error bars with memory, and the compiled loops."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numba import njit
from scipy import stats

from app.services.factor_lab.core.market import FILES
from app.services.shared.french import factor_returns
from app.services.shared.market import matrix, price_grid
from app.services.shared.prices import normalize_symbol

from .base import NUMERIC, Answer, Cannot, Frame, In, hand

MINE, OURS = ("source", ("mine",)), ("source", ("ours",))
SOURCE = In("source", "Where the series is", "choice", "mine", (("mine", "In my data"), ("ours", "Shares and factors we hold")))
DATE = In("date", "Date", takes=("date", "number", "scale", "text"), when=MINE)
NAME = In("name", "Share or factor", "text", "SPY", when=OURS, help="A ticker, or Mkt-RF, SMB, HML, RMW, CMA, Mom")
EVERY = In("every", "How often", "choice", "month", (("day", "Every day"), ("week", "Every week"), ("month", "Every month")), when=OURS)
TAKE = In("take", "Look at", "choice", "ret", (("ret", "Returns, in percent"), ("price", "Prices, in logs")), when=OURS)
ONE = (SOURCE, In("y", "Series", takes=NUMERIC, when=MINE), DATE, NAME, EVERY, TAKE)
DRIVERS = (("vix", "Fear index (VIX)"), ("term", "Ten-year less three-month rate"), ("credit", "Weak less safe borrowers' rate"), ("rate", "Three-month rate"), ("inflation", "Inflation over the past year"), ("jobless", "Unemployment"), ("own", "Its own last value"))
PAIR = (SOURCE, In("y", "What to predict (Y)", takes=NUMERIC, when=MINE), In("x", "What might predict it (X)", takes=NUMERIC, when=MINE), DATE, NAME, In("driver", "What might predict it", "choice", "term", DRIVERS, when=OURS))
MANY = (SOURCE, In("cols", "Series", "columns", takes=NUMERIC, when=MINE), DATE, In("names", "Shares", "names", when=OURS), EVERY)
FACTORS = {k.lower(): k for k in ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom")}
STEP = {"day": (5, 252), "week": (52, 52), "month": (12, 12), "quarter": (4, 4), "year": (1, 1)}  # rows in a season, rows in a year


def _still(d: pd.DataFrame) -> None:
    for c in d:
        step = np.diff(d[c].to_numpy(float))
        if np.ptp(step) <= 1e-12 * (np.abs(d[c]).max() + 1):
            raise Cannot(f"{c} never changes" if not step.any() else f"{c} moves by the same amount every time, like a counter, so there is nothing to learn from it")


@dataclass
class Series:
    d: pd.DataFrame
    every: str  # day, week, month, quarter, year, or row when the order is all that is known

    @property
    def season(self) -> int:
        return STEP.get(self.every, (1, 1))[0]

    @property
    def year(self) -> int:
        return STEP.get(self.every, (1, 1))[1]

    def when(self, i: int) -> str:
        v = self.d.index[i]
        return v.strftime("%Y-%m-%d") if self.every != "row" else f"{v:g}"


def steps(n: float, every: str) -> str:
    return f"{n:g} {every}{'' if n == 1 else 's'}"


def mine(f: Frame, cols: list[str], date: str) -> Series:
    if date in cols or len(set(cols)) < len(cols):
        raise Cannot("Choose a different column for each setting")
    when = f.df[date]
    if pd.api.types.is_numeric_dtype(when) or f.kind(date) in ("number", "scale"):
        index = pd.to_numeric(when, errors="coerce")
        seen = index.dropna()
        if len(seen) and (seen % 1 == 0).all() and seen.between(1500, 2200).all():
            index = pd.to_datetime(index.astype("Int64").astype("string") + "-12-31", errors="coerce")
    else:
        index = pd.to_datetime(when, errors="coerce")
    d = pd.DataFrame({f.label(c): f.number(c).to_numpy() for c in cols})
    d.index = pd.Index(index.to_numpy())
    d = d[d.index.notna()].sort_index()
    if d.empty:
        raise Cannot(f"{f.label(date)} does not hold dates")
    if d.index.duplicated().any():
        raise Cannot(f"{f.label(date)} holds {d.index[d.index.duplicated()][0]:%Y-%m-%d} more than once. This page takes one series, with one row a date" if isinstance(d.index, pd.DatetimeIndex) else "A date appears more than once. This page takes one series, with one row a date")
    if not isinstance(d.index, pd.DatetimeIndex):
        return Series(d, "row")
    gap = float(pd.Series(d.index).diff().dt.days.median()) if len(d) > 1 else 0
    return Series(d, "day" if gap <= 4 else "week" if gap <= 10 else "month" if gap <= 45 else "quarter" if gap <= 135 else "year")


def ours(names: list[str], every: str, take: str) -> Series:
    fac = [FACTORS[n.lower()] for n in names if n.lower() in FACTORS]
    shares = [normalize_symbol(n) for n in names if n.lower() not in FACTORS]
    missing = [n for n in shares if n not in price_grid().at]
    if missing:
        raise Cannot(f"Not in our price file: {', '.join(missing[:10])}")
    parts = []
    if shares:
        parts.append(np.log(matrix(shares, "Close")[shares]))
    if fac:
        parts.append(np.log1p(factor_returns()[fac].dropna()).cumsum())
    d = pd.concat(parts, axis=1)
    if every != "day":
        d = d.resample({"week": "W-FRI", "month": "ME"}[every]).last()
        d = d.iloc[:-1]  # the last week or month is not over
    if take == "ret":
        d = np.expm1(d.diff()) * 100
    d = d[[FACTORS.get(n.lower(), normalize_symbol(n)) for n in names]]
    d.columns = [str(c) for c in d.columns]
    return Series(d, every)


def _driver(kind: str) -> pd.Series:
    path = FILES / "macro.parquet"
    if not path.exists():
        raise Cannot("Rates and other figures are not on this computer. Use a column of your own")
    m = pd.read_parquet(path).set_index("date")
    if kind == "inflation":
        return (m["cpiaucsl"].dropna().resample("ME").last().pct_change(12) * 100).shift(1)  # published a month later
    if kind == "jobless":
        return m["unrate"].dropna().resample("ME").last().shift(1)
    v = {"vix": m["vixcls"], "term": m["dgs10"] - m["dgs3mo"], "credit": m["baa10y"], "rate": m["dgs3mo"]}[kind]
    return v.dropna().resample("ME").last()


def _give(z: Series, s: dict[str, Any], cols: list[str]) -> None:
    """The dates and values as the code reads them, under the names the code uses."""
    dates = {"date": z.d.index} | ({s["date"]: z.d.index} if s["source"] == "mine" else {})
    hand("data", lambda: pd.DataFrame(dates | {k: z.d.iloc[:, i].to_numpy() for i, pair_ in enumerate(zip(z.d.columns, cols, strict=True)) for k in pair_}))


def economy(when: pd.DatetimeIndex) -> list[tuple[str, str, str, np.ndarray]]:
    """States of the economy on some dates, from figures that were out by then: what is asked, the two answers, and 1, 0 or missing. The figures are today's versions, and a recession is only dated about a year later."""
    path = FILES / "macro.parquet"
    if not path.exists():
        raise Cannot("Rates and other figures are not on this computer, so the states of the economy are not known")
    m = pd.read_parquet(path).set_index("date")
    end = lambda c: m[c].dropna().resample("ME").last()  # noqa: E731
    above = lambda v: (v > v.expanding(24).median()).astype(float).where(v.expanding(24).median().notna())  # noqa: E731
    bill, price = end("dgs3mo"), end("cpiaucsl").pct_change(12).shift(1)  # prices are published a month later
    got = [
        ("Interest rates over the past year", "Rising", "Falling", (bill > bill.shift(12)).astype(float).where(bill.shift(12).notna())), ("Inflation", "Above 3%", "3% or less", (price > 0.03).astype(float).where(price.notna())),
        ("The economy", "In recession", "Growing", end("usrec")), ("Fear (VIX)", "Above its middle so far", "Below it", above(end("vixcls"))), ("Weak less safe borrowers' rate", "Above its middle so far", "Below it", above(end("baa10y"))),
    ]
    at = lambda v: pd.Series(v.dropna().to_numpy(), v.dropna().index).reindex(when, method="ffill", tolerance=pd.Timedelta(days=70)).to_numpy(float)  # noqa: E731
    return [(k, yes, no, at(v)) for k, yes, no, v in got]


def one(f: Frame, s: dict[str, Any], least: int = 40) -> tuple[Series, str, np.ndarray]:
    """One series: with its dates, its name and its values, without missing ones."""
    z = mine(f, [s["y"]], s["date"]) if s["source"] == "mine" else ours([s["name"]], s["every"], s["take"])
    z.d = z.d.dropna()
    name = z.d.columns[0]
    v = z.d[name].to_numpy(float)
    if len(v) < least:
        raise Cannot(f"{name} has {len(v)} values. This needs {least} or more")
    _still(z.d)
    _give(z, s, [s["y"] if s["source"] == "mine" else "name"])
    return z, name, v


def pair(f: Frame, s: dict[str, Any], least: int = 60) -> tuple[Series, str, str, np.ndarray, np.ndarray]:
    """Two series on the same dates: Y as it was, X as it was known on that date."""
    if s["source"] == "mine":
        z = mine(f, [s["y"], s["x"]], s["date"])
    else:
        z = ours([s["name"]], "month", "ret")
        y = z.d.columns[0]
        label = dict(DRIVERS)[s["driver"]]
        z.d[label] = z.d[y] if s["driver"] == "own" else _driver(s["driver"]).reindex(z.d.index)
    z.d = z.d.dropna()
    a, b = z.d.columns
    y, x = z.d[a].to_numpy(float), z.d[b].to_numpy(float)
    if len(y) < least:
        raise Cannot(f"There are {len(y)} dates with both. This needs {least} or more")
    _still(z.d)
    _give(z, s, [s["y"], s["x"]] if s["source"] == "mine" else ["name", "driver"])
    return z, a, b, y, x


def many(f: Frame, s: dict[str, Any], take: str, least: int = 60, most: int = 8) -> Series:
    z = mine(f, s["cols"], s["date"]) if s["source"] == "mine" else ours(list(dict.fromkeys(s["names"])), s["every"], take)
    z.d = z.d.dropna()
    k = z.d.shape[1]
    if not 2 <= k <= most:
        raise Cannot(f"Choose 2 to {most} series. You chose {k}")
    if len(z.d) < least:
        raise Cannot(f"There are {len(z.d)} dates on which all have a value. This needs {least} or more")
    _still(z.d)
    _give(z, s, s["cols"] if s["source"] == "mine" else list(z.d.columns))
    return z


def draw(a: Answer, id: str, title: str, z: Series, rows: dict[str, np.ndarray], ylabel: str, start: int = 0, marks: list[tuple[int, str]] | None = None, muted: tuple[str, ...] = ()) -> None:
    """Series over time. Very long ones are thinned for the picture only."""
    n = len(next(iter(rows.values())))
    keep = np.unique(np.linspace(0, n - 1, min(n, 1500)).astype(int))
    if z.every == "row":
        a.chart(id, title, "xy", points=[], xlabel="Time", ylabel=ylabel, lines=[{"label": k, "points": [{"x": float(z.d.index[start + i]), "y": float(v[i])} for i in keep if np.isfinite(v[i])]} for k, v in rows.items()], refx=[{"x": float(z.d.index[i]), "label": t} for i, t in marks or []])
        return
    a.chart(id, title, "line", rows=[{"date": z.when(start + i)} | {f"s{j}": float(v[i]) for j, v in enumerate(rows.values())} for i in keep], series=[{"key": f"s{j}", "label": k, "muted": k in muted} for j, k in enumerate(rows)], ylabel=ylabel, marks=[{"date": z.when(i), "label": t} for i, t in marks or []])


def usual_lags(n: int) -> int:
    return int(4 * (n / 100) ** (2 / 9))


def hac(y: np.ndarray, x: np.ndarray, lags: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A line with a constant first, Newey-West (1987) errors over `lags`, and what is left."""
    x = np.column_stack([np.ones(len(y)), x])
    n, k = x.shape
    inv = np.linalg.pinv(x.T @ x)
    b = inv @ (x.T @ y)
    e = y - x @ b
    g = x * e[:, None]
    s = g.T @ g
    for j in range(1, min(lags, n - 1) + 1):
        c = g[j:].T @ g[:-j]
        s += (1 - j / (lags + 1)) * (c + c.T)
    return b, inv @ s @ inv * n / (n - k), e


def long_run(e: np.ndarray, lags: int) -> float:
    """The variance of a sum of `e`, for one step, with memory up to `lags`."""
    n = len(e)
    return float((e @ e + 2 * sum((1 - j / (lags + 1)) * (e[j:] @ e[:-j]) for j in range(1, min(lags, n - 1) + 1))) / n)


def t_p(t: float, df: int) -> float:
    return float(2 * stats.t.sf(abs(t), df))


def unseen(y: np.ndarray, x: np.ndarray, first: int) -> tuple[np.ndarray, np.ndarray]:
    """For each date from `first` on, the forecast of y by a line on x and by the plain average, both learned from earlier dates only. `x[t]` is what was known before `y[t]`."""
    n = np.arange(1, len(y) + 1)
    sx, sy, sxx, sxy = (np.cumsum(v)[first - 1 : -1] for v in (x, y, x * x, x * y))
    n = n[first - 1 : -1]
    b = (sxy - sx * sy / n) / (sxx - sx**2 / n)
    return sy / n + b * (x[first:] - sx / n), sy / n


def clark_west(y: np.ndarray, small: np.ndarray, big: np.ndarray, lags: int) -> float:
    """Clark and West (2007): is the larger model better than the one inside it? One-sided p."""
    d = (y - small) ** 2 - (y - big) ** 2 + (small - big) ** 2
    b, v, _ = hac(d, np.empty((len(d), 0)), lags)
    return float(stats.norm.sf(b[0] / v[0, 0] ** 0.5))


@njit(cache=True)
def split_scan(y: np.ndarray, x: np.ndarray, least: int) -> tuple:
    """For each place a series can be cut in two, the squared misses of a line on each side added up. `x` holds the columns of the line. The best cut, its misses, and the misses without a cut."""
    n, k = x.shape
    a, b = np.zeros((k, k)), np.zeros(k)
    whole, wb, yy = x.T @ x, x.T @ y, y @ y
    total = yy - wb @ np.linalg.solve(whole, wb)
    best, at = np.inf, -1
    for t in range(n - least):
        for i in range(k):
            b[i] += x[t, i] * y[t]
            for j in range(k):
                a[i, j] += x[t, i] * x[t, j]
        if t + 1 >= least:
            r = wb - b
            left = yy - b @ np.linalg.solve(a, b) - r @ np.linalg.solve(whole - a, r)
            if left < best:
                best, at = left, t + 1
    return at, best, total


@njit(cache=True)
def best_cuts(y: np.ndarray, x: np.ndarray, least: int, most: int) -> tuple:
    """Bai and Perron (2003): the cuts with the smallest squared misses for every number of cuts up to `most`, by dynamic programming over all pieces."""
    n, k = x.shape
    miss = np.full((n, n + 1), np.inf)
    for i in range(n - least + 1):
        a, b, yy = np.zeros((k, k)), np.zeros(k), 0.0
        for t in range(i, n):
            yy += y[t] * y[t]
            for p in range(k):
                b[p] += x[t, p] * y[t]
                for q in range(k):
                    a[p, q] += x[t, p] * x[t, q]
            if t - i + 1 >= least:
                miss[i, t + 1] = yy - b @ np.linalg.solve(a, b)
    cost = np.full((most + 1, n + 1), np.inf)
    back = np.zeros((most + 1, n + 1), np.int64)
    cost[0] = miss[0]
    for m in range(1, most + 1):
        for e in range((m + 1) * least, n + 1):
            for c in range(m * least, e - least + 1):
                v = cost[m - 1, c] + miss[c, e]
                if v < cost[m, e]:
                    cost[m, e] = v
                    back[m, e] = c
    return cost[:, n], back


def fit_memory(e: np.ndarray, most: int = 4) -> np.ndarray:
    """How `e` follows its own past, by as many lags as BIC asks for."""
    n = len(e)
    best, out = n * np.log(e @ e / n), np.zeros(0)
    for p in range(1, most + 1):
        x = np.column_stack([e[most - j : n - j] for j in range(1, p + 1)])
        b = np.linalg.lstsq(x, e[most:], rcond=None)[0]
        r = e[most:] - x @ b
        v = n * np.log(r @ r / len(r)) + p * np.log(n)
        if v < best:
            best, out = v, b
    return out


@njit(cache=True)
def replay(shock: np.ndarray, phi: np.ndarray) -> np.ndarray:
    """Series that follow their own past by `phi`, driven by these shocks, one a row. The first fifth is a run-up and is thrown away."""
    r, n = shock.shape
    out = np.zeros((r, n))
    for i in range(r):
        for t in range(n):
            v = shock[i, t]
            for j in range(len(phi)):
                if t > j:
                    v += phi[j] * out[i, t - j - 1]
            out[i, t] = v
    return out[:, n // 6 :]


@njit(cache=True)
def shake(e: np.ndarray, x: np.ndarray, least: int, lags: int, sims: np.ndarray) -> np.ndarray:
    """The largest break statistic in each simulated series without a break."""
    out = np.empty(len(sims))
    for r in range(len(sims)):
        out[r] = sup_break(sims[r], x, least, lags)[0]
    return out


@njit(cache=True)
def sup_break(y: np.ndarray, x: np.ndarray, least: int, lags: int) -> tuple:
    """How much one cut improves the fit, against the noise with its memory, and where."""
    at, best, total = split_scan(y, x, least)
    n = len(y)
    e = np.empty(n)
    for lo, hi in ((0, at), (at, n)):
        a = x[lo:hi]
        e[lo:hi] = y[lo:hi] - a @ np.linalg.solve(a.T @ a, a.T @ y[lo:hi])
    v = e @ e
    for j in range(1, lags + 1):
        v += 2 * (1 - j / (lags + 1)) * (e[j:] @ e[:-j])
    return (total - best) / (max(v, 1e-3 * (e @ e)) / n), at
