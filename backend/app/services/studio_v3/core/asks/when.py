"""When it made money, and how sure any of its statistics is."""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from numba import njit
from scipy import stats as st

from .. import data, edge, formula
from .. import engine as E
from ..backtest import CRISES, Refusal
from ..options import Answer, Opt

if TYPE_CHECKING:
    from ..suite import Case

MORE_CRISES = [
    ("Asia and Russia", "1998-07-17", "1998-10-08"), ("September 2001", "2001-09-10", "2001-10-10"), ("Quant crash", "2007-08-01", "2007-08-31"), ("Lehman", "2008-09-12", "2008-11-20"), ("Flash crash", "2010-04-23", "2010-07-02"), ("Fukushima", "2011-03-10", "2011-03-31"), ("US downgrade", "2011-07-22", "2011-08-19"),
    ("Taper tantrum", "2013-05-21", "2013-06-24"), ("Volmageddon", "2018-01-26", "2018-02-08"), ("Repo squeeze", "2019-09-13", "2019-10-15"), ("Covid rebound", "2020-03-23", "2020-08-18"), ("Meme squeeze", "2021-01-13", "2021-02-12"), ("Growth sell-off", "2021-11-19", "2022-06-16"), ("Regional banks", "2023-03-06", "2023-03-31"),
    ("Autumn 2023", "2023-07-31", "2023-10-27"), ("Yen unwind", "2024-07-16", "2024-08-07"),
]


