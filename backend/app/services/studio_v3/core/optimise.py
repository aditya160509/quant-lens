"""st02 Optimise: sweep parameters, find the plateau (not the best cell), rank what matters. Every cell is a trial on the ledger.

A sweep scores each setting on the in-sample part only and reports the unseen part beside it. Cells run on every core, and a setting
already simulated for the same strategy, settings and data comes from the cache.
"""

from __future__ import annotations

import hashlib
import math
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

from . import choose, data, engine, formula, goals, limits, pasts, search, validate
from . import compile as C
from .backtest import Refusal, prepare, simulate
from .goals import MORE, OBJECTIVES
from .objective import ObjectiveError, Scorer
from .search import METHODS, Space
from .spec import Settings, Strategy
from .store import effective_trials as store_effective

CACHE_CELLS = 5_000
TRADES_EACH = 40  # trades per searched parameter below which a choice means little
CURVES, CURVE_POINTS = 1_000, 96  # equity lines sent to the page: the best settings, thinned
def _month_ends(dates: pd.DatetimeIndex) -> np.ndarray:
    m = dates.year * 12 + dates.month
    return np.flatnonzero(np.append(m[1:] != m[:-1], True))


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


def _cell(spec: Strategy, prep, settings: Settings, key: tuple, params: dict[str, float], frame: goals.Frame, ends: np.ndarray, costs: float = 1.0) -> dict:
    """One setting's searched and unseen statistics and curve, simulated once per strategy, settings and data."""
    cut, start = frame.cut, frame.start
    full = (*key, len(prep.panel.dates), cut, start, costs, frame.half_life, frame.rules, frame.benchmark is not None, tuple(sorted(params.items())))
    hit = _cache.get(full)
    if hit is not None:
        _cache.move_to_end(full)
        return {**hit, "cached": True}
    t = time.perf_counter()
    r = simulate(spec, prep, settings, params=params, cost_multiple=costs)
    closed = r.trades[r.trades[:, engine.T_REASON] != engine.R_OPEN] if len(r.trades) else np.zeros((0, engine.NT))
    exits = closed[:, engine.T_EXIT_BAR]
    seen, unseen = closed[(exits < cut) & (exits >= start)], closed[exits >= cut]
    held = seen[:, engine.T_EXIT_BAR] - seen[:, engine.T_ENTRY_BAR]
    e = r.equity[ends]
    out = {"m": goals.measure(r.equity[start:cut], seen[:, engine.T_PNL], frame, seen[:, engine.T_RET], held, r.gross_exposure[start:cut], seen[:, engine.T_SYM]),
           "oos": goals.measure(r.equity[cut - 1:], unseen[:, engine.T_PNL]) if cut < len(r.equity) else None, "returns": e[1:] / e[:-1] - 1,
           "equity": r.equity.astype(np.float32), "trades": {"pnl": seen[:, engine.T_PNL].tolist(), "return": seen[:, engine.T_RET].tolist(), "bars": held.tolist()}}
    _cache[full] = out
    _pace[key] = time.perf_counter() - t
    while len(_cache) > CACHE_CELLS:
        _cache.popitem(last=False)
    return out


def _partial(cells: list[dict], names: list[str]) -> tuple:
    """The finished cells as [x, y, score], so the map fills in while the sweep runs."""
    return ({"x": names[0], "y": names[1] if len(names) > 1 else None, "cells": [[c[names[0]], c[names[1]] if len(names) > 1 else 0, c["score"]] for c in cells]},)


def _warm(spec: Strategy, space: Space, prep) -> int:
    """Sessions the longest look-back in the search still needs after the earlier prices the run holds, so a slow setting is not scored on a shorter period."""
    far = [{k: hi for k, hi in zip(space.axes, [a.hi for a in space.axes.values()], strict=True)}, space.complete({k: a.hi for k, a in space.axes.items()}) or {}]
    need = max(C.warmup_bars(spec.model_copy(update={"params": {k: p.model_copy(update={"value": f.get(k, p.value)}) for k, p in spec.params.items()}})) for f in far)
    return max(0, need - prep.sig_bars.lead)


