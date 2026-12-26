"""Questions asked of a finished run without running it again: statistics for any dates and side, other exits, other orderings, one trade up close.

Everything reads the stored result (daily curves and the trade list), so the answers use the same definitions as the run's own statistics.
"""

from __future__ import annotations

import io
import itertools
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from app.services.shared import metrics as M

from . import data, engine, formula, paths
from .spec import Strategy

SIDES = ("all", "long", "short")
OPEN = "open at end"


@lru_cache(maxsize=8)
def _read(path: str, stamp: int) -> dict:
    return json.loads(Path(path).read_text())


def load(path: Path) -> dict:
    """A stored result, cached: a dragged date range asks many times a second."""
    return _read(str(path), path.stat().st_mtime_ns)


# --- statistics --------------------------------------------------------------------------------------------------


def metrics_of(equity: np.ndarray, gross: np.ndarray, bench: np.ndarray | None, dates: pd.DatetimeIndex, traded: float, closed: dict[str, np.ndarray], capital: float, held: np.ndarray | None = None) -> dict[str, dict]:
    """The full statistics of one run or one slice of it, in the four groups the report uses. `closed` holds one array per trade column."""
    ret = M.return_metrics(equity, dates)
    years = ret.get("years") or len(dates) / M.ANN
    trades = M.trade_metrics(closed["pnl"], closed["return"], closed["bars"], closed["mae"], closed["mfe"], closed["risk"], years)
    against = M.benchmark_metrics(equity, bench) if bench is not None else {}
    base = capital + np.concatenate(([0.0], np.cumsum(closed["pnl"])[:-1])) if len(closed["pnl"]) else np.empty(0)
    lean = M.lean_trade_stats(closed["pnl"], base)
    extra = {**M.extra_metrics(equity, bench, dates), "psr_benchmark_sharpe": 1.0, "profit_loss_ratio": lean.get("profit_loss_ratio"), "lean_expectancy": lean.get("expectancy"),
             "fees_total": float((gross[-1] - gross[0]) - (equity[-1] - equity[0])), "volume_traded": traded, **M.more_metrics(equity, bench, dates, held, closed["pnl"]), "turnover": traded / float(equity.mean()) / years if years else None}
    return {"returns": ret, "trades": trades, "benchmark": against, "extra": extra}


def slice_stats(result: dict, start: str | None = None, end: str | None = None, side: str = "all") -> dict:
    """Every statistic between two dates, for all trades or one side. A side uses its realised curve: capital plus the profit of its closed trades."""
    curve, dates = result["charts"]["equity_curve"], pd.DatetimeIndex([r["date"] for r in result["charts"]["equity_curve"]])
    lo = int(dates.searchsorted(pd.Timestamp(start))) if start else 0
    hi = int(dates.searchsorted(pd.Timestamp(end), side="right")) if end else len(dates)
    if hi - lo < 3:
        raise ValueError("Pick at least three sessions")
    column = lambda key: np.array([np.nan if r.get(key) is None else r[key] for r in curve[lo:hi]], dtype=float)
    whole = side == "all"
    equity = column("strategy") if whole else np.array([r[side] for r in result["charts"]["side_equity"][lo:hi]], dtype=float)
    gross, bench = column("gross") if whole else equity, column("benchmark")
    first, last = str(dates[lo].date()), str(dates[hi - 1].date())
    trades = [t for t in result["tables"]["trades"] if t["exit_reason"] != OPEN and first <= t["exit_date"] <= last and (whole or t["side"] == side)]
    closed = {k: np.array([np.nan if t.get(k) is None else t[k] for t in trades], dtype=float) for k in ("pnl", "return", "bars", "mae", "mfe", "risk")}
    capital = result["meta"]["settings"]["capital"] if lo == 0 else float(equity[0])
    traded = float(sum(r.get("traded") or 0.0 for r in result["charts"]["exposure"][lo:hi])) if whole else float(sum(t["shares"] * (t["entry"] + t["exit"]) for t in trades))
    held = np.array([r.get("gross") or 0.0 for r in result["charts"]["exposure"][lo:hi]], dtype=float) if whole else None
    groups = metrics_of(equity, gross, None if np.isnan(bench).all() else pd.Series(bench).bfill().to_numpy(), dates[lo:hi], traded, closed, capital, held)
    if not whole:
        groups["extra"]["fees_total"] = float(sum(t["costs"] or 0.0 for t in trades))
    return {"from": first, "to": last, "sessions": hi - lo, "side": side, "metrics": {k: v for g in groups.values() for k, v in g.items()}}


