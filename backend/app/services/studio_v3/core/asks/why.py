"""Why it made money: what each rule adds, what separates the winners, the signals left behind, and which names made or lost it between two dates."""

from __future__ import annotations

import ast
import math
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from numba import njit
from scipy import stats as st

from .. import compile as C
from .. import edge, engine, fills, formula
from ..backtest import Refusal, simulate
from ..options import Answer, Opt
from ..validate import cores

if TYPE_CHECKING:
    from ..suite import Case

E = engine
OPEN = E.R_OPEN


# --- what each rule adds -----------------------------------------------------------------------------------------


def parts(rule: str, params: dict) -> tuple[list[str], str]:
    """The conditions a rule joins at its top level, and the word that joins them ("&", "|", or "" for a single one)."""
    top, op = formula.parse(rule, params).body, None
    if isinstance(top, ast.BinOp) and isinstance(top.op, (ast.BitAnd, ast.BitOr)):
        op = type(top.op)

    def flat(n):
        return flat(n.left) + flat(n.right) if isinstance(n, ast.BinOp) and op and isinstance(n.op, op) else [n]

    return [ast.unparse(n) for n in flat(top)], {ast.BitAnd: "&", ast.BitOr: "|"}.get(op, "")


def without(spec) -> list[tuple[str, str, object]]:
    """(part of the strategy, what is taken out, the strategy without it), one change each."""
    out, coded = [], bool(spec.code.strip())
    drop = lambda part, name, **change: out.append((part, name, spec.model_copy(update=change)))
    leaves = lambda part, name, what, **change: out.append((part, name, spec.model_copy(update={what: getattr(spec, what).model_copy(update=change)})))
    if not coded:
        for role, word in (("entry_long", "Entry"), ("entry_short", "Short entry"), ("exit_long", "Exit"), ("exit_short", "Short exit"), ("market_filter", "Market rule"), ("scale_in", "Add to winners")):
            rule = getattr(spec, role).strip()
            if not rule:
                continue
            each, joined = parts(rule, spec.values())
            for i, text in enumerate(each if len(each) > 1 else []):
                drop(word, text, **{role: f" {joined} ".join(f"({p})" for k, p in enumerate(each) if k != i)})
            if not role.startswith("entry") and len(each) == 1:
                drop(word, rule, **{role: ""})
            elif role.startswith("exit"):
                drop(word, "the whole rule", **{role: ""})
        if spec.score.strip():
            drop("Ranking", spec.score, score="")
        if spec.frequency != "daily":
            drop("Timing", "entries only at the start of a week" if spec.frequency == "week_start" else "entries only at the start of a month", frequency="daily")
        if spec.sizing.mode != "equal" and not coded:
            leaves("Size", spec.sizing.mode.replace("_", " "), "sizing", mode="equal")
    e, needs_stop = spec.exits, spec.sizing.mode == "risk"
    shares = lambda v: f"{v:.3g}" if v >= 1 else f"{v * 100:.3g}%"
    for key, word in (("stop", "stop at {}"), ("stop_atr", "stop at {} × ATR"), ("target", "target at {}"), ("trail", "trailing stop at {}"), ("time_stop", "out after {} days"), ("breakeven", "stop to entry after {}"), ("scale_at", "sells a part at {}"), ("scale_at2", "sells a second part at {}")):
        v = getattr(e, key, 0)
        if v and not (needs_stop and key in ("stop", "stop_atr")):
            leaves("Exit", word.format(f"{v:g}" if key in ("stop_atr", "time_stop") else shares(v)), "exits", **{key: 0})
    for key, word in (("opposite_signal", "out on the opposite signal"), ("end_of_week", "out at the end of the week")):
        if getattr(e, key, False):
            leaves("Exit", word, "exits", **{key: False})
    for key, word in (("max_drawdown", "stops trading after a fall of {}"), ("max_daily_loss", "stops trading after a day of -{}"), ("max_position", "at most {} in a name"), ("max_gross", "at most {} invested")):
        if v := getattr(spec.risk, key, 0):
            leaves("Limit", word.format(shares(v)), "risk", **{key: 0})
    if spec.risk.cooldown_losses:
        leaves("Limit", f"rests after {spec.risk.cooldown_losses} losses", "risk", cooldown_losses=0)
    return out


def _measure(eq: np.ndarray, trades: np.ndarray, cap: float) -> dict:
    peak = np.maximum.accumulate(eq)
    return {"sharpe": edge.sharpe(np.diff(eq) / eq[:-1]), "cagr": float(max(eq[-1], 1e-9) / cap) ** (252 / len(eq)) - 1, "max_drawdown": float((eq / peak - 1).min()), "trades": len(trades)}


READ = {"sharpe": "Sharpe", "cagr": "Return a year", "max_drawdown": "Worst fall"}


