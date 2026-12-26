"""What the published signals say: where one stands among them, what each leaves of it, whether a mix of all gets better with it, and what became of them after their papers."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from app.services.factor_lab.core import build as B
from app.services.factor_lab.core import library, published, record
from app.services.factor_lab.pages.shelf import _months

from ._series import long_run, usual_lags
from ._signals import mean

TWINS = {"french:Mom": "ret_12_1", "french:LT_Rev": "ret_60_12", "french:SMB": "market_equity", "french:HML": "be_me", "french:RMW": "ope_be", "french:CMA": "at_gr1"}  # the same idea in Global Factor Data, which also holds India


def twin(key: str) -> str | None:
    """The column of Global Factor Data that stands for one of our signals."""
    group, column = library.ALL[key].twin if key in library.ALL else ("", "")
    return (column if group == "jkp_usa" else TWINS.get(f"{group}:{column}")) or None


def everyone(index: pd.DatetimeIndex | None = None) -> pd.DataFrame:
    """Every published factor of the US by month, those of the market left out."""
    t = _months(published.version(), "usa").drop(columns="french:Mkt-RF", errors="ignore")
    return t if index is None else t.reindex(index)


def sharpe(r: np.ndarray) -> float:
    r = r[np.isfinite(r)]
    return float(r.mean() / r.std(ddof=1) * 12**0.5) if len(r) > 11 and r.std() > 0 else np.nan


def place(y: pd.Series, t: pd.DataFrame, x: np.ndarray) -> list[dict[str, Any]]:
    """The signal as a mark on the spread of all published ones, over the same months."""
    def figures(v: np.ndarray) -> tuple[float, float, float, float]:
        whole, left = mean(v), mean(v, x)
        return whole["mean"], sharpe(v), left["mean"], left["t"]

    mine, theirs = figures(y.to_numpy()), np.array([figures(v) for v in t.to_numpy().T])
    names = ("Return a month (%)", "Sharpe ratio, a year", "Left after six factors (%)", "t of what is left")
    return [{"what": n, "mine": m, "low": float(np.nanquantile(v, 0.1)), "mid": float(np.nanmedian(v)), "high": float(np.nanquantile(v, 0.9)), "above": float(np.nanmean(v < m))} for n, m, v in zip(names, mine, theirs.T, strict=True)]


def one_by_one(y: pd.Series, t: pd.DataFrame) -> list[dict[str, Any]]:
    """What is left of the signal after each published factor alone."""
    out = []
    for k in t:
        q, s = mean(y.to_numpy(), t[[k]].to_numpy()), published.series(k)
        if np.isfinite(q["t"]):
            out.append({"key": k, "what": s.name, "theme": s.theme, "link": float(y.corr(t[k])), "mean": q["mean"], "t": q["t"], "p": q["p"]})
    return sorted(out, key=lambda q: abs(q["t"]))


def better(a: np.ndarray, b: np.ndarray) -> float:
    """p that two Sharpe ratios of the same months differ, with memory allowed for (Ledoit and Wolf 2008)."""
    pull = 0.0
    for r, sign in ((a, 1), (b, -1)):
        z = (r - r.mean()) / r.std()
        pull = pull + sign * (z - r.mean() / r.std() / 2 * (z**2 - 1))
    d = a.mean() / a.std() - b.mean() / b.std()
    se = (long_run(pull, usual_lags(len(a))) / len(a)) ** 0.5
    return float(2 * stats.t.sf(abs(d) / se, len(a) - 1)) if se > 0 else np.nan


def _weigh(r: np.ndarray, how: str) -> np.ndarray:
    sd, k = r.std(0, ddof=1), r.shape[1]
    if how == "equal":
        return np.ones(k)
    if how == "calm":
        return 1 / sd
    c = np.cov(r.T)
    c = 0.5 * c + 0.5 * np.diag(np.diag(c))  # half way to no links at all, since links learned from the past are rough
    if how == "least":
        return np.linalg.solve(c, np.ones(k))
    m = r.mean(0) / sd
    return np.linalg.solve(c, (0.5 * m + 0.5 * m.mean()) * sd)


MIXES = (("equal", "All alike"), ("calm", "Less of the wild ones"), ("least", "The calmest mix"), ("best", "The best mix of the past, pulled to the middle"))


def mixed(y: pd.Series, t: pd.DataFrame, first: int = 60) -> list[dict[str, Any]] | None:
    """Mixes of the kinds of published signals with and without this one. Weights are set each January from earlier months only, so every month counted is one the mix had not seen."""
    kinds = {}
    for k in t:
        if k.startswith("jkp_usa:"):
            kinds.setdefault(published.series(k).theme, []).append(k)
    r = pd.DataFrame({n: t[c].mean(axis=1) for n, c in kinds.items()}).assign(own=y).dropna()
    if len(r) < first + 36 or r.shape[1] < 5:
        return None
    v, out = r.to_numpy(), []
    v = v / v[:first].std(0)  # each as wild as the others in the first years, so that "all alike" means something
    starts = [i for i in range(first, len(v)) if i == first or r.index[i].month == 1]
    for how, name in MIXES:
        path = np.full((len(v), 2), np.nan)
        for i, j in zip(starts, [*starts[1:], len(v)], strict=True):
            for c, x in enumerate((v[:, :-1], v)):
                w = _weigh(x[:i], how)
                path[i:j, c] = x[i:j] @ w / np.abs(w).sum()
        a, b = path[first:, 1], path[first:, 0]
        out.append({"what": name, "without": sharpe(b), "with": sharpe(a), "gain": sharpe(a) - sharpe(b), "p": better(a, b), "n": len(a), "kinds": r.shape[1] - 1})
    return out


def agrees(link: float, apart: float) -> str:
    """Whether ours is the published one: it has to move alike and to pay alike."""
    if link < 0.8:
        return "Partly" if link >= 0.5 else "Does not match"
    return "Matches" if abs(apart) < 2 else f"Moves alike, pays {'more' if apart > 0 else 'less'}"


def abroad(key: str, mine: pd.Series) -> dict[str, Any] | None:
    """The published version of one of our signals: in its paper's years, after it, over our months, and in India."""
    column, f = twin(key), library.ALL.get(key)
    us = published.table("jkp_usa")
    if not column or us is None or column not in us:
        return None
    v, india = us[column].dropna(), published.table("jkp_ind")
    year = v.index.year
    same = pd.concat([mine, v], axis=1).dropna()
    parts = [(f"US, {f.sample[0]} to {f.sample[1]}, the paper's years", v[(year >= f.sample[0]) & (year <= f.sample[1])]), (f"US, after {f.year}, published", v[year > f.year]), (f"US, our months ({same.index[0]:%Y-%m} to {same.index[-1]:%Y-%m})" if len(same) else "US, our months", same.iloc[:, 1])]
    if india is not None and column in india:
        parts.append(("India, all years in the file", india[column].dropna()))
    rows = [{"what": n, **mean(q.to_numpy())} for n, q in parts if len(q) >= 36]
    return {"rows": rows, "link": float(same.corr().iloc[0, 1]) if len(same) > 35 else np.nan, "ours": mean(same.iloc[:, 0].to_numpy()) if len(same) > 35 else None, "apart": mean(same.iloc[:, 0].to_numpy() - same.iloc[:, 1].to_numpy())["t"] if len(same) > 35 else np.nan, "name": published.series(f"jkp_usa:{column}").name}