def estimate(spec: Strategy, settings: Settings, method: str, n_max: int, space: dict | None = None, link: str = "", tried: float = 0, tests: list[str] | None = None, copies: int = 20) -> dict:
    """How many settings a sweep will run, how long it should take here, and the Sharpe luck alone would reach after that many tries."""
    where = search.space_of(spec, space, link)
    method = search.choose_method(where, n_max) if method == "auto" else method
    if method not in METHODS:
        raise Refusal("Unknown search method.", [f"methods: {', '.join(METHODS)}"])
    n = int(min(n_max, where.size())) if method in search.LEARN else len(search.planned("sobol" if method == "halving" else method, where, n_max, settings.seed))
    removed = dict(where.removed)
    sample = [p for q in where.random(200, settings.seed + 1) if (p := where.complete(q))][: max(12, 2 * _workers(spec))]
    if not sample:
        raise Refusal("The rules between parameters reject every setting.", ["loosen a rule"])
    prep = _prepared(settings)
    dates = prep.panel.dates
    key, ends, frame = (spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION), _month_ends(dates), goals.Frame(dates, 0, len(dates), prep.benchmark)
    run = lambda p: _cell(spec, prep, settings, key, p, frame, ends)
    run(sample[0])  # the first call also loads what later calls reuse
    with ThreadPoolExecutor(_workers(spec)) as pool:
        cells = list(pool.map(run, sample))
    each = _pace[key] / _workers(spec)
    sharpes = np.array([c["m"]["sharpe"] for c in cells if c["m"]["sharpe"] is not None])
    hurdle = _hurdle(tried + store_effective([c["returns"] for c in cells]), sharpes, len(dates))
    more = pasts.per_setting([t for t in tests or [] if t in pasts.TESTS], copies)
    extra = more * min(n, pasts.MOST, max(12, pasts.RUNS // more)) if more else 0
    return {"cells": n, "seconds": each * (n * (0.5 if method == "halving" else 1) + extra), "cores": _workers(spec), "hurdle": hurdle, "tried": tried, "parameters": [*where.axes, *where.derived], "method": METHODS[method], "removed": removed,
            "trades": float(np.median([c["m"]["trades"] for c in cells])) / len(where.axes)}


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


def _warnings(plat: dict, ranges: dict, cells: list[dict], unseen: float, settings: Settings | None = None, market: np.ndarray | None = None) -> list[dict]:
    out = []
    trades = [c["trades"] for c in cells if c.get("trades") is not None]
    if trades and np.median(trades) < TRADES_EACH * len(ranges):
        out.append({"level": "medium", "warning": f"{np.median(trades):.0f} trades to choose {len(ranges)} parameter{'s' if len(ranges) > 1 else ''}", "detail": f"About {TRADES_EACH} trades per parameter are needed before a choice means much. Add names or years, or search fewer parameters."})
    if settings and not (settings.costs.commission_bps or settings.costs.commission_share or settings.costs.slippage_bps or settings.costs.slippage_range):
        out.append({"level": "high", "warning": "No costs in this search", "detail": "Without costs a search drifts to settings that trade too often to survive them."})
    if settings and not settings.symbols:
        out.append({"level": "medium", "warning": "The names were picked with hindsight", "detail": "The default list holds today's largest names, so past winners are already in it. Expect less."})
    if market is not None and len(market) and np.min(np.cumprod(1 + market) / np.maximum.accumulate(np.cumprod(1 + market)) - 1) > -0.2:
        out.append({"level": "medium", "warning": "No bear market in the searched part", "detail": "The benchmark never fell 20%, so no setting was tested in one. Start the period earlier."})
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


def _nearly(cells: list[dict], plat: dict, prefer: str, close: float) -> None:
    """When settings on the plateau score within `close` of its middle, take the one the user would rather hold."""
    if plat.get("status") != "plateau" or prefer not in PREFER or prefer == "score":
        return
    key, low = PREFER[prefer][1:]
    line = plat["centre_score"] - close * abs(plat["centre_score"])
    near = [c for c in cells if c.get("neighbourhood") is not None and c["neighbourhood"] >= line and c.get(key) is not None]
    if near:
        best = min(near, key=lambda c: (c[key] if low else -c[key], -c["neighbourhood"]))
        plat["centre"], plat["centre_score"] = {n: best[n] for n in plat["centre"]}, best["neighbourhood"]


PREFER = {"score": ("Highest score", "", False), "fewer_trades": ("Fewer trades", "trades", True), "smaller_falls": ("Smaller falls", "max_drawdown", False), "less_exposure": ("Less exposure", "exposure", True)}


def run_optimise(spec: Strategy, settings: Settings, method: str = "grid", objective: str = "sharpe", n_max: int = 200, progress=None, cancelled=lambda: False,
                 custom: str = "", link: str = "", limit: str = "", mix: dict | None = None, radius: int = 1, budget_s: float = 0, unseen: float = 0.0, patience: int = 0,
                 space: dict | None = None, rule: str = "plateau", same_dates: bool = False, costs: float = 1.0, half_life: float = 3.0, prefer: str = "score", close: float = 0.03, tests: list[str] | None = None, copies: int = 20) -> dict:
    stage = progress or (lambda *_: None)
    method, objective = {"optuna": "bayesian"}.get(method, method), {"ulcer": "ulcer_return"}.get(objective, objective)
    if method not in METHODS or objective not in OBJECTIVES or rule not in choose.RULES or prefer not in PREFER:
        raise Refusal("Unknown search method, objective or rule for choosing.", [f"methods: {', '.join(METHODS)}", f"objectives: {', '.join(OBJECTIVES)}", f"rules: {', '.join(choose.RULES)}"])
    found = C.compile_spec(spec)
    if not found["ok"]:
        raise Refusal("The strategy does not compile.", ["fix the rule in Build"])
    where = search.space_of(spec, space, link)
    names = [*where.axes, *where.derived]
    bounds = goals.split(limit)
    for expr in bounds + ([custom or "x"] if objective == "custom" else []):
        goals.check_expr(expr, goals.NAMES)
    asked, tests = method, [t for t in tests or [] if t in pasts.TESTS]
    if method == "auto":
        method = search.choose_method(where, n_max)
        if objective == "mix" and method in search.LEARN:
            method = "sobol"
    if objective == "mix":
        goals.mixed([], mix or {})
        if method in (*search.LEARN, "halving"):
            raise Refusal("A mix ranks settings against each other, so they must all be run first.", ["search by grid, random or Sobol"])
    t0 = time.perf_counter()
    stage("load", 5)
    prep = _prepared(settings)
    dates = prep.panel.dates
    cut = len(dates) - int(len(dates) * unseen)
    if cut < 60:
        raise Refusal("Too few sessions to search on.", ["lengthen the period", "keep less of it unseen"])
    start = _warm(spec, where, prep) if same_dates else 0
    if start > cut // 2:
        raise Refusal(f"The longest look-back needs {start} sessions before it can trade, over half of the {cut} searched.", ["lengthen the period", "lower the highest value of the slowest parameter"])
    uses = " ".join([*bounds, custom if objective == "custom" else objective, *(mix or {} if objective == "mix" else {})])
    account = (settings.rule_target, settings.rule_daily_loss, settings.rule_max_dd, settings.rule_min_days) if "pass_chance" in uses else None
    frame = goals.Frame(dates, start, cut, prep.benchmark, half_life, account)
    key = (spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION)
    try:
        scorer = Scorer(spec.files, [str(d.date()) for d in dates[start:cut]]) if objective == "python" else None
    except ObjectiveError as exc:
        raise Refusal(str(exc), ["fix the file in Build"]) from exc
    leading = max(mix, key=lambda k: mix[k]) if objective == "mix" else None  # shown while a mix runs; ranks need every setting
    ends = _month_ends(dates)

    def one(params: dict[str, float], on=None) -> dict:
        p, f, month_ends = on or (prep, frame, ends)
        params = where.complete(params)
        raw = _cell(spec, p, settings, key, params, f, month_ends, costs)
        m, later = raw["m"], raw["oos"] or {}
        excluded = goals.broken(bounds, m)
        score = None if excluded else score_with(raw["equity"][f.start:f.cut], raw["trades"], m, params) if scorer else (m[leading] if goals.CATALOG[leading][3] else None if m[leading] is None else -m[leading]) if leading else goals.value(m, objective, custom)
        return {**params, "score": score, "excluded": excluded, **{k: m[k] for k in goals.BASIC},
                **({"unseen_sharpe": later.get("sharpe"), "unseen_return": later.get("total_return"), "unseen_drawdown": later.get("max_drawdown")} if unseen else {}),
                **{k: round(m[k], 5) for k in MORE if m[k] is not None}, **({"pass_chance": m["pass_chance"]} if account else {}),
                "_returns": raw["returns"], "_equity": raw["equity"], "_cached": "cached" in raw}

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

    early: dict[tuple, dict] = {}  # settings scored on part of the period, for a search that drops the weak ones first
    windows: dict[float, tuple] = {}
    total = int(min(n_max, where.size()))
    try:
        with ThreadPoolExecutor(_workers(spec)) as pool, (scorer or nullcontext()) as score_with:
            steps = search.plan(method, where, n_max, settings.seed)
            batch, share = next(steps, ([], 1.0))
            while batch:
                on = None
                if share < 1:
                    k = max(60, start + int((cut - start) * share))
                    on = windows.setdefault(share, (replace(prep, panel=prep.panel.window(0, k), sig_bars=prep.sig_bars.until(k), benchmark=None if prep.benchmark is None else prep.benchmark[:k]),
                                                    goals.Frame(dates[:k], start, k, None if prep.benchmark is None else prep.benchmark[:k], half_life, account), _month_ends(dates[:k])))
                done = list(pool.map(lambda p, on=on: one(p, on), batch))
                if share < 1:
                    early.update({tuple(p.values()): {**c, "score": None, "excluded": f"dropped at {share:.0%} of the period", "_equity": None} for p, c in zip(batch, done, strict=True)})
                    stage(f"first {share:.0%} of the period", 10 + 60 * share, *_partial(done, names))
                    if cancelled():
                        break
                elif not take(done, total):
                    break
                try:
                    batch, share = steps.send([c["score"] for c in done])
                except StopIteration:
                    break
    except ObjectiveError as exc:
        raise Refusal(str(exc), ["fix the file in Build"]) from exc
    finished = {tuple(c[n] for n in where.axes) for c in cells}
    cells += [c for at, c in early.items() if at not in finished]
    for n in where.derived:
        v = [c[n] for c in cells]
        where.axes[n] = search.Axis(min(v), max(v)) if v else search.Axis(0, 1)
    ranges = {n: (a.lo, a.hi if a.hi > a.lo else a.lo + 1, a.step) for n, a in where.axes.items()}
    if objective == "mix":
        kept = [c for c in cells if not c["excluded"]]
        for c, v in zip(kept, goals.mixed(kept, mix), strict=True):
            c["score"] = v
    if not cells:
        raise Refusal("No cell finished.", ["the run was cancelled before the first cell", "the rules between parameters reject every setting"])

    stage("report", 92)
    plat = plateau(cells, names, ranges)
    _nearly(cells, plat, prefer, close)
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
    held = {n: float(where.base[n]) for n in names}
    other = None
    if tests and not cancelled():
        at = [i for i, c in enumerate(cells) if plat.get("centre") and all(c[n] == v for n, v in plat["centre"].items())][:1] + [int(np.argmax([c["score"] if c["score"] is not None else -math.inf for c in cells]))]
        which = pasts.chosen(cells, tests, copies, at)
        with ThreadPoolExecutor(_workers(spec)) as pool:
            tested = pasts.run(spec, prep, settings, [{n: cells[i][n] for n in names} for i in which], tests, copies, start, cut, costs, pool, stage, cancelled)
        other = pasts.summary(tested, np.array([cells[i]["sharpe"] or 0.0 for i in which]), which, cells, names)
        kept = {r["trial"]: r for r in other["rows"]}
        for c in cells:
            if (r := kept.get(c["trial"])) and "kept" in r:
                c["kept"] = round(r["kept"], 4)
    choice = choose.study(cells, names, ranges, dates, cut, (held, _cell(spec, prep, settings, key, held, frame, ends, costs)["equity"]), prep.benchmark, hurdle, plat, rule)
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
    run_hash = hashlib.sha256(f"st02:{spec.hash()}:{settings.hash()}:{method}:{objective}:{n_max}:{custom}:{link}:{limit}:{sorted((mix or {}).items())}:{unseen}:{patience}:{rule}:{same_dates}:{costs}:{half_life}:{prefer}:{close}:{tests}:{copies if tests else 0}:{sorted((k, repr(a)) for k, a in where.axes.items())}:{spec.files.get("objective.py", "") if scorer else ""}".encode()).hexdigest()[:16]
    best = ranked[0]
    return {
        "feature_id": "st02", "status": "ok",
        "summary_cards": [{"label": "Cells", "value": len(cells)}, {"label": f"Plateau {label}", "value": plat.get("centre_score")}, {"label": f"Best cell {label}", "value": best["score"]},
                          {"label": "Profitable nearby", "value": plat.get("share_profitable_nearby"), "unit": "%"}],
        "charts": {"heatmap": heat, "spread": spread, "walk": forward.pop("curve", []), "by_year": choice.pop("by_year", []), "curves": [c for _, c in sorted(curves, key=lambda x: -x[0])[:CURVES]]},
        "tables": {"cells": ranked, "top_sets": ranked[:20], "stability": [{"score": v} for v in (stab or {}).get("scores", [])], "importance": importance(cells, names), "pareto": pareto(cells), "warnings": _warnings(plat, ranges, cells, unseen, settings, frame.market), "forward_windows": forward.pop("windows", [])},
        "meta": {"headline": headline, "plateau": plat, "parameters": names, "ranges": {k: list(v) for k, v in ranges.items()}, "objective": objective, "objective_label": label,
                 "method": method, "cells": len(cells), "stability": {k: v for k, v in (stab or {}).items() if k != "scores"} or None, "spread_labels": spread_labels, "choice": choice, "pasts": other, "curve_dates": [str(dates[i].date()) for i in at],
                 "trial_cost": {"raw": len(cells), "effective": eff}, "excluded": {f"breaks {b}": n for b in bounds if (n := sum(c.get("excluded") == f"breaks {b}" for c in cells))}, "removed": where.removed, "asked": asked, "method_label": METHODS[method], "limits": bounds, "mix": mix if objective == "mix" else None, "costs": costs,
                 "scored_from": str(dates[start].date()) if start else None, "statistics": {**{k: [v[0], v[2], v[3]] for k, v in goals.CATALOG.items()}, "kept": ["Kept on other pasts", "pct", True]},
                 "stopped_early": stopped, "cached": cached, "seconds": round(time.perf_counter() - t0, 2), "cores": _workers(spec), "hurdle": hurdle, "unseen_from": str(dates[cut].date()) if cut < len(dates) else None, "forward": forward, "dropped": sum(str(c.get("excluded")).startswith("dropped") for c in cells), "custom": custom if objective == "custom" else None, "link": link or None, "total_return": best["total_return"], "metrics": {"sharpe": best["sharpe"], "trades": best["trades"]},
                 "run_hash": run_hash, "result_hash": hashlib.sha256(str([c["score"] for c in cells]).encode()).hexdigest()[:16], "period": [str(dates[0].date()), str(dates[-1].date())],
                 "spec": spec.model_dump(), "settings": settings.model_dump(), "freshness": limits.freshness(), "verdict_chip": "not validated"},
        "_trials": trials,
    }