def rules(c: Case, o: dict, _result) -> Answer:
    """The strategy traded again with one thing taken out each time. What a part adds is the difference, with the chance that it is no accident."""
    ways = without(c.spec)
    if not ways:
        raise Refusal("There is nothing to take out: the strategy has one entry condition and no exit, filter or limit.", ["Python rules cannot be taken apart; their exits and limits can"])
    if c.spec.code.strip():
        ways = ways[:8]

    def play(way):
        try:
            return simulate(way[2], c.prep, c.settings)
        except (Refusal, ValueError):
            return None

    full, key = _measure(c.base.equity, c.base.trades, c.cap), o["reads"]
    pick, rows = edge._blocks(c.rng(61), len(c.daily), int(o["runs"]), 10), []
    level = lambda x: np.concatenate([_sharpes(x[pick[i:i + 250]]) for i in range(0, len(pick), 250)])
    mine = level(c.daily)
    for (part, name, _), r in zip(ways, cores(play, ways), strict=True):
        if r is None:
            continue
        got, other = _measure(r.equity, r.trades, c.cap), np.diff(r.equity) / r.equity[:-1]
        gap = mine - level(other) if np.isfinite(other).all() else np.zeros(1)
        rows.append({"rule": name, "part": part, "adds": full[key] - got[key], "chance": float((gap > 0).mean() + (gap == 0).mean() / 2), "same": bool(np.array_equal(r.equity, c.base.equity)),
                     **{f"without_{k}": v for k, v in got.items()}})
    rows.sort(key=lambda r: -r["adds"])
    return Answer(tables={"rule_value": rows}, detail={"rules": {"full": full, "reads": key, "idle": sum(r["same"] for r in rows), "hurts": sum(r["adds"] < 0 and r["chance"] < 0.1 for r in rows)}})


def _sharpes(x: np.ndarray) -> np.ndarray:
    sd = x.std(axis=1, ddof=1)
    return np.divide(x.mean(axis=1), sd, out=np.zeros(len(x)), where=sd > 1e-12) * math.sqrt(252)


# --- values at entry ----------------------------------------------------------------------------------------------

LOOK = (
    ("RSI, 2 days", "rsi(close, 2)"), ("RSI, 14 days", "rsi(close, 14)"), ("Above the 20-day average", "close / sma(close, 20) - 1"), ("Above the 50-day average", "close / sma(close, 50) - 1"), ("Above the 200-day average", "close / sma(close, 200) - 1"),
    ("Return, 1 day", "roc(close, 1)"), ("Return, 5 days", "roc(close, 5)"), ("Return, 1 month", "roc(close, 21)"), ("Return, 3 months", "roc(close, 63)"), ("Return, 6 months", "roc(close, 126)"), ("Return, 12 months", "roc(close, 252)"),
    ("Return, 12 months less the last", "delay(close, 21) / delay(close, 252) - 1"), ("Strength against the other names, 6 months", "rank(roc(close, 126))"), ("Volatility, 20 days", "std(returns, 20)"), ("Volatility, 120 days", "std(returns, 120)"),
    ("Volatility now against a year", "std(returns, 20) / std(returns, 252)"), ("Average range, 14 days", "atr(14) / close"), ("Place in the 20-day range", "(close - lowest(low, 20)) / (highest(high, 20) - lowest(low, 20))"),
    ("Place in the 52-week range", "(close - lowest(low, 252)) / (highest(high, 252) - lowest(low, 252))"), ("Below the 52-week high", "close / highest(high, 252) - 1"), ("Volume against 20 days", "volume / sma(volume, 20)"), ("Volume, 5 days against 60", "sma(volume, 5) / sma(volume, 60)"),
    ("Dollars traded", "sma(close * volume, 20)"), ("Price", "close"), ("Gap at the open", "open / delay(close, 1) - 1"), ("The day's range against normal", "(high - low) / atr(14)"), ("Close within the day's range", "(close - low) / (high - low)"), ("Body of the day", "(close - open) / (high - low)"),
    ("Largest day in a month", "highest(returns, 21)"), ("Smallest day in a month", "lowest(returns, 21)"), ("Hard to trade (Amihud)", "sma(abs(returns) / (close * volume), 21)"), ("Market above its 200-day average", "market / sma(market, 200) - 1"),
    ("Market return, 1 month", "roc(market, 21)"), ("Market return, 1 day", "roc(market, 1)"), ("Market volatility, 20 days", "std(roc(market, 1), 20)"), ("Market below its 52-week high", "market / highest(market, 252) - 1"), ("Return against the market, 3 months", "roc(close, 63) - roc(market, 63)"),
    ("Weekday", "weekday()"), ("Month", "month()"), ("Day of the month", "day_of_month()"),
)


def at_entry(c: Case, expr: str) -> np.ndarray:
    """The formula as each closed trade's signal day read it."""
    t = c.closed
    x = np.asarray(formula.evaluate(expr, c.prep.sig_bars, c.dates, c.spec.values()), dtype=float)
    return x[t[:, E.T_SIGNAL_BAR].astype(int), t[:, E.T_SYM].astype(int)]


