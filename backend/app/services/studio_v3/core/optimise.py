"""st02 Optimise: sweep parameters, find the plateau (not the best cell), rank what matters. Every cell is a trial on the ledger.

A sweep scores each setting on the in-sample part only and reports the unseen part beside it. Cells run on every core, and a setting
already simulated for the same strategy, settings and data comes from the cache.
"""

from __future__ import annotations

import ast
import hashlib
import itertools
import math
import operator
import os
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from app.services.research_v2.core.ledger_math import deflated_sharpe_hurdle
from app.services.shared import metrics as M

from . import choose, data, engine, formula, limits, validate
from . import compile as C
from .backtest import Refusal, prepare, simulate
from .objective import ObjectiveError, Scorer
from .spec import Settings, Strategy
from .store import effective_trials as store_effective

OBJECTIVES = {"sharpe": "Sharpe", "cagr": "CAGR", "calmar": "Calmar", "sortino": "Sortino", "profit_factor": "Profit factor", "ulcer": "Return / Ulcer", "custom": "Formula", "python": "objective.py"}
METHODS = {"grid": "Grid", "random": "Random", "sobol": "Sobol", "bayesian": "Bayesian", "genetic": "Genetic", "halving": "Halving"}
BATCH = 8  # settings a learning search asks for at once; fixed, so the same seed gives the same search on any machine
CACHE_CELLS = 5_000
CURVES, CURVE_POINTS = 1_000, 96  # equity lines sent to the page: the best settings, thinned
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
        ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
METRIC_NAMES = ("sharpe", "cagr", "max_drawdown", "sortino", "trades", "total_return", "profit_factor", "ulcer", "win_rate", "calmar", "annual_vol")


