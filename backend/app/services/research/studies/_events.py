"""The working parts of the Events page: prices around dates, what was normal, and the tests on what was not."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from app.services.factor_lab.core.market import known_names
from app.services.shared.french import factor_returns
from app.services.shared.market import cut, price_grid
from app.services.shared.prices import normalize_symbol
from app.services.vol_lab.core import files

from .base import Cannot, Frame

MARKET = "SPY"
MODELS = (("market", "The market"), ("sector", "The market and its sector"), ("ff3", "Three factors"), ("ff4", "Three factors and momentum"), ("ff5", "Five factors"), ("ff6", "Five factors and momentum"), ("matched", "The ten firms that move most like it"), ("mean", "Its own average day"))
MODEL_WORDS = {"market": "the market explains", "sector": "the market and its sector explain", "ff3": "three factors explain", "ff4": "three factors and momentum explain", "ff5": "five factors explain", "ff6": "five factors and momentum explain", "matched": "ten similar firms explain", "mean": "its average day explains"}
FACTORS = {"ff3": ["Mkt-RF", "SMB", "HML"], "ff4": ["Mkt-RF", "SMB", "HML", "Mom"], "ff5": ["Mkt-RF", "SMB", "HML", "RMW", "CMA"], "ff6": ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom"]}
GAP = 10  # trading days left out between the quiet days and the path, so that early news does not count as normal
PATH = 20  # the path starts at least this long before the date, so every study learns from the same quiet days
MOST = 5000


@dataclass
class Prices:
    days: pd.DatetimeIndex
    names: list[str]
    ret: np.ndarray  # day by name
    more: dict[str, np.ndarray]

    def __post_init__(self) -> None:
        self.at = {n: i for i, n in enumerate(self.names)}
        known = known_names()
        self.sector = np.array([known[n][1] if n in known else "" for n in self.names], dtype=object)
        self.market = self.ret[:, self.at[MARKET]] if MARKET in self.at else np.nanmean(self.ret, axis=1)

    def day0(self, dates: pd.Series, late: bool = False) -> np.ndarray:
        """The row of the first day on which the market could answer. News from four in the afternoon on belongs to the next day."""
        d = pd.DatetimeIndex(pd.to_datetime(dates))
        after = late | (d.hour >= 16)
        return np.where(after, np.searchsorted(self.days, d.normalize(), side="right"), np.searchsorted(self.days, d.normalize()))


def prices(*fields: str) -> Prices:
    """Every name in the price file. Each field is opened as memory, so this takes well under a second."""
    g, names, begin, tables = cut(price_grid().names, fields=("Close", *fields))
    close = tables[0]
    ret = np.full_like(close, np.nan)
    ret[1:] = close[1:] / close[:-1] - 1
    return Prices(pd.DatetimeIndex(g.dates[begin : begin + len(close)]), names, ret, dict(zip(("Close", *fields), tables, strict=True)))


def read_events(f: Frame, ticker: str, date: str, *also: str) -> pd.DataFrame:
    """The reader's list, one row an event, with the columns asked for. `row` points back to the reader's data."""
    t = f.need(ticker, date)
    out = pd.DataFrame({"row": t.index, "ticker": t[ticker].map(normalize_symbol).to_numpy(), "asked": pd.to_datetime(t[date], errors="coerce").to_numpy()})
    if out["asked"].isna().all():
        raise Cannot(f"{f.label(date)} does not hold dates. Write them like 2024-03-15")
    for c in also:
        out[c] = f.df.loc[t.index, c].to_numpy()
    out = out.dropna(subset=["asked"]).drop_duplicates(["ticker", "asked"]).reset_index(drop=True)
    if len(out) > MOST:
        raise Cannot(f"{len(out):,} events is more than the {MOST:,} this takes at once. Keep a part of them, such as one decade")
    return out


@dataclass
class Moves:
    """What was not normal, one row an event. `ar` covers the days from `lo` to `hi` around the date."""

    ev: pd.DataFrame
    lo: int
    hi: int
    ar: np.ndarray
    raw: np.ndarray
    resid: np.ndarray  # quiet days, NaN where the name was not quoted
    sd: np.ndarray
    dof: np.ndarray
    xw: np.ndarray
    inv: np.ndarray
    left_out: pd.DataFrame
    model: str

    def part(self, a: int, b: int) -> slice:
        return slice(a - self.lo, b - self.lo + 1)

    def car(self, a: int, b: int) -> np.ndarray:
        return self.ar[:, self.part(a, b)].sum(1)

    def car_sd(self, a: int, b: int) -> np.ndarray:
        """The spread that a sum over these days has on quiet days, with the doubt in the fitted line."""
        x = self.xw[:, self.part(a, b)].sum(1)
        return self.sd * np.sqrt(b - a + 1 + np.einsum("ej,ejk,ek->e", x, self.inv, x))

    def scar(self, a: int, b: int) -> np.ndarray:
        return self.car(a, b) / self.car_sd(a, b)

    def take(self, keep: np.ndarray) -> Moves:
        arrays = {k: getattr(self, k)[keep] for k in ("ar", "raw", "resid", "sd", "dof", "xw", "inv")}
        return Moves(ev=self.ev[keep].reset_index(drop=True), lo=self.lo, hi=self.hi, left_out=self.left_out, model=self.model, **arrays)

    @property
    def dates(self) -> int:
        return int(self.ev["p"].nunique())


def _regressors(p: Prices, model: str, col: np.ndarray, rows: np.ndarray, quiet: int, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """What explains the return of each event's name on each of its days, a constant first, and the return to be explained."""
    one = np.ones((*rows.shape, 1))
    if model == "mean":
        return one, y
    if model in FACTORS:
        f = factor_returns().reindex(p.days)
        return np.concatenate([one, f[FACTORS[model]].to_numpy()[rows]], axis=2), y - f["RF"].to_numpy()[rows]
    if model == "market":
        return np.concatenate([one, p.market[rows][..., None]], axis=2), y
    other = np.full(rows.shape, np.nan)
    if model == "sector":
        for s in np.unique(p.sector[col]):
            if s:
                mine, its = np.flatnonzero(p.sector[col] == s), p.ret[:, p.sector == s]
                total, count = np.nansum(its, axis=1), np.isfinite(its).sum(1)
                own = np.isfinite(y[mine])
                other[mine] = (total[rows[mine]] - np.where(own, y[mine], 0)) / np.maximum(count[rows[mine]] - own, 1)
        return np.concatenate([one, p.market[rows][..., None], other[..., None]], axis=2), y
    for e, c in enumerate(col):  # matched: chosen on quiet days only
        pool = np.flatnonzero(p.sector == p.sector[c]) if p.sector[c] else np.arange(len(p.names))
        its = p.ret[np.ix_(rows[e], pool[pool != c])]
        its = its[:, np.isfinite(its).all(0)]
        ok = np.isfinite(y[e, :quiet])
        if its.shape[1] < 10 or ok.sum() < 30:
            continue
        a, b = its[:quiet][ok], y[e, :quiet][ok]
        a, b = a - a.mean(0), b - b.mean()
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.nan_to_num((a.T @ b) / np.sqrt((a * a).sum(0) * (b @ b)))
        other[e] = its[:, np.argsort(-r)[:10]].mean(1)
    return np.concatenate([one, other[..., None]], axis=2), y