# --- other exits and other orderings -----------------------------------------------------------------------------


def what_if(result: dict, stop: float | None = None, target: float | None = None, max_bars: int | None = None) -> dict:
    """Close each trade early if a new stop, target or time limit would have fired on its daily bars. Approximate: sizes, later entries and freed cash stay as they were."""
    trades = [t for t in result["tables"]["trades"] if t["exit_reason"] != OPEN]
    if not trades:
        raise ValueError("This run has no closed trades")
    p = data.panel(sorted({t["symbol"] for t in trades}), trades[0]["entry_date"] if len(trades) == 1 else min(t["entry_date"] for t in trades), max(t["exit_date"] for t in trades))
    column, row = {s: i for i, s in enumerate(p.symbols)}, {str(d.date()): i for i, d in enumerate(p.dates)}
    pnl, day, moved = np.zeros(len(trades)), np.zeros(len(trades), int), {"stop": 0, "target": 0, "time": 0}
    skip = int(result["meta"].get("fill_model", "next_open") != "next_open")  # entered late in the day: that bar's range came before the entry
    first = lambda hit: int(np.argmax(hit[skip:])) + skip if hit[skip:].any() else 10**9
    for k, t in enumerate(trades):
        n, a, b, up = column[t["symbol"]], row[t["entry_date"]], row[t["exit_date"]], 1 if t["side"] == "long" else -1
        o, h, low = p.open[a:b + 1, n], p.high[a:b + 1, n], p.low[a:b + 1, n]
        bad, good = (low, h) if up > 0 else (h, low)
        stop_px, target_px = t["entry"] * (1 - up * stop) if stop else None, t["entry"] * (1 + up * target) if target else None
        at_stop = first(up * bad <= up * stop_px) if stop_px else 10**9
        at_target = first(up * good >= up * target_px) if target_px else 10**9
        at_time = max_bars if max_bars and max_bars < b - a else 10**9
        at = min(at_stop, at_target, at_time)
        # The run's own exit wins a tie on the last bar unless it left at that bar's close.
        if at >= b - a:
            pnl[k], day[k] = t["pnl"], b
            continue
        why = "stop" if at == at_stop else "target" if at == at_target else "time"  # both touched on one bar: assume the stop came first
        level = {"stop": stop_px, "target": target_px, "time": p.close[a + at, n]}[why]
        price = level if why == "time" or at == 0 or not np.isfinite(o[at]) else up * min(up * o[at], up * level) if why == "stop" else up * max(up * o[at], up * level)
        moved[why] += 1
        pnl[k], day[k] = up * (price - t["entry"]) * t["shares"] - (t["costs"] or 0.0), a + at
    capital, actual = result["meta"]["settings"]["capital"], np.array([t["pnl"] for t in trades])
    actual_day = np.array([row[t["exit_date"]] for t in trades])
    curves = {name: capital + np.cumsum(np.bincount(d, weights=v, minlength=len(p.dates))) for name, d, v in (("actual", actual_day, actual), ("changed", day, pnl))}
    keep = sorted({*range(0, len(p.dates), max(1, len(p.dates) // 1000)), len(p.dates) - 1})
    side = lambda v, name: {"pnl": float(v.sum()), "win_rate": float((v > 0).mean()), "profit_factor": float(v[v > 0].sum() / -v[v < 0].sum()) if (v < 0).any() else None,
                            "worst_trade": float(v.min()), "max_drawdown": M.max_drawdown(curves[name])}
    return {"actual": side(actual, "actual"), "changed": side(pnl, "changed"), "moved": moved, "trades": len(trades),
            "curve": [{"date": str(p.dates[i].date()), "actual": float(curves["actual"][i]), "changed": float(curves["changed"][i])} for i in keep]}


def monte_carlo(result: dict, method: str = "shuffle", runs: int = 1000) -> dict:
    trades = [t["pnl"] for t in result["tables"]["trades"] if t["exit_reason"] != OPEN]
    out = paths.trade_monte_carlo(np.array(trades, dtype=float), result["meta"]["settings"]["capital"], runs, result["meta"]["settings"].get("seed", 7), method)
    if out is None:
        raise ValueError("Fewer than 10 closed trades")
    return {**out, "method": method}


# --- one trade ---------------------------------------------------------------------------------------------------


def trade(result: dict, number: int, before: int = 40, after: int = 20) -> dict:
    """One trade with the bars around it and what the entry and exit rules read on their signal days."""
    rows = result["tables"]["trades"]
    if not 0 <= number < len(rows):
        raise ValueError("No such trade")
    t, spec = rows[number], Strategy(**result["meta"]["spec"])
    p = data.panel([t["symbol"]], None, None)
    a, b = int(p.dates.searchsorted(pd.Timestamp(t["entry_date"]))), int(p.dates.searchsorted(pd.Timestamp(t["exit_date"])))
    end = min(len(p.dates), b + after + 1)
    if result["meta"].get("holdout_from"):
        end = min(end, int(p.dates.searchsorted(pd.Timestamp(result["meta"]["holdout_from"]))))  # never show a sealed bar
    lo = max(0, a - before)
    step = lambda x: None if not np.isfinite(x) else float(x)
    bars = [{"date": str(p.dates[i].date()), **{k: step(getattr(p, k)[i, 0]) for k in ("open", "high", "low", "close", "volume")}} for i in range(lo, end)]
    roles = [("entry", spec.entry_long if t["side"] == "long" else spec.entry_short, t["signal_date"])]
    if t["exit_reason"] == "signal":
        roles.append(("exit", spec.exit_long if t["side"] == "long" else spec.exit_short, str(p.dates[max(b - (result["meta"]["fill_model"] != "same_close"), 0)].date())))
    readings = []
    if not spec.code.strip():
        sig = {k: getattr(p, k) for k in ("open", "high", "low", "close", "volume")}
        m = data.panel(["SPY"], None, None)
        sig["market"] = pd.Series(m.close[:, 0], index=m.dates).reindex(p.dates, method="ffill").to_numpy()[:, None] if len(m.dates) else np.full_like(p.close, np.nan)
        for role, rule, day in roles:
            at = int(p.dates.searchsorted(pd.Timestamp(day)))
            for part in formula.readings(rule) if rule.strip() else []:
                try:
                    value = formula.evaluate(part, sig, p.dates, spec.values())[at, 0]
                except Exception:  # noqa: BLE001, S112 a cross-sectional part has no meaning on one name
                    continue
                readings.append({"role": role, "date": day, "expression": part, "value": step(float(value))})
    return {"trade": t, "number": number, "of": len(rows), "bars": bars, "readings": readings, "rules": [{"role": r, "rule": rule, "date": d} for r, rule, d in roles] if not spec.code.strip() else []}


def parquet(result: dict) -> bytes:
    """The trade list as a Parquet file."""
    buffer = io.BytesIO()
    pd.DataFrame(result["tables"]["trades"]).to_parquet(buffer, index=False)
    return buffer.getvalue()


# --- what drove the return ---------------------------------------------------------------------------------------


def _ols(y: np.ndarray, x: np.ndarray, lags: int = 5) -> tuple[np.ndarray, np.ndarray, float]:
    """Least squares with Newey-West t-statistics and R squared; the first column of x is the constant."""
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    e = y - x @ beta
    inv = np.linalg.pinv(x.T @ x)
    u = x * e[:, None]
    s = u.T @ u
    for k in range(1, lags + 1):
        g = u[k:].T @ u[:-k]
        s += (1 - k / (lags + 1)) * (g + g.T)
    se = np.sqrt(np.maximum(np.diag(inv @ s @ inv), 0))
    return beta, np.divide(beta, se, out=np.zeros_like(beta), where=se > 0), float(1 - e.var() / y.var()) if y.var() > 0 else 0.0


def drivers(result: dict) -> dict:
    """Return by factor (five Fama-French factors and momentum) and by sector. Either part says why when its data file is missing."""
    from app.services.portfolio_v2.core import data_loader
    from app.services.shared import french

    out: dict = {"factors": [], "alpha": None, "alpha_t": None, "r2": None, "rolling": [], "factor_reason": None, "sectors": [], "sector_weights": [], "sector_reason": None}
    curve = result["charts"]["equity_curve"]
    dates = pd.DatetimeIndex([r["date"] for r in curve])
    equity = pd.Series([r["strategy"] for r in curve], index=dates, dtype=float)
    try:
        table = french.factor_returns()
        names = [c for c in ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom") if c in table]
        both = pd.concat([equity.pct_change().rename("y"), table], axis=1, join="inner").dropna(subset=["y", *names])
        if len(both) < 60:
            out["factor_reason"] = "fewer than 60 sessions overlap the factor data"
        else:
            y, f = (both["y"] - both.get("RF", 0.0)).to_numpy(), both[names].to_numpy()
            beta, t, r2 = _ols(y, np.column_stack([np.ones(len(y)), f]))
            out.update(alpha=float(beta[0] * M.ANN), alpha_t=float(t[0]), r2=r2, factors=[{"factor": n, "beta": float(b), "t": float(s), "yearly": float(b * m * M.ANN)} for n, b, s, m in zip(names, beta[1:], t[1:], f.mean(axis=0), strict=True)])
            for i in range(252, len(y) + 1, max(1, (len(y) - 252) // 150)):
                b, *_ = np.linalg.lstsq(np.column_stack([np.ones(252), f[i - 252:i]]), y[i - 252:i], rcond=None)
                out["rolling"].append({"date": str(both.index[i - 1].date()), **{n: float(v) for n, v in zip(names, b[1:], strict=True)}})
    except (OSError, ValueError, KeyError):
        out["factor_reason"] = "the factor return files are not in the data folder"
    try:
        sector = data_loader.sectors()
    except (OSError, ValueError):
        sector = {}
    trades = result["tables"]["trades"]
    if not any(t["symbol"] in sector for t in trades):
        out["sector_reason"] = "no sector is known for these names"
        return out
    p = data.panel(sorted({t["symbol"] for t in trades}), curve[0]["date"], curve[-1]["date"])
    close = pd.DataFrame(p.close, index=p.dates, columns=p.symbols).reindex(dates).ffill()
    groups = sorted({sector.get(t["symbol"], "Unknown") for t in trades})
    held = {g: np.zeros(len(dates)) for g in groups}
    totals = {g: {"sector": g, "pnl": 0.0, "trades": 0} for g in groups}
    for t in trades:
        g = sector.get(t["symbol"], "Unknown")
        a, b = dates.searchsorted(pd.Timestamp(t["entry_date"])), dates.searchsorted(pd.Timestamp(t["exit_date"])) + (t["exit_reason"] == OPEN)
        held[g][a:b] += t["shares"] * (1 if t["side"] == "long" else -1) * np.nan_to_num(close[t["symbol"]].to_numpy()[a:b])
        totals[g]["pnl"] += t["pnl"]
        totals[g]["trades"] += 1
    weight = {g: v / equity.to_numpy() for g, v in held.items()}
    out["sectors"] = sorted(({**totals[g], "weight": float(weight[g].mean())} for g in groups), key=lambda r: -r["pnl"])
    out["sector_weights"] = [{"date": str(dates[i].date()), **{g: float(weight[g][i]) for g in groups}} for i in range(0, len(dates), max(1, len(dates) // 500))]
    return out


# --- extra tables of a run ---------------------------------------------------------------------------------------


def run_ups(equity: np.ndarray, dates: pd.DatetimeIndex, top: int = 10) -> list[dict]:
    """The largest rises, each from a low to the high reached before the account next fell by a quarter of its worst drawdown."""
    fall = max(0.01, abs(M.max_drawdown(equity)) / 4)
    out, low, high = [], 0, 0
    for i, v in enumerate(equity):
        if v > equity[high]:
            high = i
        elif v < equity[high] * (1 - fall):
            if high > low:
                out.append((low, high))
            low = high = i
        elif v < equity[low] and high == low:
            low = high = i
    if high > low:
        out.append((low, high))
    rows = [{"gain": float(equity[b] / equity[a] - 1), "from": str(dates[a].date()), "to": str(dates[b].date()), "months": (b - a) / 21, "open": b == len(equity) - 1} for a, b in out]
    return sorted(rows, key=lambda r: -r["gain"])[:top]


def weights(trades: np.ndarray, close: np.ndarray, equity: np.ndarray, symbols, dates: pd.DatetimeIndex, top: int = 8, points: int = 500) -> tuple[list[dict], np.ndarray, np.ndarray]:
    """Share of the account in each of the most-held names over time, plus the largest single share and the effective number of names per day."""
    n = len(dates)
    names = np.unique(trades[:, engine.T_SYM].astype(int))
    at = {s: i for i, s in enumerate(names)}
    change = np.zeros((n + 1, len(names)))
    for t in trades:
        k, a, b = at[int(t[engine.T_SYM])], int(t[engine.T_ENTRY_BAR]), int(t[engine.T_EXIT_BAR])
        size = t[engine.T_SHARES] * t[engine.T_DIR]
        change[a, k] += size
        change[n if t[engine.T_REASON] == engine.R_OPEN else b, k] -= size
    held = np.cumsum(change[:n], axis=0)
    prices = pd.DataFrame(close[:, names]).ffill().fillna(0.0).to_numpy()
    share = np.where(np.abs(held) > 1e-9, held * prices, 0.0) / equity[:, None]
    size = np.abs(share)
    total = size.sum(axis=1)
    largest = size.max(axis=1) if len(names) else np.zeros(n)
    effective = np.divide(total**2, (size**2).sum(axis=1), out=np.zeros(n), where=total > 1e-9)
    order = np.argsort(-size.mean(axis=0))[:top]
    rest = np.setdiff1d(np.arange(len(names)), order)
    keep = sorted({*range(0, n, max(1, n // points)), n - 1})
    rows = [{"date": str(dates[i].date()), **{symbols[names[k]]: float(share[i, k]) for k in order}, **({"Other": float(share[i, rest].sum())} if len(rest) else {})} for i in keep]
    return rows, largest, effective


def borrow_cost(trades: np.ndarray, close: np.ndarray, bps: float) -> float:
    """What short positions paid to borrow: the engine's daily fee, summed over each short's held bars."""
    if not bps:
        return 0.0
    total = 0.0
    for t in trades[trades[:, engine.T_DIR] < 0]:
        a, b = int(t[engine.T_ENTRY_BAR]), int(t[engine.T_EXIT_BAR])
        total += float(np.nansum(close[a:b, int(t[engine.T_SYM])]) * t[engine.T_SHARES])
    return total * bps / 1e4 / 252.0


def doubts(r: engine.Result, p: data.Panel, closed: np.ndarray, dates: pd.DatetimeIndex) -> list[tuple[str, str, str]]:
    """What the account itself gives away: profit from a short stretch, growth that is only compounding, orders its names could not take, and days whose order of events is unknown."""
    out, eq, n = [], r.equity, len(dates)
    daily = np.diff(eq) / eq[:-1]
    total = float(np.log(max(eq[-1], 1e-9) / eq[0])) if eq[0] > 0 else 0.0
    if n > 500 and total > 0.1:
        late = float(np.log(max(eq[-1], 1e-9) / max(eq[n * 3 // 4], 1e-9))) / total
        year = np.convolve(np.log1p(np.maximum(daily, -0.999)), np.ones(252), "valid")
        if late > 0.7:
            out.append(("medium", f"{late:.0%} of the growth came in the last quarter of the run", f"Before {dates[n * 3 // 4].date()} it made little."))
        elif year.max() / total > 0.6 and n > 1000:
            at = int(np.argmax(year))
            out.append(("medium", f"One year made {year.max() / total:.0%} of the growth", f"{dates[at].date()} to {dates[at + 252].date()}."))
        flat = float(daily.sum())
        if eq[-1] / eq[0] - 1 > 3 * flat and flat > 0:
            out.append(("low", f"Compounding turns {flat:.0%} into {eq[-1] / eq[0] - 1:.0%}", "At a constant size the same trades add up to the first number."))
    with np.errstate(invalid="ignore", divide="ignore"):
        usual = pd.DataFrame(p.volume).rolling(20, min_periods=1).mean().shift(1).to_numpy()
        share = r.trades[:, engine.T_SHARES] / usual[r.trades[:, engine.T_ENTRY_BAR].astype(int), r.trades[:, engine.T_SYM].astype(int)]
    share = share[np.isfinite(share)]
    if len(share) and np.quantile(share, 0.9) > 0.01:
        out.append(("high" if np.quantile(share, 0.9) > 0.05 else "medium", f"One entry in ten is over {np.quantile(share, 0.9):.0%} of a day's volume", "Orders that size move the price. Charge for it with the cost profile By order size."))
    both = closed[np.isfinite(closed[:, engine.T_STOP]) & np.isfinite(closed[:, engine.T_TGT])]
    if len(both):
        at, k, up = both[:, engine.T_EXIT_BAR].astype(int), both[:, engine.T_SYM].astype(int), both[:, engine.T_DIR] > 0
        o, h, low, stop, target = p.open[at, k], p.high[at, k], p.low[at, k], both[:, engine.T_STOP], both[:, engine.T_TGT]
        with np.errstate(invalid="ignore"):
            unclear = int(np.where(up, (low <= stop) & (h >= target) & (o > stop) & (o < target), (h >= stop) & (low <= target) & (o < stop) & (o > target)).sum())
        if unclear > max(3, 0.02 * len(closed)):
            out.append(("medium", f"{unclear} trades ended on a day that held both the stop and the target", "Daily bars cannot say which came first; the stop is assumed."))
    return out


_KEEPS = {"sma", "ema", "wma", "highest", "lowest", "delay", "std", "atr", "abs", "weekly", "monthly", "median"}  # give back something in the units they are handed
_PRICES = {"open", "high", "low", "close", "market"}


def fixed_prices(spec) -> list[tuple[str, str, str]]:
    """A rule that compares a price with a fixed amount. Past prices are adjusted for later splits and dividends, so `close > 5` reads a number nobody saw that day."""
    import ast

    def power(n) -> int:  # 1 for a price, 0 for a ratio or a plain number
        if isinstance(n, ast.Name):
            return 9 if n.id == "volume" else int(n.id in _PRICES)  # dollars traded are not a price
        if isinstance(n, ast.BinOp):
            a, b = power(n.left), power(n.right)
            return a - b if isinstance(n.op, ast.Div) else a + b if isinstance(n.op, ast.Mult) else max(a, b)
        if isinstance(n, ast.UnaryOp):
            return power(n.operand)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _KEEPS:
            return 1 if n.func.id == "atr" else power(n.args[0]) if n.args else 0
        return 0

    fixed = lambda n: isinstance(n, ast.Constant) and n.value or isinstance(n, ast.Name) and n.id in spec.params
    found = []
    for role in ("entry_long", "entry_short", "exit_long", "exit_short", "market_filter", "scale_in"):
        try:
            tree = ast.parse(getattr(spec, role).strip() or "0", mode="eval")
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Compare):
                sides = [n.left, *n.comparators]
                found += [ast.unparse(n) for a, b in itertools.pairwise(sides) if (power(a) == 1 and fixed(b)) or (power(b) == 1 and fixed(a))]
    return [("high", f"{'; '.join(dict.fromkeys(found))} compares a price with a fixed amount", "Old prices are adjusted for splits and dividends that came later, so this reads the future. Use a ratio, or dollars traded.")] if found else []


def warnings(*, closed: int, few: int, carried: list[dict], costs_off: bool, cost_share: float | None, same_close: bool, dead: int, picked: bool, gaps: int, params: dict, thirds: list, unfilled: int,
             holdout_from: str | None, free_leverage: float, findings: list[dict], more: list[tuple[str, str, str]] = (), faults: list[dict] = ()) -> list[dict]:
    """Reasons to doubt this run, worst first. Each is a fact about the run, not a judgement of the idea."""
    out: list[dict] = []

    def add(level: str, title: str, detail: str) -> None:
        out.append({"level": level, "warning": title, "detail": detail})

    for f in findings:
        if f.get("lookahead"):
            add("high", "May read the future", f["message"])
    if same_close:
        add("high", "Fills at the close it reads", "The signal and the fill use the same price. Live orders cannot do that; run it again with next open.")
    if closed < few:
        add("high", f"{closed} closed trades", f"Under {few}, every trade statistic here can be luck.")
    best = next((c for c in carried if c["top"] == 1), None)
    if best and best["share"] is not None and best["share"] > 0.2:
        add("high", f"One trade made {best['share']:.0%} of the profit", "Above 20%, the result rests on a single event.")
    for level, title, detail in more:
        add(level, title, detail)
    out += faults
    if costs_off:
        add("high", "Costs are off", "No commission or slippage was charged.")
    elif cost_share is not None and cost_share > 0.5:
        add("high", f"Costs took {cost_share:.0%} of gross profit", "Slightly worse fills would erase the edge.")
    edge = [k for k, v in params.items() if v.min is not None and v.max is not None and v.max > v.min and v.value in (v.min, v.max)]
    if edge:
        add("medium", f"{', '.join(edge)} at the end of its range", "The best value may lie outside the range that was searched.")
    if len(thirds) == 3 and all(x is not None for x in thirds) and thirds[0] > 0.5 and thirds[2] < thirds[0] / 2:
        add("medium", "Fading", f"Sharpe fell from {thirds[0]:.1f} in the first third to {thirds[2]:.1f} in the last.")
    if not dead:
        add("medium", "Only names that survived", "The symbols were picked by hand, so failures are missing." if picked else "No name in this universe stops trading inside the period.")
    if free_leverage > 1.0:
        add("medium", f"{free_leverage:.0%} average exposure", "The borrowed cash was not charged interest.")
    if unfilled:
        add("low", f"{unfilled:,} orders did not fill", "Their trades are not in the result.")
    if gaps:
        add("low", f"{gaps:,} missing prices", "Bars missing inside a name's life were carried forward for indicators.")
    if holdout_from:
        add("low", f"Hold-out sealed from {holdout_from}", "Nothing after that date is in these numbers.")
    return sorted(out, key=lambda w: ("high", "medium", "low").index(w["level"]))
