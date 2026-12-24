"""The same settings on pasts that did not happen: altered prices, rearranged history, higher costs, late or missed entries, other names, more money.

Only the searched part of the period is used. A setting that needs the past exactly as it was loses most of its Sharpe here.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from . import compile as C
from . import formula, validate
from .levers import simulate

# key: (label, uses random copies, works on Python strategies)
TESTS = {
    "noise": ("Altered prices", True, True), "histories": ("Rearranged history", True, True), "shuffled": ("Shuffled days", True, True), "flat": ("Market drift removed", False, True),
    "dear": ("Three times the costs", False, True), "double": ("Twice the costs", False, True), "fill": ("Filled at the other price", False, True), "late": ("Entered a day late", False, False), "missed": ("A tenth of entries missed", True, False), "starts": ("Other start days", False, True),
    "halves": ("Each half of the names", False, True), "large": ("A hundred times the money", False, True),
    "names": ("A setting for each name", False, True),
}
RUNS = 4_000  # backtests in one go; settings are thinned to stay under it
MOST = 150
NAMES = 12  # names given a setting of their own; the most traded ones when there are more
STARTS = (1, 2, 3, 5, 10, 15)


def _rows(prep, order: np.ndarray, drift: np.ndarray | float = 0.0):
    """The run on another order of the same days. Every name keeps the same day, so the market still moves together; `drift` is taken off each day's log return."""
    bars = prep.sig_bars
    close = bars["close"]
    step = np.vstack([np.zeros((1, close.shape[1])), np.diff(np.log(close), axis=0)])
    known = np.isfinite(step)
    moved = np.where(known, step, 0.0)[order] - drift
    first = np.argmax(np.isfinite(close), axis=0)
    base = close[first, np.arange(close.shape[1])]
    rebuilt = base * np.exp(np.cumsum(np.where(np.isfinite(close), moved, 0.0), axis=0))
    rebuilt = np.where(np.isfinite(close), rebuilt, np.nan)
    ratio = rebuilt / close[order]  # a day's open, high and low keep their distance to its close
    volume = bars["volume"]
    out = {k: (v[order] * ratio if k != "volume" else v[order]) for k, v in bars.items()}
    out = {k: np.where(np.isfinite(rebuilt), np.where(np.isfinite(v), v, rebuilt if k != "volume" else np.nan_to_num(volume)), np.nan) for k, v in out.items()}
    return _with(prep, bars.like(out))


def level(prep, start: int, cut: int):
    """The run with each name's average daily rise over the searched part taken out of every day."""
    drift = np.nan_to_num(np.nanmean(np.diff(np.log(prep.sig_bars["close"][start:cut]), axis=0), axis=0))
    return _rows(prep, np.arange(len(prep.panel.dates)), drift)


def _with(prep, bars):
    bars.memo = formula.Memo()
    return replace(prep, sig_bars=bars, panel=validate._panel_from(prep.panel, bars))


def _blocks(n: int, size: int, rng) -> np.ndarray:
    starts = rng.integers(0, max(1, n - size), math.ceil(n / size))
    return np.concatenate([np.arange(s, s + size) for s in starts])[:n]


def per_setting(tests: list[str], copies: int) -> int:
    """Backtests each tested setting needs."""
    return sum(copies if TESTS[t][1] else {"starts": len(STARTS), "halves": 2, "names": NAMES}.get(t, 1) for t in tests)


