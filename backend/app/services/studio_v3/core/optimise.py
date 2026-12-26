"""st02 Optimise: sweep parameters, find the plateau (not the best cell), rank what matters. Every cell is a trial on the ledger.

A sweep scores each setting on the in-sample part only and reports the unseen part beside it. Cells run on every core, and a setting
already simulated for the same strategy, settings and data comes from the cache.
"""

from __future__ import annotations

import hashlib
import itertools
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

from . import (
    choose,
    data,
    engine,
    formula,
    goals,
    honest,
    levers,
    limits,
    pasts,
    search,
    validate,
)
from . import compile as C
from .backtest import Refusal, prepare
from .crew import WORTH_IT, Crew
from .goals import MORE, OBJECTIVES
from .levers import apply as pull
from .levers import simulate
from .objective import ObjectiveError, Scorer, Searcher
from .search import METHODS, Space
from .shelf import Shelf
from .spec import Settings, Strategy
from .store import effective_trials as store_effective

CACHE_CELLS = 5_000
LARGE, SHOWN = 5_000, 5_000  # above this many settings the curves are not kept, and the page gets the best and an even sample of the rest
LASTING = ("max_drawdown", "worst_year")  # limits that, once broken, stay broken however the rest of the period goes
TRADES_EACH = 40  # trades per searched parameter below which a choice means little
SLOW = 0.02  # seconds; a setting that took longer is also kept on disk, so a restart or a crash does not lose it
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
    ok = sorted((c for c in cells if c.get("sharpe") is not None and c.get("max_drawdown") is not None), key=lambda c: (-c["sharpe"], -c["max_drawdown"]))
    out: list[dict] = []
    for c in ok:  # best Sharpe first: a later one stays only by falling less than every one before it
        if not out or c["max_drawdown"] > out[-1]["max_drawdown"] or (c["sharpe"], c["max_drawdown"]) == (out[-1]["sharpe"], out[-1]["max_drawdown"]):
            out.append(c)
    return out


def interactions(cells: list[dict], names: list[str], objective: str = "score") -> list[dict]:
    """Which pairs of parameters matter together: the spread of the pair's averages that neither explains alone. `lift` is each one's rank correlation with the score."""
    df = pd.DataFrame([c for c in cells if c.get(objective) is not None])
    if len(df) < 20 or len(names) < 2 or not df[objective].var():
        return []
    y, total = df[objective] - df[objective].mean(), float(df[objective].var())
    bins = {n: df[n].rank(method="dense") if df[n].nunique() <= 8 else pd.qcut(df[n], 6, labels=False, duplicates="drop") for n in names}
    alone = {n: y.groupby(bins[n]).transform("mean") for n in names}
    lift = {n: float(df[n].corr(df[objective], method="spearman")) if df[n].nunique() > 1 else 0.0 for n in names}
    out = []
    for a, b in itertools.combinations(names, 2):
        groups = y.groupby([bins[a], bins[b]])
        if groups.size().median() < 1 or groups.ngroups > len(df) * 0.8 and len(names) > 2:
            continue
        rest = groups.transform("mean") - alone[a] - alone[b]
        out.append({"a": a, "b": b, "share": max(0.0, float(rest.var() / total)), "lift_a": lift[a], "lift_b": lift[b]})
    return sorted(out, key=lambda r: -r["share"])


def _agreement(begun: list[dict]) -> dict | None:
    """Whether searches from different starts ended on the same hill: within an eighth of the range of each other on every parameter."""
    if len(begun) < 2:
        return None
    at = np.array([b.pop("at") for b in begun])
    middle = np.median(at, 0)
    return {"runs": begun, "agree": int((np.abs(at - middle).max(1) <= 0.125).sum())}


def _where_time(spec: Strategy, prep, settings: Settings, setting: dict, fresh: int) -> dict:
    """Where one setting's time goes: working out the rules, or trading them. Measured on one run with nothing remembered."""
    pulled, own = pull(spec, setting)
    if spec.code.strip():
        return {"each": _pace.get((spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION)), "tip": "Python runs one process per setting. Rules and blocks run many times faster." if fresh else None}
    bare = replace(prep, sig_bars=prep.sig_bars.like(dict(prep.sig_bars)))
    t = time.perf_counter()
    s = C.signals(pulled, bare.sig_bars, prep.panel.dates, own)
    rules = time.perf_counter() - t
    t = time.perf_counter()
    simulate(spec, prep, settings, params=setting, alter=lambda _: s)
    trade = max(time.perf_counter() - t, 1e-6)
    return {"rules": rules, "trading": trade, "tip": "Most time goes into indicators; fewer names or a shorter period helps most." if rules > 2 * trade else "Most time goes into trading; fewer entries or names helps most."}


