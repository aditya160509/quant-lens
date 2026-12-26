"""st01 Backtest: one run of the compiled strategy on the development period, and everything the page shows about it."""

from __future__ import annotations

import hashlib
import itertools
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from typing import Any

import numpy as np
import pandas as pd

from app.services.screener_v2.core import data_loader
from app.services.shared import metrics as M

from . import analyse, data, doctor, engine, formula, limits, paths, pycode, report
from . import compile as C
from .spec import FILLS, Settings, Strategy, engine_params

FEW_TRADES = 30
_POOL = ThreadPoolExecutor(max_workers=os.cpu_count() or 2, thread_name_prefix="backtest")  # the engine and the Python children let go of the interpreter
CRISES = [("Dot-com bust", "2000-03-24", "2002-10-09"), ("Financial crisis", "2007-10-09", "2009-03-09"), ("Euro debt", "2011-04-29", "2011-10-03"),
          ("China and oil", "2015-05-21", "2016-02-11"), ("Q4 2018", "2018-09-20", "2018-12-24"), ("Covid crash", "2020-02-19", "2020-03-23"),
          ("2022 bear", "2022-01-03", "2022-10-12"), ("2025 tariffs", "2025-02-19", "2025-04-08")]


class Refusal(ValueError):
    """A run that must not produce a report (K-7): the reason and the most likely causes."""

    def __init__(self, reason: str, causes: list[str]):
        super().__init__(reason + " Likely causes: " + "; ".join(causes) + ".")
        self.reason, self.causes = reason, causes


@dataclass
class Prepared:
    panel: data.Panel  # development period only
    sig_bars: formula.History  # bars with gaps inside a name's life filled, for indicators, and up to LEAD sessions before the start
    benchmark: np.ndarray | None
    holdout_from: str | None  # first sealed date
    requested: int
    all_dates: pd.DatetimeIndex  # development + hold-out (dates only; hold-out bars never leave this module)
    earlier_benchmark: np.ndarray | None = None  # over the same sessions as the earlier bars in `sig_bars`


def _universe(settings: Settings) -> list[str]:
    if settings.symbols:
        return [data_loader.normalize_symbol(s) for s in settings.symbols]
    ranked = list(data_loader.parse_symbols({"universe": "master", "primary_only": True, "max_symbols": settings.top_n}, max_symbols=5000))
    return ranked or list(data.most_traded(data.data_version())[: settings.top_n])


LEAD, LEAD_DAYS = 756, 1130  # sessions of earlier bars indicators may read, and the calendar days that hold them


def _earlier(symbols: tuple[str, ...], start: pd.Timestamp) -> data.Panel | None:
    """Bars before the run's first session, on the same columns; None when the data starts there."""
    q = data.panel(list(symbols), str((start - pd.Timedelta(days=LEAD_DAYS)).date()), str((start - pd.Timedelta(days=1)).date()))
    if not len(q.dates) or not q.close.shape[1]:
        return None
    at = {s: i for i, s in enumerate(q.symbols)}
    pick = [at.get(s) for s in symbols]
    wide = lambda a: np.column_stack([a[:, i] if i is not None else np.full(len(a), np.nan) for i in pick])
    keep = np.isfinite(q.close).sum(axis=1) >= max(1, 0.5 * np.isfinite(q.close[-1]).sum())  # drops other markets' holidays, as the run does
    return data.Panel(q.dates[keep][-LEAD:], symbols, *(wide(getattr(q, f))[keep][-LEAD:] for f in data.FIELDS))


def _fill_gaps(a: np.ndarray, alive: np.ndarray) -> np.ndarray:
    out = pd.DataFrame(a).ffill().to_numpy(copy=True)
    out[~alive] = np.nan
    return out


def prepare(settings: Settings, *, include_holdout: bool = False) -> Prepared:
    symbols = _universe(settings)
    p = data.panel(symbols, settings.start, settings.end)
    if not len(p.dates) or not p.close.shape[1]:
        raise Refusal("No bars for this universe in the chosen period.", ["the period is outside the data we hold", "the symbols are not in the file", "the universe is empty"])
    ok = np.isfinite(p.close)
    # keep sessions where at least half the live names trade: drops other markets' holidays from a shared calendar
    first, last = np.argmax(ok, axis=0), ok.shape[0] - 1 - np.argmax(ok[::-1], axis=0)
    t = np.arange(ok.shape[0])[:, None]
    alive = (t >= first) & (t <= last) & ok.any(axis=0)
    keep = ok.sum(axis=1) >= np.maximum(1, 0.5 * alive.sum(axis=1))
    p = data.Panel(p.dates[keep], p.symbols, *(getattr(p, f)[keep] for f in data.FIELDS))
    alive, all_dates = alive[keep], p.dates
    # The hold-out is the last share of the WHOLE history (SPY's calendar), not of this run's window, so a short quick run
    # cannot show dates a full run keeps sealed.
    cal = data.panel(["SPY"], None, None).dates
    sealed = cal[min(int(len(cal) * (1 - settings.holdout)), len(cal) - 1)] if len(cal) else None
    cut = (len(p.dates) if include_holdout or not settings.holdout
           else max(int(p.dates.searchsorted(sealed)), 1) if sealed is not None else max(int(len(p.dates) * (1 - settings.holdout)), 1))
    holdout_from = str(p.dates[cut].date()) if cut < len(p.dates) else None
    p, alive = p.window(0, cut), alive[:cut]
    sig_bars = {f: _fill_gaps(getattr(p, f), alive) for f in ("open", "high", "low", "close")} | {"volume": np.where(alive, np.nan_to_num(p.volume), np.nan)}
    m = data.panel(["SPY"], None, None)
    mkt = pd.Series(m.close[:, 0], index=m.dates).reindex(p.dates, method="ffill").to_numpy() if len(m.dates) else np.full(len(p.dates), np.nan)
    sig_bars["market"] = np.repeat(mkt[:, None], p.close.shape[1], axis=1)  # SPY close on every column, for market rules
    before = _earlier(p.symbols, p.dates[0]) if settings.start and len(p.dates) else None
    earlier = None
    if before is not None:
        live = np.maximum.accumulate(np.isfinite(before.close), axis=0)
        earlier = {f: _fill_gaps(getattr(before, f), live) for f in ("open", "high", "low", "close")} | {"volume": np.where(live, np.nan_to_num(before.volume), np.nan)}
        spy = pd.Series(m.close[:, 0], index=m.dates).reindex(before.dates, method="ffill").to_numpy() if len(m.dates) else np.full(len(before.dates), np.nan)
        earlier["market"] = np.repeat(spy[:, None], len(p.symbols), axis=1)
    sig_bars = formula.History(sig_bars, earlier, before.dates if before is not None else None)
    bench = bench_before = None
    if settings.benchmark:
        b = data.panel([settings.benchmark], None, None)
        if len(b.dates):
            bench = pd.Series(b.close[:, 0], index=b.dates).reindex(p.dates, method="ffill").to_numpy()
            if not np.isfinite(bench).any():
                bench = None
            elif sig_bars.lead:
                bench_before = pd.Series(b.close[:, 0], index=b.dates).reindex(sig_bars.earlier_dates, method="ffill").to_numpy()
    return Prepared(p, sig_bars, bench, holdout_from, len(symbols), all_dates, bench_before)


COST_OVERRIDES = ("commission_bps", "commission_share", "commission_min", "slippage_bps", "slippage_range", "borrow_bps", "financing_bps", "spread", "impact")


def _override_params(values: dict, cost_multiple: float = 1.0) -> dict:
    """Class attributes from the code as engine parameters (B-63); cost values still climb the ladder."""
    out = {k: (v * cost_multiple if k in COST_OVERRIDES else v) for k, v in values.items() if k != "fill"}
    if "fill" in values:
        out["fill"] = float(FILLS[str(values["fill"])])
    return out