def _dealt(rng, n: int, runs: int) -> np.ndarray:
    """Orders to put n trades in, moved six long runs of neighbours at a time. Trades opened together share the market's luck. Where that is so and no value means anything,
    this calls the best of forty real 5 times in 100; dealing the trades one by one does it 36 times in 100."""
    size = max(1, round(n / 6))
    blocks = math.ceil(n / size)
    start = np.argsort(rng.random((runs, blocks)), axis=1) * size
    at = (start[:, :, None] + np.arange(size)).reshape(runs, -1)
    kept = at[at < n].reshape(runs, n)  # the last block is short, whichever place it was dealt
    return (kept + rng.integers(0, n, (runs, 1))) % n


def _ranks(x: np.ndarray) -> np.ndarray:
    r = st.rankdata(x, axis=-1)
    r = r - r.mean(axis=-1, keepdims=True)
    size = np.sqrt((r * r).sum(axis=-1, keepdims=True))
    return np.divide(r, size, out=np.zeros_like(r), where=size > 0)


def _group(ret: np.ndarray, pnl: np.ndarray) -> dict:
    lost = -pnl[pnl < 0].sum()
    return {"trades": len(ret), "win_rate": float((pnl > 0).mean()), "average_trade": float(ret.mean()), "pnl": float(pnl.sum()), "profit_factor": float(pnl[pnl > 0].sum() / lost) if lost > 0 else None}


def entry_value(c: Case, o: dict, _result) -> Answer:
    """Trades split by what a formula read on their signal day, and the account if only part of that range had been traded."""
    value = at_entry(c, o["formula"])
    ok = np.isfinite(value)
    if ok.sum() < 10:
        raise Refusal("Fewer than 10 trades have a value for this.", ["the formula needs more history than the strategy waits for", "the run has few trades"])
    t, v = c.closed[ok], value[ok]
    order = np.argsort(t[:, E.T_SIGNAL_BAR], kind="stable")
    t, v = t[order], v[order]
    ret, pnl = t[:, E.T_RET], t[:, E.T_PNL]
    edges = np.unique(np.quantile(v, np.linspace(0, 1, int(o["groups"]) + 1)))
    place = np.clip(np.searchsorted(edges, v, side="right") - 1, 0, max(len(edges) - 2, 0))
    groups = [{"group": k + 1, "from": float(edges[k]), "to": float(edges[min(k + 1, len(edges) - 1)]), **_group(ret[place == k], pnl[place == k])} for k in range(max(len(edges) - 1, 1)) if (place == k).any()]
    r, draws = _ranks(ret), _ranks(v[_dealt(c.rng(62), len(v), 1000)])
    rho = float(_ranks(v) @ r)
    chance = float((1 + (np.abs(draws @ r) >= abs(rho) - 1e-12).sum()) / 1001)
    lo, hi = sorted((float(o["low"]), float(o["high"])))
    out = Answer(tables={"entry_groups": groups, "entry_points": [{"symbol": c.panel.symbols[int(x[E.T_SYM])], "date": str(c.dates[int(x[E.T_SIGNAL_BAR])].date()), "value": float(y), "return": float(x[E.T_RET]), "pnl": float(x[E.T_PNL])} for x, y in zip(t, v, strict=True)]},
                 detail={"entry": {"formula": o["formula"], "rho": rho, "p": chance, "missing": int((~ok).sum()), "of": len(value)}})
    if lo > 0 or hi < 1:
        a, b = np.quantile(v, [lo, hi])
        out.detail["entry"]["kept"] = _kept(c, o["formula"], float(a), float(b), out)
    return out


