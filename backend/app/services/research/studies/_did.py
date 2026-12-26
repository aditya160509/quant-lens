"""The working parts of difference in differences: the reader's panel, and each estimator on it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import Cannot, Frame, In, hand

NEVER = 10**6
HOW = (("on", "It is yes in the periods when the unit is treated"), ("group", "It marks the treated group, and all start on one date"), ("first", "It holds the time each unit was first treated, blank if never"))
PANEL = (
    In("y", "Outcome", takes=("number", "scale", "yesno")),
    In("unit", "Who (firm, state, person)", takes=("id", "text", "group", "number", "scale")),
    In("time", "When", takes=("date", "number", "scale", "text")),
    In("treat", "Treatment"),
    In("how", "What the treatment column holds", "choice", "on", HOW),
    In("start", "First treated time", "text", help="Written as in the time column", when=("how", ("group",))),
)


@dataclass
class Panel:
    y: np.ndarray  # unit by time, NaN where nothing was seen
    g: np.ndarray  # row of the first treated time, NEVER if not treated in these data
    units: np.ndarray
    times: list[str]
    dates: bool  # whether the times are dates
    off: int  # units whose treatment stops again

    @property
    def treated(self) -> np.ndarray:
        return self.g < NEVER

    @property
    def on(self) -> np.ndarray:
        return np.arange(self.y.shape[1]) >= self.g[:, None]

    @property
    def starts(self) -> np.ndarray:
        return np.unique(self.g[self.treated])


def _when(f: Frame, v: Any, col: str) -> pd.Series:
    """Times as numbers or dates, whichever the column is."""
    s = v if isinstance(v, pd.Series) else pd.Series([v])
    if f.kind(col) in ("number", "scale") or pd.api.types.is_numeric_dtype(s):
        out = pd.to_numeric(s, errors="coerce")
    else:
        out = pd.to_datetime(s, errors="coerce")
        if out.isna().all():
            out = pd.to_numeric(s, errors="coerce")
    return out


def panel(f: Frame, s: dict[str, Any], leave: set | None = None) -> Panel:
    """The reader's columns as units by times. `leave` holds units that must stay out."""
    y, unit, time, treat, how = s["y"], s["unit"], s["time"], s["treat"], s["how"]
    if len({y, unit, time, treat}) < 4:
        raise Cannot("The outcome, the unit, the time and the treatment must be four different columns")
    t = pd.DataFrame({"unit": f.df[unit], "time": _when(f, f.df[time], time), "y": f.number(y)}).dropna(subset=["unit", "time"])
    if leave:
        t = t[~t["unit"].isin(leave)]
    if t.empty:
        raise Cannot(f"{f.label(time)} does not hold dates or numbers")
    if t.duplicated(["unit", "time"]).any():
        d = t[t.duplicated(["unit", "time"])].iloc[0]
        raise Cannot(f"{d['unit']} has more than one row for the same time. Keep one row for each unit and time, or add them up first")
    wide = t.pivot(index="unit", columns="time", values="y")
    if wide.shape[1] < 2:
        raise Cannot("There is only one time in the data. This needs the same units before and after")
    times, off = wide.columns, 0
    if how == "on":
        on = f.number(treat).loc[t.index]
        if not on.dropna().isin([0, 1]).all():
            raise Cannot(f"{f.label(treat)} must be yes or no (1 or 0). It holds other values. If it holds dates, say so in the next setting")
        m = t.assign(on=on).pivot(index="unit", columns="time", values="on").reindex(index=wide.index).to_numpy(float)
        any_ = (m == 1).any(1)
        first = np.where(any_, np.argmax(m == 1, axis=1), NEVER)
        off = int((any_ & ((m == 0) & (np.arange(m.shape[1]) > first[:, None])).any(1)).sum())
    elif how == "first":
        v = _when(f, f.df[treat], treat)
        v = v.where(v != 0) if pd.api.types.is_numeric_dtype(v) else v  # 0 means never in many files
        g = v.groupby(f.df[unit]).first().reindex(wide.index)
        try:
            first = np.where(g.isna(), NEVER, np.searchsorted(times, g.fillna(times[0])))
        except TypeError:
            raise Cannot(f"{f.label(treat)} and {f.label(time)} are not the same kind. Both must be dates, or both years") from None
        first = np.where(first >= len(times), NEVER, first)
    else:
        v = f.number(treat).groupby(f.df[unit]).max().reindex(wide.index)
        at = _when(f, s["start"], time).iloc[0]
        if pd.isna(at):
            raise Cannot("The first treated time is not written like the time column")
        k = int(np.searchsorted(times, at))
        if k >= len(times):
            raise Cannot("The first treated time is after the last time in the data")
        first = np.where(v == 1, k, NEVER)
    dates = isinstance(times, pd.DatetimeIndex)
    names = [d.strftime("%Y-%m-%d") for d in times] if dates else [f"{x:g}" for x in times]
    at = dict(zip(wide.index, first, strict=True))
    hand("data", lambda: t.assign(g=[times[at[u]] if at[u] < len(times) else None for u in t["unit"]], treated=(times.get_indexer(t["time"]) >= t["unit"].map(at)).astype(int)))
    return Panel(wide.to_numpy(float), first.astype(int), wide.index.to_numpy(), names, dates, off)