def _effective(spec: Strategy, settings: Settings, cost_multiple: float = 1.0) -> engine.Params:
    """The engine parameters the run actually uses: the card, then the code's class attributes."""
    params = engine_params(spec, settings, cost_multiple)
    overrides = pycode.engine_overrides(spec.code) if spec.code.strip() else {}
    return replace(params, **_override_params(overrides, cost_multiple)) if overrides else params


def _simulate_python(spec, prep, settings, *, cost_multiple=1.0, lo=0, mask=None, params=None, exits_override=None,
                     output=None, repaint_from=None, debug_symbol=None, debug_after=None, debug_event=None, debug_breakpoint=None, debug_loss=None, orders=None):
    params = {**spec.values(), **(params or {})}
    panel = prep.panel
    symbols = panel.symbols
    dates = panel.dates[lo:]
    bars = {k: v[lo:] for k, v in panel.bars().items()}
    signal_bars = prep.sig_bars.since(lo, panel.dates)
    benchmark = prep.benchmark
    if benchmark is not None:
        benchmark = np.concatenate([prep.earlier_benchmark if prep.earlier_benchmark is not None else np.full(prep.sig_bars.lead, np.nan), benchmark])
    if mask is not None:
        symbols = tuple(s for s, keep in zip(symbols, mask, strict=True) if keep)
        bars = {k: v[:, mask] for k, v in bars.items()}
        signal_bars = signal_bars.columns(mask)
    # A declared warm-up reads sessions before the start when the data has them, so trading can begin on the first day. The run is
    # simulated from there and cut back to its own dates below.
    lead = min(pycode.declared_warmup(spec.code), signal_bars.lead)
    if lead:
        bars = {k: np.vstack([signal_bars.earlier[k][-lead:], v]) for k, v in bars.items()}
        signal_bars, dates = signal_bars.since(-lead, dates), signal_bars.earlier_dates[-lead:].append(dates)
    if benchmark is not None:
        benchmark = benchmark[len(benchmark) - len(dates):]
    cache: dict = {}
    args = (signal_bars, dates, params, cache)
    stop_dist = spec.exits.stop_atr * formula.evaluate("atr(14)", *args) if spec.exits.stop_atr else None
    market_filter = C._bool(spec.market_filter, *args) if spec.market_filter.strip() else None
    size_vol = C._vol(spec, *args)
    overrides = pycode.engine_overrides(spec.code)
    engine_settings = _effective(spec, settings, cost_multiple)
    if overrides and output is not None:
        output["settings_overrides"] = overrides
    if exits_override:
        engine_settings = replace(engine_settings, **exits_override)
    repaint_bars = None
    if repaint_from is not None:
        last = len(dates) - 1
        repaint_bars = np.unique(np.linspace(min(max(repaint_from + lead, 1), last), last, 50).astype(int)).tolist()
    r = pycode.run_event(
        spec.code, bars, dates, params, list(symbols), engine_settings, output=output, repaint_bars=repaint_bars, signal_bars=signal_bars,
        stop_dist=None if stop_dist is None else np.nan_to_num(stop_dist), size_vol=size_vol, market_filter=market_filter, benchmark=benchmark,
        files=spec.files, debug_symbol=debug_symbol, debug_after=None if debug_after is None else debug_after + lead, debug_event=debug_event, debug_breakpoint=debug_breakpoint, debug_loss=debug_loss, orders=orders,
    )
    return _without_lead(r, lead, output) if lead else r


def _without_lead(r: engine.Result, lead: int, output: dict | None) -> engine.Result:
    """A run simulated from `lead` sessions before its start, on its own dates. Nothing trades in the lead, so only bar numbers move."""
    trades = r.trades.copy()
    trades[:, [engine.T_ENTRY_BAR, engine.T_EXIT_BAR, engine.T_SIGNAL_BAR]] -= lead
    if output and output.get("debug"):
        output["debug"]["bar_index"] -= lead
    if output and output.get("warmup"):
        output["warmup"]["bars"] -= lead
    adds = r.adds.copy()
    adds[:, 1:3] -= lead
    return replace(r, trades=trades, adds=adds, **{k: getattr(r, k)[lead:] for k in ("equity", "gross_equity", "gross_exposure", "net_exposure", "positions", "traded")},
                   risk_events=[{**e, "bar": e["bar"] - lead} for e in r.risk_events], orders=[{**o, "bar": o["bar"] - lead, "signal_bar": o["signal_bar"] - lead} for o in r.orders])


def simulate(spec: Strategy, prep: Prepared, settings: Settings, *, sig: C.Signals | None = None, cost_multiple: float = 1.0, lo: int = 0,
             mask: np.ndarray | None = None, params: dict[str, float] | None = None, exits_override: dict | None = None) -> engine.Result:
    if spec.code.strip() and sig is None:
        return _simulate_python(spec, prep, settings, cost_multiple=cost_multiple, lo=lo, mask=mask, params=params, exits_override=exits_override)
    sig = sig or C.signals(spec, prep.sig_bars, prep.panel.dates, params)
    traded = np.isfinite(prep.panel.close)
    entries = np.where(traded if mask is None else traded & mask[None, :], sig.entries, 0).astype(np.int8)
    exits = sig.exits
    if spec.defensive.strip() and spec.market_filter.strip():
        # B-122 allocate if/else: while the market rule is false, hold the defensive name; sell it when the rule turns true
        name = spec.defensive.strip().upper()
        if name not in prep.panel.symbols:
            raise Refusal(f"The defensive symbol {name} is not in the universe.", [f"add {name} to the universe", "or clear the defensive symbol to sit in cash"])
        j = prep.panel.symbols.index(name)
        on = C.market_on(spec, prep.sig_bars, prep.panel.dates, params)[:, j]
        entries[:, j] = np.where(on | ~traded[:, j], 0, 1)
        exits = exits.copy()
        exits[:, j] = np.where(on, 1, 0)
    p = _effective(spec, settings, cost_multiple)
    if exits_override:
        p = replace(p, **exits_override)
    if spec.scale_in.strip():
        adds = C.market_on(spec.model_copy(update={"market_filter": spec.scale_in}), prep.sig_bars, prep.panel.dates, params) & traded
        bars = {k: v[lo:] for k, v in prep.panel.bars().items()}
        return engine.run(bars, entries[lo:], exits[lo:], p, score=None if sig.score is None else sig.score[lo:], stop_dist=None if sig.stop_dist is None else sig.stop_dist[lo:],
                          size_vol=None if sig.size_vol is None else sig.size_vol[lo:], strategy=engine.ScaleInStrategy(entries[lo:], exits[lo:], adds[lo:], spec.max_entries))
    if lo:
        bars = {k: v[lo:] for k, v in prep.panel.bars().items()}
        return engine.run(bars, entries[lo:], exits[lo:], p, score=None if sig.score is None else sig.score[lo:], stop_dist=None if sig.stop_dist is None else sig.stop_dist[lo:],
                          size_vol=None if sig.size_vol is None else sig.size_vol[lo:])
    return engine.run(prep.panel.bars(), entries, exits, p, score=sig.score, stop_dist=sig.stop_dist, size_vol=sig.size_vol)


def _cagr(eq: np.ndarray, capital: float) -> float | None:
    if len(eq) < 2 or eq[-1] <= 0:
        return None
    return float((eq[-1] / capital) ** (M.ANN / len(eq)) - 1)