def _grade(spec: Strategy, settings: Settings, choice: dict, most: int, stage, cancelled) -> list[dict]:
    """The quick validation of the first few picks, so the page can say which of them also passes."""
    out = []
    picks = [p for p in choice.get("picks", []) if p["setting"]][:most]
    for i, p in enumerate(picks):
        if cancelled():
            break
        stage(f"validate {i + 1} / {len(picks)}", 98)
        if (same := next((g for g in out if g["setting"] == p["setting"]), None)) is None:
            g = validate.run_validate(levers.written(spec, p["setting"]), settings, profile="quick")["meta"]["grade"]
            same = {"setting": p["setting"], "grade": g["grade"], "reason": g["reason"]}
        out.append({**same, "key": p["key"]})
    return out


def _answer(choice: dict, other: dict | None, doubts: list[dict], effective: float) -> dict | None:
    """The result in one sentence, with the two strongest reasons on each side. Written by rules, from numbers on the page."""
    if choice.get("status") != "ok":
        return None
    e, picks = choice["expect"], {p["key"]: p for p in choice["picks"]}
    pick, state = picks["plateau"], choice["verdict"]["state"]
    good, bad = [], []
    if pick["unseen_sharpe"] is not None and pick["sharpe"]:
        share = pick["unseen_sharpe"] / pick["sharpe"]
        (good if share >= 0.6 else bad).append((abs(share - 0.6) + 0.2, f"It kept {max(0, share):.0%} of its Sharpe on the unseen part"))
    if choice["pbo"] is not None:
        (good if choice["pbo"] <= 0.3 else bad).append((abs(choice["pbo"] - 0.3) + 0.1, f"The chance the search is overfit is {choice['pbo']:.0%}"))
    if e["low"] is not None:
        (good if e["low"] > 0 else bad).append((0.3 if e["low"] > 0 else 0.5, f"The Sharpe to expect is {e['sharpe']:.2f}, somewhere between {e['low']:.2f} and {e['high']:.2f}"))
    if other and other["tests"]:
        row = next((r for r in other["rows"] if all(r.get(k) == v for k, v in pick["setting"].items())), None)
        shares = sorted((row[t["key"]] / row["real"], t["label"]) for t in other["tests"] if t["key"] != "shuffled") if row and row["real"] > 0 else []
        if shares:
            low, name = shares[0]
            (good if low >= 0.5 else bad).append((abs(low - 0.5) + 0.4, f"On other pasts it kept at least {low:.0%}" if low >= 0.5 else f"It kept only {max(0, low):.0%} with: {name.lower()}"))
        if other["luck"] and other["luck"]["chance"] >= 0.05:
            bad.append((0.4 + other["luck"]["chance"], f"{other['luck']['chance']:.0%} of the same searches on shuffled days did as well"))
    if (blind := choice.get("random")) and (blind["as_good"] <= 0.05 or blind["as_good"] >= 0.2):
        (good if blind["as_good"] <= 0.05 else bad).append((0.7, f"Searching as hard among random trades does as well {'less than 1' if blind['as_good'] < 0.01 else round(100 * blind['as_good'])}% of the time"))
    if state == "paid":
        good.append((0.6, "Choosing again each year beat leaving it alone"))
    bad += [(0.45 if d["level"] == "high" else 0.25, d["warning"]) for d in doubts]
    text = "Leave the setting where it is: tuning made it worse" if state == "lost" else "Use the new setting: tuning paid" if state == "paid" and len(bad) <= len(good) + 1 else "Tuning paid, but there are reasons to doubt it" if state == "paid" else "Tuning made no clear difference, so there is no reason to change the setting"
    top = lambda side: [t for _, t in sorted(side, key=lambda x: -x[0])[:2]]
    return {"text": text, "for": top(good), "against": top(bad)}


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
_shelf = Shelf()
_pace: dict[tuple, float] = {}  # seconds the last fresh setting took, per strategy, settings and data


def _cell(spec: Strategy, prep, settings: Settings, key: tuple, params: dict[str, float], frame: goals.Frame, ends: np.ndarray, costs: float = 1.0) -> dict:
    """One setting's searched and unseen statistics and curve, simulated once per strategy, settings and data."""
    full = _name(key, len(prep.panel.dates), frame, costs, params)
    hit = _cache.get(full)
    if hit is not None:
        _cache.move_to_end(full)
        return {**{k: v for k, v in hit.items() if k != "new"}, **({} if hit.pop("new", False) else {"cached": True})}
    slow = _pace.get(key, 0) > SLOW
    if slow and (kept := _shelf.get(full)) is not None:
        _cache[full] = kept
        return {**kept, "cached": True}
    t = time.perf_counter()
    out = _score(spec, prep, settings, params, frame, ends, costs)
    _pace[key] = time.perf_counter() - t
    if _pace[key] > SLOW:
        _shelf.put(full, out)
    _remember(full, out)
    return out