def possible(p: Panel) -> None:
    """Refuse what no estimator can answer, and say what would do."""
    if np.nanmax(p.y) == np.nanmin(p.y):
        raise Cannot("The outcome has the same value everywhere, so nothing can have moved it")
    if not p.treated.any():
        raise Cannot("No unit is ever treated in these data, so there is nothing to compare. Check which column holds the treatment and what it means")
    if (p.g[p.treated] == 0).all():
        raise Cannot("Every treated unit is treated from the first time on, so no before is seen. Add earlier periods, or compare across units with matching")
    if p.treated.all() and len(p.starts[p.starts > 0]) < 2:
        raise Cannot("Every unit is treated, and all at the same time, so nobody shows what would have happened. Add units that were not treated, or look for a cut-off that decided who was treated")


def cells(p: Panel, x: np.ndarray | None, against: str) -> dict[str, np.ndarray]:
    """Callaway and Sant'Anna (2021): the effect on each group of starters at each time, against units not treated (yet), measured from the last period before. With controls the untreated change is predicted from their values in that period.

    `psi` is each unit's pull on each number, which is all that any error bar or average of them needs."""
    y, g, (n, periods) = p.y, p.g, p.y.shape
    out: dict[str, list] = {"g": [], "t": [], "att": [], "psi": [], "n": []}
    for start in p.starts:
        b = start - 1
        if b < 0:
            continue
        for t in range(periods):
            if t == b:
                continue
            d = y[:, t] - y[:, b]
            design = np.ones((n, 1)) if x is None else np.column_stack([np.ones(n), x[:, b]])
            seen = np.isfinite(d) & np.isfinite(design).all(1)
            mine = seen & (g == start)
            others = seen & ((g == NEVER) if against == "never" else (g > max(t, b)) & (g != start))
            k, m1, m0 = design.shape[1], mine.sum(), others.sum()
            if not m1 or m0 < k + 1:
                continue
            xo = design[others]
            inv = np.linalg.pinv(xo.T @ xo)
            beta = inv @ (xo.T @ d[others])
            left = d - np.where(np.isfinite(design), design, 0) @ beta
            att = left[mine].mean()
            psi = np.zeros(n)
            psi[mine] = (left[mine] - att) / m1 * np.sqrt(m1 / max(m1 - 1, 1))
            psi[others] = -(xo @ (inv @ design[mine].mean(0))) * left[others] * np.sqrt(m0 / (m0 - k))
            for key, v in (("g", start), ("t", t), ("att", att), ("psi", psi), ("n", m1)):
                out[key].append(v)
    if not out["att"]:
        raise Cannot("No group of treated units has both a period before and units to compare with")
    return {k: np.array(v) for k, v in out.items()}


def average(c: dict[str, np.ndarray], keep: np.ndarray, g: np.ndarray) -> tuple[float, np.ndarray]:
    """Some of the cells as one number, each by how many units it stands for, and each unit's pull on it, the weights included."""
    w = c["n"][keep].astype(float)
    att, total = c["att"][keep], w.sum()
    est = float(w @ att / total)
    psi = (w / total) @ c["psi"][keep]
    share = np.array([(g == s).astype(float) for s in c["g"][keep]])
    return est, psi + ((att - est) @ (share - w[:, None] / len(g))) / total


def freedom(psi: np.ndarray, g: np.ndarray) -> float:
    """How much is known about the spread: each group of starters, and the untreated, by its share in it (Welch and Satterthwaite). A small group that carries much of the doubt leaves little."""
    _, k = np.unique(g, return_inverse=True)
    v, n = np.bincount(k, psi**2), np.bincount(k)
    return float(max(1.0, v.sum() ** 2 / max((v**2 / np.maximum(n - 1, 1)).sum(), 1e-300)))


def bar(est: float, psi: np.ndarray, g: np.ndarray | None) -> dict[str, Any]:
    """An estimate with its range. No range without `g`: with a few units on one side any would be false."""
    se = float(np.sqrt((psi**2).sum()))
    if se == 0 or g is None:
        return {"est": est, "se": None, "lo": None, "hi": None, "t": None, "p": None, "df": None}
    df = freedom(psi, g)
    half = float(stats.t.ppf(0.975, df)) * se
    return {"est": est, "se": se, "lo": est - half, "hi": est + half, "t": est / se, "p": float(2 * stats.t.sf(abs(est / se), df)), "df": df}


def events(c: dict[str, np.ndarray], p: Panel) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The effect by time since the start: the times, the estimates, and each unit's pull on them."""
    e = c["t"] - c["g"]
    when = np.unique(e)
    got = [average(c, e == k, p.g) for k in when]
    return when, np.array([q[0] for q in got]), np.array([q[1] for q in got])


def whole_path(psi: np.ndarray, level: float = 0.95) -> float:
    """How many standard errors wide a band must be to hold the whole path at once."""
    sd = np.sqrt((psi**2).sum(1))
    r = (psi / sd[:, None]) @ (psi / sd[:, None]).T
    z = np.random.default_rng(1).multivariate_normal(np.zeros(len(r)), r, 5000, method="eigh")
    return float(np.quantile(np.abs(z).max(1), level))