def _clean(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, (np.floating, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def trades_table(r: engine.Result, p: data.Panel) -> list[dict]:
    t, d = r.trades, [str(x.date()) for x in p.dates]
    opened = {(o["sym"], o["signal_bar"]): o["tag"] for o in r.orders if o["tag"] and o["state"] in ("filled", "partial")}
    closed = {(o["sym"], o["bar"]): o["tag"] for o in r.orders if o["tag"] and o["state"] in ("filled", "partial")}
    tag = lambda x: " / ".join(dict.fromkeys(v for v in (opened.get((int(x[cols.T_SYM]), int(x[cols.T_SIGNAL_BAR]))), closed.get((int(x[cols.T_SYM]), int(x[cols.T_EXIT_BAR])))) if v))
    cols = engine
    return [{
        "symbol": p.symbols[int(x[cols.T_SYM])], "side": "long" if x[cols.T_DIR] > 0 else "short", "entry_date": d[int(x[cols.T_ENTRY_BAR])], "exit_date": d[int(x[cols.T_EXIT_BAR])],
        "entry": x[cols.T_ENTRY_PX], "exit": x[cols.T_EXIT_PX], "shares": x[cols.T_SHARES], "pnl": x[cols.T_PNL], "return": x[cols.T_RET],
        "bars": int(x[cols.T_EXIT_BAR] - x[cols.T_ENTRY_BAR]), "mae": x[cols.T_MAE], "mfe": x[cols.T_MFE], "exit_reason": engine.REASONS[int(x[cols.T_REASON])],
        "costs": x[cols.T_COSTS], "signal_date": d[int(x[cols.T_SIGNAL_BAR])], "risk": x[cols.T_RISK],
        "stop": None if np.isnan(x[cols.T_STOP]) else x[cols.T_STOP], "target": None if np.isnan(x[cols.T_TGT]) else x[cols.T_TGT],
        **({"tag": tag(x)} if opened or closed else {}),
    } for x in t]


def check_limits(spec: Strategy, ret: dict, trade: dict, bench: dict, cost_share: float | None, start_pass: float | None) -> list[dict]:
    """My limits strip: each walk-away condition with pass or fail and the room left."""
    lim, rows = spec.limits, []

    def add(name: str, value: float | None, limit: float | None, lower_is_better: bool, fmt: str):
        if limit is None:
            return
        if value is None:
            rows.append({"limit": name, "value": None, "bound": limit, "pass": None, "room": None, "format": fmt})
            return
        ok = value <= limit if lower_is_better else value >= limit
        room = (limit - value) / limit if lower_is_better and limit else (value - limit) / limit if limit else None
        rows.append({"limit": name, "value": value, "bound": limit, "pass": bool(ok), "room": room, "format": fmt})

    add("Drawdown", abs(ret.get("max_drawdown", 0.0)) if ret else None, lim.max_drawdown, True, "pct")
    add("Drawdown length (months)", ret.get("max_drawdown_bars", 0) / 21 if ret else None, lim.max_drawdown_months, True, "num")
    add("Trades", trade.get("trades"), lim.min_trades, False, "int")
    add("Years", ret.get("years") if ret else None, lim.min_years, False, "num")
    add("Beta", bench.get("beta") if bench else None, lim.max_beta, True, "num")
    add("Cost share of gross", cost_share, lim.max_cost_share, True, "pct")
    add("Start dates passing", start_pass, lim.min_start_pass, False, "pct")
    return rows


def start_dates(spec: Strategy, prep: Prepared, settings: Settings, sig: C.Signals | None, starts: list[int], runs=None) -> list[dict]:
    """The same strategy begun on other dates, each run to the end of the development period (K-5)."""
    out, lim = [], spec.limits.max_drawdown
    for lo, r in zip(starts, runs or [simulate(spec, prep, settings, sig=sig, lo=lo) for lo in starts], strict=True):
        dd = M.max_drawdown(r.equity)
        out.append({"start": str(prep.panel.dates[lo].date()), "cagr": _cagr(r.equity, settings.capital), "total_return": float(r.equity[-1] / settings.capital - 1), "max_drawdown": dd,
                    "trades": len(r.trades), "passes": None if lim is None else bool(abs(dd) <= lim)})
    return out


def side_curves(closed: np.ndarray, n: int, cap: float) -> dict[str, np.ndarray]:
    """Realised equity per side: capital plus the P&L of the trades that closed by each bar (the same trades as `trade_split`)."""
    out = {}
    for k, m in (("all", closed[:, engine.T_DIR] != 0), ("long", closed[:, engine.T_DIR] > 0), ("short", closed[:, engine.T_DIR] < 0)):
        out[k] = cap + np.cumsum(np.bincount(closed[m, engine.T_EXIT_BAR].astype(int), weights=closed[m, engine.T_PNL], minlength=n)[:n])
    return out


def order_rows(orders: list[dict], trades: np.ndarray, dates, symbols) -> list[dict]:
    """Each order event with its signal date, and for fills the P&L of the trade that signal opened (the signal log)."""
    pnl = {(int(s), int(b)): float(v) for s, b, v in trades[:, [engine.T_SYM, engine.T_SIGNAL_BAR, engine.T_PNL]]} if len(trades) else {}
    return [{"date": str(dates[o["bar"]].date()), "symbol": symbols[o["sym"]], "state": o["state"], "side": o["side"], "quantity": o["quantity"], "price": o["price"],
             "signal_date": str(dates[o["signal_bar"]].date()), "note": o["note"], "tag": o["tag"],
             "trade_pnl": pnl.get((o["sym"], o["signal_bar"])) if o["state"] in ("filled", "partial") else None} for o in orders]


def attribution(trades: np.ndarray, borrow: float = 0.0) -> list[dict]:
    """Closed trades, like the side split: gross gains and losses before any cost, then commissions, borrow and slippage; the steps add up to net P&L."""
    slip = float(trades[:, engine.T_SLIP].sum())
    comm = float(trades[:, engine.T_COSTS].sum()) - slip
    gross = trades[:, engine.T_PNL] + trades[:, engine.T_COSTS]
    gains, losses = float(gross[gross > 0].sum()), float(gross[gross < 0].sum())
    return [{"step": k, "value": v} for k, v in (("Gross gains", gains), ("Gross losses", losses), ("Commissions", borrow - comm), ("Borrow", -borrow), ("Slippage", -slip), ("Net P&L", gains + losses - comm - slip))]


def event_study(trades: np.ndarray, close: np.ndarray, span: int = 20) -> list[dict]:
    """Mean close around each entry, relative to the entry bar and signed by trade side; n counts the entries with a bar at that offset."""
    sym, eb, d = trades[:, engine.T_SYM].astype(int), trades[:, engine.T_ENTRY_BAR].astype(int), trades[:, engine.T_DIR]
    rows = []
    for k in range(-span, span + 1):
        t = eb + k
        ok = (t >= 0) & (t < close.shape[0])
        v = np.full(len(eb), np.nan)
        v[ok] = d[ok] * (close[t[ok], sym[ok]] / close[eb[ok], sym[ok]] - 1)
        v = v[np.isfinite(v)]
        rows.append({"offset": k, "mean": float(v.mean()) if len(v) else None, "n": len(v), "coverage": len(v) / len(eb)})
    return rows


def benchmark_curve(mode: str, close: np.ndarray, cap: float) -> np.ndarray | None:
    """Equal-weight (daily rebalanced over the names trading each day) or cash; None leaves the ticker benchmark."""
    if mode == "cash":
        return np.full(len(close), cap)
    if mode == "equal_weight":
        r = np.nan_to_num(np.nanmean(np.where(np.isfinite(close[1:] / close[:-1]), close[1:] / close[:-1] - 1, np.nan), axis=1))
        return cap * np.concatenate(([1.0], np.cumprod(1 + r)))
    return None


def mix_curve(text: str, dates: pd.DatetimeIndex, cap: float) -> tuple[np.ndarray, str]:
    """A fixed mix such as `SPY 60, AGG 40`, put back to its weights at each month end."""
    parts = re.findall(r"([A-Za-z][A-Za-z0-9.\-]*)\s*[: ]\s*(\d+(?:\.\d+)?)", text)
    if not parts:
        raise Refusal("The benchmark mix is empty.", ["write it as SPY 60, AGG 40"])
    names, w = [data_loader.normalize_symbol(s) for s, _ in parts], np.array([float(x) for _, x in parts])
    w /= w.sum()
    p = data.panel(names, None, None)
    missing = sorted(set(names) - set(p.symbols))
    if missing:
        raise Refusal(f"No prices for {', '.join(missing)} in the benchmark mix.", ["the symbol is not in the data file"])
    close = pd.DataFrame(p.close, index=p.dates, columns=p.symbols)[names].reindex(dates, method="ffill").bfill()
    if close.isna().any().any():
        raise Refusal("The benchmark mix has no prices in this period.", ["the period starts before its names do"])
    value, prices, months = np.empty(len(dates)), close.to_numpy(), dates.month
    units, value[0] = cap * w / prices[0], cap
    for i in range(1, len(dates)):
        value[i] = units @ prices[i]
        if i + 1 < len(dates) and months[i + 1] != months[i]:
            units = value[i] * w / prices[i]
    return value, " / ".join(f"{n} {x:.0%}" for n, x in zip(names, w, strict=True))


def strategy_curve(sid: str, prep: Prepared, settings: Settings) -> tuple[np.ndarray, str]:
    """Another saved strategy, run on the same names, dates, capital and costs."""
    from . import store

    try:
        other = Strategy(**store.get(sid)["spec"])
    except KeyError as exc:
        raise Refusal("The strategy to beat was not found.", ["pick a saved strategy"]) from exc
    return simulate(other, prep, settings).equity, other.name


def run_settings(spec: Strategy, settings: Settings, effective: engine.Params, dates: pd.DatetimeIndex, universe: int) -> list[dict]:
    """The inputs the run really used and what it ran on, as rows for the Run settings table."""
    s = settings.model_dump()
    rows = [("Inputs", k, v) for k, v in {**{k: v for k, v in s.items() if k != "costs"}, **{f"costs.{k}": v for k, v in s["costs"].items()}}.items()]
    rows += [("Parameters", k, v) for k, v in spec.values().items()]
    rows += [("Engine", k, v) for k, v in asdict(effective).items()]
    rows += [("Run", "engine_version", engine.ENGINE_VERSION), ("Run", "data_version", data.data_version()), ("Run", "period", f"{dates[0].date()} to {dates[-1].date()}"),
             ("Run", "bars", len(dates)), ("Run", "universe_size", universe)]
    return [{"group": g, "setting": k, "value": ", ".join(map(str, v)) if isinstance(v, (list, tuple)) else v} for g, k, v in rows]


def branches(spec: Strategy, prep: Prepared, trades: np.ndarray) -> list[str] | None:
    """For a rule joined by "or": which of its sides were true on each trade's signal day. None when there is only one way in."""
    if spec.code.strip() or not len(trades):
        return None
    from .asks.why import parts

    said, bar, sym = [""] * len(trades), trades[:, engine.T_SIGNAL_BAR].astype(int), trades[:, engine.T_SYM].astype(int)
    for role, sign in (("entry_long", 1), ("entry_short", -1)):
        rule = getattr(spec, role).strip()
        each, joined = parts(rule, spec.values()) if rule else ([], "")
        if joined != "|":
            continue
        for text in each:
            on = C._bool(text, prep.sig_bars, prep.panel.dates, spec.values(), {})[bar, sym] & (trades[:, engine.T_DIR] == sign)
            for k in np.flatnonzero(on):
                said[k] += (" and " if said[k] else "") + text
    return said if any(said) else None


def yearly(r: engine.Result, bench: np.ndarray | None, dates: pd.DatetimeIndex, closed: np.ndarray, cap: float) -> list[dict]:
    """Each calendar year of the run on its own."""
    rows, years, left = [], dates.year.to_numpy(), closed[:, engine.T_EXIT_BAR].astype(int)
    paid = np.diff(r.gross_equity - r.equity, prepend=0.0)
    for y in np.unique(years):
        on = np.flatnonzero(years == y)
        a, b = max(on[0] - 1, 0), on[-1]
        eq, t = r.equity[a: b + 1], closed[(left >= on[0]) & (left <= b)]
        daily, base = np.diff(eq) / eq[:-1] if len(eq) > 1 else np.zeros(1), eq[0] if on[0] else cap
        rows.append({"year": int(y), "return": float(eq[-1] / base - 1), "benchmark": float(bench[b] / bench[a] - 1) if bench is not None else None, "sharpe": M.sharpe(daily) if len(daily) > 20 and daily.std() > 1e-12 else None,
                     "volatility": float(daily.std() * math.sqrt(M.ANN)), "max_drawdown": float((eq / np.maximum.accumulate(eq) - 1).min()), "trades": len(t), "win_rate": float((t[:, engine.T_PNL] > 0).mean()) if len(t) else None, "pnl": float(t[:, engine.T_PNL].sum()),
                     "invested": float(r.gross_exposure[on].mean()), "turnover": float(r.traded[on].sum() / r.equity[on].mean()), "costs": float(paid[on].sum()), "sessions": len(on)})
    return rows


def months_against(eq: np.ndarray, bench: np.ndarray | None, dates: pd.DatetimeIndex) -> list[dict]:
    """The strategy's months beside the benchmark's."""
    if bench is None:
        return []
    both = pd.DataFrame({"strategy": eq, "benchmark": bench}, index=dates).resample("ME").last().pct_change().dropna()
    return [{"month": str(i.date())[:7], "benchmark": float(x.benchmark), "strategy": float(x.strategy)} for i, x in both.iterrows()]


def _rolling(eq: np.ndarray, bench: np.ndarray | None, dates: pd.DatetimeIndex) -> list[dict]:
    e = pd.Series(eq, index=dates)
    r = e.pct_change()
    cols = {}
    for w, k in ((126, "6m"), (252, "12m"), (756, "36m")):
        cols[f"return_{k}"], cols[f"vol_{k}"] = e / e.shift(w) - 1, r.rolling(w).std() * math.sqrt(M.ANN)
        cols[f"sharpe_{k}"] = r.rolling(w).mean() / r.rolling(w).std() * math.sqrt(M.ANN)
    if bench is not None:
        b = pd.Series(bench, index=dates).pct_change()
        for w, k in ((126, "6m"), (252, "12m"), (756, "36m")):
            cols[f"beta_{k}"] = r.rolling(w).cov(b) / b.rolling(w).var()
        cols["correlation_12m"] = r.rolling(252).corr(b)
    out = pd.DataFrame(cols).replace([np.inf, -np.inf], np.nan).dropna(how="all")
    out = out.iloc[:: max(1, len(out) // 500)]
    return [{"date": str(i.date()), **{k: (float(v) if math.isfinite(v) else None) for k, v in row.items()}} for i, row in out.iterrows()]


def run_backtest(spec: Strategy, settings: Settings, progress=None) -> dict:
    """The st01 result in the labs' FeatureResult shape. Raises Refusal instead of returning an empty report."""
    started = time.perf_counter()
    info: dict = {"budget_seconds": pycode.TIMEOUT_S}

    def stage(name: str, percent: float) -> None:
        """Progress with what the run is working on and how long it has taken; a cancelled job stops at the next stage (B-85, B-86)."""
        if progress is None:
            return
        if getattr(progress, "cancelled", lambda: False)():
            raise Refusal("The run was cancelled.", ["start it again when ready"])
        progress(name, percent, {**info, "elapsed_seconds": round(time.perf_counter() - started, 2)})

    found = C.compile_spec(spec)
    if not found["ok"]:
        first = next(f for f in found["findings"] if f["severity"] == "error")
        raise Refusal(f"The strategy does not compile: {first['message']}" + (f" (line {first['line']}, '{first['token']}')" if first["token"] else "") + ".",
                      ["a rule has a typo", "a rule reads a future bar", "a setting is missing"])
    stage("load", 10)
    prep = prepare(settings)
    p = prep.panel
    info.update(symbols=len(p.symbols), bars=len(p.dates))
    stage("signals", 30)
    sig = None if spec.code.strip() else C.signals(spec, prep.sig_bars, p.dates)
    stage("simulate", 50)
    output: dict = {}
    costs_used = _effective(spec, settings)
    if sig is None:
        try:
            r = _simulate_python(spec, prep, settings, output=output)
        except pycode.CodeError as exc:
            location = f" on line {exc.line}" if exc.line else ""
            raise Refusal(f"Python strategy failed{location}: {exc.message}", ["check the failing line in the Build preview"]) from exc
        n_entries = output.pop("entry_signals")
    else:
        n_entries = int(np.count_nonzero(sig.entries[np.isfinite(p.close)]))
        r = simulate(spec, prep, settings, sig=sig)
    if n_entries == 0:
        raise Refusal("0 entries: the rule is never true on this universe.",
                      ["a threshold is never reached on these names", f"the period is too short for the longest window ({len(p.dates)} bars)", "an entry needs data these names do not have"])
    if len(r.trades) == 0:
        raise Refusal(f"{n_entries} entry signals but 0 fills.", ["the position size rounds to nothing", "the volume cap leaves no room", "signals fall on a name's last bar"])
    return report_on(spec, settings, prep, r, sig=sig, n_entries=n_entries, costs_used=costs_used, output=output, found=found, started=started, stage=stage)


def report_on(spec: Strategy, settings: Settings, prep: Prepared, r: engine.Result, *, sig: C.Signals | None, n_entries: int, costs_used: engine.Params, output: dict, found: dict, started: float, stage=lambda *_: None, again: bool = True) -> dict:
    """Everything the page shows about one account. `again` False: the account came from elsewhere, so nothing in it can be traded again at other costs or from other dates."""
    p, cap, dates = prep.panel, settings.capital, prep.panel.dates
    closed = r.trades[r.trades[:, engine.T_REASON] != engine.R_OPEN]
    bench_eq = None
    if prep.benchmark is not None:
        b = pd.Series(prep.benchmark).bfill().to_numpy()
        bench_eq = b / b[0] * cap
    regime_eq, bench_label = bench_eq, settings.benchmark  # regimes always read the ticker
    mode_eq = benchmark_curve(settings.benchmark_mode, p.close, cap)
    if mode_eq is not None:
        bench_eq, bench_label = mode_eq, "Equal weight" if settings.benchmark_mode == "equal_weight" else "Cash"
    elif settings.benchmark_mode == "mix":
        bench_eq, bench_label = mix_curve(settings.benchmark_mix, dates, cap)
    elif settings.benchmark_mode == "strategy":
        bench_eq, bench_label = strategy_curve(settings.benchmark_strategy, prep, settings)
    # Trade statistics count closed trades only, the same basis as the side split; open positions are reported as open_trades.
    columns = {"pnl": engine.T_PNL, "return": engine.T_RET, "mae": engine.T_MAE, "mfe": engine.T_MFE, "risk": engine.T_RISK}
    groups = analyse.metrics_of(r.equity, r.gross_equity, bench_eq, dates, float(r.traded.sum()), {**{k: closed[:, c] for k, c in columns.items()}, "bars": closed[:, engine.T_EXIT_BAR] - closed[:, engine.T_ENTRY_BAR]}, cap, r.gross_exposure)
    ret, tr, bm, ext = groups.values()
    years = ret.get("years") or len(dates) / M.ANN
    costs_total = float(r.gross_equity[-1] - r.equity[-1])
    base = cap + np.concatenate(([0.0], np.cumsum(closed[:, engine.T_PNL])[:-1]))
    side = closed[:, engine.T_DIR]
    trade_split = {k: M.lean_trade_stats(closed[m, engine.T_PNL], base[m]) for k, m in (("all", side != 0), ("long", side > 0), ("short", side < 0))}
    gross_profit = float(r.gross_equity[-1] - cap)
    cost_share = costs_total / gross_profit if gross_profit > 0 else None
    turnover = float(r.traded.sum() / r.equity.mean() / years)

    # Higher costs, other start dates and the survivors alone are separate runs: they are traded side by side.
    n_starts = 12
    starts = sorted({int(i) for i in np.linspace(0, len(dates) // 2, n_starts)}) if again and len(dates) > 4 * n_starts else [0]
    last_bar = engine._last_bar(p.close)
    dead = (last_bar < len(dates)) & (last_bar >= 0)
    ends = bool(again and dead.any() and (~dead).any())
    other = lambda **change: _POOL.submit(simulate, spec, prep, settings, sig=sig, **change)
    dearer, begun, lived = {m: other(cost_multiple=m) for m in (2, 4)} if again else {}, [other(lo=lo) for lo in starts if lo], other(mask=~dead) if ends else None

    stage("cost ladder", 60)
    ladder = []
    for m in (1, *dearer):
        rr = r if m == 1 else dearer[m].result()
        ladder.append({"multiple": m, "cagr": _cagr(rr.equity, cap), "sharpe": M.return_metrics(rr.equity).get("sharpe"), "total_return": float(rr.equity[-1] / cap - 1)})

    stage("start dates", 70)
    sd = start_dates(spec, prep, settings, sig, starts, [r, *(x.result() for x in begun)])
    sd_pass = float(np.mean([s["passes"] for s in sd])) if sd and sd[0]["passes"] is not None else None
    cagrs = [s["cagr"] for s in sd if s["cagr"] is not None]

    stage("survivorship", 78)
    held = int((last_bar >= 0).sum())
    surv = None
    if lived is not None:
        rs = lived.result()
        surv = {"status": "ok", "with_delisted": ret.get("cagr"), "survivors_only": _cagr(rs.equity, cap), "delisted": int(dead.sum()), "equity": rs.equity}

    stage("report", 90)
    trades = trades_table(r, p)
    for t, said in zip(trades, branches(spec, prep, r.trades) or [], strict=False):
        t["rule"] = said
    pnl = r.trades[:, engine.T_PNL]
    order = np.argsort(-pnl)
    net_profit = float(pnl.sum())
    carried = [{"top": k, "share": float(pnl[order[:k]].sum() / net_profit) if net_profit > 0 else None,
                "cagr_without": _cagr(np.array([cap, r.equity[-1] - pnl[order[:k]].sum()]).repeat([1, len(dates) - 1]), cap) if r.equity[-1] - pnl[order[:k]].sum() > 0 else None}
               for k in (1, 5, 10) if len(pnl) >= k]
    s = pd.Series(r.equity, index=dates)
    monthly = s.resample("ME").last().pct_change().dropna()
    without_best = float((1 + monthly.sort_values().iloc[:-3]).prod() ** (12 / max(len(monthly) - 3, 1)) - 1) if len(monthly) > 6 else None
    crises = []
    for name, a, z in CRISES:
        a, z = pd.Timestamp(a), pd.Timestamp(z)
        if a >= dates[0] and z <= dates[-1]:
            i, j = dates.searchsorted(a), dates.searchsorted(z, side="right") - 1
            crises.append({"period": name, "from": str(dates[i].date()), "to": str(dates[j].date()), "strategy": float(r.equity[j] / r.equity[i] - 1),
                           "benchmark": float(bench_eq[j] / bench_eq[i] - 1) if bench_eq is not None else None})
    episodes = sorted(M.drawdowns(r.equity), key=lambda d: d["depth"])[:10]
    dd_rows = [{"depth": d["depth"], "peak": str(dates[max(d["peak"], 0)].date()), "trough": str(dates[d["trough"]].date()),
                "recovered": str(dates[d["recovery"]].date()) if d["recovery"] is not None else None, "months": d["bars"] / 21} for d in episodes]
    steps = np.diff(r.equity) / r.equity[:-1]
    third = len(steps) // 3
    thirds = [M.sharpe(steps[i * third:(i + 1) * third]) for i in range(3)] if third > 20 else []
    # capacity: the capital at which the 10th-percentile trade would be 1% of its entry bar's dollar volume
    eb, sy = r.trades[:, engine.T_ENTRY_BAR].astype(int), r.trades[:, engine.T_SYM].astype(int)
    dollar_volume = p.volume[eb, sy] * p.close[eb, sy]
    notional = r.trades[:, engine.T_SHARES] * r.trades[:, engine.T_ENTRY_PX]
    room = 0.01 * dollar_volume / notional
    room = room[np.isfinite(room) & (room > 0)]
    capacity = float(cap * np.quantile(room, 0.10)) if len(room) else None
    by_name: dict[str, list[float]] = {}
    for t in trades:
        by_name.setdefault(t["symbol"], []).append(t["pnl"])
    per_name = sorted(({"symbol": k, "trades": len(v), "pnl": float(sum(v)), "win_rate": float(np.mean([x > 0 for x in v])), "share": float(sum(v) / net_profit) if net_profit > 0 else None,
                        "best": max(v), "worst": min(v)} for k, v in by_name.items()), key=lambda x: -x["pnl"])
    labels = paths.regimes(regime_eq, dates) if regime_eq is not None else None
    market = prep.sig_bars["market"][:, 0] if "market" in prep.sig_bars else None
    regime_rows = paths.by_regime(labels, r.trades[:, engine.T_ENTRY_BAR].astype(int), pnl, r.trades[:, engine.T_RET]) if regime_eq is not None else []
    mc = paths.trade_monte_carlo(closed[:, engine.T_PNL], cap, seed=settings.seed)
    lim_rows = check_limits(spec, ret, tr, bm, cost_share, sd_pass)
    judged = [x for x in lim_rows if x["pass"] is not None]
    closest = min((x for x in judged if x["room"] is not None), key=lambda x: x["room"], default=None)

    step = max(1, len(dates) // 5000)  # every session for 20 years or more, so statistics can be recomputed on any range
    idx = sorted(set(range(0, len(dates), step)) | {len(dates) - 1})
    curve = [{"date": str(dates[i].date()), "strategy": r.equity[i], "gross": r.gross_equity[i], "benchmark": bench_eq[i] if bench_eq is not None else None,
              "survivors_only": surv["equity"][i] if surv else None,
              "regime": labels[i] if labels is not None else None} for i in idx]
    rules = paths.rule_check(r.equity, dates, settings.rule_target, settings.rule_daily_loss, settings.rule_max_dd, settings.rule_min_days)
    if surv:
        surv.pop("equity")
    curves = side_curves(closed, len(dates), cap)
    side_equity = [{"date": str(dates[i].date()), **{k: float(v[i]) for k, v in curves.items()}} for i in idx]
    weights, largest, effective = analyse.weights(r.trades, p.close, r.equity, p.symbols, dates)
    exposure = [{"date": str(dates[i].date()), "gross": r.gross_exposure[i], "net": r.net_exposure[i], "positions": r.positions[i], "traded": r.traded[i], "largest": largest[i], "effective_names": effective[i]} for i in idx]

    costs_off = not any(getattr(costs_used, k) for k in ("commission_bps", "commission_share", "commission_min", "slippage_bps", "slippage_range", "spread", "impact"))
    alerts = analyse.warnings(closed=len(closed), few=FEW_TRADES, carried=carried, costs_off=costs_off, cost_share=cost_share, same_close=costs_used.fill == FILLS["same_close"], dead=int(dead.sum()), picked=bool(settings.symbols),
                              gaps=int((np.isfinite(prep.sig_bars["close"]) & ~np.isfinite(p.close)).sum()), params=spec.params, thirds=thirds, unfilled=r.unfilled, holdout_from=prep.holdout_from,
                              free_leverage=0.0 if costs_used.financing_bps else float(r.gross_exposure.mean()), findings=found["findings"], more=[*analyse.doubts(r, p, closed, dates), *analyse.fixed_prices(spec)], faults=doctor.faults(spec, settings, prep, r, closed, sig, time.perf_counter() - started))
    sign = lambda v: f"{'+' if v > 0 else ''}{v * 100:.0f}%"
    total = float(r.equity[-1] / cap - 1)
    headline = ", ".join(x for x in [
        f"{sign(total)}" + (f" vs {bench_label} {sign(bm['benchmark_total_return'])}" if bm else ""), f"{years:.1f} years",
        f"Sharpe {ret['sharpe']:.2f}" if ret.get("sharpe") is not None else "", f"worst drawdown {ret['max_drawdown'] * 100:.0f}%" if ret else "", f"{len(r.trades)} trades"] if x)
    result_hash = hashlib.sha256(r.trades.tobytes() + r.equity.tobytes()).hexdigest()[:16]
    run_hash = hashlib.sha256(f"{spec.hash()}:{settings.hash()}:{data.data_version()}".encode()).hexdigest()[:16]
    few = len(closed) < FEW_TRADES
    cards = [("Sharpe", ret.get("sharpe"), None), ("CAGR", ret.get("cagr"), "%"), ("Max drawdown", ret.get("max_drawdown"), "%"), ("Trades", len(closed), None),
             ("Win rate", tr.get("win_rate"), "%"), ("Profit factor", tr.get("profit_factor"), "×")]
    out = {
        "feature_id": "st01", "status": "ok",
        "summary_cards": [{"label": k, "value": v, **({"unit": u} if u else {})} for k, v, u in cards],
        "charts": {"side_equity": side_equity, "event_study": event_study(r.trades, p.close), "trade_mc": mc["fan"] if mc else [], "equity_curve": curve, "cost_ladder": ladder, "start_dates": sd, "exposure": exposure, "weights": weights, "rolling": _rolling(r.equity, bench_eq, dates)},
        "tables": {"side_stats": [{"side": k, **v, "net_pnl": float(closed[m, engine.T_PNL].sum())} for (k, v), m in zip(trade_split.items(), (side != 0, side > 0, side < 0), strict=True)],
                   "attribution": attribution(closed, analyse.borrow_cost(closed, p.close, costs_used.borrow_bps)), "orders": order_rows(r.orders, r.trades, dates, p.symbols), "run_settings": run_settings(spec, settings, costs_used, dates, len(p.symbols)), "by_regime": regime_rows, "conditions": paths.conditions(r.equity, market, dates) if market is not None and np.isfinite(market).any() else [],
                   "rule_check": rules.pop("rows"), "holdings": [{"date": x["date"], "names": x["positions"]} for x in exposure], "seasonality": paths.seasonality(r.equity, dates), "ruin": mc["ruin"] if mc else [], "streaks": mc["streaks"] if mc else [],
                   "trades": trades, "carried_by": carried, "crises": crises, "drawdowns": dd_rows, "years": yearly(r, bench_eq, dates, closed, cap), "months": months_against(r.equity, bench_eq, dates), "run_ups": analyse.run_ups(r.equity, dates), "warnings": alerts, "per_name": per_name, "my_limits": lim_rows,
                   "limits": limits.run_limits(start=str(dates[0].date()), end=str(dates[-1].date()), requested=prep.requested, held=held, delisted=int(dead.sum()), fill=settings.fill,
                                               costs=settings.costs.model_dump(), haircut=settings.delist_haircut,
                                               holdout_from=prep.holdout_from, top_n=None if settings.symbols else settings.top_n),
                   "statistics": [{"metric": k, "value": v} for k, v in {**ret, **tr, **bm, **ext}.items()]},
        "meta": {
            **output,
            "headline": headline, "verdict_chip": "not validated", "metrics": {**ret, **tr, **bm, **ext}, "total_return": total, "years": years, "benchmark": bench_label if bm or mode_eq is not None else None, "benchmark_mode": settings.benchmark_mode,
            "rule_check": {**rules, "target": settings.rule_target, "daily_loss": settings.rule_daily_loss, "max_dd": settings.rule_max_dd, "min_days": settings.rule_min_days},
            "costs_off": costs_off, "seconds": round(time.perf_counter() - started, 2), "engine_version": engine.ENGINE_VERSION,
            "few_trades": few, "open_trades": len(r.trades) - len(closed), "unfilled": r.unfilled, "entry_signals": n_entries,
            "trade_split": trade_split, "distribution": M.return_distribution(r.equity, dates),
            "costs": {"interest": float((np.maximum(1 - (r.gross_exposure + r.net_exposure) / 2, 0) * r.equity).sum() * settings.cash_bps / 1e4 / 252) if settings.cash_bps else 0.0, "total": costs_total, "financing": max(0.0, costs_total - float(r.trades[:, engine.T_COSTS].sum())) if costs_used.financing_bps else 0.0, "share_of_gross": cost_share, "gross_return": float(r.gross_equity[-1] / cap - 1), "net_return": total, "turnover_per_year": turnover},
            "exposure": {"time_in_market": float((r.positions > 0).mean()), "avg_gross": float(r.gross_exposure.mean()), "avg_net": float(r.net_exposure.mean())},
            "start_dates": {"positive": int(sum(c > 0 for c in cagrs)), "of": len(cagrs), "cagr_low": min(cagrs) if cagrs else None, "cagr_high": max(cagrs) if cagrs else None, "pass_share": sd_pass},
            "survivorship": surv or {"status": "skipped", "reason": "no name in this universe stops trading inside the period"},
            "paths": {k: v for k, v in mc.items() if k not in ("fan", "ruin", "streaks")} if mc else {"status": "skipped", "reason": "fewer than 10 closed trades"},
            "without_best_months": without_best, "thirds_sharpe": thirds, "capacity": capacity,
            "my_limits": {"passed": sum(x["pass"] for x in judged), "of": len(judged), "closest": closest},
            "holdout_from": prep.holdout_from, "period": [str(dates[0].date()), str(dates[-1].date())], "universe": {"requested": prep.requested, "held": held, "delisted": int(dead.sum())},
            "fill_model": next(k for k, v in FILLS.items() if v == costs_used.fill), "data_version": data.data_version(), "freshness": limits.freshness(), "run_hash": run_hash, "result_hash": result_hash,
            "risk_events": [{"bar": e["bar"], "date": str(dates[e["bar"]].date()), "kind": e["kind"], "value": e["value"], "limit": e["limit"]} for e in r.risk_events],
            "spec": spec.model_dump(), "settings": settings.model_dump(), "description": found["description"], "findings": found["findings"],
            "limitations": [x["detail"] for x in []],
        },
    }
    if report.wanted(spec.files):
        stage("your page", 95)
        page = report.build(spec.files, dates=dates, symbols=p.symbols, bars=p.bars(), equity=r.equity, gross=r.gross_equity, benchmark=bench_eq,
                            exposure={"gross": r.gross_exposure, "net": r.net_exposure, "positions": r.positions}, trades=_clean(trades), orders=_clean(out["tables"]["orders"]),
                            metrics=_clean(out["meta"]["metrics"]), params=spec.values(), about={"strategy": spec.name, "headline": headline, "benchmark": bench_label, "capital": cap})
        for trade, note in zip(trades, page.pop("notes") or [], strict=False):
            if note:
                trade["note"] = note
        out["report"] = page
    out["_trial"] = {"returns": monthly.to_numpy(), "sharpe": ret.get("sharpe")}  # for the ledger; removed before the result is stored
    return _clean(out) | {"_trial": out["_trial"]}



def checks(spec: Strategy, settings: Settings) -> dict:
    """Build checks card rows (B-119): warm-up, data each rule reads and survivorship exposure."""
    prep = prepare(settings)
    p = prep.panel
    last_bar = engine._last_bar(p.close)
    dead = (last_bar < len(p.dates)) & (last_bar >= 0)
    names = [p.symbols[i] for i in np.flatnonzero(dead)]
    warmup = C.warmup_bars(spec)
    warnings = []
    if warmup and len(p.dates) and warmup >= len(p.dates):
        warnings.append(f"Warm-up needs {warmup} bars and the period holds {len(p.dates)}; no bar is eligible.")
    elif warmup and len(p.dates) and warmup > len(p.dates) / 2:
        warnings.append(f"Warm-up uses {warmup} of the {len(p.dates)} bars in the period.")
    return {
        "warmup_bars": warmup,
        "warmup_share": warmup / len(p.dates) if len(p.dates) else None,
        "warnings": warnings,
        "first_eligible_date": str(p.dates[min(warmup, len(p.dates) - 1)].date()) if len(p.dates) else None,
        "data_used": C.data_used(spec),
        "period": [str(p.dates[0].date()), str(p.dates[-1].date())] if len(p.dates) else [],
        "universe": {"symbols": len(p.symbols), "held": int((last_bar >= 0).sum()), "delisted": len(names),
                     "delisted_names": names[:10]},
        "survivorship": (
            {"status": "ok", "delisted": len(names),
             "note": "Names that stop trading inside the period are settled at their last close. Names missing from the data are not represented."}
            if names else {"status": "skipped", "reason": "no name in this universe stops trading inside the period"}
        ),
        "parameters": spec.values(),
    }


def debug_bar(spec: Strategy, settings: Settings, symbol: str, date: str, step: int, event: str | None = None, breakpoint: dict | None = None, loss_fraction: float | None = None) -> dict:
    if not spec.code.strip():
        raise Refusal("The debugger needs Python source.", ["Switch to Python or generate Python from the formula."])
    prep = prepare(settings)
    panel = prep.panel
    if symbol not in panel.symbols:
        raise Refusal(f"{symbol} is outside the run universe.", ["Select one of the strategy symbols."])
    available = np.flatnonzero(np.isfinite(panel.close[:, panel.symbols.index(symbol)]))
    dates = panel.dates[available]
    target = int(dates.searchsorted(pd.Timestamp(date)))
    if target >= len(dates) or dates[target] != pd.Timestamp(date) or not 0 <= target + step < len(dates):
        raise Refusal(f"No selected bar for {symbol} on {date} with step {step}. Valid dates run from {dates[0].date()} to {dates[-1].date()}.", ["Select an observed session within the development window."])
    target += step
    bar = int(available[target])
    output: dict = {}
    if event is not None:
        _simulate_python(spec, prep, settings, output=output, debug_symbol=symbol, debug_after=bar, debug_event=event,
                         debug_breakpoint=breakpoint, debug_loss=loss_fraction)
        if "debug" not in output:
            label = "equity loss at the requested threshold" if event == "equity" else event
            raise Refusal(f"No later {label} for {symbol}.", ["Try an earlier session or choose a different symbol."])
        target = int(available.searchsorted(output["debug"]["bar_index"]))
    else:
        end = bar + 1
        prefix = replace(prep, panel=panel.window(0, end), sig_bars=prep.sig_bars.until(end),
                         benchmark=None if prep.benchmark is None else prep.benchmark[:end])
        _simulate_python(spec, prefix, settings, output=output, debug_symbol=symbol)
    return {**output["debug"], "previous_date": str(dates[target - 1].date()) if target else None,
            "next_date": str(dates[target + 1].date()) if target + 1 < len(dates) else None}

def watch(spec: Strategy, symbol: str, date: str, expressions: list[str], history: int = 20) -> list[dict]:
    """Watch expressions at a paused bar (B-71): each formula's value on `date` and over the `history` bars up to it. Formulas only read bars up to
    their own date, so a watch never shows the future, and nothing the strategy owns is touched."""
    settings = Settings(symbols=[symbol], benchmark="")
    prep = prepare(settings)
    dates = prep.panel.dates
    at = int(dates.searchsorted(pd.Timestamp(date)))
    if at >= len(dates) or dates[at] != pd.Timestamp(date):
        raise Refusal(f"No bar for {symbol} on {date}. Valid dates run from {dates[0].date()} to {dates[-1].date()}.", ["Select an observed session within the development window."])
    params = spec.values()
    rows = []
    for expression in expressions:
        try:
            series = formula.evaluate(expression, prep.sig_bars, dates, params)[:, 0]
        except Exception as exc:  # noqa: BLE001 a bad watch is reported on its own row
            rows.append({"expression": expression, "error": getattr(exc, "message", str(exc)), "value": None, "history": []})
            continue
        window = series[max(0, at + 1 - history):at + 1]
        clean = [None if not np.isfinite(v) else float(v) for v in window.astype(float)]
        rows.append({"expression": expression, "error": None, "value": clean[-1], "history": [{"date": str(d.date()), "value": v} for d, v in zip(dates[at + 1 - len(clean):at + 1], clean, strict=True)]})
    return rows


def resolve_universe(attribute: list[str] | str | None, fallback: list[str], limit: int = 50) -> list[str]:
    """Strategy.universe: a list, a library universe id, or an index name such as "master" (B-43)."""
    if attribute is None:
        return fallback
    if isinstance(attribute, list):
        return [data_loader.normalize_symbol(s) for s in attribute]
    from . import library  # lazy: library imports this module

    try:
        item = library.get(attribute)
    except KeyError:
        item = None
    if item and item.get("kind") == "universe":
        return library._pool(library.UniverseBody(**item["body"]))[:limit]
    try:
        return list(data_loader.parse_symbols({"universe": attribute, "primary_only": True}, max_symbols=limit))[:limit]
    except ValueError as exc:
        raise Refusal(f"Strategy.universe {attribute!r} is not a symbol list, library universe or index name.", [str(exc)]) from exc


def preview(spec: Strategy, symbol: str, years: float = 2.0, symbols: list[str] | None = None, *, profile: bool = False, repaint: bool = True, logpoints: list[dict] | None = None, coverage: bool = False) -> dict:
    """Build's preview: one name, the last `years` of development bars, closes plus the trades the rule takes there (B-5).
    repaint=False skips the look-ahead replay (most of the time on Python code) so a typing preview stays fast; Build asks for it once typing stops."""
    found = C.compile_spec(spec)
    if not found["ok"]:
        return {"status": "skipped", "reason": "the rule does not compile", "bars": [], "trades": []}
    # load extra history so long windows are warm before the visible span
    chosen = symbols or resolve_universe(pycode.universe_attribute(spec.code) if spec.code.strip() else None, [symbol])
    settings = Settings(symbols=chosen, benchmark="")
    prep = prepare(settings)
    p = prep.panel
    lo = max(0, int(p.dates.searchsorted(p.dates[-1] - pd.DateOffset(days=int(365 * years)))))
    output: dict = {"order_lines": True, "profile": profile, **({"logpoints": logpoints} if logpoints else {}), **({"coverage": True} if coverage else {})}
    if spec.code.strip():
        # Start a year before the window so history-based code is warm, then shift the bar indexes back to the full panel.
        run_from = max(0, lo - 252)
        r = _simulate_python(spec, prep, settings, lo=run_from, output=output, repaint_from=None if profile or not repaint else lo - run_from)
        output.pop("entry_signals")
        for col in (engine.T_ENTRY_BAR, engine.T_EXIT_BAR, engine.T_SIGNAL_BAR):
            r.trades[:, col] += run_from
        for event in r.risk_events:
            event["bar"] += run_from
    else:
        sig = C.signals(spec, prep.sig_bars, p.dates)
        r = simulate(spec, prep, settings, sig=sig)
        if repaint:
            output["repaint"] = repaint_check(spec, prep, lo, full=sig)
    start = str(p.dates[lo].date())
    trades = [t for t in trades_table(r, p) if t["exit_date"] >= start]  # a position carried into the window counts
    # Per-symbol stats on the server (CH-12): a 4,000-name preview sends one row per name, and closes only for the first
    # name and the 50 busiest; the chart fetches bars for the symbol it shows.
    stats: dict[str, dict] = {}
    for t in sorted(trades, key=lambda x: x["exit_date"]):
        row = stats.setdefault(t["symbol"], {"symbol": t["symbol"], "trades": 0, "pnl": 0.0, "wins": 0, "max_dd": 0.0, "_peak": 0.0})
        row["trades"] += 1
        row["pnl"] += float(t["pnl"])
        row["wins"] += int(t["pnl"] > 0)
        row["_peak"] = max(row["_peak"], row["pnl"])
        row["max_dd"] = min(row["max_dd"], row["pnl"] - row["_peak"])
    symbol_stats = sorted(({k: v for k, v in r.items() if k != "_peak"} | {"win_rate": r["wins"] / r["trades"]} for r in stats.values()), key=lambda r: -r["trades"])
    keep = set(p.symbols) if len(p.symbols) <= 50 else {p.symbols[0], *(r["symbol"] for r in symbol_stats[:50])}
    by_symbol = {name: [{"date": str(d.date()), "close": float(c)} for d, c in zip(p.dates[lo:], p.close[lo:, i], strict=True) if np.isfinite(c)]
                 for i, name in enumerate(p.symbols) if name in keep}
    bars = by_symbol[p.symbols[0]]
    account = r.equity[lo - run_from if spec.code.strip() else lo:]
    account = account / account[0]  # the account over the window, from 1
    total = float(account[-1] - 1)
    equity = [{"date": str(d.date()), "strategy": round(float(e), 5)} for d, e in zip(p.dates[lo:], account, strict=True)]
    risk = [{"date": str(p.dates[e["bar"]].date()), "kind": e["kind"], "value": e["value"], "limit": e["limit"]} for e in r.risk_events]
    output.pop("risk_events", None)
    if isinstance(output.get("warmup"), dict):  # B-53: the longest window any rule needs, when the code sets no warmup of its own
        needed = C.warmup_bars(spec)
        output["warmup"] = {**output["warmup"], "inferred_bars": needed, "inferred_start_date": str(p.dates[needed].date()) if needed < len(p.dates) else None}
    if output.get("profile") in (False, None):
        output.pop("profile", None)
    if output.get("order_lines") is True:  # formula strategies place no Python orders
        output["order_lines"] = []
    # CH-49: market regime (SPY trend x volatility, the chart symbol when SPY is not held) as spans, and P&L by the regime at entry.
    m = data.panel(["SPY"])
    reg = paths.regimes(pd.Series(m.close[:, 0], index=m.dates).reindex(p.dates).ffill().to_numpy() if m.symbols else p.close[:, 0], p.dates)[lo:]
    cut = [0, *(i for i in range(1, len(reg)) if reg[i] != reg[i - 1]), len(reg)]
    regimes = [{"regime": reg[a], "from": str(p.dates[lo + a].date()), "to": str(p.dates[lo + z - 1].date())} for a, z in itertools.pairwise(cut)]
    at = {str(d.date()): i - lo for i, d in enumerate(p.dates[lo:], lo)}
    regime_pnl = paths.by_regime(reg, np.array([at.get(t["entry_date"], 0) for t in trades], dtype=int), np.array([t["pnl"] for t in trades]), np.array([t["return"] for t in trades]))
    return {"status": "ok", "symbol": p.symbols[0], "symbols": list(p.symbols), "bars_by_symbol": by_symbol, "window": {"start": start, "end": str(p.dates[-1].date())}, "bars": bars, "trades": trades, "symbol_stats": symbol_stats, "equity": equity, "total_return": total, **output, "risk_events": risk, "regimes": regimes, "regime_pnl": regime_pnl}


def repaint_check(spec: Strategy, prep: Prepared, lo: int = 0, cuts: int = 50, *, full: C.Signals | None = None) -> dict:
    """Recompute the rule on history cut at `cuts` bars; the signal on each cut bar must equal the full-history signal. Any mismatch reads the future."""
    dates = prep.panel.dates
    symbols = list(prep.panel.symbols)
    full = full if full is not None else C.signals(spec, prep.sig_bars, dates, symbols=symbols)
    at = np.unique(np.linspace(max(lo, 1), len(dates) - 1, cuts).astype(int))
    bad = []
    for t in at:
        cut = C.signals(spec, prep.sig_bars.until(t + 1), dates[:t + 1], symbols=symbols, next_session=dates[t + 1] if t + 1 < len(dates) else None)
        same = np.array_equal(cut.entries[t], full.entries[t]) and np.array_equal(cut.exits[t], full.exits[t])
        if not same:
            bad.append(str(dates[t].date()))
    return {"cuts": len(at), "changed": len(bad), "dates": bad[:5]}