def moves(p: Prices, ev: pd.DataFrame, lo: int, hi: int, model: str = "market", quiet: int = 250, late: bool = False) -> Moves:
    """Fit what is normal on the quiet days before each event and take it out of the days around it. Events that cannot be judged are listed with the reason."""
    ev = ev.copy()
    ev["p"] = p.day0(ev["asked"], late)
    ev["i"] = ev["ticker"].map(p.at)
    why = pd.Series("", index=ev.index)
    end = min(lo, -PATH) - GAP
    why[ev["i"].isna()] = "Not in our price file"
    why[(why == "") & (ev["p"] + end - quiet < 1)] = f"Fewer than {quiet} trading days of prices before the date"
    why[(why == "") & (ev["p"] + hi >= len(p.days))] = "The days after the date have not come yet, or are not in our prices"
    out = [ev[why != ""].assign(why=why[why != ""])]
    ev = ev[why == ""].copy()
    if ev.empty:
        raise Cannot(f"None of the events can be used. {_reasons(out[0])}")
    ev["i"] = ev["i"].astype(int)
    ev["date"] = p.days[ev["p"]]
    ev = ev.drop_duplicates(["i", "p"])
    rows = ev["p"].to_numpy()[:, None] + np.r_[np.arange(end - quiet, end), np.arange(lo, hi + 1)]
    col = ev["i"].to_numpy()
    raw = p.ret[rows, col[:, None]]
    x, y = _regressors(p, model, col, rows, quiet, raw)
    fine = np.isfinite(y) & np.isfinite(x).all(2)
    q = fine[:, :quiet]
    xq, yq = np.where(q[..., None], x[:, :quiet], 0.0), np.where(q, y[:, :quiet], 0.0)
    ok = (q.sum(1) >= max(0.6 * quiet, x.shape[2] + 20)) & fine[:, quiet:].all(1)
    if not ok.all():
        why = np.where(~fine[:, quiet:].all(1), "No price, or no value of the benchmark, on some of the days around the date", "Too few quiet days with a price")
        out.append(ev[~ok].assign(why=why[~ok]))
    if not ok.any():
        raise Cannot(f"None of the events can be used. {_reasons(pd.concat(out))}")
    ev, raw, x, y, xq, yq, q = ev[ok].reset_index(drop=True), raw[ok], x[ok], y[ok], xq[ok], yq[ok], q[ok]
    inv = np.linalg.pinv(np.swapaxes(xq, 1, 2) @ xq)
    b = (inv @ (np.swapaxes(xq, 1, 2) @ yq[..., None]))[..., 0]
    left = y - (x @ b[..., None])[..., 0]
    resid = np.where(q, left[:, :quiet], np.nan)
    dof = q.sum(1) - x.shape[2]
    sd = np.sqrt(np.nansum(resid**2, axis=1) / dof)
    flat = sd < 1e-9
    if flat.any():
        out.append(ev[flat].assign(why="Nothing is left once the benchmark is taken out"))
        if flat.all():
            raise Cannot("Nothing is left once the benchmark is taken out: the name is the benchmark itself, or its price never moved. For a fund such as SPY choose its own average day as what is normal")
    m = Moves(ev, lo, hi, left[:, quiet:], raw[:, quiet:], resid, sd, dof, x[:, quiet:], inv, pd.concat(out), model)
    return m.take(~flat) if flat.any() else m