def chosen(cells: list[dict], tests: list[str], copies: int, must: list[int]) -> list[int]:
    """Which settings to test: all when they fit, else the best hills and an even sample of the rest, so the picture keeps its bad parts."""
    ok = [i for i, c in enumerate(cells) if c["score"] is not None]
    per = per_setting(tests, copies) or 1
    room = max(12, min(MOST, RUNS // per))
    if len(ok) <= room:
        return ok
    order = sorted(ok, key=lambda i: -(cells[i].get("neighbourhood") or cells[i]["score"]))
    top, rest = order[: room // 2], order[room // 2:]
    picked = [*must, *top, *[rest[i] for i in np.unique(np.linspace(0, len(rest) - 1, room - len(top)).astype(int))]]
    return list(dict.fromkeys(picked))[: max(room, len(must))]


def run(spec, prep, settings, params: list[dict], tests: list[str], copies: int, start: int, cut: int, costs: float, pool, stage, cancelled) -> dict:
    """Sharpe of every setting on every altered past: {test: settings × copies}. A test that does not apply gives its reason instead."""
    rng, python = np.random.default_rng([settings.seed, 77]), bool(spec.code.strip())
    seen = replace(prep, panel=prep.panel.window(0, cut), sig_bars=prep.sig_bars.until(cut), benchmark=None if prep.benchmark is None else prep.benchmark[:cut])
    seen.sig_bars.memo = formula.Memo()
    names, days = seen.panel.close.shape[1], cut
    out: dict[str, np.ndarray | str] = {}
    sharpe = lambda eq, lo=0: validate._sharpe(eq[max(0, start - lo):])

    def every(on, settings=settings, **how) -> list[float]:
        return list(pool.map(lambda p: sharpe(simulate(spec, on, settings, params=p, **how).equity, how.get("lo", 0)), params))

    def signals(alter) -> list[float]:
        return every(seen, cost_multiple=costs, alter=alter)

    def missed(sig: C.Signals, gone: np.ndarray) -> C.Signals:
        return C.Signals(np.where(gone, 0, sig.entries).astype(sig.entries.dtype), sig.exits, sig.score, sig.stop_dist, sig.size_vol)

    for i, test in enumerate(tests):
        if cancelled():
            break
        n = copies if TESTS[test][1] else 1
        columns = []
        if python and not TESTS[test][2]:
            out[test] = "needs rules, not Python"
            continue
        if test in ("halves", "names") and names < 4:
            out[test] = "needs four names or more"
            continue
        for k in range(n):
            stage(f"{TESTS[test][0].lower()} {k + 1} / {n}" if n > 1 else TESTS[test][0].lower(), 90 + 8 * (i + k / n) / len(tests))
            if cancelled():
                break
            if test == "noise":
                columns.append(every(_with(seen, validate._noisy(seen.sig_bars, rng, 0.5)), cost_multiple=costs))
            elif test in ("histories", "shuffled"):
                columns.append(every(_rows(seen, _blocks(days, 63, rng) if test == "histories" else rng.permutation(days)), cost_multiple=costs))
            elif test == "flat":
                close = seen.sig_bars["close"]
                columns.append(every(_rows(seen, np.arange(days), np.nan_to_num(np.nanmean(np.diff(np.log(close), axis=0), axis=0))), cost_multiple=costs))
            elif test == "double":
                columns.append(every(seen, cost_multiple=2 * max(costs, 1e-9)))
            elif test == "fill":
                columns.append(every(seen, settings.model_copy(update={"fill": "same_close" if settings.fill == "next_open" else "next_open"}), cost_multiple=costs))
            elif test == "dear":
                columns.append(every(seen, cost_multiple=3 * max(costs, 1e-9)))
            elif test == "late":
                columns.append(signals(lambda s: C.Signals(validate._shift(s, 1).entries, s.exits, s.score, s.stop_dist, s.size_vol)))
            elif test == "missed":
                gone = rng.random(seen.panel.close.shape) < 0.1
                columns.append(signals(lambda s, gone=gone: missed(s, gone)))
            elif test == "starts":
                columns += [every(seen, cost_multiple=costs, lo=lo) for lo in STARTS]
            elif test == "halves":
                first = np.zeros(names, bool)
                first[rng.permutation(names)[: names // 2]] = True
                columns += [every(seen, cost_multiple=costs, mask=m) for m in (first, ~first)]
            elif test == "large":
                columns.append(every(seen, settings.model_copy(update={"capital": settings.capital * 100, "costs": settings.costs.model_copy(update={"volume_cap": settings.costs.volume_cap or 0.02})}), cost_multiple=costs))
            elif test == "names":
                worth = np.nansum(seen.sig_bars["close"] * np.nan_to_num(seen.sig_bars["volume"]), axis=0)
                for j in np.argsort(-worth)[:NAMES]:
                    only = np.zeros(names, bool)
                    only[j] = True
                    lines = list(pool.map(lambda p, only=only: simulate(spec, seen, settings, params=p, mask=only, cost_multiple=costs).equity, params))
                    half = (start + cut) // 2
                    columns += [[validate._sharpe(eq[start:half]) for eq in lines], [validate._sharpe(eq[half:]) for eq in lines]]
                out["_symbols"] = [seen.panel.symbols[j] for j in np.argsort(-worth)[:NAMES]]
        if columns:
            out[test] = np.nan_to_num(np.array(columns).T)
    return out


def summary(results: dict, real: np.ndarray, indexes: list[int], cells: list[dict], names: list[str], low_at: float = 10) -> dict:
    """What each setting kept: its middle and near-worst Sharpe on every test, and one score, the average share of its Sharpe that survived."""
    kept, rows = [], [{"trial": cells[i]["trial"], **{n: cells[i][n] for n in names}, "real": float(r)} for i, r in zip(indexes, real, strict=True)]
    skipped = [{"test": TESTS[t][0], "reason": v} for t, v in results.items() if isinstance(v, str)]
    tests = []
    for t, m in results.items():
        if isinstance(m, str):
            continue
        middle, low = np.median(m, 1), np.percentile(m, low_at, axis=1) if m.shape[1] > 2 else m.min(1)
        for row, a, b in zip(rows, middle, low, strict=True):
            row[t], row[f"{t}_low"] = float(a), float(b)
        tests.append({"key": t, "label": TESTS[t][0], "copies": m.shape[1]})
        if t != "shuffled":  # shuffled days should ruin a strategy that reads trends; it measures luck, not strength
            kept.append(np.clip(np.where(real > 0, middle / np.where(real > 0, real, 1), 0), 0, 1))
    if kept:
        for row, k in zip(rows, np.mean(kept, 0), strict=True):
            row["kept"] = float(k)
    luck = None
    if isinstance(results.get("shuffled"), np.ndarray):
        best = results["shuffled"].max(0)
        luck = {"best": float(real.max()), "chance": float((best >= real.max()).mean()), "copies": len(best), "middle": float(np.median(best)), "high": float(np.percentile(best, 95)), "values": [round(float(v), 3) for v in best]}
    halves = results.get("halves")
    agree = float(np.corrcoef(np.argsort(np.argsort(halves[:, 0])), np.argsort(np.argsort(halves[:, 1])))[0, 1]) if isinstance(halves, np.ndarray) and len(halves) > 4 and halves.std(0).min() > 0 else None
    return {"tests": tests, "skipped": skipped, "rows": sorted(rows, key=lambda r: -r.get("kept", 0) * max(r["real"], 0)), "luck": luck, "halves_agree": agree}


def by_name(results: dict, params: list[dict], space) -> dict | None:
    """One setting for every name against one each: both chosen on the first half of the searched part and scored on the second."""
    from .search import _hood

    table, symbols = results.pop("names", None), results.pop("_symbols", [])
    if isinstance(table, str):
        results["names"] = table
    if not isinstance(table, np.ndarray) or len(params) < 5:
        return None
    x = np.array([space.unit({k: p[k] for k in space.axes}) for p in params])
    first, second = table[:, ::2], table[:, 1::2]
    one = int(np.argmax(_hood(x, first.mean(1))))
    each = [int(np.argmax(_hood(x, first[:, j]))) for j in range(first.shape[1])]
    rows = [{"name": n, "setting": params[k], "own": float(second[k, j]), "shared": float(second[one, j])} for j, (n, k) in enumerate(zip(symbols, each, strict=True))]
    return {"setting": params[one], "shared": float(np.mean([r["shared"] for r in rows])), "own": float(np.mean([r["own"] for r in rows])), "rows": rows}


def by_cost(results: dict, params: list[dict], space) -> list[dict]:
    """The best hill at one, two and three times the costs, when those were run: whether the choice moves as trading gets dearer."""
    from .search import _hood

    levels = [(t, results[k][:, 0]) for t, k in ((2, "double"), (3, "dear")) if isinstance(results.get(k), np.ndarray)]
    if not levels or len(params) < 5:
        return []
    x = np.array([space.unit({k: p[k] for k in space.axes}) for p in params])
    best = lambda y: int(np.argmax(_hood(x, y)))
    return [{"times": t, "setting": params[best(y)], "sharpe": float(y[best(y)])} for t, y in levels]
