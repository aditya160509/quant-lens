"""Validate's Scenarios and Compare tabs: questions asked of a finished validation one at a time, answered in a second or two and changed by hand.

The rule, its settings and its development period are those of the run. Nothing here opens the hold-out or changes the grade."""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import replace
from threading import Lock
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from numba import njit

from . import data, edge, engine, store
from .backtest import Prepared, Refusal, _universe, simulate
from .spec import Settings, Strategy

if TYPE_CHECKING:
    from .suite import Case

FALLS = (0.1, 0.2, 0.3, 0.5)
KINDS = ("shocks", "markets", "challenges", "rounds", "tests")


_kept: OrderedDict[tuple, Case] = OrderedDict()
_lock = Lock()


def tested(spec: Strategy, settings: Settings, sid: str | None = None, profile: str = "quick") -> Case:
    """The run being asked about. The last few are kept, so a slider does not test the strategy again."""
    from .suite import Case
    from .validate import PROFILES

    key = (spec.hash(), settings.hash(), data.data_version(), sid, profile)
    with _lock:
        if key in _kept:
            _kept.move_to_end(key)
            return _kept[key]
    out = Case(spec, settings, sid=sid, prof=PROFILES.get(profile))
    if len(out.daily) < 60 or out.daily.std() < 1e-12:
        raise Refusal("The strategy did not trade long enough to ask this.", ["fewer than 60 days", "no trades"])
    with _lock:
        _kept[key] = out
        while len(_kept) > 3:
            _kept.popitem(last=False)
    return out


# --- what the reader keeps: shocks, markets, challenge rules and round plans --------------------------------------------

def own(kind: str) -> list[dict]:
    if kind not in KINDS:
        raise ValueError(f"Kept lists are {', '.join(KINDS)}")
    return store.kv_get(f"validation_{kind}", []) or []


def keep(kind: str, item: dict) -> list[dict]:
    """Adds an item, or replaces the one with the same name."""
    name = str(item.get("name") or "").strip()[:60]
    if not name:
        raise ValueError("Give it a name")
    if kind == "shocks":
        item = shock_design(item)
    elif kind == "tests":
        from . import verdict

        item = {"policy": verdict.checked(item.get("policy") or {})}
    elif kind == "markets":
        item = {"symbols": _symbols(item.get("symbols") or [])}
    rows = [r for r in own(kind) if r["name"] != name] + [{**item, "name": name}]
    if len(rows) > 30:
        raise ValueError("30 are kept already; remove one first")
    store.kv_set(f"validation_{kind}", rows)
    return rows


def forget(kind: str, name: str) -> list[dict]:
    rows = [r for r in own(kind) if r["name"] != name]
    store.kv_set(f"validation_{kind}", rows)
    return rows


# --- shocks -------------------------------------------------------------------------------------------------------------

READY = [{"name": "Gap down 10%", "gap": -0.10, "days": 1}, {"name": "Volatility ×3 for 20 bars", "volatility": 3.0, "days": 20}, {"name": "Everything moves with the market for 20 bars", "together": 1.0, "days": 20}]


CALM = {"gap": 0.0, "slide": 0.0, "volatility": 1.0, "together": 0.0}


def shock_design(d: dict) -> dict:
    """A shock in plain numbers, checked. gap: the jump at the first open. slide: the extra move spread over the days. volatility: times the usual moves.
    together: 0 as it was, 1 every name moves as the market. path: the level of prices on each day against the day before the shock, drawn by hand; it replaces gap and slide. when: `most` (the day it held the most), `best` (the end of its best 60 days), `anywhere` (24 dates over the period) or a date."""
    num = lambda k, default, lo, hi: min(hi, max(lo, float(d.get(k) if d.get(k) is not None else default)))
    when = str(d.get("when") or "most")
    if when not in ("most", "best", "anywhere"):
        try:
            when = str(pd.Timestamp(when).date())
        except ValueError as exc:
            raise ValueError("The date reads as year-month-day") from exc
    if drawn := d.get("path"):
        path = [min(5.0, max(0.01, float(v))) for v in list(drawn)[:500]]
        if len(path) < 2 or not all(math.isfinite(v) for v in path):
            raise ValueError("A drawn shock needs at least two days")
        return {**CALM, "path": path, "days": len(path), "together": num("together", 0, 0, 1), "who": "largest" if d.get("who") == "largest" else "all", "when": when}
    return {"gap": num("gap", 0, -0.95, 3), "slide": num("slide", 0, -0.95, 3), "volatility": num("volatility", 1, 0, 10), "together": num("together", 0, 0, 1), "days": int(num("days", 20, 1, 500)), "who": "largest" if d.get("who") == "largest" else "all", "when": when}