def _name(key: tuple, days: int, frame: goals.Frame, costs: float, params: dict[str, float]) -> tuple:
    return (*key, days, frame.cut, frame.start, costs, frame.half_life, frame.rules, frame.benchmark is not None, None if frame.book is None else hashlib.sha256(frame.book.tobytes()).hexdigest()[:12], tuple(sorted(params.items())))


def _remember(full: tuple, out: dict) -> None:
    _cache[full] = out
    while len(_cache) > CACHE_CELLS:
        _cache.popitem(last=False)


def _score(spec: Strategy, prep, settings: Settings, params: dict[str, float], frame: goals.Frame, ends: np.ndarray, costs: float) -> dict:
    """The setting run once: what `_cell` remembers."""
    cut, start = frame.cut, frame.start
    r = simulate(spec, prep, settings, params=params, cost_multiple=costs)
    closed = r.trades[r.trades[:, engine.T_REASON] != engine.R_OPEN] if len(r.trades) else np.zeros((0, engine.NT))
    exits = closed[:, engine.T_EXIT_BAR]
    seen, unseen = closed[(exits < cut) & (exits >= start)], closed[exits >= cut]
    held = seen[:, engine.T_EXIT_BAR] - seen[:, engine.T_ENTRY_BAR]
    e = r.equity[ends]
    return {"m": goals.measure(r.equity[start:cut], seen[:, engine.T_PNL], frame, seen[:, engine.T_RET], held, r.gross_exposure[start:cut], seen[:, engine.T_SYM]),
            "oos": goals.measure(r.equity[cut - 1:], unseen[:, engine.T_PNL]) if cut < len(r.equity) else None, "returns": e[1:] / e[:-1] - 1,
            "equity": r.equity.astype(np.float32), "trades": {"pnl": seen[:, engine.T_PNL].tolist(), "return": seen[:, engine.T_RET].tolist(), "bars": held.tolist()}}


def _partial(cells: list[dict], names: list[str], since: float = 0.0, total: int = 0, paused: bool = False) -> tuple:
    """The sweep so far for the page: every finished cell as [x, y, score], the five best, the best one's line, the pace and the time left."""
    out = {"x": names[0], "y": names[1] if len(names) > 1 else None, "names": names, "paused": paused, "cells": [[c[names[0]], c[names[1]] if len(names) > 1 else 0, c["score"]] for c in cells[-3_000:]]}
    top = sorted((c for c in cells if c["score"] is not None), key=lambda c: -c["score"])[:5]
    if top and since:
        rate = len(cells) / max(time.perf_counter() - since, 1e-3)
        eq = top[0].get("_equity")
        out.update(top=[[c["score"], [c[n] for n in names]] for c in top], rate=round(rate, 2), left=round(max(0, total - len(cells)) / rate, 1),
                   line=[] if eq is None else [round(float(eq[i] / eq[0]), 4) for i in np.linspace(0, len(eq) - 1, 60).astype(int)])
    return (out,)


def _warm(spec: Strategy, space: Space, prep) -> int:
    """Sessions the longest look-back in the search still needs after the earlier prices the run holds, so a slow setting is not scored on a shorter period."""
    far = {k: a.hi for k, a in space.axes.items()}
    need = 0
    for f in (far, space.complete(far) or {}):
        pulled, own = pull(spec, f)
        need = max(need, C.warmup_bars(pulled.model_copy(update={"params": {k: p.model_copy(update={"value": own.get(k, p.value)}) for k, p in pulled.params.items()}})))
    return max(0, need - prep.sig_bars.lead)


def estimate(spec: Strategy, settings: Settings, method: str, n_max: int, space: dict | None = None, link: str = "", tried: float = 0, tests: list[str] | None = None, copies: int = 20, objective: str = "sharpe") -> dict:
    """How many settings a sweep will run, how long it should take here, and the Sharpe luck alone would reach after that many tries."""
    where = search.space_of(spec, space, link)
    method = search.choose_method(where, n_max, objective == "mix") if method == "auto" else method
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