def _reasons(t: pd.DataFrame) -> str:
    return " ".join(f"{w}: {n}." for w, n in t["why"].value_counts().items())


def shared(m: Moves, a: int, b: int) -> float:
    """The average link between two events that comes from sharing days: the correlation of their quiet days, for pairs whose windows overlap, by how much they overlap (Kolari and Pynnonen 2010; Kolari, Pape and Pynnonen 2018). Never below 0."""
    n, days = len(m.ev), b - a + 1
    if n < 2:
        return 0.0
    z = np.nan_to_num(m.resid - np.nanmean(m.resid, axis=1, keepdims=True))
    z /= np.sqrt((z**2).sum(1, keepdims=True))
    when, group = np.unique(m.ev["p"].to_numpy(), return_inverse=True)
    sums = np.zeros((len(when), z.shape[1]))
    np.add.at(sums, group, z)
    total = ((sums**2).sum() - n) / 2  # the sum over all pairs of one day is the square of their sum, less each with itself
    for d in range(1, days):
        j = np.searchsorted(when, when + d)
        k = np.flatnonzero((j < len(when)) & (when[np.minimum(j, len(when) - 1)] == when + d))
        total += (days - d) / days * float((sums[k, d:] * sums[j[k], :-d]).sum())
    return float(np.clip(total / (n * (n - 1) / 2), 0, 0.99))