def two_way(w: np.ndarray, m: np.ndarray) -> np.ndarray:
    """The best unit plus time part of `m` on the cells where `w` is 1, for every cell."""
    m = np.where(w > 0, m, 0.0)
    rows = np.maximum(w.sum(1), 1e-300)
    a = np.diag(w.sum(0)) - w.T @ (w / rows[:, None])
    time = np.linalg.lstsq(a, m.sum(0) - (w / rows[:, None]).T @ m.sum(1), rcond=None)[0]
    unit = (m.sum(1) - w @ time) / rows
    return unit[:, None] + time


def old_way(p: Panel) -> dict[str, Any]:
    """The two-way fixed effects slope, with the pull of each unit and the share of treated cells that enter with a negative weight (de Chaisemartin and D'Haultfoeuille 2020)."""
    w = np.isfinite(p.y).astype(float)
    d = p.on.astype(float)
    dd = np.where(w > 0, d - two_way(w, d), 0.0)
    ss = (dd * d).sum()
    if ss < 1e-9:
        raise Cannot("Treatment does not change over time in a way that can be told apart from units and times")
    y = np.where(w > 0, p.y, 0.0)
    b = (dd * y).sum() / ss
    z = np.where(w > 0, y - b * d, 0.0)
    e = np.where(w > 0, z - two_way(w, z), 0.0)
    n = len(p.g)
    on = (w > 0) & p.on
    return {"est": float(b), "psi": (dd * e).sum(1) / ss * np.sqrt(n / (n - 1)), "negative": float((dd[on] < 0).mean()), "dd": dd, "ss": ss}


def imputed(p: Panel) -> dict[str, Any]:
    """Borusyak, Jaravel and Spiess (2024): unit and time effects from untreated cells only, the rest of treated cells is the effect. Gardner (2022) gives the same number with other error bars. Units treated from the first time on are left out."""
    use = p.g > 0
    y, on, g = p.y[use], p.on[use], p.g[use]
    seen = np.isfinite(y)
    w0, w1 = (seen & ~on).astype(float), (seen & on)
    ok = (w0.sum(0) > 0) & (w0.sum(1) > 0)[:, None]  # times and units with something untreated to learn from
    w1 &= ok
    if not w1.any():
        raise Cannot("No treated period has an untreated unit beside it")
    left = np.where(seen, y - two_way(w0, y), 0.0)
    total = w1.sum()
    est = float(left[w1].sum() / total)
    # the number is a weighted sum of outcomes: 1 / total on treated cells, minus the two-way part on untreated ones
    rows = np.maximum(w0.sum(1), 1e-300)
    a = np.diag(w0.sum(0)) - w0.T @ (w0 / rows[:, None])
    r, c = w1.sum(1) / total, w1.sum(0) / total
    time = np.linalg.lstsq(a, c - (w0 / rows[:, None]).T @ r, rcond=None)[0]
    unit = (r - w0 @ time) / rows
    v = np.where(w1, 1 / total, -w0 * (unit[:, None] + time))
    by_cell = left.copy()
    for start in np.unique(g[g < NEVER]):
        m = g == start
        k = w1[m].sum(0)
        by_cell[m] = np.where(w1[m], left[m] - (left[m] * w1[m]).sum(0) / np.maximum(k, 1), left[m])
    psi_all, psi_cell = np.zeros(len(p.g)), np.zeros(len(p.g))
    psi_all[use] = (v * np.where(w1, left - est, left)).sum(1)
    psi_cell[use] = (v * by_cell).sum(1)
    return {"est": est, "gardner": psi_all, "borusyak": psi_cell}


def stacked(p: Panel) -> dict[str, Any]:
    """Cengiz and others (2019): each group of starters beside units untreated over the whole of the same window, joined by precision."""
    periods = p.y.shape[1]
    starts = p.starts[p.starts > 0]
    before, after = int(min(starts.min(), 5)), int(min(periods - starts.max(), 5))
    est, psi, weight = [], [], []
    for start in starts:
        window = p.y[:, start - before : start + after]
        full = np.isfinite(window).all(1)
        d = window[:, before:].mean(1) - window[:, :before].mean(1)
        mine, others = full & (p.g == start), full & (p.g >= start + after)
        m1, m0 = mine.sum(), others.sum()
        if m1 < 1 or m0 < 2:
            continue
        k = np.zeros(len(p.g))
        k[mine], k[others] = (d[mine] - d[mine].mean()) / m1, -(d[others] - d[others].mean()) / m0
        est.append(d[mine].mean() - d[others].mean())
        psi.append(k)
        weight.append(m1 * m0 / (m1 + m0))
    if not est:
        raise Cannot("No group of starters has units that stay untreated over the same window")
    w = np.array(weight) / sum(weight)
    return {"est": float(w @ est), "psi": w @ np.array(psi) * np.sqrt(len(p.g) / (len(p.g) - 1)), "before": before, "after": after}