def try_goal(spec: Strategy, settings: Settings, objective: str, custom: str, limit: str) -> dict:
    """The strategy's own setting scored by a goal: its value, or why it has none."""
    if objective == "custom":
        goals.check_expr(custom or "x", goals.NAMES)
    prep = _prepared(settings)
    dates = prep.panel.dates
    frame = goals.Frame(dates, 0, len(dates), prep.benchmark, 3.0, (settings.rule_target, settings.rule_daily_loss, settings.rule_max_dd, settings.rule_min_days) if objective == "pass_chance" else None)
    raw = _cell(spec, prep, settings, (spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION), {k: float(v) for k, v in spec.values().items()}, frame, _month_ends(dates))
    broken = goals.broken(goals.split(limit), raw["m"])
    if objective == "python":
        try:
            with Scorer(spec.files, [str(d.date()) for d in dates]) as score:
                value = score(raw["equity"], raw["trades"], raw["m"], spec.values())
        except ObjectiveError as exc:
            raise Refusal(str(exc), ["fix the file in Build"]) from exc
    else:
        value = goals.value(raw["m"], objective, custom)
    return {"value": value, "broken": broken, "reason": None if value is not None else "no value for the present setting"}


def _hurdle(independent: float, sharpes: np.ndarray, sessions: int) -> float | None:
    """The best Sharpe that many independent tries of a worthless strategy should reach. Neighbouring settings differ little from each other,
    so their spread alone understates chance: it is never taken below the sampling error of one Sharpe over this many sessions."""
    if len(sharpes) < 2:
        return None
    return deflated_sharpe_hurdle(independent, max(float(sharpes.var(ddof=1)), M.ANN / sessions))


def _workers(spec: Strategy, most: int = 0) -> int:
    """Each Python setting runs in its own process, so they use every core. Rules run here and share their indicators instead: threads would only wait for each other."""
    return max(1, min(os.cpu_count() or 1, most or 16)) if spec.code.strip() else 1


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


def _warnings(plat: dict, ranges: dict, cells: list[dict], unseen: float, settings: Settings | None = None, market: np.ndarray | None = None, seen_before: int = 0) -> list[dict]:
    out = []
    if seen_before and unseen:
        out.append({"level": "high" if seen_before > 2 else "medium", "warning": f"The unseen part has been looked at {'once' if seen_before == 1 else 'twice' if seen_before == 2 else f'{seen_before} times'} before", "detail": "Each look makes it part of the search. The sealed hold-out in Validate is still untouched."})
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


def _told(c: dict, mix: dict) -> list[float | None]:
    """A setting's statistics for a search over several at once, each turned so that higher is better."""
    return [None if c["excluded"] or c.get(k) is None else float(c[k]) * (1 if goals.CATALOG[k][3] else -1) for k in mix]


def _settled(cells: list[dict], last: int) -> bool:
    """Whether the best score stopped moving by more than a tenth of the settings' own spread."""
    y = np.array([c["score"] for c in cells if c["score"] is not None])
    return len(y) > last + 10 and y.max() - y[:-last].max() < 0.1 * (y.std() or 1e-9)


