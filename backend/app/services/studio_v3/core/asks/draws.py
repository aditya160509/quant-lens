"""One run is one draw: the same strategy made again with its accidents changed, one trade left out, a day's choices opened up, and prices that cannot be trusted taken away.
Also how its numbers stood before and after a date, near its limits, and by the money it could have carried."""

from __future__ import annotations

import itertools
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from .. import compile as C
from .. import edge, engine, formula
from ..backtest import Refusal, _effective, simulate
from ..options import Answer, Opt
from ..validate import cores
from .why import OPEN, _measure, parts

if TYPE_CHECKING:
    from ..suite import Case

E = engine
RULES_ONLY = "A Python strategy decides for itself as it runs, so this cannot be changed from outside."


def _day(c: Case, text: str) -> int:
    try:
        t = int(c.dates.searchsorted(pd.Timestamp(str(text).strip()), "right")) - 1
    except ValueError as exc:
        raise Refusal("Write a date like 2020-03-16.", ["year, month, day"]) from exc
    if not 0 <= t < len(c.dates):
        raise Refusal("The run has no such day.", [f"it runs from {c.dates[0].date()} to {c.dates[-1].date()}"])
    return t


def _lines(c: Case, **curves) -> list[dict]:
    step = max(1, len(c.dates) // 700)
    keep = sorted({*range(0, len(c.dates), step), len(c.dates) - 1})
    return [{"date": str(c.dates[i].date()), **{k: float(v[i]) if np.isfinite(v[i]) else None for k, v in curves.items()}} for i in keep]


def _sig(c: Case, **change) -> C.Signals:
    s = c.sig
    return C.Signals(change.get("entries", s.entries), s.exits, change.get("score", s.score), s.stop_dist, s.size_vol)


# --- copies ----------------------------------------------------------------------------------------------------------


def copies(c: Case, o: dict, _result) -> Answer:
    """The run made again many times with what was left to chance drawn anew: which of two equal signals came first, the exact fill, an order that went in a day late, and what trading cost."""
    if c.sig is None:
        raise Refusal(RULES_ONLY, ["rules and formulas can be drawn again"])
    p, sig, moved = c.panel, c.sig, c.settings.fill == "next_open" and o["fills"] > 0
    rng_size = np.where(np.isfinite(p.high - p.low), p.high - p.low, 0.0)

    def draw(k):
        r = c.rng(100, k)
        prep, entries, score = c.prep, sig.entries, sig.score
        if o["ties"]:
            noise = r.random(entries.shape)
            if score is None:
                score = noise
            else:  # places among equals only: the noise is smaller than any real gap between scores
                size = np.nanmax(np.abs(np.where(np.isfinite(score), score, 0.0))) or 1.0
                score = score + noise * size * 1e-10
        if o["late"] > 0:
            slow = (entries != 0) & (r.random(entries.shape) < o["late"])
            entries = np.where(slow, 0, entries).astype(np.int8)
            put = np.zeros_like(entries)
            put[1:] = np.where(slow[:-1], sig.entries[:-1], 0)
            entries = np.where(entries == 0, put, entries).astype(np.int8)
        if moved:
            at = np.clip(p.open + rng_size * o["fills"] * (2 * r.random(p.open.shape) - 1), p.low, p.high)
            prep = replace(c.prep, panel=replace(p, open=at))
        times = float(np.exp(r.uniform(-1, 1) * np.log(o["costs"]))) if o["costs"] > 1 else 1.0
        got = simulate(c.spec, prep, c.settings, sig=_sig(c, entries=entries, score=score), cost_multiple=times)
        return got.equity, _measure(got.equity, got.trades, c.cap)

    made = cores(draw, range(int(o["runs"])))
    eq = np.stack([e for e, _ in made])
    lo, mid, hi = np.quantile(eq, [0.05, 0.5, 0.95], axis=0)
    own, rows = _measure(c.base.equity, c.base.trades, c.cap), []
    for k in ("cagr", "sharpe", "max_drawdown", "trades"):
        v = np.array([m[k] for _, m in made], float)
        rows.append({"metric": k, "value": float(own[k]), "low": float(np.quantile(v, 0.05)), "middle": float(np.median(v)), "high": float(np.quantile(v, 0.95)), "beats": float((v < own[k]).mean() + (v == own[k]).mean() / 2)})
    out = Answer(tables={"copies": [{"run": i + 1, **m} for i, (_, m) in enumerate(made)], "copy_ranges": rows}, charts={"copy_band": _lines(c, tested=c.base.equity, low=lo, middle=mid, high=hi)})
    out.detail["copies"] = {"runs": len(made), "lucky": rows[1]["beats"], "low": rows[0]["low"], "high": rows[0]["high"], "fills": moved, "losing": float((eq[:, -1] < c.cap).mean())}
    return out


# --- leave one trade out ----------------------------------------------------------------------------------------------


def fork(c: Case, o: dict, _result) -> Answer:
    """The run made again without one entry. Every later trade that differs does so because of it."""
    from .. import against, backtest

    if c.sig is None:
        raise Refusal(RULES_ONLY, ["rules and formulas can be forked"])
    t, names = c.base.trades, c.panel.symbols
    want, day = str(o["symbol"]).strip().upper(), str(o["date"]).strip()
    if not want and not day:
        k = int(np.argmax(np.abs(t[:, E.T_PNL])))
    else:
        on = np.ones(len(t), bool)
        if want:
            on &= np.array([names[int(n)] == want for n in t[:, E.T_SYM]])
        if not on.any():
            raise Refusal(f"The run never traded {want}.", ["pick a name from the trade list"])
        far = np.abs(t[:, E.T_ENTRY_BAR] - (_day(c, day) if day else t[np.flatnonzero(on)[np.argmax(np.abs(t[on, E.T_PNL]))], E.T_ENTRY_BAR]))
        k = int(np.argmin(np.where(on, far, np.inf)))
    x = t[k]
    entries = c.sig.entries.copy()
    entries[int(x[E.T_SIGNAL_BAR]), int(x[E.T_SYM])] = 0
    r = simulate(c.spec, c.prep, c.settings, sig=_sig(c, entries=entries))
    rows = against.trades(backtest.trades_table(c.base, c.panel), backtest.trades_table(r, c.panel))
    gone = {"symbol": names[int(x[E.T_SYM])], "entry_date": str(c.dates[int(x[E.T_ENTRY_BAR])].date())}
    self_ = lambda q: q["symbol"] == gone["symbol"] and q["entry_date"] == gone["entry_date"]
    changed = [q for q in rows if not self_(q) and (q["in"] != "Both" or abs(q["gap"]) > 0.02 * max(abs(q["pnl"]), 1.0))]
    resized = [q for q in rows if not self_(q) and q["in"] == "Both" and q not in changed]
    apart = np.flatnonzero(np.abs(r.equity / c.base.equity - 1) > 1e-9)
    was, now = _measure(c.base.equity, t, c.cap), _measure(r.equity, r.trades, c.cap)
    return Answer(tables={"fork_trades": changed[:2000]}, charts={"fork_line": _lines(c, tested=c.base.equity, without=r.equity)}, detail={"fork": {
        **gone, "exit_date": str(c.dates[int(x[E.T_EXIT_BAR])].date()), "pnl": float(x[E.T_PNL]), "was": was, "now": now, "parts": str(c.dates[int(apart[0])].date()) if len(apart) else None, "changed": len(changed), "same": len(resized), "end_gap": float(r.equity[-1] - c.base.equity[-1])}})


# --- a day's choices ---------------------------------------------------------------------------------------------------


def choices(c: Case, o: dict, _result) -> Answer:
    """Every name on one evening: what each condition read, its place in the ranking, and what became of it."""
    if c.sig is None:
        raise Refusal("A Python strategy keeps its reasons in its code.", ["open it in Build and step through that day"])
    tr, names, want = c.base.trades, c.panel.symbols, str(o["symbol"]).strip().upper()
    if want and want not in names:
        raise Refusal(f"{want} is not among the names of this run.", ["it was never looked at"])
    room = _crowded(c)
    t = _day(c, o["date"]) if str(o["date"]).strip() else room
    spec, values, bars = c.spec, c.spec.values(), c.prep.sig_bars
    live = tr[(tr[:, E.T_ENTRY_BAR] <= t) & ((tr[:, E.T_EXIT_BAR] > t) | (tr[:, E.T_REASON] == OPEN))]
    holding = {int(n) for n in live[:, E.T_SYM]}
    took = {int(x[E.T_SYM]) for x in tr[tr[:, E.T_SIGNAL_BAR] == t]}
    raw = C.signals(spec.model_copy(update={"market_filter": "", "frequency": "daily"}), bars, c.dates)
    trades_now = np.isfinite(c.panel.close[t])
    gate = C.market_on(spec, bars, c.dates)[t]
    free = spec.sizing.max_positions and max(int(spec.sizing.max_positions) - len({n for n in holding if not any(int(x[E.T_SYM]) == n and x[E.T_EXIT_BAR] == t + 1 and x[E.T_REASON] in (E.R_SIGNAL, E.R_TIME) for x in live)}), 0)
    fired = [int(n) for n in np.flatnonzero((c.sig.entries[t] != 0) & trades_now)]
    score = c.sig.score[t] if c.sig.score is not None else None
    queue = [n for n in fired if n not in holding]
    if score is not None:
        queue.sort(key=lambda n: -score[n] if np.isfinite(score[n]) else np.inf)
    place = {n: i + 1 for i, n in enumerate(queue)}
    stopped = [e for e in c.base.risk_events if e.get("bar", len(c.dates)) <= t]
    long_rule = spec.entry_long.strip()
    rule = long_rule or spec.entry_short.strip()
    each = parts(rule, values)[0] if rule else []
    read = {}
    for q in each[:8]:
        v = np.asarray(formula.evaluate(q, bars, c.dates, values))[t]
        read[q] = v if v.dtype == bool else np.nan_to_num(v) > 0

    def fate(n):
        if n in took:
            return "Bought" if c.sig.entries[t, n] > 0 else "Sold short"
        if not trades_now[n]:
            return "No price that day"
        if n in holding:
            return "Held already"
        if c.sig.entries[t, n] != 0:
            if stopped:
                return "Trading had stopped"
            if t + 1 >= len(c.dates):
                return "The run ends here"
            if free is not None and spec.sizing.max_positions and place[n] > free:
                return f"No room: {place[n]} of {len(queue)} for {free} place{'' if free == 1 else 's'}"
            return "Order not filled: no cash, or no price the next day"
        if raw.entries[t, n] != 0:
            return "The market rule was off" if not gate[n] else "Not an entry day"
        return "The rule did not fire"

    shown = [*queue, *sorted(holding & set(range(len(names))))]
    shown += [n for n in np.flatnonzero((raw.entries[t] != 0) & trades_now) if n not in shown]
    if want and names.index(want) not in shown:
        shown.insert(0, names.index(want))
    if not want and not shown:
        shown = [int(n) for n in np.flatnonzero(trades_now)[:20]]
    rows = [{"symbol": names[n], "place": place.get(n), "score": float(score[n]) if score is not None and np.isfinite(score[n]) else None, "outcome": fate(n), **{q: bool(v[n]) for q, v in read.items()}} for n in dict.fromkeys(int(n) for n in shown)][:300]
    asked = next((r for r in rows if r["symbol"] == want), None)
    fails = [q for q in read if asked and not asked[q]]
    return Answer(tables={"day_choices": rows}, detail={"choices": {"date": str(c.dates[t].date()), "before": str(c.dates[max(t - 1, 0)].date()), "after": str(c.dates[min(t + 1, len(c.dates) - 1)].date()), "signals": len(fired), "bought": len(took), "free": int(free) if spec.sizing.max_positions else None,
                                                                    "symbol": want or None, "why": asked["outcome"] if asked else None, "fails": fails, "rules": list(read)}})


def _crowded(c: Case) -> int:
    """The day with most signals left without a place: the one worth opening first."""
    code = {(int(x[E.T_SIGNAL_BAR]), int(x[E.T_SYM])) for x in c.base.trades}
    fired = (c.sig.entries != 0) & np.isfinite(c.panel.close)
    n = fired.sum(axis=1)
    for t, _ in code:
        n[t] -= 1
    n[-1] = 0
    busy = {t for t, _ in code}
    return max(busy, key=lambda t: (n[t], t))


# --- doubtful prices ----------------------------------------------------------------------------------------------------


def suspects(c: Case, jump: float, stuck: int) -> list[tuple[str, np.ndarray]]:
    """(what is wrong, days by names) for prices that may never have traded."""
    p = c.panel
    o, h, low, close, v = p.open, p.high, p.low, p.close, p.volume
    live = np.isfinite(close)
    with np.errstate(invalid="ignore", divide="ignore"):
        outside = live & ((o > h * 1.0005) | (o < low * 0.9995) | (close > h * 1.0005) | (close < low * 0.9995))
        r = np.full(close.shape, np.nan)
        r[1:] = close[1:] / close[:-1] - 1
        back = np.zeros(close.shape, bool)
        back[1:-1] = (np.abs(r[1:-1]) > jump) & (np.abs(close[2:] / close[:-2] - 1) < 0.25 * np.abs(r[1:-1]))
        spike = np.zeros(close.shape, bool)
        spike[1:-1] = (np.maximum(h[1:-1] / np.maximum(close[:-2], close[1:-1]) - 1, 1 - low[1:-1] / np.minimum(close[:-2], close[1:-1])) > jump)
        still = np.zeros(close.shape, bool)
        still[1:] = close[1:] == close[:-1]
    run, flat = np.zeros(close.shape[1], int), np.zeros(close.shape, bool)
    for t in range(len(close)):
        run = np.where(still[t], run + 1, 0)
        flat[t] = run >= stuck
    return [("Price outside the day's range", outside), (f"A jump above {jump:.0%} gone the next day", back), (f"A spike above {jump:.0%} inside the day", spike), (f"Stuck for {stuck} days", flat), ("No volume", live & ~(v > 0) & np.isfinite(v))]


def doubtful(c: Case, o: dict, _result) -> Answer:
    """Trades whose entry or exit fell on a day with a suspect price, and the run without them."""
    t, found = c.base.trades, suspects(c, float(o["jump"]), int(o["stuck"]))
    n, a, b = t[:, E.T_SYM].astype(int), t[:, E.T_ENTRY_BAR].astype(int), t[:, E.T_EXIT_BAR].astype(int)
    why = [[] for _ in range(len(t))]
    for name, bad in found:
        for k in np.flatnonzero(bad[a, n]):
            why[k].append(f"{name}, at entry")
        for k in np.flatnonzero(bad[b, n]):
            why[k].append(f"{name}, at exit")
    hit = np.array([bool(w) for w in why])
    total = float(t[:, E.T_PNL].sum())
    rows = [{"symbol": c.panel.symbols[int(x[E.T_SYM])], "entry_date": str(c.dates[int(x[E.T_ENTRY_BAR])].date()), "exit_date": str(c.dates[int(x[E.T_EXIT_BAR])].date()), "return": float(x[E.T_RET]), "pnl": float(x[E.T_PNL]), "reason": "; ".join(w)} for x, w in zip(t[hit], [w for w in why if w], strict=True)]
    rows.sort(key=lambda r: -abs(r["pnl"]))
    d = {"trades": int(hit.sum()), "of": len(t), "pnl": float(t[hit, E.T_PNL].sum()), "total": total, "days": {name: int(bad[:, c.traded].sum()) for name, bad in found}}
    out = Answer(tables={"doubtful_trades": rows, "doubtful_days": [{"check": name, "days": int(bad[:, c.traded].sum()), "names": int(bad[:, c.traded].any(axis=0).sum())} for name, bad in found]})
    if hit.any() and c.sig is not None:
        entries = c.sig.entries.copy()
        entries[t[hit, E.T_SIGNAL_BAR].astype(int), n[hit]] = 0
        r = simulate(c.spec, c.prep, c.settings, sig=_sig(c, entries=entries))
        d |= {"was": _measure(c.base.equity, t, c.cap), "now": _measure(r.equity, r.trades, c.cap)}
        out.charts["doubtful_line"] = _lines(c, tested=c.base.equity, without=r.equity)
    out.detail["doubtful"] = d
    return out


# --- before and after a date -----------------------------------------------------------------------------------------------


def _side(eq: np.ndarray, t: np.ndarray, bench: np.ndarray | None) -> dict:
    r, m = np.diff(eq) / eq[:-1], _measure(eq, t, eq[0])
    return {**m, "volatility": float(r.std(ddof=1) * np.sqrt(252)), "win_rate": float((t[:, E.T_PNL] > 0).mean()) if len(t) else None, "average_trade": float(t[:, E.T_RET].mean()) if len(t) else None, "ahead": m["cagr"] - (float(bench[-1] / bench[0]) ** (252 / len(bench)) - 1) if bench is not None and np.isfinite(bench[0]) else None}


def _falls(q: np.ndarray) -> np.ndarray:
    grown = np.cumprod(1 + q, axis=1)
    return (grown / np.maximum(np.maximum.accumulate(grown, axis=1), 1) - 1).min(axis=1)


def before_after(c: Case, o: dict, _result) -> Answer:
    """Every main statistic on both sides of a date, and how often two stretches cut at random from the whole run differ as much."""
    t = _day(c, o["date"]) if str(o["date"]).strip() else len(c.dates) // 2
    n = len(c.dates)
    if min(t, n - 1 - t) < 40:
        raise Refusal("One side has fewer than 40 days.", ["pick a date nearer the middle"])
    tr, eq, b = c.closed, c.base.equity, c.prep.benchmark
    first = tr[:, E.T_ENTRY_BAR] <= t
    left, right = _side(eq[: t + 1], tr[first], b[: t + 1] if b is not None else None), _side(eq[t:], tr[~first], b[t:] if b is not None else None)
    pick, r = edge._blocks(c.rng(110), n - 1, 1000, 10), c.daily
    x, y = r[pick[:, :t]], r[pick[:, t:]]
    stat = {"sharpe": lambda q: q.mean(1) / np.maximum(q.std(1), 1e-12) * np.sqrt(252), "cagr": lambda q: np.exp(np.log1p(np.maximum(q, -0.999)).mean(1) * 252) - 1, "volatility": lambda q: q.std(1) * np.sqrt(252),
            "max_drawdown": _falls}
    rows = []
    for k in ("sharpe", "cagr", "ahead", "max_drawdown", "volatility", "win_rate", "average_trade", "trades"):
        p = None
        if k in stat:
            gap = np.abs(stat[k](y) - stat[k](x))
            p = float((1 + (gap >= abs(right[k] - left[k])).sum()) / 1001)
        rows.append({"metric": k, "before": left[k], "after": right[k], "p": p})
    return Answer(tables={"before_after": rows}, charts={"split_line": _lines(c, before=np.where(np.arange(n) <= t, eq, np.nan), after=np.where(np.arange(n) >= t, eq, np.nan))}, detail={"split": {"date": str(c.dates[t].date()), "before": left["sharpe"], "after": right["sharpe"], "p": rows[0]["p"]}})


# --- limits -----------------------------------------------------------------------------------------------------------------


def limits(c: Case, o: dict, _result) -> Answer:
    """How close the run came to the reader's limits, and every stretch it spent past one."""
    from app.services.factors_v2.core import data_loader

    from .why import _daily_profit

    eq = c.base.equity
    _, held = c.once("daily_profit", lambda: _daily_profit(c.base.trades, pd.DataFrame(c.panel.close).ffill().to_numpy(), len(c.dates), len(c.panel.symbols), OPEN))
    each = np.abs(held) / eq[:, None]
    top, who = each.max(axis=1), each.argmax(axis=1)
    lines = {"gross": c.base.gross_exposure, "name": top, "fall": 1 - eq / np.maximum.accumulate(eq), "day": np.concatenate([[0.0], np.maximum(-c.daily, 0)])}
    try:
        of = data_loader.load_sector_maps()["sector"]
    except (OSError, ValueError):
        of = {}
    names = np.array([of.get(s) or "" for s in c.panel.symbols])
    if len(known := sorted(set(names) - {""})):  # a name with no sector on file counts towards none
        lines["sector"] = np.stack([each[:, names == g].sum(axis=1) for g in known]).max(axis=0)
    words = {"gross": "Invested", "sector": "One sector", "name": "One name", "fall": "Fall from the high", "day": "Loss in a day"}
    rows, breaches = [], []
    for k, v in lines.items():
        bar = float(o[k])
        over = v > bar * 1.001  # buying costs a little more than the order
        at = int(np.argmax(v))
        rows.append({"limit": words[k], "bound": bar, "highest": float(v[at]), "usual": float(np.median(v)), "used": float(v[at] / bar) if bar else None, "date": str(c.dates[at].date()), "days_over": int(over.sum())})
        i = 0
        while over.any() and i < len(over):
            if not over[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(over) and over[j + 1]:
                j += 1
            m = i + int(np.argmax(v[i:j + 1]))
            traded = [c.panel.symbols[int(x[E.T_SYM])] for x in c.base.trades if x[E.T_ENTRY_BAR] == i]
            cause = f"{c.panel.symbols[who[m]]} grew" if k == "name" and not traded else f"bought {', '.join(traded[:3])}" if traded and k in ("gross", "name", "sector") else "prices moved" if k in ("gross", "name", "sector") else f"{c.panel.symbols[int(np.argmin(np.diff(held, axis=0, prepend=held[:1])[m]))]} fell most that day" if each[m].any() else ""
            breaches.append({"limit": words[k], "from": str(c.dates[i].date()), "to": str(c.dates[j].date()), "days": j - i + 1, "highest": float(v[m]), "cause": cause})
            i = j + 1
    breaches.sort(key=lambda r: r["from"])
    return Answer(tables={"limit_use": rows, "limit_breaches": breaches[:2000]}, charts={"limit_line": _lines(c, **{k: v for k, v in lines.items() if k != "day"})}, detail={"limits": {"broken": [r["limit"] for r in rows if r["days_over"]], "breaches": len(breaches)}})


# --- room by year ------------------------------------------------------------------------------------------------------------


def room(c: Case, o: dict, _result) -> Answer:
    """The account each year could have carried with 19 orders in 20 under a share of the name's day."""
    t, vol = c.base.trades, pd.DataFrame(c.panel.volume).rolling(20, min_periods=1).mean().shift(1).to_numpy()
    n, rows, all_ = t[:, E.T_SYM].astype(int), [], []
    for col, ok in ((E.T_ENTRY_BAR, np.ones(len(t), bool)), (E.T_EXIT_BAR, t[:, E.T_REASON] != OPEN)):
        bar = t[ok, col].astype(int)
        with np.errstate(invalid="ignore", divide="ignore"):
            all_.append(np.c_[c.dates[bar].year.to_numpy(), c.base.equity[np.maximum(bar - 1, 0)] * float(o["share"]) / (t[ok, E.T_SHARES] / vol[bar, n[ok]])])
    every = np.concatenate(all_)
    every = every[np.isfinite(every[:, 1]) & (every[:, 1] > 0)]
    if not len(every):
        raise Refusal("No volume is known for these names.", ["the price file holds no volume for them"])
    for y in np.unique(every[:, 0]):
        v = every[every[:, 0] == y, 1]
        if len(v) >= 5:
            rows.append({"year": int(y), "room": float(np.quantile(v, 0.05)), "middle": float(np.median(v)), "orders": len(v)})
    if not rows:
        raise Refusal("No year has five orders.", ["the strategy trades too seldom for this"])
    return Answer(tables={"room_years": rows}, detail={"room": {"least": min(rows, key=lambda r: r["room"]), "last": rows[-1], "share": float(o["share"])}})


# --- being short ---------------------------------------------------------------------------------------------------------------


def short_costs(c: Case, o: dict, _result) -> Answer:
    """Short trades charged by how thin and how jumpy the name was, and refused where nobody would have lent it. The rates are the reader's guess: daily prices hold none."""
    t = c.base.trades
    on = t[:, E.T_DIR] < 0
    if not on.any():
        raise Refusal("The strategy is never short.", ["this is about the cost of borrowing shares"])
    p = c.panel
    s, n = np.maximum(t[:, E.T_SIGNAL_BAR].astype(int), 0), t[:, E.T_SYM].astype(int)
    dollars = pd.DataFrame(p.close * p.volume).rolling(20, min_periods=5).mean().to_numpy()
    jumpy = pd.DataFrame(p.close).pct_change(fill_method=None).rolling(60, min_periods=20).std().to_numpy() * np.sqrt(252)
    thin_all, wild_all = dollars < o["thin"] * 1e6, jumpy > o["jumpy"]
    thin, wild = thin_all[s, n], wild_all[s, n]
    rate = o["easy"] + o["extra"] * (thin.astype(float) + wild)
    days = np.maximum(t[:, E.T_EXIT_BAR] - t[:, E.T_ENTRY_BAR], 1)
    was = float(c.settings.costs.borrow_bps) / 1e4
    size = t[:, E.T_SHARES] * t[:, E.T_ENTRY_PX]
    fee = np.where(on, size * (rate - was) * days / 252, 0.0)
    barred = on & thin & wild & bool(o["bar"])
    rows = []
    for name, k in (("Easy to borrow", on & ~thin & ~wild), ("Thin or jumpy", on & (thin ^ wild)), ("Thin and jumpy", on & thin & wild)):
        if k.any():
            rows.append({"names": name, "trades": int(k.sum()), "rate": float(rate[k].mean()), "pnl": float(t[k, E.T_PNL].sum()), "after": 0.0 if barred[k].all() and o["bar"] else float((t[k, E.T_PNL] - fee[k]).sum()), "refused": bool(barred[k].any())})
    eq, trades = c.base.equity, t
    if barred.any() and c.sig is not None:
        entries = np.where((c.sig.entries < 0) & thin_all & wild_all, 0, c.sig.entries).astype(np.int8)
        r = simulate(c.spec, c.prep, c.settings, sig=_sig(c, entries=entries))
        eq, trades = r.equity, r.trades
        s2, n2 = trades[:, E.T_SIGNAL_BAR].astype(int), trades[:, E.T_SYM].astype(int)
        rate2 = o["easy"] + o["extra"] * (thin_all[s2, n2].astype(float) + wild_all[s2, n2])
        fee = np.where(trades[:, E.T_DIR] < 0, trades[:, E.T_SHARES] * trades[:, E.T_ENTRY_PX] * (rate2 - was) * np.maximum(trades[:, E.T_EXIT_BAR] - trades[:, E.T_ENTRY_BAR], 1) / 252, 0.0)
    paid = np.zeros(len(eq) + 1)
    for x, f in zip(trades, fee, strict=True):  # a fee is spread over the days it is owed for, as a share of the account that day
        a, b = int(x[E.T_ENTRY_BAR]), max(int(x[E.T_EXIT_BAR]), int(x[E.T_ENTRY_BAR]) + 1)
        paid[a:b] += f / (b - a) / eq[min(a, len(eq) - 1)]
    after = eq * np.cumprod(1 - paid[:-1])
    if c.sig is None and barred.any():
        raise Refusal(RULES_ONLY, ["switch off Refuse the hardest to see the fees alone"])
    return Answer(tables={"short_names": rows}, charts={"short_line": _lines(c, tested=c.base.equity, charged=after)}, detail={"shorts": {"was": _measure(c.base.equity, t, c.cap), "now": _measure(after, trades, c.cap), "refused": int(barred.sum()), "shorts": int(on.sum()), "fees": float(fee.sum())}})


# --- a region of settings ----------------------------------------------------------------------------------------------------------


def _planned_orders(r: E.Result) -> np.ndarray:
    """(bar, name, money: bought above zero, sold below) of the orders that fill at the day's one price. Stops and targets fill at their own moment and cross with nothing."""
    t, d = r.trades, r.trades[:, E.T_DIR]
    out = np.isin(t[:, E.T_REASON], (E.R_SIGNAL, E.R_TIME))
    buys = np.c_[t[:, E.T_ENTRY_BAR], t[:, E.T_SYM], d * t[:, E.T_SHARES] * t[:, E.T_ENTRY_PX]]
    return np.concatenate([buys, np.c_[t[out, E.T_EXIT_BAR], t[out, E.T_SYM], -d[out] * t[out, E.T_SHARES] * t[out, E.T_EXIT_PX]]])


def _crossed(orders: np.ndarray, days: int) -> tuple[np.ndarray, float]:
    """(money each day that need not reach the market because another setting wants the opposite, its part of all orders)."""
    g = pd.DataFrame(orders, columns=["bar", "sym", "money"])
    g = g.assign(size=g["money"].abs()).groupby(["bar", "sym"], as_index=False).sum()
    spare = g["size"] - g["money"].abs()
    return np.bincount(g["bar"].astype(int), spare, days), float(spare.sum() / max(g["size"].sum(), 1e-9))


def blend(c: Case, o: dict, _result) -> Answer:
    """The settings around the present one, each traded with an equal part of the money, beside the one setting. What one setting buys and another sells at the same fill is crossed inside the account and pays no costs."""
    move, n = c.moving(), int(o["each"])
    if not move:
        raise Refusal("The strategy has no settings to vary.", ["give a rule a named number in Build"])
    axes = {}
    for k, d in move.items():
        whole = float(d.value).is_integer() and float(d.step or 1).is_integer()
        vals = [d.value * (1 + float(o["reach"]) * x) for x in np.linspace(-1, 1, n)]
        vals = [round(v) if whole else v for v in vals]
        axes[k] = sorted({min(max(v, d.min), d.max) if d.min is not None and d.max is not None and d.min < d.max else v for v in vals})
    grid = [dict(zip(axes, v, strict=True)) for v in itertools.product(*axes.values())]
    if len(grid) > 64:  # the nearest 64 to the present setting
        far = lambda g: sum(((g[k] - move[k].value) / (abs(move[k].value) or 1)) ** 2 for k in g)
        grid = sorted(grid, key=far)[:64]

    def play(g):
        try:
            r = simulate(c.spec, c.prep, c.settings, params=g)
            return r.equity, _planned_orders(r)
        except (Refusal, ValueError):
            return None

    got = [(g, e) for g, e in zip(grid, cores(play, grid), strict=True) if e is not None]
    if len(got) < 2:
        raise Refusal("Fewer than two of the settings around it can be run.", ["widen the reach"])
    eq = np.stack([e for _, (e, _) in got])
    whole = eq.mean(axis=0)
    spared, part = _crossed(np.concatenate([o for _, (_, o) in got]), len(c.dates))
    p = _effective(c.spec, c.settings)
    spared *= (p.commission_bps + p.slippage_bps) / 1e4 / len(got)
    grown, saved = whole / whole[0], 0.0
    if spared.any():
        saved = np.cumsum(spared / grown) * grown  # costs not paid stay in the account and grow with it
        whole = whole + saved
        saved = float(saved[-1])
    none = np.empty((0, E.NT))
    rows = [{"setting": ", ".join(f"{k} {v:g}" for k, v in g.items()), **_measure(e, none, c.cap)} for g, (e, _) in got]
    for r in rows:
        r.pop("trades")
    rows.sort(key=lambda r: -r["sharpe"])
    now, was = _measure(whole, none, c.cap), _measure(c.base.equity, none, c.cap)
    return Answer(tables={"blend_settings": rows}, charts={"blend_line": _lines(c, tested=c.base.equity, blend=whole, low=eq.min(axis=0), high=eq.max(axis=0))}, detail={"blend": {"was": was, "now": now, "settings": len(got), "beats": float(np.mean([r["sharpe"] < was["sharpe"] for r in rows])), "worst": rows[-1]["sharpe"], "crossed": part, "saved": saved}})


_DATE = Opt("date", "Day", "", kind="text")
ASKS = {
    "copies": ((Opt("runs", "Copies", 200, 50, 1000, 50), Opt("ties", "Equal ranks in another order", True, kind="switch"), Opt("fills", "Fills moved, of the day's range", 0.1, 0, 0.5, 0.05, "share"), Opt("late", "Entries a day late", 0.1, 0, 0.5, 0.05, "share"), Opt("costs", "Costs up to", 2.0, 1, 5, 0.5, unit="× and as far below")), copies),
    "fork": ((Opt("symbol", "Name", "", kind="text"), _DATE), fork),
    "choices": ((_DATE, Opt("symbol", "Why not", "", kind="text")), choices),
    "doubtful": ((Opt("jump", "A jump above", 0.25, 0.05, 1, 0.05, "share"), Opt("stuck", "Stuck for", 5, 2, 30, unit="days")), doubtful),
    "before_after": ((_DATE,), before_after),
    "limits": ((Opt("gross", "Invested at most", 1.0, 0.1, 5, 0.05, "share"), Opt("name", "In one name", 0.2, 0.01, 1, 0.01, "share"), Opt("sector", "In one sector", 0.4, 0.05, 1, 0.05, "share"), Opt("fall", "Fall at most", 0.2, 0.01, 1, 0.01, "share"), Opt("day", "Lost in a day", 0.05, 0.005, 0.5, 0.005, "share")), limits),
    "room": ((Opt("share", "Orders under, of a day", 0.01, 0.001, 0.2, 0.001, "share"),), room),
    "short_costs": ((Opt("easy", "Usual rate a year", 0.005, 0, 0.2, 0.005, "share"), Opt("extra", "More for thin, more for jumpy", 0.05, 0, 1, 0.01, "share"), Opt("thin", "Thin under, $ million a day", 5, 0.1, 500, 0.1), Opt("jumpy", "Jumpy above, volatility", 0.6, 0.1, 3, 0.05, "share"), Opt("bar", "Refuse the hardest", True, kind="switch")), short_costs),
    "blend": ((Opt("each", "Values of each setting", 5, 2, 9), Opt("reach", "How far either side", 0.2, 0.02, 0.6, 0.02, "share")), blend),
}