def periods(c: Case, o: dict, _result) -> Answer:
    """Named stretches the run lived through, and the reader's own, beside the benchmark."""
    own = []
    for text in filter(None, (x.strip() for x in str(o["mine"]).split(";"))):
        found = re.fullmatch(r"(.*?)\s*(\d{4}-\d{2}-\d{2})\s*(?:to|-|,|\s)\s*(\d{4}-\d{2}-\d{2})", text)
        if not found:
            raise Refusal(f"Cannot read '{text}'.", ["write a name and two dates, such as Election 2020-10-12 2020-11-20; separate several with ;"])
        own.append((found[1] or found[2][:7], found[2], found[3]))
    eq, b, rows, lines = c.base.equity, c.prep.benchmark, [], []
    for name, a, z in [*own, *sorted(CRISES + (MORE_CRISES if o["all"] else []), key=lambda x: x[1])]:
        i, j = int(c.dates.searchsorted(pd.Timestamp(a))), int(c.dates.searchsorted(pd.Timestamp(z), "right")) - 1
        if j - i < 3 or pd.Timestamp(a) < c.dates[0] or pd.Timestamp(z) > c.dates[-1]:
            continue
        part, bench = eq[i: j + 1], b[i: j + 1] if b is not None and np.isfinite(b[i]) else None
        fall = lambda x: float((x / np.maximum.accumulate(x) - 1).min())
        later = np.flatnonzero(eq[j:] >= eq[i])
        rows.append({"period": name, "from": str(c.dates[i].date()), "to": str(c.dates[j].date()), "strategy": float(part[-1] / part[0] - 1), "benchmark": float(bench[-1] / bench[0] - 1) if bench is not None else None, "max_drawdown": fall(part), "benchmark_fall": fall(bench) if bench is not None else None,
                     "invested": float(c.base.gross_exposure[i: j + 1].mean()), "days_back": 0 if part[-1] >= part[0] else int(later[0]) if len(later) else None, "mine": (name, a, z) in own})
        lines += [{"period": name, "day": k, "strategy": float(part[k] / part[0]), **({"benchmark": float(bench[k] / bench[0])} if bench is not None else {})} for k in range(0, len(part), max(1, len(part) // 120))]
    if not rows:
        raise Refusal("No named period lies inside this run.", ["add your own dates", "test a longer stretch"])
    return Answer(tables={"stretches": rows}, charts={"stretch_lines": lines}, detail={"stretches": {"beat": sum(r["benchmark"] is not None and r["strategy"] > r["benchmark"] for r in rows), "of": len(rows), "made": sum(r["strategy"] > 0 for r in rows)}})


def _state(x: np.ndarray, eq_days: int) -> dict:
    sd = x.std(ddof=1) if len(x) > 2 else 0.0
    grown = np.cumprod(1 + x)
    return {"days": len(x), "share_of_days": len(x) / eq_days, "annual_return": float(grown[-1] ** (252 / len(x)) - 1), "sharpe": float(x.mean() / sd * math.sqrt(252)) if sd > 1e-12 else None, "volatility": float(sd * math.sqrt(252)), "hit_rate": float((x > 0).mean()), "profit": float(np.log1p(np.maximum(x, -0.999)).sum())}


def when(c: Case, o: dict, _result) -> Answer:
    """The strategy's days split by a condition on the market, read the evening before each one."""
    sym = str(o["symbol"]).strip().upper() or "SPY"
    p = data.panel([sym], None, str(c.dates[-1].date()))
    if not len(p.dates):
        raise Refusal(f"No prices for {sym}.", ["the symbol is not in the data file"])
    bars = {k: getattr(p, k) for k in data.FIELDS}
    m = p if sym == "SPY" else data.panel(["SPY"], None, str(c.dates[-1].date()))
    bars["market"] = pd.Series(m.close[:, 0], index=m.dates).reindex(p.dates, method="ffill").to_numpy()[:, None] if len(m.dates) else np.full_like(p.close, np.nan)
    raw = np.asarray(formula.evaluate(o["formula"], bars, p.dates, c.spec.values()))
    x = pd.Series(raw[:, 0].astype(float), index=p.dates).reindex(c.dates, method="ffill").shift(1).to_numpy()[1:]
    truth = raw.dtype == bool
    ready = np.isfinite(x)
    if truth:  # before the longest window is full a rule reads false, not unknown
        warm = np.flatnonzero(raw[:, 0])
        ready &= c.dates[1:] > (p.dates[warm[0]] if len(warm) else p.dates[-1])
    if ready.sum() < 40:
        raise Refusal("Fewer than 40 days can be read with this.", ["the condition is never true", "it needs more history"])
    r, rows, n = c.daily, [], int(ready.sum())
    bench = np.diff(c.prep.benchmark) / c.prep.benchmark[:-1] if c.prep.benchmark is not None else None
    if truth:
        split = [("True", ready & (x > 0)), ("False", ready & (x <= 0))]
    else:
        edges = np.unique(np.quantile(x[ready], np.linspace(0, 1, int(o["groups"]) + 1)))
        place = np.clip(np.searchsorted(edges, x, side="right") - 1, 0, max(len(edges) - 2, 0))
        split = [(f"{edges[k]:.4g} to {edges[k + 1]:.4g}", ready & (place == k)) for k in range(len(edges) - 1)]
    for name, on in split:
        if on.sum() >= 5:
            rows.append({"when": name, **_state(r[on], n), "benchmark": float(np.nanmean(bench[on]) * 252) if bench is not None else None})
    whole = sum(x["profit"] for x in rows)
    for x_ in rows:
        x_["share_of_profit"] = x_.pop("profit") / whole if whole > 0 else None
    gap = st.ttest_ind(r[split[0][1]], r[split[-1][1]], equal_var=False).pvalue if len(split) > 1 and min(split[0][1].sum(), split[-1][1].sum()) > 5 else None
    step = max(1, len(c.dates) // 700)
    line = [{"date": str(c.dates[i + 1].date()), "strategy": float(c.base.equity[i + 1]), "on": float(x[i]) if ready[i] else None} for i in range(0, len(r), step)]
    return Answer(tables={"when_true": rows}, charts={"when_line": line}, detail={"when": {"formula": o["formula"], "symbol": sym, "truth": truth, "p": float(gap) if gap is not None and np.isfinite(gap) else None}})


DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def calendar(c: Case, o: dict, _result) -> Answer:
    """The strategy's average day by where it falls in the calendar, with how easily luck gives a gap that wide."""
    d, r, by = c.dates[1:], c.daily, o["by"]
    month = d.to_period("M")
    into = pd.Series(range(len(d))).groupby(np.asarray(month)).cumcount().to_numpy() + 1
    left = pd.Series(range(len(d)))[::-1].groupby(np.asarray(month)[::-1]).cumcount()[::-1].to_numpy() + 1
    if by == "weekday":
        label, order = np.array(DAYS, dtype=object)[np.minimum(d.day_of_week, 4)], list(DAYS)
    elif by == "month":
        label, order = np.array(MONTHS, dtype=object)[d.month - 1], list(MONTHS)
    elif by == "day":
        label, order = np.array([str(k) for k in into], dtype=object), [str(k) for k in range(1, 24)]
    elif by == "turn":
        label = np.where(left <= 4, "Last 4 days", np.where(into <= 3, "First 3 days", "The rest")).astype(object)
        order = ["Last 4 days", "First 3 days", "The rest"]
    elif by == "holiday":
        gap = np.concatenate([(d[1:] - d[:-1]).days.to_numpy(), [1]])
        ahead = np.array([np.busday_count(a, b) for a, b in zip(d[:-1].values.astype("datetime64[D]"), d[1:].values.astype("datetime64[D]"), strict=True)] + [1])
        before = (ahead > 1) & (gap > 1)
        after = np.concatenate([[False], before[:-1]])
        label = np.where(before, "Before a holiday", np.where(after, "After a holiday", "The rest")).astype(object)
        order = ["Before a holiday", "After a holiday", "The rest"]
    else:  # the week of the third Friday, when monthly options end
        third = d.to_series().apply(lambda x: x.replace(day=1) + pd.offsets.Week(weekday=4) * (3 if x.replace(day=1).weekday() != 4 else 2)).to_numpy()
        away = (d.values.astype("datetime64[D]") - third.astype("datetime64[D]")).astype(int)
        label = np.where((away >= -4) & (away <= 0), "Options week", np.where((away > 0) & (away <= 7), "The week after", "The rest")).astype(object)
        order = ["Options week", "The week after", "The rest"]
    bench = np.diff(c.prep.benchmark) / c.prep.benchmark[:-1] if c.prep.benchmark is not None else None
    rows, sets = [], []
    for name in order:
        on = label == name
        if on.sum() < 5:
            continue
        x = r[on]
        sets.append(x)
        sd = x.std(ddof=1)
        rows.append({"when": name, "days": int(on.sum()), "average": float(x.mean()), "low": float(x.mean() - 1.96 * sd / math.sqrt(len(x))), "high": float(x.mean() + 1.96 * sd / math.sqrt(len(x))), "hit_rate": float((x > 0).mean()), "total": float(np.prod(1 + x) - 1), "benchmark": float(np.nanmean(bench[on])) if bench is not None else None})
    p = float(st.kruskal(*sets).pvalue) if len(sets) > 1 and any(s.std() > 0 for s in sets) else None
    return Answer(tables={"calendar_days": rows}, detail={"calendar": {"by": by, "p": p, "best": max(rows, key=lambda x: x["average"])["when"], "worst": min(rows, key=lambda x: x["average"])["when"]}})


# --- a range for every statistic ----------------------------------------------------------------------------------

DAILY = ("total_return", "cagr", "annual_vol", "sharpe", "sortino", "max_drawdown", "calmar", "ulcer", "upi", "omega", "time_under_water", "beta", "alpha", "information_ratio", "excess_return", "pain_index", "up_days")


@njit(cache=True, nogil=True)
def _redrawn(r, b, pick):
    runs, n = pick.shape
    out = np.empty((runs, 17))
    for i in range(runs):
        s = ss = down = gains = losses = under = pain = squares = up = 0.0
        sb = sbb = srb = 0.0
        level = peak = other = 1.0
        worst = 0.0
        for k in range(n):
            x, y = r[pick[i, k]], b[pick[i, k]]
            s += x
            ss += x * x
            sb += y
            sbb += y * y
            srb += x * y
            level *= 1 + x
            other *= 1 + y
            if x < 0:
                down += x * x
                losses -= x
            else:
                gains += x
                up += x > 0
            peak = max(peak, level)
            dd = level / peak - 1
            worst = min(worst, dd)
            under += dd < 0
            pain -= dd
            squares += dd * dd
        mean, year = s / n, 252.0 / n
        var = max((ss - n * mean * mean) / (n - 1), 1e-18)
        cagr = max(level, 1e-9) ** year - 1
        ulcer, vol = np.sqrt(squares / n), np.sqrt(var * 252)
        mb = sb / n
        vb = max((sbb - n * mb * mb) / (n - 1), 1e-18)
        cov = (srb - n * mean * mb) / (n - 1)
        beta = cov / vb
        te = np.sqrt(max(var + vb - 2 * cov, 1e-18) * 252)
        out[i] = np.array([level - 1, cagr, vol, mean * 252 / vol, mean * 252 / np.sqrt(max(down / n, 1e-18) * 252), worst, cagr / max(-worst, 1e-9), ulcer, cagr / max(ulcer, 1e-9), gains / max(losses, 1e-12), under / n, beta, (mean - beta * mb) * 252, (mean - mb) * 252 / te, cagr - (max(other, 1e-9) ** year - 1), pain / n, up / n])
    return out


def ranges(c: Case, o: dict, _result) -> Answer:
    """Every statistic with the range it falls in when the run's days, and its trades, are drawn again in runs. A wide range means the past is too short to know the number."""
    runs, side = int(o["runs"]), (1 - float(o["sure"])) / 2
    bench = np.diff(c.prep.benchmark) / c.prep.benchmark[:-1] if c.prep.benchmark is not None else None
    known = bench is not None and np.isfinite(bench).all()
    got = _redrawn(c.daily, bench if known else np.zeros(len(c.daily)), edge._blocks(c.rng(67), len(c.daily), runs, int(o["block"])))
    rows = [{"metric": k, "low": float(np.quantile(got[:, i], side)), "high": float(np.quantile(got[:, i], 1 - side))} for i, k in enumerate(DAILY) if known or k not in ("beta", "alpha", "information_ratio", "excess_return")]
    t = c.closed
    if len(t) >= 5:
        k = min(runs, max(200, int(2e7 // len(t))))
        at = edge._blocks(c.rng(68), len(t), k, 5)
        pnl, ret = t[:, E.T_PNL][at], t[:, E.T_RET][at]
        win, loss = pnl > 0, pnl < 0
        with np.errstate(divide="ignore", invalid="ignore"):
            won, lost, nw, nl = (pnl * win).sum(1), -(pnl * loss).sum(1), win.sum(1), loss.sum(1)
            wr, payoff = nw / pnl.shape[1], (won / nw) / (lost / nl)
            drawn = {"win_rate": wr, "profit_factor": won / lost, "payoff_ratio": payoff, "expectancy": pnl.mean(1), "avg_return": ret.mean(1), "avg_win": won / nw, "avg_loss": -lost / nl, "sqn": math.sqrt(pnl.shape[1]) * ret.mean(1) / ret.std(1, ddof=1), "kelly": wr - (1 - wr) / payoff}
        for name, v in drawn.items():
            v = v[np.isfinite(v)]
            if len(v) > 50:
                rows.append({"metric": name, "low": float(np.quantile(v, side)), "high": float(np.quantile(v, 1 - side))})
    return Answer(tables={"stat_ranges": rows}, detail={"ranges": {"sure": float(o["sure"]), "sharpe_above_zero": float((got[:, 3] > 0).mean()), "ahead": float((got[:, 14] > 0).mean()) if known else None}})


ASKS = {
    "periods": ((Opt("mine", "My periods", "", kind="text"), Opt("all", "Smaller events too", True, kind="switch")), periods),
    "when": ((Opt("formula", "Condition", "close > sma(close, 200)", kind="text"), Opt("symbol", "Read on", "SPY", kind="text"), Opt("groups", "Groups for a number", 5, 2, 10)), when),
    "calendar": ((Opt("by", "Split by", "weekday", kind="choice", choices=(("weekday", "Weekday"), ("month", "Month"), ("day", "Trading day of the month"), ("turn", "Turn of the month"), ("holiday", "Holidays"), ("options", "Options week"))),), calendar),
    "ranges": ((Opt("sure", "Sure to", 0.9, 0.5, 0.99, 0.01, "share"), Opt("runs", "Redraws", 1000, 200, 5000, 100), Opt("block", "Days drawn together", 20, 1, 120, unit="days")), ranges),
}