def shocked(bars, market: np.ndarray, t: int, design: dict, names: np.ndarray | None = None):
    """The same history with one stretch changed from bar t on; what comes after keeps its own moves from the new level. Each day keeps its shape around
    the close before it, so a high is never below a low. `market` is the universe's daily return, one shorter than the bars."""
    close, end = pd.DataFrame(bars["close"]).ffill().to_numpy(), min(t + design["days"], len(bars["close"]))
    cols = np.arange(close.shape[1]) if names is None else names
    out, wild, near, slide = {k: v.copy() for k, v in bars.items()}, design["volatility"], design["together"], (1 + design["slide"]) ** (1 / design["days"])
    drawn = np.asarray(design["path"]) / np.r_[1.0, design["path"][:-1]] if design.get("path") else None  # each day's extra move

    def rebuild(old: np.ndarray, fields: dict[str, np.ndarray], together: float) -> dict[str, np.ndarray]:
        level, new = old[t - 1].copy(), {k: v.copy() for k, v in fields.items()}
        for i in range(t, end):
            day = {k: v[i] / old[i - 1] - 1 for k, v in fields.items()}
            to_market = together * (market[i - 1] - wild * day["close"])  # the whole day moves by the gap between its own close and the market's
            jump = drawn[i - t] if drawn is not None else slide * (1 + design["gap"] if i == t else 1)
            for k, v in day.items():
                new[k][i] = level * np.maximum((1 + wild * v + to_market) * jump, 0.01)
            level = np.where(np.isfinite(new["close"][i]), new["close"][i], level)
        after = np.where(np.isfinite(level) & (old[end - 1] > 0), level / old[end - 1], 1.0)
        for v in new.values():
            v[end:] *= after
        return new

    with np.errstate(invalid="ignore", divide="ignore"):
        for k, v in rebuild(close[:, cols], {f: bars[f][:, cols] for f in ("open", "high", "low", "close")}, near).items():
            out[k][:, cols] = v
        if "market" in bars and names is None:
            out["market"] = rebuild(bars["market"], {"close": bars["market"]}, 0.0)["close"]
    return bars.like(out)


def _world(prep: Prepared, bars) -> Prepared:
    p = prep.panel
    return replace(prep, sig_bars=bars, panel=data.Panel(p.dates, p.symbols, *(bars[f] if f in bars else getattr(p, f) for f in data.FIELDS)))


def _fall(eq: np.ndarray) -> float:
    return float((eq / np.maximum.accumulate(eq) - 1).min())


def _held_most(base: engine.Result, t: int, n: int) -> np.ndarray:
    """The name with the most money in it at bar t."""
    size = np.zeros(n)
    at = base.trades[(base.trades[:, engine.T_ENTRY_BAR] <= t) & (base.trades[:, engine.T_EXIT_BAR] >= t)]
    np.add.at(size, at[:, engine.T_SYM].astype(int), np.abs(at[:, engine.T_SHARES] * at[:, engine.T_ENTRY_PX]))
    return np.array([int(size.argmax())])