def _again(method: str, space: Space, n: int, seed: int, how: search.How, starts: int, begun: list[dict]) -> search.Search:
    """The same search from several random starts, sharing the tries. Notes the best setting of each."""
    for i in range(starts):
        best: tuple[float, dict] | None = None
        steps = search.plan(method, space, max(4, n // starts), seed + 101 * i, how if i == 0 else replace(how, first=[], prior=[]))
        batch, share = next(steps, ([], 1.0))
        while batch:
            scores = yield batch, share
            for p, s in zip(batch, scores, strict=True):
                v = s[0] if isinstance(s, list) else s
                if v is not None and (best is None or v > best[0]):
                    best = (v, p)
            try:
                batch, share = steps.send(scores)
            except StopIteration:
                break
        if best and starts > 1:
            begun.append({"start": i + 1, "score": best[0], "setting": best[1], "at": space.unit(best[1])})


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
                 space: dict | None = None, rule: str = "plateau", same_dates: bool = False, costs: float = 1.0, half_life: float = 3.0, prefer: str = "score", close: float = 0.03, tests: list[str] | None = None, copies: int = 20, how: search.How | None = None, starts: int = 1, enough: bool = False,
                 detrend: bool = False, held: list[Strategy] | None = None, gap: int = 0, low: float = 10, cores: int = 0, grade: int = 0, paused=lambda: False, seen_before: int = 0) -> dict:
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
        method = search.choose_method(where, n_max, objective == "mix")
    if objective == "mix":
        goals.mixed([], mix or {})
        if method in (*search.LEARN, "halving") and method != "tradeoffs":
            raise Refusal("A mix ranks settings against each other, so they must all be run first.", ["search by grid, random or Sobol"])
    if method == "tradeoffs" and (objective != "mix" or not 2 <= len(mix or {}) <= 4):
        raise Refusal("Trade-offs need two to four statistics.", ["choose Mix of several as the goal and give it two to four"])
    how = how or search.How()
    offered = levers.available(spec)
    how.stages = {n: levers.stage_of(spec, n, offered) for n in names}
    how.goals = len(mix or {})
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
    book = None
    if held:
        lines = [levers.simulate(h, prep, settings, params=h.values()).equity for h in held]
        book = np.mean([np.r_[0.0, e[1:] / e[:-1] - 1] for e in lines], axis=0)
    elif "adds" in uses.split() or objective == "adds":
        raise Refusal("There is nothing held to add to.", ["choose the strategies you already hold under Advanced"])
    frame = goals.Frame(dates, start, cut, prep.benchmark, half_life, account, book)
    flat = pasts.level(prep, start, cut) if detrend else None
    key = (spec.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION)
    try:
        scorer = Scorer(spec.files, [str(d.date()) for d in dates[start:cut]]) if objective == "python" else None
        searcher = Searcher(spec.files) if method == "own" else None
    except ObjectiveError as exc:
        raise Refusal(str(exc), ["fix the file in Build"]) from exc
    leading = max(mix, key=lambda k: mix[k]) if objective == "mix" else None  # shown while a mix runs; ranks need every setting
    ends = _month_ends(dates)

    def one(params: dict[str, float], on=None) -> dict:
        p, f, month_ends = on or (prep, frame, ends)
        params = where.complete(params)
        try:
            raw = _cell(spec, p, settings, key, params, f, month_ends, costs)
        except Refusal:
            raise
        except Exception as exc:  # noqa: BLE001 one bad setting of the user's code must not lose the others
            line = getattr(exc, "line", None)
            return {**params, "score": None, "excluded": f"failed: {str(exc)[:160]}{f' (line {line})' if line else ''}", **dict.fromkeys(goals.BASIC), "trades": 0, "_returns": np.zeros(len(month_ends) - 1), "_equity": None, "_cached": False}
        m, later = raw["m"], raw["oos"] or {}
        if flat is not None and on is None:  # scored without the market's drift, shown with it
            m = {**m, **{f"flat_{k}": v for k, v in _cell(spec, flat, settings, (*key, "flat"), params, f, month_ends, costs)["m"].items()}}
        scored = {k: m[f"flat_{k}"] for k in goals.NAMES} if flat is not None and on is None else m
        excluded = goals.broken([b for b in bounds if on is None or b.split()[0] in LASTING], m)
        score = None if excluded else score_with(raw["equity"][f.start:f.cut], raw["trades"], m, params) if scorer else (scored[leading] if goals.CATALOG[leading][3] else None if scored[leading] is None else -scored[leading]) if leading else goals.value(scored, objective, custom)
        return {**params, "score": score, "excluded": excluded, **{k: m[k] for k in goals.BASIC},
                **({"unseen_sharpe": later.get("sharpe"), "unseen_return": later.get("total_return"), "unseen_drawdown": later.get("max_drawdown")} if unseen else {}),
                **{k: round(m[k], 5) for k in MORE if m[k] is not None}, **({"pass_chance": m["pass_chance"]} if account else {}), **({"adds": m["adds"]} if held else {}), **({"flat_sharpe": m["flat_sharpe"]} if flat is not None and on is None else {}),
                "_returns": raw["returns"], "_equity": raw["equity"], "_cached": "cached" in raw}

    cells: list[dict] = []
    best, since, stopped, busy = -math.inf, 0, None, 0.0
    listed: set[tuple] = set()
    begun: list[dict] = []  # each start of the search and the hill it ended on

    def take(batch: list[dict], total: int) -> bool:
        """Adds finished cells; false when the search should stop."""
        nonlocal best, since, stopped, busy
        for c in batch:
            at = tuple(c[n] for n in where.axes)
            if at in listed:  # another start of the search came here too
                continue
            listed.add(at)
            cells.append(c)
            since = 0 if c["score"] is not None and c["score"] > best else since + 1
            best = max(best, c["score"] if c["score"] is not None else -math.inf)
        stage(f"cell {len(cells)} / {total}", 10 + 80 * min(1.0, len(cells) / total), *_partial(cells, names, t0 + busy, total))
        while paused() and not cancelled():
            was = time.perf_counter()
            stage("paused", 10 + 80 * min(1.0, len(cells) / total), *_partial(cells, names, t0 + busy, total, True))
            time.sleep(0.5)
            busy += time.perf_counter() - was  # time paused is not time spent
        stopped = "cancelled" if cancelled() else "time budget" if budget_s and time.perf_counter() - t0 - busy > budget_s else "little left to gain" if enough and since >= max(40, 10 * len(where.axes)) and _settled(cells, max(40, 10 * len(where.axes))) else f"no better setting in {patience} tries" if patience and since >= patience else None
        return stopped is None

    early: dict[tuple, dict] = {}  # settings scored on part of the period, for a search that drops the weak ones first
    windows: dict[float, tuple] = {}
    total = int(min(n_max, where.size()))
    crew = Crew(spec, settings, frame, costs, cores) if total >= WORTH_IT and not spec.code.strip() and not (scorer or detrend) and (os.cpu_count() or 1) > 1 and cores != 1 else None

    def ahead(params: list[dict]) -> None:
        """Runs a batch on every core and remembers it, so that `one` finds each setting ready."""
        if crew is None:
            return
        full = {_name(key, len(dates), frame, costs, p): p for q in params if (p := where.complete(q))}
        todo = {k: p for k, p in full.items() if k not in _cache}
        for k, out in zip(todo, crew.score(list(todo.values())), strict=True):
            _remember(k, {**out, "new": True})

    starts = max(1, min(starts, 5)) if method in search.LEARN and method != "own" else 1
    try:
        with ThreadPoolExecutor(_workers(spec, cores)) as pool, (scorer or nullcontext()) as score_with, (searcher or nullcontext()) as ask:
            how.ask = ask
            if how.prior:  # an earlier sweep's settings come first; they are scored again, from memory when it still has them
                old = [p for p, _ in how.prior if set(p) == set(where.axes)]
                total += len(old)
                again: list[dict] = []
                for i in range(0, len(old), 32):
                    again += list(pool.map(one, old[i:i + 32]))
                    take(again[-32:] if i + 32 <= len(old) else again[i:], total)
                how.prior = [(p, _told(c, mix) if method == "tradeoffs" else c["score"]) for p, c in zip(old, again, strict=True)]
            steps = _again(method, where, n_max, settings.seed, how, starts, begun)
            batch, share = next(steps, ([], 1.0))
            while batch:
                on = None
                if share < 1:
                    k = max(60, start + int((cut - start) * share))
                    on = windows.setdefault(share, (replace(prep, panel=prep.panel.window(0, k), sig_bars=prep.sig_bars.until(k), benchmark=None if prep.benchmark is None else prep.benchmark[:k]),
                                                    goals.Frame(dates[:k], start, k, None if prep.benchmark is None else prep.benchmark[:k], half_life, account), _month_ends(dates[:k])))
                if on is None:
                    ahead(batch)
                done = list(pool.map(lambda p, on=on: one(p, on), batch))
                if total > LARGE:
                    for c in done:
                        c["_equity"] = None  # the few that are looked at closely are run again
                if share < 1:
                    early.update({tuple(p.values()): {**c, "score": None, "excluded": f"dropped at {share:.0%} of the period", "_equity": None} for p, c in zip(batch, done, strict=True)})
                    stage(f"first {share:.0%} of the period", 10 + 60 * share, *_partial(done, names))
                    if cancelled():
                        break
                elif not take(done, total):
                    break
                try:
                    batch, share = steps.send([_told(c, mix) if method == "tradeoffs" else c["score"] for c in done])
                except StopIteration:
                    break
    except ObjectiveError as exc:
        raise Refusal(str(exc), ["fix the file in Build"]) from exc
    finally:
        if crew:
            crew.close()
    searched = time.perf_counter() - t0 - busy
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
    if cells and all(str(c["excluded"]).startswith("failed") for c in cells):
        raise Refusal(f"Every setting {cells[0]['excluded']}.", ["fix the code in Build"])
    if not cells:
        raise Refusal("No cell finished.", ["the run was cancelled before the first cell", "the rules between parameters reject every setting"])

    stage("report", 92)
    plat = plateau(cells, names, ranges)
    _nearly(cells, plat, prefer, close)
    for c in cells:  # holds up around it, and on the part the search never saw
        c["robust"] = None if c["score"] is None or c.get("neighbourhood") is None else bool(c["score"] > 0 and c["neighbourhood"] >= 0.7 * c["score"] and (not unseen or (c["unseen_sharpe"] or 0) > 0))
    if total > LARGE:
        ranked_all = sorted((c for c in cells if c["score"] is not None), key=lambda c: -c["score"])
        for c in {id(c): c for c in (*ranked_all[:300], *[ranked_all[i] for i in np.unique(np.linspace(0, len(ranked_all) - 1, 700).astype(int))], *[c for c in cells if all(c[n] == v for n, v in (plat.get("centre") or {"": 0}).items() if n)][:1])}.values():
            c["_equity"] = _cell(spec, prep, settings, key, {n: c[n] for n in names}, frame, ends, costs)["equity"]
    stab = stability(cells, names, ranges, plat.get("centre") or {}, radius)
    # Spread: equity of the plateau region's cells (up to 12), best bold
    in_region = [c for c in cells if c.get("plateau") and c.get("_equity") is not None]
    in_region = sorted(in_region, key=lambda c: -c["score"])[:12]
    step = max(1, len(dates) // 400)
    idx = sorted(set(range(0, len(dates), step)) | {len(dates) - 1})
    spread = [{"date": str(dates[i].date()), **{f"c{j}": float(c["_equity"][i]) for j, c in enumerate(in_region)}} for i in idx]
    forward = _forward(cells, names, dates, cut)
    spread_labels = [", ".join(f"{n} {c[n]:g}" for n in names) for c in in_region]
    rets = [c["_returns"] for c in cells]
    size = min(len(r) for r in rets)
    eff = store_effective([r for r in rets if len(r) >= size])
    hurdle = _hurdle(eff, np.array([c["sharpe"] for c in cells if c["sharpe"] is not None and not str(c["excluded"]).startswith("dropped")]), cut)
    cached = sum(c["_cached"] for c in cells)
    for i, c in enumerate(cells):
        c["trial"] = i + 1
    held_at = {n: float(where.base[n]) for n in names}
    other = None
    if tests and not cancelled():
        at = [i for i, c in enumerate(cells) if plat.get("centre") and all(c[n] == v for n, v in plat["centre"].items())][:1] + [int(np.argmax([c["score"] if c["score"] is not None else -math.inf for c in cells]))]
        which = pasts.chosen(cells, tests, copies, at)
        with ThreadPoolExecutor(_workers(spec)) as pool:
            tested = pasts.run(spec, prep, settings, [{n: cells[i][n] for n in names} for i in which], tests, copies, start, cut, costs, pool, stage, cancelled)
        costed, named = (f(tested, [{n: cells[i][n] for n in names} for i in which], where) for f in (pasts.by_cost, pasts.by_name))
        other = pasts.summary(tested, np.array([cells[i]["sharpe"] or 0.0 for i in which]), which, cells, names, low)
        other["costs"], other["names"] = costed, named
        kept = {r["trial"]: r for r in other["rows"]}
        for c in cells:
            if (r := kept.get(c["trial"])) and "kept" in r:
                c["kept"] = round(r["kept"], 4)
                for t in other["tests"]:
                    c[f"on_{t['key']}"] = round(r[t["key"]], 4)
                    if t["copies"] > 1:
                        c[f"low_{t['key']}"] = round(r[f"{t['key']}_low"], 4)
    choice = choose.study(cells, names, ranges, dates, cut, (held_at, _cell(spec, prep, settings, key, held_at, frame, ends, costs)["equity"]), prep.benchmark, hurdle, plat, rule, gap, 2 * (settings.costs.commission_bps + settings.costs.slippage_bps) * costs / 1e4)
    if choice.get("status") == "ok":
        stage("random search", 96)
        picked = next((p["setting"] for p in choice["picks"] if p["key"] == "plateau"), None)
        if picked:
            choice["random"] = honest.random_search(simulate(spec, prep, settings, params=picked).trades, prep.panel.close, eff, start, cut, settings.seed)
    graded = _grade(spec, settings, choice, grade, stage, cancelled)
    trials = [{"returns": c.pop("_returns"), "sharpe": c["sharpe"], "hash": hashlib.sha256(f"{spec.hash()}:{settings.hash()}:{sorted((k, v) for k, v in c.items() if k in names)}".encode()).hexdigest()[:16]} for c in cells]
    at = np.unique(np.linspace(0, len(dates) - 1, CURVE_POINTS).astype(int))
    curves = []
    for c in cells:
        eq = c.pop("_equity", None)
        if eq is not None and len(eq) == len(dates):
            curves.append((c["score"] if c["score"] is not None else -math.inf, {"trial": c["trial"], "v": [round(float(x), 4) for x in eq[at] / eq[0]]}))
        c.pop("_cached", None)
    ranked = sorted(cells, key=lambda c: -(c["score"] if c["score"] is not None else -1e18))
    if len(ranked) > SHOWN:
        ranked = [ranked[i] for i in sorted({*range(SHOWN // 2), *np.linspace(0, len(ranked) - 1, SHOWN // 2).astype(int).tolist()})]
    heat = [{"x": c[names[0]], "y": c[names[1]] if len(names) > 1 else 0.0, "value": c["score"], "neighbourhood": c.get("neighbourhood")} for c in ranked]
    label = OBJECTIVES.get(objective, objective)
    if plat["status"] == "plateau":
        region = ", ".join(f"{n} {a:g}-{b:g}" for n, (a, b) in plat["region"].items())
        headline = f"Plateau at {region}: {label} {plat['centre_score']:.2f} around the centre (best single cell {plat['best_score']:.2f})"
    elif plat["status"] == "spike":
        headline = f"Spike only: best cell {label} {plat['best_score']:.2f}, its neighbours {plat['best_neighbourhood']:.2f}"
    else:
        headline = f"{len(cells)} cells; {plat['reason']}"
    run_hash = hashlib.sha256(f"st02:{spec.hash()}:{settings.hash()}:{method}:{objective}:{n_max}:{custom}:{link}:{limit}:{sorted((mix or {}).items())}:{unseen}:{patience}:{rule}:{same_dates}:{costs}:{half_life}:{prefer}:{close}:{tests}:{copies if tests else 0}:{starts}:{enough}:{detrend}:{[h.hash() for h in held or []]}:{gap}:{low}:{grade}:{len(how.prior)}:{how.population}:{how.mutation}:{how.warmup}:{how.explore}:{sorted(where.only.items())}:{sorted((k, repr(a)) for k, a in where.axes.items())}:{(spec.files.get("objective.py", "") if scorer else "") + (spec.files.get("search.py", "") if searcher else "")}".encode()).hexdigest()[:16]
    best = ranked[0]
    return {
        "feature_id": "st02", "status": "ok",
        "summary_cards": [{"label": "Cells", "value": len(cells)}, {"label": f"Plateau {label}", "value": plat.get("centre_score")}, {"label": f"Best cell {label}", "value": best["score"]},
                          {"label": "Profitable nearby", "value": plat.get("share_profitable_nearby"), "unit": "%"}],
        "charts": {"heatmap": heat, "spread": spread, "walk": forward.pop("curve", []), "by_year": choice.pop("by_year", []), "curves": [c for _, c in sorted(curves, key=lambda x: -x[0])[:CURVES]]},
        "tables": {"cells": ranked, "top_sets": ranked[:20], "stability": [{"score": v} for v in (stab or {}).get("scores", [])], "importance": importance(cells, names), "pareto": pareto(cells), "warnings": _warnings(plat, ranges, cells, unseen, settings, frame.market, seen_before), "forward_windows": forward.pop("windows", [])},
        "meta": {"headline": headline, "plateau": plat, "parameters": names, "ranges": {k: list(v) for k, v in ranges.items()}, "objective": objective, "objective_label": label,
                 "method": method, "cells": len(cells), "shown": len(ranked), "stability": {k: v for k, v in (stab or {}).items() if k != "scores"} or None, "spread_labels": spread_labels, "choice": choice, "pasts": other, "together": interactions(cells, names), "starts": _agreement(begun), "levers": {k: {"label": offered[k].label, "choices": list(offered[k].choices)} for k in names if k in offered}, "holdout_from": prep.holdout_from,
                 "answer": _answer(choice, other, _warnings(plat, ranges, cells, unseen, settings, frame.market, seen_before), eff), "grades": graded, "time": _where_time(spec, prep, settings, plat.get("centre") or held_at, len(cells) - cached), "stages": how.stages if method == "staged" else None, "curve_dates": [str(dates[i].date()) for i in at],
                 "trial_cost": {"raw": len(cells), "effective": eff}, "excluded": {f"breaks {b}": n for b in bounds if (n := sum(c.get("excluded") == f"breaks {b}" for c in cells))}, "removed": where.removed, "asked": asked, "method_label": METHODS[method], "limits": bounds, "mix": mix if objective == "mix" else None, "costs": costs,
                 "scored_from": str(dates[start].date()) if start else None, "statistics": {**{k: [v[0], v[2], v[3]] for k, v in goals.CATALOG.items()}, "kept": ["Kept on other pasts", "pct", True], "adds": ["Sharpe added to what is held", "num", True], "flat_sharpe": ["Sharpe without market drift", "num", True],
                                **{f"on_{t["key"]}": [f"Sharpe, {t["label"].lower()}", "num", True] for t in (other or {}).get("tests", [])}, **{f"low_{t["key"]}": [f"Near worst, {t["label"].lower()}", "num", True] for t in (other or {}).get("tests", []) if t["copies"] > 1}},
                 "stopped_early": stopped, "cached": cached, "searched": round(searched, 3), "seconds": round(time.perf_counter() - t0, 2), "cores": crew.size if crew else _workers(spec, cores), "hurdle": hurdle, "unseen_from": str(dates[cut].date()) if cut < len(dates) else None, "forward": forward, "dropped": sum(str(c.get("excluded")).startswith("dropped") for c in cells), "custom": custom if objective == "custom" else None, "link": link or None, "total_return": best["total_return"], "metrics": {"sharpe": best["sharpe"], "trades": best["trades"]},
                 "run_hash": run_hash, "result_hash": hashlib.sha256(str([c["score"] for c in cells]).encode()).hexdigest()[:16], "period": [str(dates[0].date()), str(dates[-1].date())],
                 "spec": spec.model_dump(), "settings": settings.model_dump(), "freshness": limits.freshness(), "verdict_chip": "not validated"},
        "_trials": trials,
    }