def widen(m: Moves, a: int, b: int) -> float:
    """How much wider the error bar must be because events share days."""
    r, n = shared(m, a, b), len(m.ev)
    return float(np.sqrt((1 + (n - 1) * r) / (1 - r)))


def two(t: float, df: float | None = None) -> float:
    return float(2 * (stats.t.sf(abs(t), df) if df else stats.norm.sf(abs(t))))


def wild(x: np.ndarray, group: np.ndarray, draws: int = 1999, seed: int = 1) -> tuple[float, float]:
    """Is the mean 0? The signs of whole groups are flipped at random (Cameron, Gelbach and Miller 2008). Every way is tried when there are 10 groups or fewer."""
    _, g = np.unique(group, return_inverse=True)
    total, count, n = np.bincount(g, x), np.bincount(g), len(x)
    k = len(total)
    flips = 1 - 2 * ((np.arange(2**k)[:, None] >> np.arange(k)) & 1) if k <= 10 else np.random.default_rng(seed).choice([-1.0, 1.0], (draws, k))

    def t(s: np.ndarray) -> np.ndarray:
        mean = s.sum(-1) / n
        return mean * n / np.sqrt(((s - count * mean[..., None]) ** 2).sum(-1))

    real, fake = float(t(total)), np.abs(t(flips * total))
    hits = (fake >= abs(real) * (1 - 1e-12)).sum()
    return real, float(hits / len(flips) if k <= 10 else (1 + hits) / (1 + draws))


def lead(m: Moves, a: int, b: int) -> dict[str, float]:
    """The average move, its range and the test that allows both for wilder days around events and for shared days."""
    n = len(m.ev)
    if n < 2:
        raise Cannot("Only one event can be used, and an average needs two or more. For one firm and one date use the first study on this page")
    car, scar, wide = m.car(a, b), m.scar(a, b), widen(m, a, b)
    se = car.std(ddof=1) / np.sqrt(n) * wide
    t = scar.mean() / (scar.std(ddof=1) / np.sqrt(n)) / wide
    half = stats.t.ppf(0.975, n - 1) * se
    return {"mean": float(car.mean()), "se": float(se), "lo": float(car.mean() - half), "hi": float(car.mean() + half), "t": float(t), "p": two(t, n - 1), "n": n, "wide": wide}