def _arith(expr: str, names: dict[str, float | None]) -> float | bool | None:
    """Arithmetic and comparisons over named numbers; nothing else parses. None when a name has no value."""
    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in names:
                raise ValueError(f"unknown name '{n.id}'")
            return names[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "abs" and len(n.args) == 1:
            v = go(n.args[0])
            return None if v is None else abs(v)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            v = go(n.operand)
            return None if v is None else _OPS[type(n.op)](v)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = go(n.left), go(n.right)
            if a is None or b is None or (isinstance(n.op, ast.Div) and b == 0):
                return None
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in _OPS:
            a, b = go(n.left), go(n.comparators[0])
            return None if a is None or b is None else _OPS[type(n.ops[0])](a, b)
        raise ValueError("only numbers, names, + - * / **, abs() and one comparison")
    return go(ast.parse(expr, mode="eval"))


def check_expr(expr: str, names) -> None:
    try:
        _arith(expr, dict.fromkeys(names, 1.0))
    except (SyntaxError, ValueError) as e:
        raise Refusal(f"Cannot read '{expr}': {e}", [f"names allowed: {', '.join(names)}"]) from e


def _ranges(spec: Strategy, space: dict | None = None) -> dict[str, tuple[float, float, float | None]]:
    """What to search: each parameter's own range, or the one the setup sheet gives it ({name: {on, min, max, step}})."""
    out = {}
    for k, p in spec.parameter_definitions().items():
        row = (space or {}).get(k) or {}
        if row.get("on") is False:
            continue
        lo, hi, step = (row.get(f) if row.get(f) is not None else getattr(p, f) for f in ("min", "max", "step"))
        if lo is not None and hi is not None and float(hi) > float(lo):
            out[k] = (float(lo), float(hi), float(step) if step else None)
    if not out:
        raise Refusal("No parameter has a range to search.", ["give a parameter a lowest and highest value"])
    return out


def _grid(ranges: dict, n_max: int) -> list[dict[str, float]]:
    k = len(ranges)
    per = max(2, int(n_max ** (1 / k)))
    axes = []
    for lo, hi, step in ranges.values():
        if step:
            vals = np.arange(lo, hi + step / 2, step)
            if len(vals) > per:
                vals = vals[np.linspace(0, len(vals) - 1, per).round().astype(int)]
        else:
            vals = np.linspace(lo, hi, per)
        axes.append(np.unique(np.round(vals, 6)))
    return [dict(zip(ranges, c, strict=True)) for c in itertools.product(*axes)][:n_max]


def _snap(v: float, lo: float, step: float | None) -> float:
    return round(lo + round((v - lo) / step) * step, 6) if step else round(v, 6)


def _random(ranges: dict, n: int, seed: int, logs: set[str] = frozenset()) -> list[dict[str, float]]:
    rng = np.random.default_rng(seed)
    def draw(k, lo, hi):
        return float(np.exp(rng.uniform(np.log(lo), np.log(hi)))) if k in logs and lo > 0 else rng.uniform(lo, hi)
    return [{k: _snap(draw(k, lo, hi), lo, step) for k, (lo, hi, step) in ranges.items()} for _ in range(n)]


def _sobol(ranges: dict, n: int, seed: int, logs: set[str] = frozenset()) -> list[dict[str, float]]:
    """Points spread evenly over the whole space: fewer gaps and clumps than random."""
    from scipy.stats import qmc

    points = qmc.Sobol(len(ranges), seed=seed).random_base2(max(1, math.ceil(math.log2(n))))[:n]
    at = lambda u, k, lo, hi: math.exp(math.log(lo) + u * (math.log(hi) - math.log(lo))) if k in logs and lo > 0 else lo + u * (hi - lo)
    return [{k: min(hi, _snap(at(u, k, lo, hi), lo, step)) for u, (k, (lo, hi, step)) in zip(row, ranges.items(), strict=True)} for row in points]


def _month_ends(dates: pd.DatetimeIndex) -> np.ndarray:
    m = dates.year * 12 + dates.month
    return np.flatnonzero(np.append(m[1:] != m[:-1], True))


def _measure(eq: np.ndarray, pnl: np.ndarray) -> dict:
    """The sweep's statistics for one curve, by the same definitions as a full run but without its calendar tables."""
    out = dict.fromkeys(METRIC_NAMES)
    out["trades"] = len(pnl)
    if len(eq) < 3 or not np.isfinite(eq).all() or (eq <= 0).any():
        return out
    r = eq[1:] / eq[:-1] - 1
    dd = eq / np.maximum.accumulate(eq) - 1
    sd, down = r.std(ddof=1), math.sqrt(float(np.mean(np.minimum(r, 0) ** 2)))
    cagr, fall, ulcer = float((eq[-1] / eq[0]) ** (M.ANN / len(r)) - 1), float(dd.min()), math.sqrt(float(np.mean(dd**2)))
    wins, losses = float(pnl[pnl > 0].sum()), float(-pnl[pnl < 0].sum())
    out.update(sharpe=float(r.mean() / sd * math.sqrt(M.ANN)) if sd > 1e-12 else None, cagr=cagr, max_drawdown=fall, sortino=float(r.mean() * M.ANN / (down * math.sqrt(M.ANN))) if down > 1e-12 else None,
               total_return=float(eq[-1] / eq[0] - 1), profit_factor=wins / losses if losses > 0 else None, ulcer=ulcer, win_rate=float((pnl > 0).mean()) if len(pnl) else None,
               calmar=cagr / abs(fall) if fall < -1e-12 else None, annual_vol=float(sd * math.sqrt(M.ANN)))
    return out


def _value(m: dict, objective: str, custom: str) -> float | None:
    v = (m["cagr"] / m["ulcer"] if m["cagr"] is not None and m["ulcer"] else None) if objective == "ulcer" else _arith(custom, {k: m.get(k) for k in METRIC_NAMES}) if objective == "custom" else m.get(objective)
    return None if v is None or isinstance(v, bool) or not math.isfinite(v) else float(v)


def plateau(cells: list[dict], names: list[str], ranges: dict, objective: str = "score") -> dict:
    """Neighbourhood median of the objective in normalised parameter space. The plateau centre maximises it; a best cell whose
    neighbours fall far below it is a spike (O-1)."""
    ok = [c for c in cells if c.get(objective) is not None]
    if len(ok) < 5:
        return {"status": "skipped", "reason": "fewer than 5 cells with a result"}
    x = np.array([[(c[k] - ranges[k][0]) / (ranges[k][1] - ranges[k][0]) for k in names] for c in ok])
    y = np.array([c[objective] for c in ok])
    k = min(len(ok) - 1, 2 * len(names) + 2)
    nbr = cKDTree(x).query(x, k + 1)[1][:, 1:]
    hood = np.median(y[nbr], axis=1)
    for c, h in zip(ok, hood, strict=True):
        c["neighbourhood"] = float(h)
    best, centre = int(np.argmax(y)), int(np.argmax(hood))
    spread = float(np.std(y)) or 1e-9
    spike = (y[best] - hood[best]) > 1.0 * spread and hood[centre] < y[best] - 0.5 * spread
    keep = hood >= hood[centre] - 0.25 * spread
    for c, on in zip(ok, keep, strict=True):
        c["plateau"] = bool(on)
    region = {n: [float(min(c[n] for c, kk in zip(ok, keep, strict=True) if kk)), float(max(c[n] for c, kk in zip(ok, keep, strict=True) if kk))] for n in names}
    return {"status": "spike" if spike else "plateau", "centre": {n: ok[centre][n] for n in names}, "centre_score": float(hood[centre]), "best": {n: ok[best][n] for n in names},
            "best_score": float(y[best]), "best_neighbourhood": float(hood[best]), "region": region, "share_profitable_nearby": float((y[nbr[centre]] > 0).mean())}


def importance(cells: list[dict], names: list[str], objective: str = "score") -> list[dict]:
    """Share of the objective's variance explained by each parameter's own value (one-way)."""
    df = pd.DataFrame([c for c in cells if c.get(objective) is not None])
    if len(df) < 3 or df[objective].var() == 0:
        return []
    total = df[objective].var()
    out = []
    for n in names:
        bins = df[n] if df[n].nunique() <= 12 else pd.qcut(df[n], 8, duplicates="drop")
        out.append({"parameter": n, "share": float(df.groupby(bins, observed=True)[objective].mean().reindex(bins).var() / total)})
    return sorted(out, key=lambda r: -r["share"])


def pareto(cells: list[dict]) -> list[dict]:
    ok = [c for c in cells if c.get("sharpe") is not None and c.get("max_drawdown") is not None]
    return [c for c in ok if not any(o["sharpe"] >= c["sharpe"] and o["max_drawdown"] >= c["max_drawdown"] and (o["sharpe"] > c["sharpe"] or o["max_drawdown"] > c["max_drawdown"]) for o in ok)]


def stability(cells: list[dict], names: list[str], ranges: dict, centre: dict, radius: int = 1, objective: str = "score") -> dict | None:
    """Cells within `radius` steps of the plateau centre on every axis: their scores, and the share within 20% of the best."""
    ok = [c for c in cells if c.get(objective) is not None]
    if not ok or not centre:
        return None
    def near(c):
        return all(abs(c[n] - centre[n]) <= radius * (ranges[n][2] or (ranges[n][1] - ranges[n][0]) / 10) + 1e-9 for n in names)
    hood = [c[objective] for c in ok if near(c)]
    best = max(c[objective] for c in ok)
    if not hood:
        return None
    within = [v for v in hood if (best - v) <= 0.2 * abs(best)] if best else hood
    return {"radius": radius, "cells": len(hood), "within_20pct": len(within) / len(hood), "scores": hood}


_cache: OrderedDict[tuple, dict] = OrderedDict()
_pace: dict[tuple, float] = {}  # seconds the last fresh setting took, per strategy, settings and data


def _cell(spec: Strategy, prep, settings: Settings, key: tuple, params: dict[str, float], cut: int, ends: np.ndarray) -> dict:
    """One setting's in-sample and unseen statistics and curve, simulated once per strategy, settings and data."""
    full = (*key, len(prep.panel.dates), cut, tuple(sorted(params.items())))
    hit = _cache.get(full)
    if hit is not None:
        _cache.move_to_end(full)
        return {**hit, "cached": True}
    t = time.perf_counter()
    r = simulate(spec, prep, settings, params=params)
    closed = r.trades[r.trades[:, engine.T_REASON] != engine.R_OPEN] if len(r.trades) else np.zeros((0, engine.NT))
    exits = closed[:, engine.T_EXIT_BAR]
    seen, unseen = closed[exits < cut], closed[exits >= cut]
    e = r.equity[ends]
    out = {"m": _measure(r.equity[:cut], seen[:, engine.T_PNL]), "oos": _measure(r.equity[cut - 1:], unseen[:, engine.T_PNL]) if cut < len(r.equity) else None, "returns": e[1:] / e[:-1] - 1,
           "equity": r.equity.astype(np.float32), "trades": {"pnl": seen[:, engine.T_PNL].tolist(), "return": seen[:, engine.T_RET].tolist(), "bars": (seen[:, engine.T_EXIT_BAR] - seen[:, engine.T_ENTRY_BAR]).tolist()}}
    _cache[full] = out
    _pace[key] = time.perf_counter() - t
    while len(_cache) > CACHE_CELLS:
        _cache.popitem(last=False)
    return out


def _partial(cells: list[dict], names: list[str]) -> tuple:
    """The finished cells as [x, y, score], so the map fills in while the sweep runs."""
    return ({"x": names[0], "y": names[1] if len(names) > 1 else None, "cells": [[c[names[0]], c[names[1]] if len(names) > 1 else 0, c["score"]] for c in cells]},)


def _candidates(method: str, ranges: dict, n: int, seed: int, logs: set[str], allowed) -> list[dict[str, float]]:
    """The settings a search without feedback will try, in order."""
    draw = {"grid": lambda k: _grid(ranges, k), "random": lambda k: _random(ranges, k, seed, logs), "sobol": lambda k: _sobol(ranges, k, seed, logs), "halving": lambda k: _sobol(ranges, k, seed, logs)}[method]
    for k in (n, n * 2, n * 4):  # a link rule rejects some; ask for more until enough pass
        todo = list({tuple(p.values()): p for p in draw(k) if allowed(p)}.values())
        if len(todo) >= n:
            break
    return todo[:n]


def estimate(spec: Strategy, settings: Settings, method: str, n_max: int, space: dict | None = None, link: str = "", tried: float = 0) -> dict:
    """How many settings a sweep will run, how long it should take here, and the Sharpe luck alone would reach after that many tries."""
    ranges = _ranges(spec, space)
    if link:
        check_expr(link, list(spec.parameter_definitions()))
    logs = {k for k, p in spec.parameter_definitions().items() if ((space or {}).get(k) or {}).get("log", p.log)}
    allowed = lambda p: not link or bool(_arith(link, {**spec.values(), **p}))
    n = n_max if method in ("bayesian", "genetic") else len(_candidates(method, ranges, n_max, settings.seed, logs, allowed))
    sample = [p for p in _random(ranges, 200, settings.seed + 1, logs) if allowed(p)][: max(12, 2 * _workers(spec))]
    if not sample:
        raise Refusal("The link rule rejects every setting.", ["loosen the link rule"])
    prep = _prepared(settings)
    dates = prep.panel.dates
    key, ends = (spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION), _month_ends(dates)
    run = lambda p: _cell(spec, prep, settings, key, p, len(dates), ends)
    run(sample[0])  # the first call also loads what later calls reuse
    with ThreadPoolExecutor(_workers(spec)) as pool:
        cells = list(pool.map(run, sample))
    each = _pace[key] / _workers(spec)
    sharpes = np.array([c["m"]["sharpe"] for c in cells if c["m"]["sharpe"] is not None])
    hurdle = _hurdle(tried + store_effective([c["returns"] for c in cells]), sharpes, len(dates))
    return {"cells": n, "seconds": each * n * (0.5 if method == "halving" else 1), "cores": _workers(spec), "hurdle": hurdle, "tried": tried, "parameters": list(ranges)}


def _hurdle(independent: float, sharpes: np.ndarray, sessions: int) -> float | None:
    """The best Sharpe that many independent tries of a worthless strategy should reach. Neighbouring settings differ little from each other,
    so their spread alone understates chance: it is never taken below the sampling error of one Sharpe over this many sessions."""
    if len(sharpes) < 2:
        return None
    return deflated_sharpe_hurdle(independent, max(float(sharpes.var(ddof=1)), M.ANN / sessions))


def _workers(spec: Strategy) -> int:
    """Each Python setting runs in its own process, so they use every core. Rules run here and share their indicators instead: threads would only wait for each other."""
    return max(1, min(os.cpu_count() or 1, 16)) if spec.code.strip() else 1


def _prepared(settings: Settings):
    prep = prepare(settings)
    prep.sig_bars.memo = formula.Memo()
    return prep


def _forward(cells: list[dict], names: list[str], dates: pd.DatetimeIndex, cut: int, windows: int = 5) -> dict:
    """The sweep replayed as it would have been traded: at each step pick the best setting so far, then trade it on the next stretch (O-24)."""
    curves = [({n: c[n] for n in names}, np.asarray(c["_equity"], dtype=float)) for c in cells if c.get("_equity") is not None and len(c["_equity"]) == len(dates)]
    if len(curves) < 3 or len(dates) < 60 * (windows + 1):
        return {"status": "skipped", "reason": "too few settings or sessions"}
    summary, rows, curve = validate.walk_forward(curves, dates, windows)
    return {"status": "ok", **summary, "windows": rows, "curve": curve}


def _warnings(plat: dict, ranges: dict, cells: list[dict], unseen: float) -> list[dict]:
    out = []
    at_edge = [f"{n} {v:g}" for n, v in (plat.get("best") or {}).items() if v in ranges[n][:2] or (ranges[n][2] and min(v - ranges[n][0], ranges[n][1] - v) < ranges[n][2])]
    if plat.get("status") == "spike":
        out.append({"level": "high", "warning": "The best setting is a lone peak", "detail": "Its neighbours do far worse. Use the plateau, not the peak."})
    if at_edge:
        out.append({"level": "medium", "warning": f"Best at the edge: {', '.join(at_edge)}", "detail": "Better values may lie outside the range. Widen it and search again."})
    if unseen:
        ok = [c for c in cells if c["score"] is not None and c.get("unseen_sharpe") is not None and c["sharpe"] is not None]
        if len(ok) >= 10:
            rank = pd.Series([c["score"] for c in ok]).corr(pd.Series([c["unseen_sharpe"] for c in ok]), method="spearman")
            if math.isfinite(rank) and rank < 0.1:
                out.append({"level": "high", "warning": "Good settings did not stay good", "detail": f"Rank correlation between the searched and unseen periods is {rank:.2f}. Choosing the best setting here is close to chance."})
    return out


def run_optimise(spec: Strategy, settings: Settings, method: str = "grid", objective: str = "sharpe", n_max: int = 200, progress=None, cancelled=lambda: False,
                 custom: str = "", link: str = "", min_trades: int = 0, max_dd: float | None = None, radius: int = 1, budget_s: float = 0, unseen: float = 0.0, patience: int = 0,
                 space: dict | None = None, rule: str = "plateau") -> dict:
    stage = progress or (lambda *_: None)
    method = {"optuna": "bayesian"}.get(method, method)
    if method not in METHODS or objective not in OBJECTIVES or rule not in choose.RULES:
        raise Refusal("Unknown search method, objective or rule for choosing.", [f"methods: {', '.join(METHODS)}", f"rules: {', '.join(choose.RULES)}"])
    found = C.compile_spec(spec)
    if not found["ok"]:
        raise Refusal("The strategy does not compile.", ["fix the rule in Build"])
    ranges = _ranges(spec, space)
    names = list(ranges)
    if objective == "custom":
        check_expr(custom or "x", METRIC_NAMES)
    if link:
        check_expr(link, list(spec.parameter_definitions()))
    logs = {k for k, p in spec.parameter_definitions().items() if ((space or {}).get(k) or {}).get("log", p.log)}
    t0 = time.perf_counter()
    stage("load", 5)
    prep = _prepared(settings)
    dates = prep.panel.dates
    cut = len(dates) - int(len(dates) * unseen)
    if cut < 60:
        raise Refusal("Too few sessions to search on.", ["lengthen the period", "keep less of it unseen"])
    key = (spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION)
    try:
        scorer = Scorer(spec.files, [str(d.date()) for d in dates[:cut]]) if objective == "python" else None
    except ObjectiveError as exc:
        raise Refusal(str(exc), ["fix the file in Build"]) from exc

    def one(params: dict[str, float], on=None) -> dict:
        p, c, month_ends = on or (prep, cut, ends)
        raw = _cell(spec, p, settings, key, params, c, month_ends)
        m, later = raw["m"], raw["oos"] or {}
        excluded = "too few trades" if m["trades"] < min_trades else "drawdown over limit" if max_dd and m["max_drawdown"] is not None and m["max_drawdown"] < -max_dd else None
        score = None if excluded else score_with(raw["equity"][:c], raw["trades"], m, params) if scorer else _value(m, objective, custom)
        return {**params, "score": score, "excluded": excluded, **{k: m[k] for k in ("sharpe", "cagr", "max_drawdown", "profit_factor", "total_return", "win_rate", "trades")},
                **({"unseen_sharpe": later.get("sharpe"), "unseen_return": later.get("total_return"), "unseen_drawdown": later.get("max_drawdown")} if unseen else {}),
                "_returns": raw["returns"], "_equity": raw["equity"], "_cached": "cached" in raw}

    def allowed(p: dict[str, float]) -> bool:
        return not link or bool(_arith(link, {**spec.values(), **p}))

    ends = _month_ends(dates)
    cells: list[dict] = []
    best, since, stopped = -math.inf, 0, None

    def take(batch: list[dict], total: int) -> bool:
        """Adds finished cells; false when the search should stop."""
        nonlocal best, since, stopped
        for c in batch:
            cells.append(c)
            since = 0 if c["score"] is not None and c["score"] > best else since + 1
            best = max(best, c["score"] if c["score"] is not None else -math.inf)
        stage(f"cell {len(cells)} / {total}", 10 + 80 * min(1.0, len(cells) / total), *_partial(cells, names))
        stopped = "cancelled" if cancelled() else "time budget" if budget_s and time.perf_counter() - t0 > budget_s else f"no better setting in {patience} tries" if patience and since >= patience else None
        return stopped is None

    try:
        with ThreadPoolExecutor(_workers(spec)) as pool, (scorer or nullcontext()) as score_with:
            if method in ("bayesian", "genetic"):
                import optuna

                optuna.logging.set_verbosity(optuna.logging.WARNING)
                sampler = optuna.samplers.TPESampler(seed=settings.seed, constant_liar=True) if method == "bayesian" else optuna.samplers.NSGAIISampler(seed=settings.seed, population_size=max(8, min(50, n_max // 6)))
                study = optuna.create_study(direction="maximize", sampler=sampler)
                asked, known = 0, {}  # a learning search returns to good settings; a repeat is answered from here and is not another try
                while asked < n_max * 3 and len(cells) < n_max:
                    batch = []
                    for _ in range(min(BATCH, n_max - len(cells))):
                        t = study.ask()
                        asked += 1
                        p = {k: (t.suggest_float(k, lo, hi, log=True) if k in logs and lo > 0 else t.suggest_float(k, lo, hi, step=step) if step else t.suggest_float(k, lo, hi)) for k, (lo, hi, step) in ranges.items()}
                        at = tuple(p.values())
                        if not allowed(p):
                            study.tell(t, -1e9)
                        elif at in known:
                            study.tell(t, known[at])
                        elif any(p == q for _, q in batch):
                            study.tell(t, state=optuna.trial.TrialState.FAIL)
                        else:
                            batch.append((t, p))
                    done = list(pool.map(one, [p for _, p in batch]))
                    for (t, _), c in zip(batch, done, strict=True):
                        known[tuple(c[n] for n in names)] = c["score"] if c["score"] is not None else -1e9
                        study.tell(t, known[tuple(c[n] for n in names)])
                    if done and not take(done, n_max):
                        break
            else:
                todo = _candidates(method, ranges, n_max, settings.seed, logs, allowed)
                if method == "halving":
                    # Everything on the first quarter, the better third on the first half, the better third of those on all of it.
                    for share in (0.25, 0.5):
                        if len(todo) < 9 or cut * share < 60:
                            continue
                        k = int(cut * share)
                        early = (replace(prep, panel=prep.panel.window(0, k), sig_bars=prep.sig_bars.until(k), benchmark=None if prep.benchmark is None else prep.benchmark[:k]), k, _month_ends(dates[:k]))
                        tried = list(pool.map(lambda p, early=early: one(p, early), todo))
                        order = sorted(range(len(todo)), key=lambda i: -(tried[i]["score"] if tried[i]["score"] is not None else -math.inf))
                        keep = set(order[: max(3, -(-len(todo) // 3))])
                        cells += [{**c, "score": None, "excluded": f"dropped at {share:.0%} of the period", "_equity": None} for i, c in enumerate(tried) if i not in keep]
                        todo = [p for i, p in enumerate(todo) if i in keep]
                        stage(f"kept {len(todo)}", 10 + 60 * share, *_partial(cells, names))
                size = max(_workers(spec) * 2, 8)
                total = len(cells) + len(todo)
                for i in range(0, len(todo), size):
                    if not take(list(pool.map(one, todo[i:i + size])), total):
                        break
    except ObjectiveError as exc:
        raise Refusal(str(exc), ["fix the file in Build"]) from exc
    if not cells:
        raise Refusal("No cell finished.", ["the run was cancelled before the first cell", "the link rule rejects every setting"])

    stage("report", 92)
    plat = plateau(cells, names, ranges)
    for c in cells:  # holds up around it, and on the part the search never saw
        c["robust"] = None if c["score"] is None or c.get("neighbourhood") is None else bool(c["score"] > 0 and c["neighbourhood"] >= 0.7 * c["score"] and (not unseen or (c["unseen_sharpe"] or 0) > 0))
    stab = stability(cells, names, ranges, plat.get("centre") or {}, radius)
    # Spread: equity of the plateau region's cells (up to 12), best bold
    in_region = [c for c in cells if c.get("plateau")]
    in_region = sorted(in_region, key=lambda c: -c["score"])[:12]
    step = max(1, len(dates) // 400)
    idx = sorted(set(range(0, len(dates), step)) | {len(dates) - 1})
    spread = [{"date": str(dates[i].date()), **{f"c{j}": float(c["_equity"][i]) for j, c in enumerate(in_region)}} for i in idx]
    forward = _forward(cells, names, dates, cut)
    spread_labels = [", ".join(f"{n} {c[n]:g}" for n in names) for c in in_region]
    rets = [c["_returns"] for c in cells]
    eff = store_effective(rets)
    hurdle = _hurdle(eff, np.array([c["sharpe"] for c in cells if c["sharpe"] is not None and not str(c["excluded"]).startswith("dropped")]), cut)
    cached = sum(c["_cached"] for c in cells)
    for i, c in enumerate(cells):
        c["trial"] = i + 1
    held = {n: float(spec.values()[n]) for n in names}
    choice = choose.study(cells, names, ranges, dates, cut, (held, _cell(spec, prep, settings, key, held, cut, ends)["equity"]), prep.benchmark, hurdle, plat, rule)
    trials = [{"returns": c.pop("_returns"), "sharpe": c["sharpe"], "hash": hashlib.sha256(f"{spec.hash()}:{settings.hash()}:{sorted((k, v) for k, v in c.items() if k in names)}".encode()).hexdigest()[:16]} for c in cells]
    at = np.unique(np.linspace(0, len(dates) - 1, CURVE_POINTS).astype(int))
    curves = []
    for c in cells:
        eq = c.pop("_equity", None)
        if eq is not None and len(eq) == len(dates):
            curves.append((c["score"] if c["score"] is not None else -math.inf, {"trial": c["trial"], "v": [round(float(x), 4) for x in eq[at] / eq[0]]}))
        c.pop("_cached", None)
    ranked = sorted(cells, key=lambda c: -(c["score"] if c["score"] is not None else -1e18))
    heat = [{"x": c[names[0]], "y": c[names[1]] if len(names) > 1 else 0.0, "value": c["score"], "neighbourhood": c.get("neighbourhood")} for c in cells]
    label = OBJECTIVES.get(objective, objective)
    if plat["status"] == "plateau":
        region = ", ".join(f"{n} {a:g}-{b:g}" for n, (a, b) in plat["region"].items())
        headline = f"Plateau at {region}: {label} {plat['centre_score']:.2f} around the centre (best single cell {plat['best_score']:.2f})"
    elif plat["status"] == "spike":
        headline = f"Spike only: best cell {label} {plat['best_score']:.2f}, its neighbours {plat['best_neighbourhood']:.2f}"
    else:
        headline = f"{len(cells)} cells; {plat['reason']}"
    run_hash = hashlib.sha256(f"st02:{spec.hash()}:{settings.hash()}:{method}:{objective}:{n_max}:{custom}:{link}:{min_trades}:{max_dd}:{unseen}:{patience}:{rule}:{sorted(ranges.items())}:{sorted(logs)}:{spec.files.get("objective.py", "") if scorer else ""}".encode()).hexdigest()[:16]
    best = ranked[0]
    return {
        "feature_id": "st02", "status": "ok",
        "summary_cards": [{"label": "Cells", "value": len(cells)}, {"label": f"Plateau {label}", "value": plat.get("centre_score")}, {"label": f"Best cell {label}", "value": best["score"]},
                          {"label": "Profitable nearby", "value": plat.get("share_profitable_nearby"), "unit": "%"}],
        "charts": {"heatmap": heat, "spread": spread, "walk": forward.pop("curve", []), "by_year": choice.pop("by_year", []), "curves": [c for _, c in sorted(curves, key=lambda x: -x[0])[:CURVES]]},
        "tables": {"cells": ranked, "top_sets": ranked[:20], "stability": [{"score": v} for v in (stab or {}).get("scores", [])], "importance": importance(cells, names), "pareto": pareto(cells), "warnings": _warnings(plat, ranges, cells, unseen), "forward_windows": forward.pop("windows", [])},
        "meta": {"headline": headline, "plateau": plat, "parameters": names, "ranges": {k: list(v) for k, v in ranges.items()}, "objective": objective, "objective_label": label,
                 "method": method, "cells": len(cells), "stability": {k: v for k, v in (stab or {}).items() if k != "scores"} or None, "spread_labels": spread_labels, "choice": choice, "curve_dates": [str(dates[i].date()) for i in at],
                 "trial_cost": {"raw": len(cells), "effective": eff}, "excluded": {k: sum(c.get("excluded") == k for c in cells) for k in ("too few trades", "drawdown over limit")},
                 "stopped_early": stopped, "cached": cached, "seconds": round(time.perf_counter() - t0, 2), "cores": _workers(spec), "hurdle": hurdle, "unseen_from": str(dates[cut].date()) if cut < len(dates) else None, "forward": forward, "dropped": sum(str(c.get("excluded")).startswith("dropped") for c in cells), "custom": custom if objective == "custom" else None, "link": link or None, "total_return": best["total_return"], "metrics": {"sharpe": best["sharpe"], "trades": best["trades"]},
                 "run_hash": run_hash, "result_hash": hashlib.sha256(str([c["score"] for c in cells]).encode()).hexdigest()[:16], "period": [str(dates[0].date()), str(dates[-1].date())],
                 "spec": spec.model_dump(), "settings": settings.model_dump(), "freshness": limits.freshness(), "verdict_chip": "not validated"},
        "_trials": trials,
    }