def after_papers() -> pd.DataFrame:
    """Every factor of Global Factor Data in its paper's years, between them and publication, and after."""
    t = published.table("jkp_usa")
    out = []
    for k in t:
        s, v = published.series(f"jkp_usa:{k}"), t[k].dropna()
        year = v.index.year
        parts = [v[(year >= s.sample[0]) & (year <= s.sample[1])], v[(year > s.sample[1]) & (year <= s.year)], v[year > s.year]]
        got = [mean(p.to_numpy()) for p in parts]
        out.append({"key": k, "what": s.name, "theme": s.theme, "paper": published.short(s.paper, s.year), "year": s.year, "first": s.sample[0], "last": s.sample[1], "then": got[0]["mean"], "t": got[0]["t"], "between": got[1]["mean"], "since": got[2]["mean"], "t2": got[2]["t"]})
    return pd.DataFrame(out)


def ours_and_theirs() -> list[dict[str, Any]]:
    """Every signal we build beside its published version, over the months both have."""
    built, theirs, out = B.build(list(library.ALL), B.Recipe()), published.table("jkp_usa"), []
    for k, b in built.items():
        column, f = twin(k), library.ALL[k]
        if not column or column not in theirs:
            continue
        t = pd.concat([record.monthly(b.side(), b.dates).iloc[1:-1], theirs[column]], axis=1).dropna()
        if len(t) < 36:
            continue
        link, us, them = float(t.corr().iloc[0, 1]), mean(t.iloc[:, 0].to_numpy()), mean(t.iloc[:, 1].to_numpy())
        out.append({"what": f.name, "paper": published.short(f.paper, f.year), "link": link, "ours": us["mean"], "t": us["t"], "theirs": them["mean"], "t2": them["t"], "n": us["n"], "verdict": agrees(link, mean(t.iloc[:, 0].to_numpy() - t.iloc[:, 1].to_numpy())["t"])})
    return sorted(out, key=lambda q: -q["link"])