def _kept(c: Case, expr: str, lo: float, hi: float, out: Answer) -> dict:
    """The account traded again taking only entries whose value lies in the range, so the money left free goes to other signals."""
    if c.sig is None:
        raise Refusal("A Python strategy cannot be held to a range here.", ["put the condition in the code"])
    x = np.asarray(formula.evaluate(expr, c.prep.sig_bars, c.dates, c.spec.values()), dtype=float)
    r = simulate(c.spec, c.prep, c.settings, sig=C.Signals(np.where((x >= lo) & (x <= hi), c.sig.entries, 0).astype(np.int8), c.sig.exits, c.sig.score, c.sig.stop_dist, c.sig.size_vol))
    step = max(1, len(c.dates) // 700)
    keep = sorted({*range(0, len(c.dates), step), len(c.dates) - 1})
    out.charts["entry_range"] = [{"date": str(c.dates[i].date()), "tested": float(c.base.equity[i]), "kept": float(r.equity[i])} for i in keep]
    return {"from": lo, "to": hi, **_measure(r.equity, r.trades, c.cap), "was": _measure(c.base.equity, c.base.trades, c.cap)}


def separators(c: Case, o: dict, _result) -> Answer:
    """Forty things a chart shows on the signal day, ranked by how well each tells winners from losers, and how often the best of forty does as well by luck."""
    ret, rows, cols = c.closed[:, E.T_RET], [], []
    if len(ret) < 20:
        raise Refusal("Fewer than 20 closed trades: nothing can be told apart.", ["test more names or a longer period"])
    own = [(f"My formula {i + 1}", f.strip()) for i, f in enumerate(str(o["mine"]).split(";")) if f.strip()]
    for (name, expr), v in zip([*own, *LOOK], cores(lambda x: at_entry(c, x[1]), [*own, *LOOK]), strict=True):
        ok = np.isfinite(v)
        if ok.sum() < max(20, 0.8 * len(v)) or np.ptp(v[ok]) <= 1e-12:
            continue
        cols.append(np.where(ok, v, np.median(v[ok])))
        a, b = np.quantile(v[ok], [1 / 3, 2 / 3])
        low, high = ret[ok & (v <= a)], ret[ok & (v >= b)]
        rows.append({"what": name, "formula": expr, "low_third": float(low.mean()), "high_third": float(high.mean()), "gap": float(high.mean() - low.mean())})
    order = np.argsort(c.closed[:, E.T_SIGNAL_BAR], kind="stable")
    ret = ret[order]
    x, y = _ranks(np.array(cols)[:, order]), _ranks(ret)
    rho = x @ y
    drawn = np.abs(_ranks(ret[_dealt(c.rng(63), len(ret), 1000)]) @ x.T)
    most = drawn.max(axis=1)
    for i, row in enumerate(rows):
        row.update(rho=float(rho[i]), p=float((1 + (drawn[:, i] >= abs(rho[i])).sum()) / 1001), p_any=float((1 + (most >= abs(rho[i])).sum()) / 1001))
    rows.sort(key=lambda r: -abs(r["rho"]))
    return Answer(tables={"separators": rows[: int(o["show"])]}, detail={"separators": {"tried": len(rows), "real": sum(r["p_any"] < 0.05 for r in rows), "trades": len(ret)}})


# --- the signals it left behind -----------------------------------------------------------------------------------


def skipped(c: Case, o: dict, _result) -> Answer:
    """Every signal traded on its own with the same exits, split into those the account took and those it had no room for; and the account with its choice between signals made at random."""
    if c.sig is None:
        raise Refusal("A Python strategy chooses for itself, so there are no signals it left behind.", ["rules and formulas show them"])
    p, sig = engine_params_of(c), c.sig
    entries = np.where(np.isfinite(c.panel.close), sig.entries, 0).astype(np.int8)
    alone = replace(p, size_mode=fills.CASH, size=1.0, max_positions=0, max_position=0, max_gross=0, leverage=1e6, capital=1e9, volume_cap=0, lot=0, max_dd=0, max_daily_loss=0, cooldown_losses=0, max_new_orders=0, financing_bps=0, commission_min=0, impact=0, cash_bps=0)
    every = E.run(c.panel.bars(), entries, sig.exits, alone, stop_dist=sig.stop_dist).trades
    every = every[every[:, E.T_REASON] != OPEN]
    code = lambda t: t[:, E.T_SYM] * 1e7 + t[:, E.T_SIGNAL_BAR]
    left = every[~np.isin(code(every), code(c.base.trades))]
    rows = [{"signals": name, **_group(x[:, E.T_RET], x[:, E.T_RET]), "median": float(np.median(x[:, E.T_RET]))} for name, x in (("Taken", c.closed), ("Left behind", left)) if len(x)]
    for r in rows:
        r.pop("pnl")
    out = Answer(tables={"skipped_groups": rows, "skipped": [{"symbol": c.panel.symbols[int(x[E.T_SYM])], "side": "long" if x[E.T_DIR] > 0 else "short", "signal_date": str(c.dates[int(x[E.T_SIGNAL_BAR])].date()), "exit_date": str(c.dates[int(x[E.T_EXIT_BAR])].date()), "return": float(x[E.T_RET]), "bars": int(x[E.T_EXIT_BAR] - x[E.T_ENTRY_BAR])} for x in left[:5000]]},
                 detail={"skipped": {"signals": len(c.base.trades) + len(left), "left": len(left)}})
    if len(left):
        def draw(k):
            return simulate(c.spec, c.prep, c.settings, sig=C.Signals(sig.entries, sig.exits, c.rng(64, k).random(sig.entries.shape), sig.stop_dist, sig.size_vol)).equity

        runs = [_measure(eq, np.empty(0), c.cap) for eq in cores(draw, range(int(o["runs"])))]
        out.tables["random_picks"] = [{"run": i + 1, "sharpe": r["sharpe"], "cagr": r["cagr"], "max_drawdown": r["max_drawdown"]} for i, r in enumerate(runs)]
        got = np.array([r["sharpe"] for r in runs])
        out.detail["skipped"] |= {"beats": float((got < c.sharpe).mean() + (got == c.sharpe).mean() / 2), "middle": float(np.median(got)), "ranked": bool(c.spec.score.strip())}
    return out


def engine_params_of(c: Case):
    from ..backtest import _effective

    return _effective(c.spec, c.settings)


# --- who made it ---------------------------------------------------------------------------------------------------


@njit(cache=True)
def _daily_profit(trades, close, T, N, tail):
    """Each name's profit on each day, from its trades: the move since the last close, the fills, and commission on the day it leaves. Sums to the trades' own profit."""
    out, held = np.zeros((T, N)), np.zeros((T, N))
    for k in range(len(trades)):
        n, d, a, b = int(trades[k, 0]), trades[k, 1], int(trades[k, 2]), int(trades[k, 3])
        sh, last, left = trades[k, 6], trades[k, 4], trades[k, 7]
        for t in range(a, b + 1):
            px = trades[k, 5] if t == b and trades[k, 11] != tail else close[t, n]
            if not np.isfinite(px):
                continue
            step = d * sh * (px - last)
            out[t, n] += step
            left -= step
            last = px
            if t < b or trades[k, 11] == tail:
                held[t, n] += d * sh * px
        out[b, n] += left
    return out, held


SPANS = (("fall1", "Worst fall"), ("fall2", "Second worst fall"), ("fall3", "Third worst fall"), ("rise", "Best rise"), ("year", "Last year"), ("all", "Whole run"), ("dates", "Dates below"))


def span_of(c: Case, o: dict) -> tuple[int, int]:
    """First and last day of the stretch asked about."""
    from app.services.shared import metrics as M

    from .. import analyse

    n, which = len(c.dates), o["when"]
    if which.startswith("fall"):
        falls = sorted(M.drawdowns(c.base.equity), key=lambda d: d["depth"])
        k = int(which[4:]) - 1
        if k >= len(falls):
            raise Refusal("The run has fewer falls than that.", ["pick a worse one"])
        return max(int(falls[k]["peak"]), 0), int(falls[k]["trough"])
    if which == "rise" and (up := analyse.run_ups(c.base.equity, c.dates, 1)):
        return int(c.dates.searchsorted(pd.Timestamp(up[0]["from"]))), int(c.dates.searchsorted(pd.Timestamp(up[0]["to"])))
    if which == "dates":
        try:
            a, b = (pd.Timestamp(o[k]) if str(o[k]).strip() else None for k in ("start", "end"))
        except ValueError as exc:
            raise Refusal("Write dates like 2020-02-19.", ["year, month, day"]) from exc
        lo, hi = (int(c.dates.searchsorted(a)) if a is not None else 0), (int(c.dates.searchsorted(b, "right")) - 1 if b is not None else n - 1)
        if not 0 <= lo < hi < n:
            raise Refusal("No days of the run lie between those dates.", [f"it runs from {c.dates[0].date()} to {c.dates[-1].date()}"])
        return lo, hi
    return (max(0, n - 253), n - 1) if which == "year" else (0, n - 1)


def between(c: Case, o: dict, _result) -> Answer:
    """Profit by name over a stretch of the run, beside what each name's price did."""
    lo, hi = span_of(c, o)
    profit, held = c.once("daily_profit", lambda: _daily_profit(c.base.trades, pd.DataFrame(c.panel.close).ffill().to_numpy(), len(c.dates), len(c.panel.symbols), OPEN))
    part, start = profit[lo + 1: hi + 1], float(c.base.equity[lo])
    total, days = part.sum(axis=0), (np.abs(held[lo: hi + 1]) > 1e-9).sum(axis=0)
    prices = pd.DataFrame(c.panel.close).ffill().to_numpy()
    rows = [{"symbol": c.panel.symbols[n], "side": "long" if held[lo: hi + 1, n].sum() >= 0 else "short", "profit": float(total[n]), "share": float(total[n] / start), "days": int(days[n]),
             "weight": float(np.abs(held[lo: hi + 1, n] / c.base.equity[lo: hi + 1]).mean()), "price_move": float(prices[hi, n] / prices[lo, n] - 1) if prices[lo, n] > 0 else None} for n in np.flatnonzero((days > 0) | (np.abs(total) > 1e-9))]
    rows.sort(key=lambda r: r["profit"])
    eq, b = c.base.equity[lo: hi + 1], c.prep.benchmark
    known = float(total.sum())
    lines = [{"date": str(c.dates[i].date()), "strategy": float(c.base.equity[i] / start), **({"benchmark": float(b[i] / b[lo])} if b is not None and np.isfinite(b[lo]) else {})} for i in range(lo, hi + 1, max(1, (hi - lo) // 400))]
    return Answer(tables={"made_by": rows}, charts={"made_line": lines}, detail={"between": {
        "from": str(c.dates[lo].date()), "to": str(c.dates[hi].date()), "days": hi - lo, "return": float(eq[-1] / start - 1), "benchmark": float(b[hi] / b[lo] - 1) if b is not None and np.isfinite(b[lo]) else None,
        "profit": known, "rest": float(eq[-1] - start - known), "invested": float(c.base.gross_exposure[lo: hi + 1].mean()), "losers": sum(r["profit"] < 0 for r in rows), "names": len(rows)}})


# --- one day -------------------------------------------------------------------------------------------------------


def day(c: Case, o: dict, _result) -> Answer:
    """The book as it stood after one close: what was held, what it made that day, what was bought and sold, and what the rules read that evening."""
    move = c.daily
    text = str(o["date"]).strip()
    try:
        t = int(np.argmin(move)) + 1 if not text else int(c.dates.searchsorted(pd.Timestamp(text), "right")) - 1
    except ValueError as exc:
        raise Refusal("Write a date like 2020-03-16.", ["year, month, day"]) from exc
    if not 0 <= t < len(c.dates):
        raise Refusal("The run has no such day.", [f"it runs from {c.dates[0].date()} to {c.dates[-1].date()}"])
    tr, eq, names = c.base.trades, float(c.base.equity[t]), c.panel.symbols
    profit, _ = c.once("daily_profit", lambda: _daily_profit(c.base.trades, pd.DataFrame(c.panel.close).ffill().to_numpy(), len(c.dates), len(names), OPEN))
    close = pd.DataFrame(c.panel.close[max(0, t - 10): t + 1]).ffill().to_numpy()[-1]
    d = lambda x: str(c.dates[int(x)].date())
    live = tr[(tr[:, E.T_ENTRY_BAR] <= t) & ((tr[:, E.T_EXIT_BAR] > t) | ((tr[:, E.T_REASON] == OPEN) & (tr[:, E.T_EXIT_BAR] >= t)))]
    book = [{"symbol": names[int(x[E.T_SYM])], "side": "long" if x[E.T_DIR] > 0 else "short", "shares": float(x[E.T_SHARES]), "entry_date": d(x[E.T_ENTRY_BAR]), "entry": float(x[E.T_ENTRY_PX]), "price": float(close[int(x[E.T_SYM])]),
             "value": float(x[E.T_SHARES] * close[int(x[E.T_SYM])]), "weight": float(x[E.T_DIR] * x[E.T_SHARES] * close[int(x[E.T_SYM])] / eq), "gain": float(x[E.T_DIR] * (close[int(x[E.T_SYM])] / x[E.T_ENTRY_PX] - 1)), "today": float(profit[t, int(x[E.T_SYM])])} for x in live]
    done = [{"what": "Bought" if (x[E.T_DIR] > 0) == into else "Sold", "symbol": names[int(x[E.T_SYM])], "shares": float(x[E.T_SHARES]), "price": float(x[E.T_ENTRY_PX if into else E.T_EXIT_PX]), "why": "entry" if into else E.REASONS[int(x[E.T_REASON])], "pnl": None if into else float(x[E.T_PNL])}
            for into, col in ((True, E.T_ENTRY_BAR), (False, E.T_EXIT_BAR)) for x in tr[(tr[:, col] == t) & (into | (tr[:, E.T_REASON] != OPEN))]]
    reads = []
    if c.sig is not None:
        fired = [int(n) for n in np.flatnonzero((c.sig.entries[t] != 0) & np.isfinite(c.panel.close[t]))]
        took = {int(x[E.T_SYM]) for x in tr[tr[:, E.T_SIGNAL_BAR] == t]}
        holding = {int(x[E.T_SYM]) for x in live}
        asked = list(dict.fromkeys(q for role in ("entry_long", "entry_short") if getattr(c.spec, role).strip() for q in formula.readings(getattr(c.spec, role))))[:6]
        look = {q: np.asarray(formula.evaluate(q, c.prep.sig_bars, c.dates, c.spec.values()), dtype=float)[t] for q in asked}
        order = sorted({*fired, *holding}, key=lambda n: (n not in fired, names[n]))
        reads = [{"symbol": names[n], "signal": "none" if n not in fired else "buy" if c.sig.entries[t, n] > 0 else "short", "outcome": "" if n not in fired else "taken" if n in took else "already held" if n in holding else "no room", **{q: float(v[n]) if np.isfinite(v[n]) else None for q, v in look.items()}} for n in order[:200]]
    b = c.prep.benchmark
    return Answer(tables={"book_day": sorted(book, key=lambda r: -abs(r["weight"])), "fills_day": done, "reads_day": reads}, detail={"day": {
        "date": str(c.dates[t].date()), "before": str(c.dates[max(t - 1, 0)].date()), "after": str(c.dates[min(t + 1, len(c.dates) - 1)].date()), "equity": eq, "cash": float(eq * (1 - c.base.net_exposure[t])), "invested": float(c.base.gross_exposure[t]),
        "return": float(move[t - 1]) if t else 0.0, "benchmark": float(b[t] / b[t - 1] - 1) if b is not None and t and np.isfinite(b[t - 1]) else None, "below_high": float(eq / c.base.equity[: t + 1].max() - 1), "worst": not text}})


# --- inside the trades -----------------------------------------------------------------------------------------------


def inside(c: Case, o: dict, _result) -> Answer:
    """The average trade day by day, winners and losers apart; and how far prices went for it against how far against it, beside entries on random days in the same names."""
    span, t, close = int(o["days"]), c.closed, pd.DataFrame(c.panel.close).ffill().to_numpy()
    high, low = c.panel.high, c.panel.low
    T, won = len(close), t[:, E.T_PNL] > 0
    path = np.full((len(t), span + 1), np.nan)
    for k, x in enumerate(t):
        a, b, n = int(x[E.T_ENTRY_BAR]), int(x[E.T_EXIT_BAR]), int(x[E.T_SYM])
        m = min(b - a, span)
        path[k, 1: m + 1] = x[E.T_DIR] * (close[a: a + m, n] / x[E.T_ENTRY_PX] - 1)
        path[k, 0] = 0.0
        if b - a < span:
            path[k, m + 1:] = x[E.T_RET] if o["ended"] == "kept" else np.nan
    with np.errstate(invalid="ignore"):
        rows = []
        for j in range(span + 1):
            v = path[:, j][np.isfinite(path[:, j])]
            if not len(v):
                break
            pick = np.isfinite(path[:, j])
            w, loser = path[pick & won, j], path[pick & ~won, j]
            rows.append({"day": j, "all": float(v.mean()), "winners": float(w.mean()) if len(w) else None, "losers": float(loser.mean()) if len(loser) else None, "low": float(np.quantile(v, 0.1)), "high": float(np.quantile(v, 0.9)), "open": float(((t[:, E.T_EXIT_BAR] - t[:, E.T_ENTRY_BAR]) >= j).mean())})
    atr = np.asarray(formula.evaluate("atr(20)", c.prep.sig_bars, c.dates), dtype=float)

    def ratio(sym, bar, sign):
        size = atr[np.maximum(bar - 1, 0), sym]
        up, down = np.zeros((len(sym), span)), np.zeros((len(sym), span))
        base = c.panel.open[bar, sym]
        for j in range(span):
            at = np.minimum(bar + j, T - 1)
            hi, lo = high[at, sym] - base, base - low[at, sym]
            up[:, j], down[:, j] = np.where(sign > 0, hi, lo) / size, np.where(sign > 0, lo, hi) / size
        ok = np.isfinite(up).all(axis=1) & np.isfinite(down).all(axis=1)
        best, worst = np.maximum.accumulate(up[ok], axis=1).mean(axis=0), np.maximum.accumulate(down[ok], axis=1).mean(axis=0)
        return np.divide(np.maximum(best, 0), worst, out=np.ones(span), where=worst > 1e-9)

    fits = t[t[:, E.T_ENTRY_BAR] + span < T]
    sym, bar, sign, edge_rows = fits[:, E.T_SYM].astype(int), fits[:, E.T_ENTRY_BAR].astype(int), fits[:, E.T_DIR], []
    if len(fits) >= 10:
        rng, real = c.rng(65), ratio(sym, bar, sign)
        first = np.argmax(np.isfinite(atr), axis=0) + 1
        chance = np.stack([ratio(sym, (first[sym] + rng.random(len(sym)) * np.maximum(T - span - first[sym] - 1, 1)).astype(int), sign) for _ in range(40)])
        edge_rows = [{"day": j + 1, "ratio": float(real[j]), "low": float(np.quantile(chance[:, j], 0.05)), "middle": float(np.median(chance[:, j])), "high": float(np.quantile(chance[:, j], 0.95))} for j in range(span)]
    peak = max(rows, key=lambda r: r["all"])
    return Answer(charts={"trade_path": rows, "edge_ratio": edge_rows}, detail={"inside": {"best_day": peak["day"], "best": peak["all"], "end": rows[-1]["all"], "best_ratio": max((r["ratio"] for r in edge_rows), default=None), "best_ratio_day": max(edge_rows, key=lambda r: r["ratio"])["day"] if edge_rows else None}})


@njit(cache=True, parallel=False)
def _other_exits(o, h, low, close, sym, a, b, sign, entry, shares, costs, pnl, stops, targets, skip):
    """Profit of each trade under each stop and target, as analyse.what_if works it out: the stop first when a day holds both, a gap at the open, and the run's own exit otherwise."""
    out = np.empty((len(stops), len(targets), len(sym)))
    for k in range(len(sym)):
        n, d = sym[k], sign[k]
        for i in range(len(stops)):
            for j in range(len(targets)):
                s, g = entry[k] * (1 - d * stops[i]), entry[k] * (1 + d * targets[j])
                got = pnl[k]
                for t in range(a[k] + skip, b[k]):
                    bad, good = (low[t, n], h[t, n]) if d > 0 else (h[t, n], low[t, n])
                    px = np.nan
                    first = t == a[k] or not np.isfinite(o[t, n])
                    if stops[i] > 0 and d * bad <= d * s:
                        px = s if first else d * min(d * o[t, n], d * s)
                    elif targets[j] > 0 and d * good >= d * g:
                        px = g if first else d * max(d * o[t, n], d * g)
                    if np.isfinite(px):
                        got = d * (px - entry[k]) * shares[k] - costs[k]
                        break
                out[i, j, k] = got
    return out


def exit_map(c: Case, o: dict, _result) -> Answer:
    """The run's trades under every pair of stop and target. Approximate: sizes and later entries stay as they were."""
    t, n, p = c.closed, int(o["steps"]), c.panel
    stops, targets = (np.concatenate([[0.0], np.linspace(top / n, top, n)]) for top in (float(o["stop"]), float(o["target"])))
    got = _other_exits(p.open, p.high, p.low, p.close, t[:, E.T_SYM].astype(np.int64), t[:, E.T_ENTRY_BAR].astype(np.int64), t[:, E.T_EXIT_BAR].astype(np.int64), t[:, E.T_DIR], t[:, E.T_ENTRY_PX], t[:, E.T_SHARES], t[:, E.T_COSTS], t[:, E.T_PNL], stops, targets, int(c.settings.fill != "next_open"))
    rows = []
    for i, s in enumerate(stops):
        for j, g in enumerate(targets):
            v = got[i, j]
            lost = -v[v < 0].sum()
            rows.append({"stop": float(s), "target": float(g), "pnl": float(v.sum()), "win_rate": float((v > 0).mean()), "profit_factor": float(v[v > 0].sum() / lost) if lost > 0 else None, "worst_trade": float(v.min()), "average_trade": float((v / (t[:, E.T_SHARES] * t[:, E.T_ENTRY_PX])).mean())})
    best, was = max(rows, key=lambda r: r["pnl"]), rows[0]
    return Answer(tables={"exit_map": rows}, detail={"exits": {"best": best, "was": was, "tried": len(rows), "better": sum(r["pnl"] > was["pnl"] for r in rows)}})


def timing(c: Case, o: dict, _result) -> Answer:
    """How much of each trade's own range the entry and the exit caught, and the trades that lie far from the rest."""
    t = c.closed
    sign, entry, out = t[:, E.T_DIR], t[:, E.T_ENTRY_PX], t[:, E.T_EXIT_PX]
    best, worst = np.maximum(entry * (1 + sign * t[:, E.T_MFE]) * sign, np.maximum(entry * sign, out * sign)), np.minimum(entry * (1 + sign * t[:, E.T_MAE]) * sign, np.minimum(entry * sign, out * sign))
    size = np.maximum(best - worst, 1e-12)
    into, leave, ret = (best - entry * sign) / size, (out * sign - worst) / size, t[:, E.T_RET]
    far = np.abs(ret - ret.mean()) > float(o["far"]) * ret.std() if len(ret) > 2 else np.zeros(len(ret), bool)
    pnl = t[:, E.T_PNL]
    rows = [{"symbol": c.panel.symbols[int(x[E.T_SYM])], "entry_date": str(c.dates[int(x[E.T_ENTRY_BAR])].date()), "entry_part": float(a), "exit_part": float(b), "kept_part": float(a + b - 1), "return": float(x[E.T_RET]), "pnl": float(x[E.T_PNL]), "outlier": bool(f)} for x, a, b, f in zip(t, into, leave, far, strict=True)]
    return Answer(tables={"timing": rows}, detail={"timing": {"entry": float(into.mean()), "exit": float(leave.mean()), "kept": float((into + leave - 1).mean()), "outliers": int(far.sum()), "outlier_pnl": float(pnl[far].sum()), "pnl": float(pnl.sum()), "up": int((far & (ret > 0)).sum())}})


_READS = Opt("reads", "Read", "sharpe", kind="choice", choices=tuple(READ.items()))
ASKS = {
    "rules": ((_READS, Opt("runs", "Redraws", 500, 100, 2000, 100)), rules),
    "entry_value": ((Opt("formula", "Value", "rsi(close, 14)", kind="text"), Opt("groups", "Groups", 5, 2, 10), Opt("low", "Trade from", 0.0, 0, 1, 0.05, "share"), Opt("high", "Trade up to", 1.0, 0, 1, 0.05, "share")), entry_value),
    "separators": ((Opt("show", "Show", 12, 5, 45), Opt("mine", "Also test", "", kind="text")), separators),
    "skipped": ((Opt("runs", "Random picks", 200, 50, 1000, 50),), skipped),
    "between": ((Opt("when", "Between", "fall1", kind="choice", choices=SPANS), Opt("start", "From", "", kind="text", needs=("when", "dates")), Opt("end", "To", "", kind="text", needs=("when", "dates"))), between),
    "day": ((Opt("date", "Day", "", kind="text"),), day),
    "inside": ((Opt("days", "Days", 60, 5, 250, 5), Opt("ended", "Trades that have ended", "kept", kind="choice", choices=(("kept", "Stay at their result"), ("out", "Leave the average")))), inside),
    "exit_map": ((Opt("stop", "Stops up to", 0.2, 0.01, 0.5, 0.01, "share"), Opt("target", "Targets up to", 0.4, 0.01, 2, 0.01, "share"), Opt("steps", "Steps", 8, 3, 15)), exit_map),
    "timing": ((Opt("far", "Outliers beyond", 3.0, 1, 6, 0.5, unit="× spread"),), timing),
}
