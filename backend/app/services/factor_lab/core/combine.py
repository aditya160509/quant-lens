"""Factors put together: a mix that never changes, ways to change it, and what each way brought beyond the first. Weights set at a month's end use only what was known then."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from app.services.portfolio_v2.core.construction import risk_parity

from . import build as B
from . import library, market, published, record
from .statements import Statements, ranks, source

FIXED = {"equal": "Equal", "swings": "Equal swings", "risk": "Equal risk", "least": "Least risk", "typed": "Yours"}
RULES = {"momentum": "Momentum of factors", "cheap": "Cheapness", "swings": "Swings", "season": "Season", "economy": "Growth and inflation", "all": "All together"}
WARM = 36  # months before the first weights


def twin_of(key: str) -> str | None:
    """The factor built here that stands beside a published one, or the key itself."""
    if key in library.ALL:
        return key
    return next((k for k, f in library.ALL.items() if f.twin[0] and f"{f.twin[0]}:{f.twin[1]}" == key), None)


@dataclass(frozen=True)
class Panel:
    keys: list[str]
    names: list[str]
    r: pd.DataFrame  # by day, or by month where one is published so
    per_year: int
    ends: np.ndarray  # places of the last row of each whole month


def panel(keys: list[str], since: int = 0) -> Panel:
    cols, slow = {}, False
    for k in keys:
        if k in library.ALL:
            b = B.one(k, B.Recipe())
            cols[k] = pd.Series(b.side(net=True), b.dates)
        else:
            s = published.series(k)
            cols[k], slow = pd.Series(s.r, s.dates), slow or s.per_year == 12
    if slow:
        cols = {k: v if k not in library.ALL and published.series(k).per_year == 12 else record.monthly(v.to_numpy(), v.index) for k, v in cols.items()}
    r = pd.concat(cols, axis=1, sort=True).dropna()
    if since:
        r = r[r.index.year >= since]
    if len(r) < (60 if slow else 60 * 21):
        raise ValueError("These factors have fewer than five years in common")
    month = r.index.to_period("M")
    ends = np.arange(len(r)) if slow else np.flatnonzero(month[1:] != month[:-1])
    names = [library.ALL[k].name if k in library.ALL else published.series(k).name for k in keys]
    return Panel(keys, names, r, 12 if slow else 252, ends)


def fixed(p: Panel, how: str, typed: np.ndarray | None = None, months: int = 60) -> np.ndarray:
    """Weights at each month's end, sizes adding up to one. Equal and typed ones never change; the others follow the links of the past months only, so they change slowly."""
    x, n, at = p.r.to_numpy(), len(p.keys), p.ends
    if how == "typed":
        w = np.asarray(typed, float)
        if len(w) != n or not np.abs(w).sum():
            raise ValueError("Give each factor a weight")
        return np.tile(w / np.abs(w).sum(), (len(at), 1))
    out = np.full((len(at), n), 1 / n)
    if how == "equal":
        return out
    window = months * (p.per_year // 12)
    for a, e in enumerate(at):
        if a < WARM:
            continue
        past = x[max(e + 1 - window, 0) : e + 1]
        cov = np.cov(past.T) + np.eye(n) * 1e-12
        if how == "swings":
            w = 1 / np.sqrt(np.diag(cov))
        elif how == "risk":
            w = risk_parity(cov)
        else:
            shrunk = 0.8 * cov + 0.2 * np.diag(np.diag(cov))
            w = np.maximum(np.linalg.solve(shrunk, np.ones(n)), 0)
        out[a] = w / w.sum()
    out[: WARM] = out[min(WARM, len(out) - 1)]
    return out


def _known(s: pd.Series, code: str) -> pd.Series:
    """The day each month's figure came out, from the archive where it reaches, else six weeks after the month's end."""
    path, usual = market.FILES / "releases.parquet", pd.Series(s.index + pd.Timedelta(days=45), s.index)
    if not path.exists():
        return usual
    t = pd.read_parquet(path)
    t = t[t["series"].eq(code)]
    return pd.Series(t["known"].to_numpy(), t["month"] + pd.offsets.MonthEnd(0)).reindex(s.index).fillna(usual)


def corners(index: pd.DatetimeIndex) -> pd.Series | None:
    """Whether growth and prices were speeding up, 0 to 3, as told by figures that were out before each month or day began. Uses today's figures, which were corrected since."""
    t = published.table("macro")
    if t is None:
        return None
    t = t.rename(columns=str.lower)
    made, price = (t[k].dropna().resample("ME").last() for k in ("indpro", "cpiaucsl"))
    g, i = made.pct_change(12), price.pct_change(12)
    s = pd.concat([(g > g.shift(6)).where(g.shift(6).notna()), (i > i.shift(6)).where(i.shift(6).notna())], axis=1).dropna().astype(int)
    code = s.iloc[:, 0] * 2 + s.iloc[:, 1]
    out = pd.concat([_known(code, "indpro"), _known(code, "cpiaucsl")], axis=1).max(axis=1)
    told = pd.Series(code.to_numpy(float), out.to_numpy()).sort_index()
    told = told[~told.index.duplicated(keep="last")]
    monthly = len(index) > 1 and (index[1:] - index[:-1]).days.to_numpy().mean() > 20
    begins = index.to_period("M").to_timestamp() if monthly else index
    at = told.index.searchsorted(begins, side="left") - 1  # out before it began
    return pd.Series(np.where(at >= 0, told.to_numpy()[np.maximum(at, 0)], np.nan), index)


CORNERS = {2: "Growth up, prices calm", 3: "Growth up, prices up", 0: "Growth down, prices calm", 1: "Growth down, prices up"}


@lru_cache(maxsize=4)
def _cheap(version: tuple, days: bytes) -> tuple[np.ndarray, np.ndarray]:
    m, at = market.market(), np.frombuffer(days, np.int64)
    with np.errstate(all="ignore"):
        x = np.asarray(library.ALL["cheap"].make(None, Statements(m, at)), float)
    inside = np.full_like(x, np.nan)
    for g in range(len(m.sector_names)):
        inside[:, m.sectors == g] = ranks(x[:, m.sectors == g])
    return ranks(x), inside


def cheap(at: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each name's place on the four value measures on some days, among all names and inside its sector. Kept, since most factors change on the same days."""
    at = np.asarray(at, np.int64)
    every = B.changes(market.market().dates, "month").astype(np.int64)  # months once for all factors, which begin at different ones
    if np.isin(at, every).all():
        among, inside = _cheap(market.version(), every.tobytes())
        rows = np.searchsorted(every, at)
        return among[rows], inside[rows]
    return _cheap(market.version(), at.tobytes())


def dearness(key: str) -> pd.Series | None:
    """How dear what a factor buys is against what it sells: the gap in average place on the four value measures, at each change. Above zero is dear. None where no figures are here."""
    k = twin_of(key)
    if k is None or source() is None:
        return None
    b, m = B.one(k, B.Recipe()), market.market()
    at = b.starts + len(m.dates) - len(b.dates) - b.recipe.delay
    s = pd.Series(-cheaper(cheap(at)[0], b), m.dates[at]).dropna()
    return s if len(s) >= 36 else None


def tilts(p: Panel, rule: str) -> tuple[np.ndarray, list[str]]:
    """How much of each factor to hold at each month's end against the usual amount, 0 to 2, and what could not be judged."""
    x, at, y = p.r.to_numpy(), p.ends, p.per_year
    n, out, gaps = len(p.keys), np.ones((len(p.ends), len(p.keys))), []
    total, square = np.vstack([np.zeros(n), np.cumsum(x, 0)]), np.vstack([np.zeros(n), np.cumsum(x**2, 0)])
    if rule == "all":
        parts = []
        for k in ("momentum", "cheap", "swings", "season", "economy"):
            t, lost = tilts(p, k)
            if len(lost) < n:
                parts.append(t)
            gaps += lost if len(lost) == n else []
        return np.mean(parts, 0), []
    if rule == "momentum":  # the past year against its own swing (Ehsani and Linnainmaa 2022)
        for a, e in enumerate(at):
            if e + 1 >= y:
                mean = (total[e + 1] - total[e + 1 - y]) / y
                sd = np.sqrt(np.maximum((square[e + 1] - square[e + 1 - y]) / y - mean**2, 1e-16))
                out[a] = 1 + np.clip(mean / sd * np.sqrt(y), -1, 1)
    elif rule == "swings":  # usual swing over the last one (Moreira and Muir 2017)
        near = y // 4
        sd = np.array([np.sqrt((square[e + 1] - square[max(e + 1 - near, 0)]) / near) if e + 1 >= near else np.full(n, np.nan) for e in at])
        for a in range(len(at)):
            past = sd[: a + 1]
            if np.isfinite(past).all(1).sum() >= 24:
                out[a] = np.clip(np.nanmedian(past, 0) / np.maximum(sd[a], 1e-9), 0, 2)
    elif rule in ("season", "economy"):
        months = pd.DataFrame(np.array([total[e + 1] - total[(at[a - 1] + 1) if a else 0] for a, e in enumerate(at)]), p.r.index[at])
        if rule == "season":
            kind, coming = months.index.month.to_numpy(), (months.index + pd.offsets.MonthEnd(1)).month.to_numpy()
        else:
            code = corners(months.index)
            if code is None:
                return out, [f"The economic series are not on this computer. {published.HOW}"] * n
            kind = np.r_[np.nan, code.to_numpy()[:-1]]  # what a month belongs to was known when it began
            coming = code.to_numpy()
        v = months.to_numpy()
        for a in range(len(at)):
            its = kind[: a + 1] == coming[a]
            if its.sum() < 10 or a < WARM:
                continue
            past = v[: a + 1]
            se = past.std(0) / np.sqrt(its.sum())
            out[a] = 1 + np.clip((past[its].mean(0) - past.mean(0)) / np.maximum(se, 1e-9) / 2, -1, 1)
    elif rule == "cheap":
        for j, k in enumerate(p.keys):
            s = dearness(k)
            if s is None:
                gaps.append(p.names[j])
                continue
            z = (s - s.expanding(24).mean()) / s.expanding(24).std()
            got = z.reindex(p.r.index[at], method="ffill", limit=None).to_numpy()
            out[:, j] = 1 - np.clip(np.nan_to_num(got) / 2, -1, 1)
    else:
        raise ValueError(f"A way to time is one of {', '.join(RULES)}")
    return out, gaps


def cheaper(place: np.ndarray, b: B.Built) -> np.ndarray:
    """How much cheaper what a factor buys is than what it sells at each change, in average place. None with fewer than ten names a side."""
    g, ok, y = b.group[: len(place)], np.isfinite(place), np.nan_to_num(place)
    top, low = ok & (g == b.recipe.groups - 1), ok & (g == 0)
    n, q = top.sum(1), low.sum(1)
    return np.where((n >= 10) & (q >= 10), (y * top).sum(1) / np.maximum(n, 1) - (y * low).sum(1) / np.maximum(q, 1), np.nan)


@dataclass(frozen=True)
class Run:
    dates: pd.DatetimeIndex
    r: np.ndarray  # after costs
    gross: np.ndarray
    w: np.ndarray  # by row
    traded: float  # a year, both sides of each factor


def run(p: Panel, w: np.ndarray, late: int = 1, cost: float = 0.0005, begin: int = WARM) -> Run:
    """Weights set at each month's end and traded `late` rows after the first close at which they can be, held until the next. Each factor is a dollar bought and a dollar sold, so changing it trades twice."""
    x = p.r.to_numpy()
    wait = late if p.per_year == 252 else 0
    held = np.zeros_like(x)
    paid = np.zeros(len(x))
    at = np.minimum(p.ends + 1 + wait, len(x))
    was = w[begin]
    for a in range(begin, len(at)):
        end = at[a + 1] if a + 1 < len(at) else len(x)
        if at[a] < len(x):
            held[at[a] : end] = w[a]
            paid[at[a]] = 2 * np.abs(w[a] - was).sum() * cost
            was = w[a]
    first = at[begin]
    gross = (held * x).sum(1)[first:]
    years = len(gross) / p.per_year
    return Run(p.r.index[first:], gross - paid[first:], gross, held[first:], float(2 * np.abs(np.diff(w[begin:], axis=0)).sum() / years))


def same_risk(p: Panel, w: np.ndarray, base: np.ndarray, months: int = 36) -> np.ndarray:
    """Weights scaled so that, by the links of the past months, they swing as much as the fixed mix."""
    x, out = p.r.to_numpy(), w.copy()
    window = months * (p.per_year // 12)
    for a, e in enumerate(p.ends):
        past = x[max(e + 1 - window, 0) : e + 1]
        if len(past) < p.per_year:
            continue
        mine, theirs = (past @ w[a]).std(), (past @ base[a]).std()
        out[a] = w[a] * min(theirs / mine, 3) if mine > 1e-12 else base[a]
    return out


def by_luck(leads: np.ndarray, draws: int = 2000, block: float = 12, seed: int = 9) -> tuple[np.ndarray, np.ndarray]:
    """The chance of each lead when none is real: alone, and allowing for the best of so many having been picked (White 2000). Months are drawn in blocks."""
    t, k = leads.shape
    rng = np.random.default_rng(seed)
    mean, sd = leads.mean(0), leads.std(0) + 1e-15
    best, alone = np.zeros(draws), np.zeros(k)
    for q in range(draws):
        new = rng.random(t) < 1 / block
        start = rng.integers(0, t, t)
        at = np.zeros(t, int)
        run_ = np.maximum.accumulate(np.where(new | (np.arange(t) == 0), np.arange(t), 0))
        at = (start[run_] + np.arange(t) - run_) % t
        z = (leads[at].mean(0) - mean) / sd
        alone += z >= mean / sd
        best[q] = z.max()
    return alone / draws, np.array([(best >= m).mean() for m in mean / sd])


def cost_of(size: np.ndarray, traded: np.ndarray, swing: np.ndarray, push: float = 1.0) -> np.ndarray:
    """Share of a trade lost, by the formula Kyle and Obizhaeva (Econometrica 2016) fitted to 400,000 large orders: a spread that narrows, and an impact that deepens, with the third root of a day's dollars times its swing. For a share that trades 40 million dollars a day and swings 2%: 8.21 bps, and 2.50 bps for each hundredth of a day's volume. `push` strengthens the impact."""
    with np.errstate(invalid="ignore", divide="ignore"):
        busy = np.cbrt(traded * swing / 0.8e6)
        lost = swing / 0.02 * (8.21e-4 / busy + push * 2.50e-4 * busy * size / (0.01 * traded))
    return np.where(np.isfinite(lost), np.minimum(lost, 0.5), 0.05)  # one whose trading is not known is dear to trade


@dataclass(frozen=True)
class Room:
    money: np.ndarray
    net: np.ndarray  # return a year on each amount
    gross: float
    out: np.ndarray  # days to sell nine tenths
    most: float | None  # the amount at which nothing is left
    best: float  # the amount that earns the most dollars


def room(got, amounts: np.ndarray, part: float = 0.1, push: float = 1.0) -> Room:
    """How a factor's return shrinks as more money follows it, counted on each dollar bought and sold. Getting out takes as many days as it needs to stay under `part` of a day's volume."""
    from .scores import SD, Scores
    from .statements import ranks as places

    m, b = market.market(), got.books[0]
    at = b.starts + len(m.dates) - len(b.dates)
    x = np.where(b.group[: len(at)] >= 0, got.score[np.searchsorted(got.at, at - b.recipe.delay)], np.nan)
    g, k = b.group[: len(at)], b.recipe.groups - 1
    w = B.weigh(g, np.nan_to_num(places(x), nan=0.5), m.traded[at - b.recipe.delay], b.recipe, x) * np.where(g == k, 1.0, np.where(g == 0, -1.0, 0.0))
    s = Scores(m, at - b.recipe.delay)
    with np.errstate(all="ignore"):
        swing, day = s.window(63, SD), np.asarray(m.traded[at - b.recipe.delay], float)
        made = np.asarray(m.level)[np.r_[at[1:], len(m.dates) - 1]] / np.asarray(m.level)[at] - 1
    drift = np.where(np.isfinite(made), w * (1 + made), w)
    trade = np.abs(np.diff(np.vstack([np.zeros(w.shape[1]), w]), axis=0) - np.vstack([np.zeros(w.shape[1]), (drift - w)[:-1]]))
    years = len(b.dates) / 252
    gross = float(b.side().mean() * 252)
    net, out = [], []
    last = len(at) - 1
    for a in amounts:
        size = trade * a
        lost = cost_of(size, day, swing, push)
        net.append(gross - float((trade * lost)[1:].sum() / years))
        hold = np.abs(w[last]) * a
        need = np.where(day[last] > 0, hold / (part * np.where(day[last] > 0, day[last], 1)), np.inf)
        its = hold > 0
        order = np.argsort(need[its])
        out.append(float(need[its][order][np.searchsorted(np.cumsum(hold[its][order]) / hold[its].sum(), 0.9)]) if its.any() else 0.0)
    net_ = np.array(net)
    gone = np.flatnonzero(net_ <= 0)
    most = None
    if gross > 0 and len(gone):
        i = gone[0]
        most = 0.0 if i == 0 else float(np.exp(np.interp(0, [-net_[i - 1], -net_[i]], np.log([amounts[i - 1], amounts[i]]))))
    return Room(amounts, net_, gross, np.array(out), most, float(amounts[int(np.argmax(net_ * amounts))]))