def shock(spec: Strategy, settings: Settings, design: dict, run: Case | None = None) -> dict:
    """One shock on one date, or on 24 dates spread over the period."""
    design, run = shock_design(design), run or tested(spec, settings)
    prep, base, dates = run.prep, run.base, run.prep.panel.dates
    last = len(dates) - 2
    if design["when"] == "anywhere":
        at = sorted({int(x) for x in np.linspace(max(1, last // 20), max(1, last - design["days"]), 24)})
    elif design["when"] == "best":
        at = [int(np.argmax(base.equity[60:] / base.equity[:-60])) + 60]
    elif design["when"] == "most":
        at = [int(np.argmax(base.positions)) or len(dates) // 2]
    else:
        at = [int(dates.searchsorted(pd.Timestamp(design["when"])))]
        if at[0] > last:
            raise Refusal("That date is not in the tested period.", [f"it runs from {dates[0].date()} to {dates[-1].date()}"])
    rows, line = [], None
    average = lambda bars, cols: edge.curve(edge.universe_return(bars["close"][:, cols]))
    for t in (min(max(1, x), last) for x in at):
        only = _held_most(base, t, len(prep.panel.symbols)) if design["who"] == "largest" else None
        bars = shocked(prep.sig_bars, run.market, t, design, only)
        eq = simulate(spec, _world(prep, bars), settings).equity
        end = min(t + max(design["days"], 1), len(eq) - 1)
        before = float(eq[: t].max())
        back = np.flatnonzero(eq[end:] >= before)
        rows.append({"on": str(dates[t].date()), "during": float(eq[end] / eq[t - 1] - 1), "was": float(base.equity[end] / base.equity[t - 1] - 1), "worst": float((eq[t: end + 1] / before - 1).min()), "days_back": int(back[0]) if len(back) else None,
                     "max_drawdown": _fall(eq), "base_drawdown": _fall(base.equity), "total_return": float(eq[-1] / eq[0] - 1), "base_return": float(base.equity[-1] / base.equity[0] - 1)})
        if line is None or rows[-1]["worst"] <= min(r["worst"] for r in rows):
            a, b = max(0, t - 60), min(len(eq), end + 190)
            cols = np.arange(len(prep.panel.symbols)) if only is None else only
            was, now = average(prep.sig_bars, cols), average(bars, cols)
            line = [{"date": str(dates[i].date()), "shocked": float(eq[i] / eq[a]), "tested": float(base.equity[i] / base.equity[a]), "price": float(now[i] / now[a]), "price_tested": float(was[i] / was[a])} for i in range(a, b)]
    return {"design": design, "rows": rows, "line": line, "worst": min(rows, key=lambda r: r["worst"])}


# --- other markets ------------------------------------------------------------------------------------------------------

def _symbols(raw) -> list[str]:
    from app.services.research_v2.core import data_loader

    items = raw.replace(",", " ").split() if isinstance(raw, str) else raw
    out = list(dict.fromkeys(data_loader.normalize_symbol(str(s)) for s in items if str(s).strip()))
    if not out or len(out) > 500:
        raise ValueError("A market is 1 to 500 symbols")
    return out


def places(settings: Settings) -> list[dict]:
    """Ready markets for this run: the next names by size, the largest it did not use, and index funds the data holds."""
    ranked = [s for s in data.most_traded(data.data_version())]
    used = set(_universe(settings))
    rest = [s for s in ranked if s not in used]
    funds = [s for s in ("SPY", "QQQ", "IWM", "DIA", "MDY", "EFA", "EEM", "TLT", "IEF", "LQD", "HYG", "GLD", "SLV", "USO", "VNQ") if s in ranked]
    n = max(10, min(50, len(used)))
    out = [{"name": f"Next {len(rest[:n])} by size", "symbols": rest[:n]}, {"name": f"The {n} after those", "symbols": rest[n:2 * n]}, {"name": "Index funds", "symbols": funds}]
    return [m for m in out if len(m["symbols"]) >= 3]


def markets(spec: Strategy, settings: Settings, groups: list[dict], each: bool = False) -> dict:
    """The rule unchanged on other names. `each` also trades every name of the first market alone."""
    if not 1 <= len(groups) <= 12:
        raise ValueError("Choose 1 to 12 markets")

    def score(name: str, symbols: list[str]) -> dict:
        try:
            r = tested(spec, settings.model_copy(update={"symbols": symbols, "holdout": settings.holdout}))
        except Refusal as exc:
            return {"name": name, "names": len(symbols), "reason": exc.reason}
        skill, _ = edge.split(r.daily, r.market)
        return {"name": name, "names": len(r.prep.panel.symbols), "symbols": symbols, "trades": len(r.base.trades), "sharpe": edge.sharpe(r.daily), "skill": edge.sharpe(skill), "p": edge.p_above_zero(skill)[1], "total_return": float(r.base.equity[-1] / r.base.equity[0] - 1), "max_drawdown": _fall(r.base.equity)}

    groups = [{"name": str(g.get("name") or "Market")[:60], "symbols": _symbols(g.get("symbols") or [])} for g in groups]
    rows = [score("As tested", _universe(settings)), *(score(g["name"], g["symbols"]) for g in groups)]
    alone = []
    if each:
        run = tested(spec, settings.model_copy(update={"symbols": groups[0]["symbols"][:120]}))
        for j, s in enumerate(run.prep.panel.symbols):
            only = np.zeros(len(run.prep.panel.symbols), bool)
            only[j] = True
            eq = simulate(spec, run.prep, settings, mask=only).equity
            d, m = np.diff(eq) / eq[:-1], edge.universe_return(run.prep.panel.close[:, [j]])
            if d.std() > 1e-12:
                alone.append({"symbol": s, "sharpe": edge.sharpe(d), "skill": edge.sharpe(edge.split(d, m)[0])})
    return {"rows": rows, "alone": sorted(alone, key=lambda r: -r["skill"])}


# --- how much money, and at what size -----------------------------------------------------------------------------------

@njit(cache=True)
def _paths(r, pick, size, marks):
    """Deepest fall and ending value of each path at each horizon: paths by horizons."""
    runs, days = pick.shape
    fall, end = np.zeros((runs, len(marks))), np.zeros((runs, len(marks)))
    for k in range(runs):
        v = top = 1.0
        worst, m = 0.0, 0
        for d in range(days):
            v *= max(1.0 + size * r[pick[k, d]], 1e-6)
            top = max(top, v)
            worst = min(worst, v / top - 1.0)
            if d + 1 == marks[m]:
                fall[k, m], end[k, m] = worst, v
                m += 1
                if m == len(marks):
                    break
    return fall, end


def _live(daily: np.ndarray, kept: float) -> np.ndarray:
    """Daily returns with their average cut to `kept` of what was tested, since live results are usually weaker than the test."""
    return daily - (1 - min(1.0, max(0.0, kept))) * daily.mean()


def money(spec: Strategy, settings: Settings, fall: float = 0.2, chance: float = 0.05, years: int = 3, kept: float = 1.0, sims: int = 2000) -> dict:
    """The largest size at which a fall of `fall` within `years` has at most the given chance, on pasts redrawn from runs of real days, and the money that size needs."""
    if not (0.01 <= fall <= 0.95 and 0.001 <= chance <= 0.5 and 1 <= years <= 10):
        raise ValueError("The fall is 1% to 95%, the chance 0.1% to 50%, and the time 1 to 10 years")
    run = tested(spec, settings)
    r, marks = _live(run.daily, kept), np.array(sorted({1, 3, 5, years}), np.int64) * 252
    pick = edge._blocks(np.random.default_rng([settings.seed, 31]), len(r), min(max(sims, 200), 5000), 10, days=int(marks[-1]))
    at = list(marks).index(years * 252)
    risk = lambda size: float((_paths(r, pick, size, marks)[0][:, at] <= -fall).mean())
    lo, hi = 0.0, 0.05
    while hi < 10 and risk(hi) <= chance:
        lo, hi = hi, hi * 1.6
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if risk(mid) <= chance else (lo, mid)
    size = round(lo, 3)

    def table(s: float) -> list[dict]:
        f, e = _paths(r, pick, s, marks)
        return [{"years": int(m // 252), **{f"fall_{int(x * 100)}": float((f[:, i] <= -x).mean()) for x in FALLS}, "loss": float((e[:, i] < 1).mean()), "p5": float(np.percentile(e[:, i], 5) - 1), "median": float(np.median(e[:, i]) - 1)} for i, m in enumerate(marks)]

    s, days = size if size > 0 else 1.0, years * 252
    grown = np.cumprod(np.maximum(1 + s * r[pick[:400, :days]], 1e-6), 1)
    at_days = np.unique(np.linspace(0, days - 1, 60).astype(int))
    fan = np.percentile(grown[:, at_days], (5, 25, 50, 75, 95), axis=0)
    paths = [{"day": 0, **dict.fromkeys(("p5", "p25", "p50", "p75", "p95"), 1.0)}, *({"day": int(d) + 1, **{k: float(fan[j, n]) for j, k in enumerate(("p5", "p25", "p50", "p75", "p95"))}} for n, d in enumerate(at_days))]
    traded = np.unique(run.base.trades[:, engine.T_SYM].astype(int))
    price = run.prep.panel.close[-1, traded]
    price = price[np.isfinite(price)]
    slots = spec.sizing.max_positions or int(run.base.positions.max()) or 1
    return {"size": size, "capital": settings.capital, "needed": settings.capital / size if size > 0 else None, "chance_as_tested": risk(1.0), "as_tested": table(1.0), "at_size": table(size) if size > 0 else [],
            "curve": [{"size": float(s), "chance": risk(float(s))} for s in np.linspace(0.1, max(2.0, min(size * 1.5, 10)), 20)], "one_share_each": float(slots * np.percentile(price, 90)) if len(price) else None, "positions": int(slots), "sims": len(pick), "paths": paths, "paths_size": s}


def day_lows(run: Case) -> np.ndarray:
    """The worst return of each day against the close before it, with every holding at its low (a short at its high) at the same moment."""
    p, eq = run.prep.panel, run.base.equity
    close, dip = pd.DataFrame(p.close).ffill().to_numpy(), np.zeros(len(eq))
    for tr in run.base.trades:
        e, x, j = int(tr[engine.T_ENTRY_BAR]), min(int(tr[engine.T_EXIT_BAR]), len(eq) - 1), int(tr[engine.T_SYM])
        side, held = np.sign(tr[engine.T_DIR]), abs(tr[engine.T_SHARES])
        worst, before = (p.low if side > 0 else p.high)[e:x + 1, j].copy(), np.r_[tr[engine.T_ENTRY_PX], close[e:x, j]]
        if tr[engine.T_REASON] != engine.R_OPEN:
            worst[-1] = tr[engine.T_EXIT_PX]
        dip[e:x + 1] += np.nan_to_num(side * held * (worst - before))
    return np.minimum(dip[1:] / eq[:-1], np.diff(eq) / eq[:-1])


# --- a funded-account challenge -----------------------------------------------------------------------------------------

PASSED, DAILY, TOTAL, LATE, OPEN = range(5)
OUTCOMES = {PASSED: "Passed", DAILY: "Daily loss", TOTAL: "Total loss", LATE: "Out of time", OPEN: "Still going"}
CHALLENGE = {"target": 0.08, "target2": 0.0, "daily": 0.05, "total": 0.10, "trailing": "no", "days": 0, "min_days": 5, "best_day": 0.0, "fee": 500.0, "account": 100_000.0, "split": 0.8, "pay_every": 21, "size": 1.0, "low": True}


@njit(cache=True)
def _attempts(r, low, starts, last, size, targets, daily, total, trailing, days, min_days, best_day, split, pay_every, horizon):
    """Each start: outcome, days the challenge took, share of the account paid out, payouts, and whether the funded account was lost. Profit is counted on the
    account's first balance, as the firms do, so gains do not raise the size."""
    n = len(starts)
    out = np.zeros((n, 5))
    for k in range(n):
        t, phase, spent, state = starts[k], 0, 0, OPEN
        while phase < len(targets):
            bal = top = 1.0
            used, best, state = 0, 0.0, OPEN
            while t < last:
                g = size * r[t]
                t += 1
                used += 1
                bal += g
                best = max(best, g)
                line = (min(top - total, 1.0) if trailing == 2 else top - total) if trailing else 1.0 - total
                dip = min(g, size * low[t - 1])
                if daily > 0 and dip <= -daily:
                    state = DAILY
                elif bal - g + dip <= line:
                    state = TOTAL
                elif bal - 1.0 >= targets[phase] and used >= min_days and (best_day <= 0 or best <= best_day * (bal - 1.0)):
                    state = PASSED
                elif days > 0 and used >= days:
                    state = LATE
                top = max(top, bal)
                if state != OPEN:
                    break
            spent += used
            if state != PASSED:
                break
            phase += 1
        out[k, 0], out[k, 1] = state, spent
        if state != PASSED:
            continue
        bal = top = 1.0
        for d in range(1, horizon + 1):
            if t >= last:
                break
            g = size * r[t]
            t += 1
            bal += g
            line = (min(top - total, 1.0) if trailing == 2 else top - total) if trailing else 1.0 - total
            dip = min(g, size * low[t - 1])
            if (daily > 0 and dip <= -daily) or bal - g + dip <= line:
                out[k, 4] = 1
                break
            top = max(top, bal)
            if d % pay_every == 0 and bal > 1.0:
                out[k, 2] += split * (bal - 1.0)
                out[k, 3] += 1
                bal = top = 1.0
    return out


def challenge(spec: Strategy, settings: Settings, rules: dict, kept: float = 1.0, past: str = "real") -> dict:
    """The strategy put through a funded-account challenge from every start date, then through a year of the funded account. Daily bars show each day's close, so a
    loss won back before the close is read from the day's low: every holding is taken to be at its worst at once, which is harsher than what happened."""
    c = {**CHALLENGE, **{k: v for k, v in (rules or {}).items() if k in CHALLENGE and v is not None}}
    f = {k: float(v) for k, v in c.items() if k not in ("trailing", "low")}
    if not (0 < f["target"] <= 1 and 0 <= f["target2"] <= 1 and 0 <= f["daily"] < 1 and 0 < f["total"] < 1 and 0 <= f["split"] <= 1 and 0 <= f["days"] <= 2000 and 0 <= f["min_days"] <= 500 and 1 <= f["pay_every"] <= 252 and 0.05 <= f["size"] <= 20 and f["account"] > 0 and f["fee"] >= 0 and 0 <= f["best_day"] <= 1):
        raise ValueError("Target, losses and split are shares between 0 and 100%, and the size is 0.05 to 20")
    if c["trailing"] not in ("no", "yes", "until start"):
        raise ValueError("The loss line is no, yes or until start")
    run = tested(spec, settings)
    r, year = _live(run.daily, kept), 252
    low = day_lows(run) - (run.daily - r) if c["low"] else r
    if past == "redrawn":
        at = edge._blocks(np.random.default_rng([settings.seed, 32]), len(r), 1, 10, days=252 * 40)[0]
        r, low = r[at], low[at]
    last = len(r)
    starts = np.arange(0, max(1, last - year), max(1, (last - year) // 3000), dtype=np.int64)  # the last year is left out: an attempt there has no time to end
    if len(starts) < 60:
        raise Refusal("The tested period is too short.", ["a challenge needs more than a year of days"])
    targets = np.array([f["target"]] + ([f["target2"]] if f["target2"] > 0 else []))
    trail = {"no": 0, "yes": 1, "until start": 2}[c["trailing"]]
    go = lambda size: _attempts(r, low, starts, last, size, targets, f["daily"], f["total"], trail, int(f["days"]), int(f["min_days"]), f["best_day"], f["split"], int(f["pay_every"]), year)

    def read(o: np.ndarray) -> dict:
        done = o[:, 0] != OPEN
        won = o[:, 0] == PASSED
        n = max(int(done.sum()), 1)
        paid = o[done, 2] * f["account"]
        return {"pass": float(won.sum() / n), "payout": float((o[done, 3] > 0).sum() / n), "net": float(paid.mean() - f["fee"]) if done.any() else None, "days": float(np.median(o[won, 1])) if won.any() else None,
                "lost": float(o[won, 4].mean()) if won.any() else None, "paid": float(np.median(o[won, 2]) * f["account"]) if won.any() else None}

    o = go(f["size"])
    sizes = sorted({0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0, round(f["size"], 2)})
    by_size = [{"size": s, **read(go(s))} for s in sizes]
    ends = [{"outcome": OUTCOMES[k], "share": float((o[:, 0] == k).mean())} for k in OUTCOMES if (o[:, 0] == k).any()]
    took = o[o[:, 0] == PASSED, 1]
    when = [] if past == "redrawn" else [{"date": str(run.prep.panel.dates[int(s)].date()), "outcome": int(x)} for s, x in list(zip(starts, o[:, 0], strict=True))[:: max(1, len(starts) // 260)]]
    first = _attempts(r, low, starts, last, f["size"], targets[:1], f["daily"], f["total"], trail, int(f["days"]), int(f["min_days"]), f["best_day"], 0.0, 21, 0)
    shown = [k for k in np.unique(np.linspace(0, len(starts) - 1, 44).astype(int)) if first[k, 0] != OPEN]
    tried = [{"attempt": int(k), "day": int(d), "balance": float(v), "outcome": OUTCOMES[int(first[k, 0])]} for k in shown for used in [int(first[k, 1])] for run_of in [np.r_[0.0, f["size"] * np.cumsum(r[starts[k]: starts[k] + used])]]
             for d in np.unique(np.linspace(0, used, min(used + 1, 60)).astype(int)) for v in [run_of[d]]]
    best = max(by_size, key=lambda x: x["net"] if x["net"] is not None else -1e18)
    return {"rules": c, "starts": len(starts), "worst_day": float(low.min()), **read(o), "ends": ends, "by_size": by_size, "best_size": best["size"], "days_taken": [float(np.percentile(took, q)) for q in (10, 50, 90)] if len(took) else None, "when": when, "tried": tried, "lines": {"target": f["target"], "loss": -f["total"]},
            "separate": round((last - year) / max(float(np.median(o[:, 1])), 1), 1)}


# --- one strategy against another ---------------------------------------------------------------------------------------

def _depth(x: np.ndarray) -> np.ndarray:
    v = np.cumprod(1 + x, 1)
    return (v / np.maximum(np.maximum.accumulate(v, 1), 1.0) - 1).min(1)


READ = {"sharpe": ("Sharpe", lambda x: x.mean(1) / np.maximum(x.std(1), 1e-12) * math.sqrt(252)), "return": ("Return a year", lambda x: np.prod(1 + x, 1) ** (252 / x.shape[1]) - 1),
        "fall": ("Worst fall", _depth), "calmar": ("Return over worst fall", lambda x: (np.prod(1 + x, 1) ** (252 / x.shape[1]) - 1) / np.maximum(-_depth(x), 1e-3))}
READ["skill"] = ("Skill Sharpe", READ["sharpe"][1])


def versus(spec: Strategy, settings: Settings, others: list[str], sims: int = 2000, read: str = "sharpe", start: str | None = None, end: str | None = None, wrong: float = 0.05) -> dict:
    """The chance that this strategy is really better than each other one on the same names and days, by the statistic chosen. All are redrawn together, in runs of days, so what they share cancels.
    `wrong`: how often to call one better by mistake, shared over the rivals."""
    if len(others) > 12:
        raise ValueError("Choose at most 12")
    if read not in READ:
        raise ValueError(f"Compare by {', '.join(READ)}")
    if not 0.001 <= wrong <= 0.5:
        raise ValueError("Wrong this often is 0.1% to 50%")
    run = tested(spec, settings)
    a, dates, market = run.daily, run.prep.panel.dates, run.market
    rivals, failed = [("Holding the same names", market)], []
    for sid in dict.fromkeys(others):
        s = store.get(sid)
        try:
            eq = simulate(Strategy(**s["spec"]), run.prep, settings).equity
            rivals.append((s["name"], np.diff(eq) / eq[:-1]))
        except (Refusal, ValueError) as exc:
            failed.append({"name": s["name"], "reason": getattr(exc, "reason", str(exc))})
    lo, hi = (int(dates[1:].searchsorted(pd.Timestamp(start))) if start else 0), (int(dates[1:].searchsorted(pd.Timestamp(end), "right")) if end else len(a))
    if hi - lo < 60:
        raise Refusal("Fewer than 60 days between those dates.", [f"the test runs from {dates[0].date()} to {dates[-1].date()}"])
    a, market, dates, rivals = a[lo:hi], market[lo:hi], dates[lo:hi + 1], [(n, b[lo:hi]) for n, b in rivals]
    word, stat = READ[read]
    seen = (lambda x: edge.split(x, market)[0]) if read == "skill" else (lambda x: x)
    pick = edge._blocks(np.random.default_rng([settings.seed, 33]), len(a), min(max(sims, 200), 5000), 10)
    drawn = lambda x: np.concatenate([stat(x[pick[i:i + 250]]) for i in range(0, len(pick), 250)])
    one = lambda x: float(stat(seen(x)[None])[0])
    mine, level, years = drawn(seen(a)), one(a), dates[1:].year.to_numpy()
    rows, step = [], max(1, len(a) // 500)
    lines = [{"date": str(dates[0].date())}] + [{"date": str(dates[i + 1].date())} for i in range(step - 1, len(a), step)]
    grown = lambda x: np.concatenate([[1.0], np.cumprod(1 + x)[step - 1:: step]])
    for k, (_, b) in enumerate([("This strategy", a), *rivals]):
        for row, v in zip(lines, grown(b), strict=True):
            row[f"s{k}"] = float(v)
    for name, b in rivals:
        base = {"name": name, "result": one(b), "of": len(np.unique(years))}
        if np.abs(a - b).max() < 1e-12:
            rows.append({**base, "gap": 0.0, "low": 0.0, "high": 0.0, "better": 0.5, "same": True, "years": 0, "together": 1.0})
            continue
        boot = mine - drawn(seen(b))
        by_year = [np.prod(1 + a[years == y]) > np.prod(1 + b[years == y]) for y in np.unique(years)]
        rows.append({**base, "gap": level - base["result"], "low": float(np.percentile(boot, 5)), "high": float(np.percentile(boot, 95)), "better": float((boot > 0).mean() + (boot == 0).mean() / 2), "same": False, "years": int(sum(by_year)), "together": float(np.corrcoef(a, b)[0, 1]) if b.std() > 1e-12 else 0.0})
    return {"read": word, "result": level, "sharpe": edge.sharpe(a), "rows": rows, "failed": failed, "line": lines, "needed": 1 - wrong / max(len(rivals), 1), "period": [str(run.prep.panel.dates[0].date()), str(run.prep.panel.dates[-1].date())]}


ASK = {"shock": lambda s, st, o: shock(s, st, o), "markets": lambda s, st, o: markets(s, st, o.get("markets") or [], bool(o.get("each"))), "money": lambda s, st, o: money(s, st, *(type(d)(o[k]) if o.get(k) is not None else d for k, d in (("fall", 0.2), ("chance", 0.05), ("years", 3), ("kept", 1.0)))),
       "challenge": lambda s, st, o: challenge(s, st, o.get("rules") or {}, float(o.get("kept") if o.get("kept") is not None else 1), "redrawn" if o.get("past") == "redrawn" else "real"), "versus": lambda s, st, o: versus(s, st, list(o.get("strategies") or []), read=str(o.get("read") or "sharpe"), start=o.get("start") or None, end=o.get("end") or None, wrong=float(o.get("wrong") or 0.05))}