def all_tests(m: Moves, a: int, b: int) -> list[dict[str, Any]]:
    """Ten tests of "the average move is zero", each with when to trust it."""
    n, days, quiet = len(m.ev), b - a + 1, m.resid.shape[1]
    car, scar = m.car(a, b), m.scar(a, b)
    many, wide = m.dates, widen(m, a, b)
    bmp = scar.mean() / (scar.std(ddof=1) / np.sqrt(n))
    noisy = float(scar.std(ddof=1))
    clash = wide > 1.1
    up = int((car > 0).sum())
    sums = np.lib.stride_tricks.sliding_window_view(m.resid, days, axis=1).sum(-1)
    usual = float(np.nanmean(np.where(np.isfinite(sums), sums > 0, np.nan)))
    window = m.ar[:, m.part(a, b)]
    rank = stats.rankdata(np.hstack([m.resid, window]), axis=1, nan_policy="omit")
    k = np.nanmean(rank / (np.isfinite(rank).sum(1, keepdims=True) + 1) - 0.5, axis=0)
    corrado = k[quiet:].mean() * np.sqrt(days) / np.sqrt((k**2).mean())
    u = stats.rankdata(np.hstack([m.resid / m.sd[:, None], (scar / noisy)[:, None]]), axis=1, nan_policy="omit")
    here = np.isfinite(u)
    u = np.nanmean(u / (here.sum(1, keepdims=True) + 1) - 0.5, axis=0)
    z = u[-1] / np.sqrt((here.mean(0) * u**2).mean())
    long = len(u)
    grank = z * np.sqrt((long - 2) / max(long - 1 - z**2, 1e-9))
    rows = [
        {"test": "Plain t", "stat": car.mean() / (car.std(ddof=1) / np.sqrt(n)), "df": n - 1, "trust": not clash, "why": "Ignores shared days" if clash else "Fine here: the events do not share days"},
        {"test": "Patell (1976)", "stat": scar.sum() / np.sqrt((m.dof / (m.dof - 2)).sum()), "df": None, "trust": not clash and noisy < 1.1, "why": "Ignores shared days" if clash else f"Assumes event days are as calm as quiet days. Here they are {noisy:.1f} times as wild" if noisy >= 1.1 else "Fine here: event days are as calm as quiet days"},
        {"test": "Boehmer, Musumeci and Poulsen (1991)", "stat": bmp, "df": n - 1, "trust": not clash, "why": "Ignores shared days" if clash else "Allows for wilder days around events"},
        {"test": "Kolari and Pynnonen (2010)", "stat": bmp / wide, "df": n - 1, "trust": n >= 10, "why": "Allows for wilder days and for shared days" if n >= 10 else "The best of these for few events, but fewer than 10 is thin"},
        {"test": "Generalised rank (Kolari and Pynnonen 2011)", "stat": grank, "df": long - 2, "trust": True, "why": "Uses ranks, so one wild event cannot make it. Allows for shared days. A little eager: 6 to 7 false alarms in 100 in our checks"},
        {"test": "Rank (Corrado 1989)", "stat": corrado, "df": None, "trust": days == 1, "why": "Good for a single day" if days == 1 else "Loses its way over more than one day"},
        {"test": "Generalised sign (Cowan 1992)", "stat": (up - n * usual) / np.sqrt(n * usual * (1 - usual)), "df": None, "trust": not clash, "why": "Ignores shared days" if clash else f"Counts rises against the usual {usual:.0%}"},
    ]
    for r in rows:
        r["p"] = two(r["stat"], r.pop("df"))
    rows.append({"test": "Sign", "stat": up / n, "p": float(stats.binomtest(up, n).pvalue), "trust": False, "why": f"Expects half to rise, but on quiet days {usual:.0%} do" + (", and ignores shared days" if clash else "")})
    by, p = wild(scar, m.ev["p"].to_numpy()) if many >= 6 else (None, None)
    rows.append({"test": "Wild bootstrap by date", "stat": by, "p": p, "trust": many >= 6, "why": "Flips the sign of whole dates, so shared days are allowed for" if many >= 6 else f"Needs 6 or more dates, here there {'is' if many == 1 else 'are'} {many}"})
    for r in rows:
        r["trust"] = "yes" if r["trust"] else "no"
    return rows


def by_date(x: np.ndarray, p: np.ndarray) -> dict[str, float]:
    """A mean with its range when events of one date count as one proof."""
    _, g = np.unique(p, return_inverse=True)
    n, k, mean = len(x), g.max() + 1, x.mean()
    if k < 5:  # too few dates to learn the spread between them, so firms are used and the page says so
        se, df = x.std(ddof=1) / np.sqrt(n), n - 1
    else:
        se, df = np.sqrt((np.bincount(g, x - mean) ** 2).sum() * k / (k - 1)) / n, k - 1
    half = stats.t.ppf(0.975, df) * se
    return {"mean": float(mean), "lo": float(mean - half), "hi": float(mean + half), "t": float(mean / se), "p": two(mean / se, df), "df": int(df)}


def reports() -> pd.DataFrame:
    """When companies published their results, from SEC filings, where the file is here."""
    if not files.path("earnings").exists():
        return pd.DataFrame({"ticker": [], "asked": pd.to_datetime([])})
    return files.table("earnings").rename(columns={"at": "asked"})


def due(kind: str) -> pd.DataFrame:
    """Days of rate decisions (fed), inflation, jobs or output figures."""
    if not files.path("events").exists():
        raise Cannot("The dates of rate decisions and figures are not on this computer")
    t = files.table("events")
    return t[t["kind"] == kind]
