"""st03 Validate: walk-forward, robustness tiles, luck (DSR, PBO, lottery), sealed hold-out, a server-side grade (PAGES §5).

Every test runs on the development period only, except the hold-out, which is opened on purpose and logged.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import numpy as np
import pandas as pd

from app.services.research_v2.core.ledger_math import deflated_sharpe_hurdle, haircut_t
from app.services.shared import metrics as M

from . import compile as C
from . import edge, engine, limits, paths, store, tryout, verdict
from .backtest import FEW_TRADES, Refusal, _simulate_python, prepare, simulate
from .formula import History
from .spec import Settings, Strategy

PROFILES = {"check": {"noise": 3, "mcpt": 39, "search": 19, "random": 300, "windows": 4, "cells": 16, "splits": 200, "nudge": 3, "fills": 1, "redrawn": 3},  # for testing the grade: only what decides an A or a B
            "quick": {"noise": 30, "mcpt": 99, "search": 19, "random": 500, "windows": 4, "cells": 16, "splits": 300, "nudge": 30, "fills": 5, "redrawn": 40},
            "standard": {"noise": 100, "mcpt": 199, "search": 59, "random": 1000, "windows": 6, "cells": 25, "splits": 1000, "nudge": 100, "fills": 15, "redrawn": 100},
            "full": {"noise": 300, "mcpt": 499, "search": 199, "random": 5000, "windows": 8, "cells": 49, "splits": 2000, "nudge": 200, "fills": 30, "redrawn": 200}}
WEIGHTS = {"walk_forward": 3, "vs_random": 2, "noise": 2, "mcpt": 2, "delay": 1, "costs": 2, "parameters": 2, "dsr": 3, "pbo": 2,
           "mc_trades": 1, "skip_trades": 2, "regimes": 2, "sanity": 2, "unseen": 1, "invariants": 3}
NAMES = {"walk_forward": "Walk-forward", "vs_random": "Vs random entries", "noise": "Price noise", "mcpt": "Permutation (MCPT)", "delay": "Delay 1 bar",
         "costs": "Costs 2×", "parameters": "Nearby settings", "dsr": "Deflated Sharpe", "pbo": "Overfitting (PBO)",
         "mc_trades": "Trade Monte Carlo", "skip_trades": "Skipped trades and slippage", "regimes": "Every regime", "sanity": "Look-ahead and one-trade", "unseen": "Unseen symbols", "invariants": "Strategy invariants"}
MAX_SIMS = 100_000
HOLDOUT_AGENT_BUDGET = 3


def _daily(eq: np.ndarray) -> np.ndarray:
    return np.diff(eq) / eq[:-1]


def _sharpe(eq: np.ndarray) -> float:
    s = M.sharpe(_daily(eq)) if len(eq) > 3 else float("nan")
    return float(s) if s is not None and math.isfinite(s) else float("nan")


def _tile(key: str, status: str, value=None, threshold: str = "", finding: str = "", reason: str = "") -> dict:
    return {"test": key, "name": NAMES.get(key, key), "status": status, "value": value, "threshold": threshold, "finding": finding, "reason": reason, "weight": WEIGHTS.get(key, 1)}


def _shift(sig: C.Signals, k: int) -> C.Signals:
    def sh(a):
        if a is None:
            return None
        out = np.zeros_like(a)
        out[k:] = a[:-k]
        return out
    return C.Signals(sh(sig.entries), sh(sig.exits), sig.score, sig.stop_dist, sig.size_vol)


def _older(prep, n: int):
    """The strategy reads bars n sessions old, so whatever it decides is n sessions late."""
    old = {k: np.vstack([np.repeat(v[:1], n, 0), v[:-n]]) for k, v in prep.sig_bars.items()}
    b = prep.benchmark
    return replace(prep, sig_bars=prep.sig_bars.like(old), benchmark=None if b is None else np.concatenate([np.repeat(b[:1], n), b[:-n]]))


def _without(base: engine.Result, close: np.ndarray, gone: np.ndarray) -> np.ndarray:
    """The account with some trades never taken, each day's gain or loss of a trade taken out as it happened."""
    out, last, filled = np.zeros(len(base.equity)), len(base.equity) - 1, pd.DataFrame(close).ffill().to_numpy()
    for tr in base.trades[gone]:
        e, x, j, held = int(tr[engine.T_ENTRY_BAR]), min(int(tr[engine.T_EXIT_BAR]), last), int(tr[engine.T_SYM]), abs(tr[engine.T_SHARES]) * np.sign(tr[engine.T_DIR])
        path = held * (filled[e:x + 1, j] - tr[engine.T_ENTRY_PX])
        path[-1] = tr[engine.T_PNL]
        out[e:x + 1] += np.nan_to_num(path)
        out[x + 1:] += tr[engine.T_PNL]
    return np.maximum(base.equity - out, 1.0)


def played(spec, prep, settings, sig: C.Signals | None, base: engine.Result, rng, late: int = 0, missed: float = 0.0) -> np.ndarray:
    """The account with every decision late, or with a share of entries missed at random. Rules have their signals changed and are traded again; Python (sig is None)
    is run again on older bars, and has the missed trades taken out of the account it made."""
    if sig is None:
        return simulate(spec, _older(prep, late), settings).equity if late else _without(base, prep.panel.close, rng.random(len(base.trades)) < missed)
    if missed:
        sig = C.Signals(np.where(rng.random(sig.entries.shape) < missed, 0, sig.entries).astype(sig.entries.dtype), sig.exits, sig.score, sig.stop_dist, sig.size_vol)
    return simulate(spec, prep, settings, sig=_shift(sig, late) if late else sig).equity


_POOL = ThreadPoolExecutor(max_workers=os.cpu_count() or 2, thread_name_prefix="validate")  # the engine and the Python children let go of the interpreter


def cores(work, items) -> list:
    """`work` over items, a few at a time, so worlds made one after another are never all in memory. The order, and so every random draw, stays the same."""
    items, out = iter(items), []
    while chunk := list(itertools.islice(items, 8)):
        out += _POOL.map(work, chunk)
    return out


def _cells(spec: Strategy, n: int) -> list[dict[str, float]]:
    ranges = {k: (p.min, p.max, p.step or (1.0 if float(p.value).is_integer() and float(p.min).is_integer() else None))
              for k, p in spec.params.items() if p.min is not None and p.max is not None and p.max > p.min}
    if not ranges:
        return []
    per = max(2, round(n ** (1 / len(ranges))))
    axes = [np.unique([lo + round((v - lo) / st) * st if st else v for v in np.linspace(lo, hi, per)]) for lo, hi, st in ranges.values()]
    return [dict(zip(ranges, (round(float(v), 4) for v in c), strict=True)) for c in itertools.product(*axes)]


def walk_forward(curves: list[tuple[dict, np.ndarray]], dates: pd.DatetimeIndex, windows: int, anchored: bool = False, purge: int = 0, reopt: bool = True,
                 is_mult: int = 1) -> tuple[dict, list[dict], list[dict]]:
    """Optimise on an in-sample window (best Sharpe among the cells), trade the next out-of-sample window with that choice; OOS pieces are stitched.
    Rolling or anchored (in-sample always starts at the first bar); `purge` bars are dropped between in-sample and out-of-sample; without re-optimising the
    first window's choice is kept. In-sample is `is_mult` times the out-of-sample length."""
    n = len(dates) - 1
    oos_len = max(2, n // (windows + is_mult))
    rows, stitched, is_ann, oos_ann = [], [], [], []
    k = None
    for i in range(windows):
        b = (is_mult + i) * oos_len
        c = n if i == windows - 1 else b + oos_len
        a = 0 if anchored else max(0, b - is_mult * oos_len)
        e = max(a + 2, b - purge)
        scores = [_sharpe(eq[a:e + 1]) for _, eq in curves]
        if reopt or k is None:
            k = int(np.nanargmax(scores)) if np.isfinite(scores).any() else 0
        params, eq = curves[k]
        is_r, oos_r = _daily(eq[a:e + 1]), _daily(eq[b:c + 1])
        stitched.append(oos_r)
        ia, oa = float(np.mean(is_r) * 252), float(np.mean(oos_r) * 252)
        is_ann.append(ia)
        oos_ann.append(oa)
        rows.append({"window": i + 1, "is_from": str(dates[a].date()), "is_to": str(dates[b].date()), "oos_from": str(dates[b].date()), "oos_to": str(dates[c].date()),
                     **{f"param_{p}": v for p, v in params.items()}, "is_sharpe": scores[k], "oos_sharpe": _sharpe(eq[b:c + 1]), "oos_return": float(eq[c] / eq[b] - 1)})
    oos = np.concatenate(stitched)
    eq = np.concatenate([[1.0], np.cumprod(1 + oos)])
    step = max(1, len(eq) // 600)
    first = is_mult * oos_len
    curve = [{"date": str(dates[first + i].date()), "oos": float(eq[i])} for i in range(0, len(eq), step) if first + i < len(dates)]
    wfe = float(np.mean(oos_ann) / np.mean(is_ann)) if np.mean(is_ann) > 0 else None
    summary = {"wfe": wfe, "profitable": int(sum(r["oos_return"] > 0 for r in rows)), "windows": len(rows), "oos_sharpe": float(M.sharpe(oos) or 0.0)}
    return summary, rows, curve


def stress(equities: list[np.ndarray], base: np.ndarray, dates: pd.DatetimeIndex, cap: float) -> tuple[list[dict], dict]:
    """Fan of stressed equity curves (5/25/50/75/95th percentile per bar, ~120 points) and how often a stressed run still ends profitable and keeps half the Sharpe."""
    eq = np.vstack(equities) / cap
    idx = sorted(set(np.linspace(0, len(dates) - 1, 120).astype(int)))
    q = np.percentile(eq[:, idx], [5, 25, 50, 75, 95], axis=0)
    fan = [{"date": str(dates[i].date()), "original": float(base[i] / cap), **{k: float(q[j, n]) for j, k in enumerate(("p5", "p25", "p50", "p75", "p95"))}} for n, i in enumerate(idx)]
    sr, b = np.array([_sharpe(e) for e in equities]), _sharpe(base)
    return fan, {"runs": len(equities), "profitable": float((eq[:, -1] > 1).mean()), "half_sharpe": float((sr >= 0.5 * b).mean()) if b > 0 else 0.0}


def vs_random(r: engine.Result, close: np.ndarray, n: int, seed: int) -> dict:
    """Random entries with the strategy's own trade count and holding times: where does the real mean trade return rank?"""
    t = r.trades[r.trades[:, engine.T_REASON] != engine.R_OPEN]
    if len(t) < 10:
        return {"status": "skipped", "reason": "fewer than 10 closed trades"}
    rng = np.random.default_rng(seed)
    hold = np.maximum(1, (t[:, engine.T_EXIT_BAR] - t[:, engine.T_ENTRY_BAR]).astype(int))
    side = np.sign(t[:, engine.T_DIR])
    T, S = close.shape
    means = np.empty(n)
    for i in range(n):
        e = rng.integers(0, T - hold.max() - 1, len(t))
        s = rng.integers(0, S, len(t))
        r0, r1 = close[e, s], close[e + hold, s]
        ok = np.isfinite(r0) & np.isfinite(r1) & (r0 > 0)
        means[i] = np.mean(side[ok] * (r1[ok] / r0[ok] - 1)) if ok.any() else np.nan
    means = means[np.isfinite(means)]
    e0, s0 = t[:, engine.T_ENTRY_BAR].astype(int), t[:, engine.T_SYM].astype(int)
    a, b = close[e0, s0], close[np.minimum(e0 + hold, T - 1), s0]
    ok = np.isfinite(a) & np.isfinite(b) & (a > 0)
    real = float(np.mean(side[ok] * (b[ok] / a[ok] - 1))) if ok.any() else 0.0  # both sides from close to close and without costs, or random entries would start ahead
    beat = float((real > means).mean())
    return {"status": "pass" if beat >= 0.95 else "fail", "beats": beat, "real": real, "random_median": float(np.median(means)),
            "hist": np.histogram(means, bins=30)[0].tolist(), "edges": np.histogram(means, bins=30)[1].tolist()}


def _noisy(bars: History, rng, scale: float) -> History:
    c = bars["close"]
    vol = pd.DataFrame(c).pct_change().rolling(20, min_periods=5).std().bfill().to_numpy()
    z = 1 + scale * np.nan_to_num(vol) * rng.standard_normal(c.shape)
    return bars.like({k: (v * z if k != "volume" else v) for k, v in bars.items()})


def _permuted(bars: History, rng) -> History:
    """Shuffle each name's daily log returns (open, high, low kept relative to close): same distribution, no order."""
    c = bars["close"]
    lr = np.diff(np.log(c), axis=0)
    out = np.empty_like(c)
    out[0] = c[0]
    for j in range(c.shape[1]):
        col = lr[:, j]
        ok = np.isfinite(col)
        col = col.copy()
        col[ok] = rng.permutation(col[ok])
        out[1:, j] = c[0, j] * np.exp(np.nancumsum(np.where(np.isfinite(col), col, 0.0)))
        out[1:, j][~np.isfinite(c[1:, j])] = np.nan
    ratio = out / c
    return bars.like({k: (v * ratio if k != "volume" else v) for k, v in bars.items()})


def trade_mc(pnl: np.ndarray, costs: np.ndarray, cap: float, mode: str, sims: int, seed: int, years: float) -> dict[str, np.ndarray]:
    """Vectorised Monte Carlo over the closed-trade pnl array (no re-simulation): final return, max drawdown (positive share) and trade Sharpe per run.
    Modes: shuffle, resample (with replacement), skip (drop 10% at random), slip (extra 0-2x cost per trade). Chunked to bound memory."""
    n = len(pnl)
    rng = np.random.default_rng([seed, ("shuffle", "resample", "skip", "slip").index(mode)])
    out: dict[str, list] = {"ret": [], "dd": [], "sharpe": []}
    step = max(1, 2_000_000 // n)
    for a in range(0, sims, step):
        b = min(step, sims - a)
        keep = np.ones((b, n))
        if mode == "shuffle":
            x = rng.permuted(np.tile(pnl, (b, 1)), axis=1)
        elif mode == "resample":
            x = pnl[rng.integers(0, n, (b, n))]
        elif mode == "skip":
            keep = (rng.random((b, n)) >= 0.10).astype(float)
            x = pnl * keep
        else:
            x = pnl - rng.uniform(0, 2, (b, n)) * costs
        e = cap + np.cumsum(x, axis=1)
        peak = np.maximum(np.maximum.accumulate(e, axis=1), cap)
        k = np.maximum(keep.sum(1), 1)
        mu = (x.sum(1)) / k
        sd = np.sqrt(np.maximum((keep * (x - mu[:, None]) ** 2).sum(1) / k, 0))
        out["ret"].append(e[:, -1] / cap - 1)
        out["dd"].append(((peak - e) / peak).max(1))
        out["sharpe"].append(np.where(sd > 1e-12, mu / np.where(sd > 1e-12, sd, 1) * np.sqrt(k / max(years, 0.25)), 0.0))
    return {k: np.concatenate(v) for k, v in out.items()}


def regime_tables(daily: np.ndarray, labels: np.ndarray, dates: pd.DatetimeIndex) -> tuple[list[dict], list[dict]]:
    """Strategy performance per benchmark regime (a regime needs 60 bars to be judged) and per calendar year. daily[i] is the return into bar i+1."""
    lab, d = labels[1:], dates[1:]
    reg = []
    for name in sorted(set(lab) - {"warm-up"}):
        r = daily[lab == name]
        reg.append({"regime": name, "days": len(r), "sharpe": float(M.sharpe(r) or 0.0) if len(r) >= 60 else None, "total_return": float(np.prod(1 + r) - 1),
                    "judged": len(r) >= 60})
    years = [{"year": int(y), "days": len(r), "total_return": float(np.prod(1 + r) - 1), "sharpe": float(M.sharpe(r) or 0.0) if len(r) >= 60 else None}
             for y in sorted(set(d.year)) for r in [daily[d.year == y]]]
    return reg, years


def lookahead(spec, prep, settings: Settings, sig: C.Signals | None, base: engine.Result, seed: int, cuts: int = 5) -> list[dict]:
    """Run again on data cut at random dates: what was decided before the cut must be the same. Rules are compared by signal, Python by its account."""
    dates, rng = prep.panel.dates, np.random.default_rng(seed)

    def same(c: int) -> bool:
        if sig is None:
            seen = replace(prep, panel=prep.panel.window(0, c), sig_bars=prep.sig_bars.until(c), benchmark=None if prep.benchmark is None else prep.benchmark[:c])
            return bool(np.allclose(simulate(spec, seen, settings).equity[: c - 1], base.equity[: c - 1], rtol=1e-9))
        cut = C.signals(spec, prep.sig_bars.until(c), dates[:c])
        return all(a is None and b is None or a is not None and b is not None and np.array_equal(a[:c], b) for a, b in ((sig.entries, cut.entries), (sig.exits, cut.exits)))

    at = sorted(int(x) for x in rng.integers(len(dates) // 4, len(dates) - 1, cuts))
    return [{"check": f"cut at {dates[c].date()}", "ok": bool(ok)} for c, ok in zip(at, cores(same, at), strict=True)]


def luck(daily: np.ndarray, years: float, ledger: dict, trial_sharpes: list[float], seed: int) -> dict:
    n_eff = max(1.0, float(ledger.get("effective") or 1.0))
    sr = float(M.sharpe(daily) or 0.0)
    var = float(np.var(trial_sharpes)) if len(trial_sharpes) > 1 else 1.0 / max(years, 0.5)
    hurdle = deflated_sharpe_hurdle(round(n_eff), var) if n_eff >= 2 else 0.0
    dsr = M.psr(daily, benchmark_sharpe=hurdle or 0.0)
    rng = np.random.default_rng(seed)
    noise_best = (rng.standard_normal((2000, max(1, round(n_eff)))) / math.sqrt(max(years, 0.25))).max(axis=1)
    mtr = M.min_track_record(daily)
    hc = haircut_t(sr * math.sqrt(years), max(1, round(n_eff)))
    return {"sharpe": sr, "effective_trials": n_eff, "raw_trials": ledger.get("raw", 1), "hurdle": hurdle, "dsr": dsr, "lottery_p95": float(np.percentile(noise_best, 95)),
            "lottery_hist": np.histogram(noise_best, bins=30)[0].tolist(), "lottery_edges": np.histogram(noise_best, bins=30)[1].tolist(),
            "track_record_years": (mtr / 252) if mtr else None, "haircut": hc["haircut"], "sharpe_after_haircut": sr * (1 - hc["haircut"]) if hc["haircut"] is not None else None}


def pbo_cscv(m: np.ndarray, partitions: int = 8) -> float | None:
    d = pbo_detail(m, partitions)
    return d["pbo"] if d else None


def pbo_detail(m: np.ndarray, partitions: int = 8) -> dict | None:
    """CSCV (Bailey et al. 2015) as in shared.stats, except a setting flat for a whole block (in cash) scores Sharpe 0 there instead of voiding the test."""
    from itertools import combinations

    from scipy import stats as st

    if m.ndim != 2 or m.shape[1] < 8 or m.shape[0] < partitions * 2 or not np.isfinite(m).all():
        return None
    blocks = np.array_split(m, partitions)
    size, total, squares = np.array([len(b) for b in blocks], float), np.array([b.sum(0) for b in blocks]), np.array([(b**2).sum(0) for b in blocks])

    def sr(picked: list[int]):  # from each block's sums, so a combination costs one addition per block
        n = size[picked].sum()
        mean = total[picked].sum(0) / n
        var = np.maximum(squares[picked].sum(0) / n - mean**2, 0) * n / (n - 1)
        return np.where(var > 1e-20, mean / np.sqrt(np.where(var > 1e-20, var, 1)), 0.0)

    below, logits, pairs = [], [], []
    for train in combinations(range(partitions), partitions // 2):
        s_tr, s_te = sr(list(train)), sr([i for i in range(partitions) if i not in train])
        winner = int(np.argmax(s_tr))
        rank = st.rankdata(s_te, method="average")[winner] / (m.shape[1] + 1)
        below.append(rank <= 0.5)
        logits.append(float(np.log(rank / (1 - rank))))
        pairs.append({"is_sharpe": float(s_tr[winner] * math.sqrt(252)), "oos_sharpe": float(s_te[winner] * math.sqrt(252))})
    return {"pbo": float(np.mean(below)), "logits": logits, "pairs": pairs}


def grade(tiles: list[dict], few: bool) -> dict:
    judged = [t for t in tiles if t["status"] in ("pass", "fail")]
    if not judged:
        return {"grade": "—", "score": None, "reason": "no test could run", "cap": None}
    score = sum(t["weight"] for t in judged if t["status"] == "pass") / sum(t["weight"] for t in judged)
    letter = "A" if score >= 0.85 else "B" if score >= 0.7 else "C" if score >= 0.55 else "D" if score >= 0.4 else "F"
    cap = None
    wf = next((t for t in tiles if t["test"] == "walk_forward"), None)
    if few or (wf and wf["status"] == "skipped"):
        cap = "C"
        letter = max(letter, "C")  # letters sort A < F: max() keeps the worse grade
    failed = sorted((t for t in judged if t["status"] == "fail"), key=lambda t: -t["weight"])
    reason = failed[0]["finding"] if failed else "every test that ran passed"
    if any(t["test"] == "invariants" and t["status"] == "fail" for t in judged):
        letter, reason = "F", next(t for t in judged if t["test"] == "invariants")["finding"]
    if any(t["test"] == "dsr" and t["status"] == "fail" for t in judged):
        reason = "luck: " + next(t for t in judged if t["test"] == "dsr")["finding"]
    return {"grade": letter, "score": score, "reason": reason, "cap": cap}


def holdout_looks(sid: str | None) -> list[dict]:
    return store.kv_get(f"holdout:{sid}", []) if sid else []


def open_holdout(sid: str | None, version: int | None, actor: str) -> list[dict]:
    """Log a look before showing anything; agents get three, humans are logged without a limit (V-4, V-5)."""
    if not sid:
        raise Refusal("Save the strategy before opening its hold-out.", ["looks are counted per saved strategy"])
    looks = holdout_looks(sid)
    if actor.startswith("agent") and sum(1 for x in looks if x["actor"].startswith("agent")) >= HOLDOUT_AGENT_BUDGET:
        raise Refusal("Agent hold-out budget spent (3 looks).", ["a human must open it from the Validate page"])
    import time

    looks = [*looks, {"actor": actor, "version": version, "at": time.time()}]
    store.kv_set(f"holdout:{sid}", looks)
    store.log(actor, "open_holdout", sid, {"version": version})
    return looks


def data_checks(panel, traded: np.ndarray) -> list[dict]:
    """Faults in the prices of the names traded that no overfitting test can see, because they repeat out of sample."""
    o, h, lo, c, v = (getattr(panel, f)[:, traded] for f in ("open", "high", "low", "close", "volume"))
    names = [panel.symbols[i] for i in traded]
    live = np.isfinite(c)
    with np.errstate(invalid="ignore", divide="ignore"):
        jump = np.abs(c[1:] / c[:-1] - 1)
        still = c[1:] == c[:-1]
        middle = (h + lo) / 2
        wide = live & (h > lo)
        up = np.where(wide, o > middle, False).sum(0)
        n = np.maximum(wide.sum(0), 1)
        lean = (up / n - 0.5) * 2 * np.sqrt(n)
        outside = (live & ((o > h * 1.0005) | (o < lo * 0.9995) | (c > h * 1.0005) | (c < lo * 0.9995))).sum(0)
    runs = np.zeros(len(names), int)
    longest = runs.copy()
    for row in still:
        runs = np.where(row, runs + 1, 0)
        longest = np.maximum(longest, runs)
    first, last = live.argmax(0), len(c) - 1 - live[::-1].argmax(0)
    holes = np.array([(~live[a:b + 1, i]).mean() if live[:, i].any() else 0 for i, (a, b) in enumerate(zip(first, last, strict=True))])
    rows = [("Prices outside the day's range", outside > 5, outside, "days"), ("Opens lean to one side of the day", np.abs(lean) > 6, np.abs(lean), "standard errors"), ("Price stuck for a week or more", longest >= 5, longest, "days"),
            ("A move above 50% in a day", (jump > 0.5).sum(0) > 0, (jump > 0.5).sum(0), "days"), ("Missing days", holes > 0.02, holes * 100, "% of days"), ("Days without volume", (live & ~(v > 0)).sum(0) > 0.01 * live.sum(0), (live & ~(v > 0)).sum(0), "days")]
    return [{"check": label, "ok": not bad.any(), "names": int(bad.sum()), "worst": names[int(np.nanargmax(size))] if bad.any() else None, "size": float(np.nanmax(size)) if bad.any() else 0.0, "unit": unit} for label, bad, size, unit in rows]


def moved_exits(trades: np.ndarray, close: np.ndarray, sims: int, seed: int) -> tuple[float, np.ndarray]:
    """Entries kept, every exit moved at random by up to 30% of the time held (at least a day): the mean trade before, and in each run."""
    e, x, s = (trades[:, k].astype(int) for k in (engine.T_ENTRY_BAR, engine.T_EXIT_BAR, engine.T_SYM))
    side, reach = np.sign(trades[:, engine.T_DIR]), np.maximum(1, np.ceil(0.3 * (x - e))).astype(int)
    filled = pd.DataFrame(close).ffill().to_numpy()
    cost = float(trades[:, engine.T_COSTS].sum() / max(np.abs(trades[:, engine.T_SHARES] * trades[:, engine.T_ENTRY_PX]).sum(), 1e-9))
    mean = lambda at: np.nanmean(side * (filled[at, s] / filled[e, s] - 1), axis=-1) - cost
    rng = np.random.default_rng([seed, 11])
    return float(mean(x)), np.concatenate([mean(np.clip(x + rng.integers(-reach, reach + 1, (min(500, sims - a), len(x))), e + 1, len(close) - 1)) for a in range(0, sims, 500)])


def fewer_wins(pnl: np.ndarray, cap: float, seed: int, sims: int = 1000) -> dict | None:
    """The same trades winning less often: the middle and the near-worst return, and the win rate at which the profit is gone."""
    won, lost = pnl[pnl > 0], pnl[pnl <= 0]
    if len(won) < 5 or len(lost) < 5:
        return None
    n, rate, rng = len(pnl), len(won) / len(pnl), np.random.default_rng([seed, 12])
    rows = []
    for drop in (0, 0.05, 0.10, 0.15):
        hits = rng.random((sims, n)) < max(0.0, rate - drop)
        total = np.where(hits, won[rng.integers(0, len(won), (sims, n))], lost[rng.integers(0, len(lost), (sims, n))]).sum(1) / cap
        rows.append({"win_rate": rate - drop, "median": float(np.median(total)), "p5": float(np.percentile(total, 5))})
    even = -lost.mean() / (won.mean() - lost.mean())
    return {"rows": rows, "win_rate": rate, "break_even": float(even)}


def run_validate(spec: Strategy, settings: Settings, sid: str | None = None, version: int | None = None, profile: str = "quick", weights: dict | None = None,
                 show_holdout: bool = False, actor: str = "human", progress=None, anchored: bool = False, purge: int = 5, reopt: bool = True, volume_cap: float = 0.01, sims: int = 1000,
                 rules: dict | None = None, prep=None, ledger: dict | None = None, lean: bool = False) -> dict:
    """`rules`: the reader's policy (verdict.policy). `prep`: other prices than the settings', used to test the grade itself. `ledger`: the tries to count, where they are not the strategy's own. `lean`: repeat only what the tests left on read."""
    stage = progress or (lambda *_: None)
    sims = max(1, min(int(sims or 1000), MAX_SIMS))
    prof = PROFILES.get(profile, PROFILES["quick"])
    rules = {**verdict.policy(), "shocks": tryout.own("shocks"), "markets": tryout.own("markets")} if rules is None else rules
    off = set(rules.get("off") or [])
    if lean:
        prof = {**prof, **{k: least for k, least, test in (("mcpt", 0, "mcpt"), ("search", 0, "search"), ("noise", 1, "noise"), ("nudge", 1, "nudge"), ("redrawn", 1, "redrawn"), ("random", 50, "vs_random"), ("splits", 20, "splits")) if test in off}}
        prof["mcpt"] = max(prof["mcpt"], prof["search"])
    if not C.compile_spec(spec)["ok"]:
        raise Refusal("The strategy does not compile.", ["fix the rule in Build"])
    if settings.holdout < rules.get("holdout", 0) and prep is None:
        settings = settings.model_copy(update={"holdout": rules["holdout"]})
    stage("load", 3)
    own_world = prep is None
    prep = prep or prepare(settings)
    p, dates, cap, seed = prep.panel, prep.panel.dates, settings.capital, settings.seed
    sig = None if spec.code.strip() else C.signals(spec, prep.sig_bars, dates)  # Python trades through its own engine in every test
    base = simulate(spec, prep, settings, sig=sig)
    closed = base.trades[base.trades[:, engine.T_REASON] != engine.R_OPEN]
    if len(base.trades) == 0:
        raise Refusal("0 trades: nothing to validate.", ["the rule never fires on this universe"])
    years = len(dates) / 252
    base_sr, daily = _sharpe(base.equity), _daily(base.equity)
    few = len(closed) < FEW_TRADES
    market = edge.universe_return(p.close)
    skill, beta = edge.split(daily, market)
    skill_sr = edge.sharpe(skill)
    by_skill = skill_sr > 0  # what is left after a change is read on skill where there is some, on the plain Sharpe otherwise
    level = skill_sr if by_skill else base_sr
    rng = np.random.default_rng(seed)
    q = lambda a, pc: float(np.percentile(a, pc))
    tests: list[dict] = []
    tables: dict[str, list] = {}
    charts: dict[str, list] = {}
    detail: dict = {}

    def add(key: str, value, finding: str = "", reason: str = "", **more) -> None:
        if key not in off:
            tests.append(verdict.answer(key, value, finding, reason, rules, **more))

    def skills_of(eq: np.ndarray, m: np.ndarray = market) -> float:
        return edge.sharpe(edge.split(_daily(eq), m)[0])

    def read(eq: np.ndarray) -> float:
        return skills_of(eq) if by_skill else _sharpe(eq)

    def kept(values) -> float | None:
        return float(np.nanmedian(values) / level) if level > 0.05 and len(values) else None

    nothing = "there is no return to lose"

    # 1. Is there an edge ---------------------------------------------------------------------------------------------
    stage("edge", 6)
    t, pv = edge.p_above_zero(skill)
    gain = float(skill.mean() * 252)
    add("skill", pv, edge.said("it", gain, pv), sharpe=skill_sr, t=t)
    step = max(1, len(daily) // 500)
    lines = np.stack([edge.curve(daily), edge.curve(beta * market), edge.curve(skill)], 1)
    charts["edge"] = [{"date": str(dates[i].date()), "strategy": float(a), "market": float(b), "skill": float(c)} for i in [*range(0, len(lines) - 1, step), len(lines) - 1] for a, b, c in [lines[i]]]
    detail["edge"] = {"beta": beta, "skill_sharpe": skill_sr, "skill_year": gain, "market_year": float(beta * market.mean() * 252), "total_year": float(daily.mean() * 252), "t": t, "p": pv}

    vr = vs_random(base, p.close, prof["random"], seed)
    if vr["status"] == "skipped":
        add("vs_random", None, reason=vr["reason"])
    else:
        add("vs_random", vr["beats"], f"the average trade beats {vr['beats']:.0%} of {prof['random']:,} sets of random entries held as long")
        charts["vs_random"] = [{"bin": (a + b) / 2, "count": c} for a, b, c in zip(vr["edges"][:-1], vr["edges"][1:], vr["hist"], strict=True)]
        tables["vs_random"] = [{"real_mean_trade": vr["real"], "random_median": vr["random_median"], "beats": vr["beats"]}]

    stage("settings", 10)
    cells = _cells(spec, prof["cells"])
    curves = list(zip(cells, cores(lambda c: simulate(spec, prep, settings, params=c).equity, cells), strict=True)) if cells else [({}, base.equity)]
    skills = np.stack([edge.split(_daily(eq), market)[0] for _, eq in curves], 1)  # days by settings
    alone = [(c, cap * edge.curve(skills[:, k])) for k, (c, _) in enumerate(curves)]

    stage("shuffled prices", 16)
    searched = len(curves) > 1

    def worlds():
        for i in range(prof["mcpt"]):
            if i % 8 == 0:
                stage(f"shuffled prices {i} / {prof['mcpt']}", 16 + 24 * i / prof["mcpt"])
            bars = edge.shuffled(prep.sig_bars, rng)
            yield i, replace(prep, sig_bars=bars, panel=_panel_from(p, bars))

    def none_there(at) -> tuple[float, float | None]:
        i, world = at
        m = edge.universe_return(world.panel.close)
        return skills_of(simulate(spec, world, settings).equity, m), max(skills_of(simulate(spec, world, settings, params=c).equity, m) for c in cells) if searched and i < prof["search"] else None

    found_ = cores(none_there, worlds())
    perm, best_of = [x for x, _ in found_], [x for _, x in found_ if x is not None]
    pval = (1 + sum(x >= skill_sr for x in perm)) / (1 + len(perm))
    add("mcpt", pval, f"with the days in random order {sum(x >= skill_sr for x in perm)} of {len(perm)} runs showed as much skill (p {pval:.2f})")
    tables["mcpt"] = [{"run": i + 1, "sharpe": x} for i, x in enumerate(perm)]

    # 2. Is it more than luck -----------------------------------------------------------------------------------------
    stage("luck", 41)
    led = ledger or store.ledger(sid) if ledger or sid and own_world else {"raw": 1, "effective": 1.0, "trials": []}
    lk = luck(skill, years, led, [x["sharpe"] for x in led.get("trials", []) if x.get("sharpe") is not None], seed)
    dsr = lk["dsr"]
    add("dsr", dsr, f"{lk['raw_trials']:,} tries make luck alone reach Sharpe {lk['lottery_p95']:.1f}; the skill here is {lk['sharpe']:.1f}, a {dsr or 0:.0%} chance it is real" if dsr is not None else "", reason="returns too short or flat")
    charts["lottery"] = [{"bin": (a + b) / 2, "count": c} for a, b, c in zip(lk["lottery_edges"][:-1], lk["lottery_edges"][1:], lk["lottery_hist"], strict=True)]
    need = "no parameter has a range"
    wf = None
    if searched:
        top = max(edge.sharpe(skills[:, k]) for k in range(skills.shape[1]))
        beat = sum(x >= top for x in best_of)
        add("search", (1 + beat) / (1 + len(best_of)), f"the best of {len(cells)} settings has skill {top:.2f}; the same search on shuffled prices did as well {beat} of {len(best_of)} times", best=top)
        tables["search"] = [{"run": i + 1, "sharpe": x} for i, x in enumerate(best_of)]
        sp = edge.spa(skills, seed)
        add("spa", sp, f"if no setting had skill, the best would still look this good {sp or 1:.0%} of the time", reason="too few days")
    else:
        add("search", None, reason=need)
        add("spa", None, reason=need)
    if few:
        add("walk_forward", None, reason=f"{len(closed)} closed trades; needs {FEW_TRADES}")
    else:
        wf, rows, _ = walk_forward(alone, dates, prof["windows"], anchored, purge, reopt)
        raw = walk_forward(curves, dates, prof["windows"], anchored, purge, reopt)
        tables["windows"] = rows
        charts["walk_forward"] = [{"date": a["date"], "oos": a["oos"], "skill": b["oos"]} for a, b in zip(raw[2], walk_forward(alone, dates, prof["windows"], anchored, purge, reopt)[2], strict=False)]
        wfe = None if wf["wfe"] is None else wf["wfe"] if wf["oos_sharpe"] > 0 else min(0.0, wf["wfe"])
        add("walk_forward", 0.0 if wfe is None else wfe, f"in {wf['windows']} later windows it kept {max(0, wfe or 0):.0%} of its skill; {wf['profitable']} of them paid" if wfe is not None else "there was no skill in the earlier windows to keep")
        if searched:
            tables["wf_matrix"] = wf_matrix(alone, dates, anchored, purge, reopt)
            could = [r for r in tables["wf_matrix"] if r["pass"] is not None]
            detail["matrix"] = {"passed": sum(r["pass"] for r in could), "of": len(could)}
    pbo = None
    if len(curves) >= 8:
        det = pbo_detail(skills)
        if det:
            pbo = det["pbo"]
            tables["pbo_pairs"], charts["pbo_logits"] = det["pairs"], [{"logit": v} for v in det["logits"]]
    detail["pbo"] = pbo  # shown, not graded: on markets with and without an edge it passes about as often
    rs = edge.random_splits(skills, seed, prof["splits"]) if searched else None
    if rs:
        add("splits", rs["above_zero"], f"with the unseen part drawn at random {prof['splits']:,} times, the setting chosen on the rest had skill in {rs['above_zero']:.0%}")
        tables["splits"], tables["folds"] = [{"unseen": x} for x in rs["unseen"]], rs["folds"]
    else:
        add("splits", None, reason=need if not searched else "too few days")
    cp = cpcv(alone, dates)
    if cp:
        tables["cpcv"] = [{"path": j + 1, "sharpe": x} for j, x in enumerate(cp["sharpes"])]
        charts["cpcv_paths"] = cp.pop("curve")

    # 3. Does it survive small changes --------------------------------------------------------------------------------
    stage("altered prices", 50)
    hazy = lambda scale, n: cores(lambda bars: simulate(spec, replace(prep, sig_bars=bars), settings).equity, (_noisy(prep.sig_bars, rng, scale) for _ in range(n)))  # the strategy misreads prices; its orders still fill at the real ones
    noisy = hazy(0.25, prof["noise"])
    after = [read(e) for e in noisy]
    k = kept(after)
    add("noise", k, f"with prices altered a little it keeps {max(0, k or 0):.0%} of its {'skill' if by_skill else 'Sharpe'}; runs range from {q(after, 5):.2f} to {q(after, 95):.2f}", reason=nothing,
        low=q(after, 5), high=q(after, 95), above=float(np.mean(np.array(after) < level)))
    charts["noise"], detail["noise"] = stress(noisy, base.equity, dates, cap)
    tables["noise_runs"] = [{"run": i + 1, "sharpe": x} for i, x in enumerate(after)]

    stage("settings nudged", 58)
    moving = {k: d for k, d in spec.parameter_definitions().items() if d.value and not isinstance(d.value, bool)}
    whole = lambda k, v: float(max(1, round(v))) if float(moving[k].value).is_integer() else float(v)
    if searched:
        share = float(np.mean([read(eq) > 0 for _, eq in curves]))
        add("parameters", share, f"{share:.0%} of {len(curves)} settings across the ranges {'have skill' if by_skill else 'make money'}")
        tables["parameters"] = [{**c, "sharpe": _sharpe(eq), "skill": edge.sharpe(skills[:, i]), "total_return": float(eq[-1] / cap - 1)} for i, (c, eq) in enumerate(curves)]
    else:
        add("parameters", None, reason=need)
    if moving:
        at = [{k: whole(k, d.value * (1 + rng.uniform(-0.2, 0.2))) if rng.random() < 0.5 else float(d.value) for k, d in moving.items()} for _ in range(prof["nudge"])]
        score = lambda p: read(simulate(spec, prep, settings, params=p).equity)
        nudged = cores(score, at)
        k = kept(nudged)
        add("nudge", k, f"with each setting moved up to 20% at random it keeps {max(0, k or 0):.0%}", reason=nothing)
        tables["nudge"] = [{"run": i + 1, "sharpe": x} for i, x in enumerate(nudged)]
        steps = [(k, mv, whole(k, d.value * (1 + mv))) for k, d in list(moving.items())[:6] for mv in (-0.3, -0.2, -0.1, 0, 0.1, 0.2, 0.3)]
        tables["sensitivity"] = [{"parameter": k, "move": mv, "value": v, "sharpe": x} for (k, mv, v), x in zip(steps, cores(lambda t: score({t[0]: t[2]}), steps), strict=True)]
    else:
        add("nudge", None, reason="there is no number to move")

    stage("execution", 66)
    late = dict(zip((1, 2, 3, 5, 10), cores(lambda n: read(played(spec, prep, settings, sig, base, rng, late=n)), (1, 2, 3, 5, 10)), strict=True))
    k = kept([late[1]])
    add("delay", k, f"one bar late it keeps {max(0, k or 0):.0%}, five bars late {max(0, kept([late[5]]) or 0):.0%}", reason=nothing)
    ladder, multiples = [], (0, 1, 1.5, 2, 2.5, 3, 5, 8)
    for m, eq in zip(multiples, cores(lambda m: base.equity if m == 1 else simulate(spec, prep, settings, sig=sig, cost_multiple=m).equity, multiples), strict=True):
        ladder.append({"multiple": m, "total_return": float(eq[-1] / cap - 1), "sharpe": _sharpe(eq), "skill": skills_of(eq)})
    on = "skill" if by_skill else "sharpe"
    cross = next((i for i, x in enumerate(ladder) if x[on] <= 0), None)
    breakeven = None if cross is None else 0.0 if cross == 0 else round(ladder[cross - 1]["multiple"] + (ladder[cross]["multiple"] - ladder[cross - 1]["multiple"]) * ladder[cross - 1][on] / (ladder[cross - 1][on] - ladder[cross][on]), 1)
    tables["cost_sweep"] = [{**x, "break_even": breakeven} for x in ladder]
    add("costs", 8.0 if breakeven is None else breakeven, "still ahead at 8 times the costs" if breakeven is None else f"{'the skill' if by_skill else 'the profit'} is gone at {breakeven:g} times the costs")

    missed = {n: float(np.nanmedian([read(played(spec, prep, settings, sig, base, rng, missed=n)) for _ in range(prof["fills"])])) for n in (0.1, 0.25, 0.5)}
    other = settings.model_copy(update={"fill": "same_close" if settings.fill == "next_open" else "next_open"})
    capped = settings.model_copy(update={"costs": settings.costs.model_copy(update={"volume_cap": volume_cap})})
    swapped, thin = read(simulate(spec, prep, other, sig=sig).equity), read(simulate(spec, prep, capped, sig=sig).equity)
    worst_fill = min(((missed[0.25], "a quarter of entries missed"), (swapped, f"filled at the {'close' if other.fill == 'same_close' else 'next open'} instead"), (thin, f"orders held to {volume_cap:.1%} of the day's volume")))
    k = kept([worst_fill[0]])
    add("fills", k, f"at worst ({worst_fill[1]}) it keeps {max(0, k or 0):.0%}", reason=nothing)
    tables["execution"] = [{"case": "As tested", "sharpe": level}, *({"case": f"{n} bar{'s' if n > 1 else ''} late", "sharpe": v} for n, v in late.items()), *({"case": f"{n:.0%} of entries missed", "sharpe": v} for n, v in missed.items()),
                           {"case": "Filled at the close" if other.fill == "same_close" else "Filled at the next open", "sharpe": swapped}, {"case": f"At most {volume_cap:.1%} of the volume", "sharpe": thin}]

    stage("trades", 74)
    pnl, tcost = closed[:, engine.T_PNL], closed[:, engine.T_COSTS]
    if len(closed) < 10:
        for key in ("exits", "skip_trades"):
            add(key, None, reason=f"{len(closed)} closed trades; needs 10")
    else:
        was, runs = moved_exits(closed, p.close, min(sims, 5000), seed)
        k = float(np.median(runs) / was) if was > 0 else None
        add("exits", k, f"with every exit moved at random the average trade keeps {max(0, k or 0):.0%}; {(runs > 0).mean():.0%} of runs pay", reason="the average trade loses")
        tables["exits"] = [{"run": i + 1, "mean_trade": float(x)} for i, x in enumerate(runs[:2000])]
        mc = {m: trade_mc(pnl, tcost, cap, m, sims, seed, years) for m in ("shuffle", "resample", "skip", "slip")}
        tables["mc_trades"] = [{"method": {"shuffle": "Order changed", "resample": "Drawn again", "skip": "10% skipped"}[m], "confidence": c, "max_drawdown": q(mc[m]["dd"], c), "final_return": q(mc[m]["ret"], 100 - c)} for m in ("shuffle", "resample", "skip") for c in (80, 90, 95, 99)]
        sk5, sl5 = q(mc["skip"]["sharpe"], 5), q(mc["slip"]["sharpe"], 5)
        add("skip_trades", min(sk5, sl5), f"near worst, Sharpe is {sk5:.2f} with a tenth of trades skipped and {sl5:.2f} with random extra slippage")
        detail["fewer_wins"] = fewer_wins(pnl, cap, seed)

    stops = moved_stops(spec, prep, settings, sig, prof["fills"] * 4, seed)
    if stops:
        after = [read(r.equity) for r in stops]
        k = kept(after)
        add("stops", k, f"with every stop, target and time limit moved up to 30% at random it keeps {max(0, k or 0):.0%}", reason=nothing, low=q(after, 5), high=q(after, 95))
        tables["stops"] = [{"run": i + 1, "sharpe": x} for i, x in enumerate(after)]
    else:
        add("stops", None, reason="the strategy has no stop, target or time limit")

    stage("market states", 78)
    if prep.benchmark is None:
        add("regimes", None, reason="needs a benchmark")
    else:
        lab = paths.regimes(pd.Series(prep.benchmark).bfill().to_numpy(), dates)  # bfill only touches the 200-bar warm-up
        reg, yrs = regime_tables(daily, lab, dates)
        for r in reg:
            r["skill"] = edge.sharpe(skill[lab[1:] == r["regime"]]) if r["judged"] else None
        tables["regimes"], tables["years"] = reg, yrs
        judged = [r for r in reg if r["judged"]]
        if judged:
            worst = min(judged, key=lambda r: r["skill"])
            add("regimes", worst["skill"], f"weakest when the market is {worst['regime']}: skill {worst['skill']:.2f} over {worst['days']} days")
        else:
            add("regimes", None, reason="no state lasts 60 days")

    stage("other names", 82)
    ns = len(p.symbols)
    if ns < 10:
        add("unseen", None, reason=f"{ns} names; needs 10")
    else:
        order, halves = np.random.default_rng(seed).permutation(ns), []
        for j, idx in enumerate((order[:ns // 2], order[ns // 2:])):
            mask = np.zeros(ns, bool)
            mask[idx] = True
            eq = simulate(spec, prep, settings, sig=sig, mask=mask).equity
            halves.append({"half": "AB"[j], "names": int(mask.sum()), "sharpe": read(eq), "total_return": float(eq[-1] / cap - 1)})
        tables["unseen"] = halves
        a, b = sorted(h["sharpe"] if math.isfinite(h["sharpe"]) else 0.0 for h in halves)
        add("unseen", a / b if b > 0 else 0.0, f"on two random halves of the names it scores {b:.2f} and {a:.2f}")
    rel = related(spec, settings) if own_world else {"status": "skipped", "reason": ""}
    tables["related"] = [rel] if rel["status"] == "ok" else []
    if own_world and rules.get("markets"):
        tables["markets"] = tryout.markets(spec, settings, rules["markets"])["rows"][1:]

    stage("other pasts", 86)
    def pasts():
        for i in range(prof["redrawn"]):
            bars = (edge.clustered if i % 2 else edge.redrawn)(prep.sig_bars, rng)
            yield replace(prep, sig_bars=bars, panel=_panel_from(p, bars))

    made = cores(lambda world: simulate(spec, world, settings).equity, pasts())
    paid = float(np.mean([e[-1] > cap for e in made]))
    add("redrawn", paid, f"in {len(made)} pasts redrawn from the real days it made money in {paid:.0%}")
    charts["redrawn"], detail["redrawn"] = stress(made, base.equity, dates, cap)
    tables["shocks"], tables["shifted"] = shocks(spec, prep, settings, base, rules.get("shocks")), shifted_starts(spec, prep, settings)

    # 4. Can this test be trusted -------------------------------------------------------------------------------------
    stage("trust", 92)
    if "assert_invariant" in spec.code:  # B-39
        found: dict = {}
        _simulate_python(spec, prep, settings, output=found)
        broken = found.get("invariants")
        add("invariants", broken["count"] if broken else 0, f"{broken['count']} of your rules broken, first on {broken['rows'][0]['date']} at line {broken['rows'][0]['line']}: {broken['rows'][0]['text']}" if broken else "every rule you set held")
        if broken:
            tables["invariants"] = broken["rows"]
    look = lookahead(spec, prep, settings, sig, base, seed)
    bad = sum(not r["ok"] for r in look)
    add("lookahead", bad, f"it decided otherwise in {bad} of {len(look)} runs when later prices were hidden: it reads the future" if bad else f"it decides the same in {len(look)} runs with later prices hidden")
    traded = np.unique(base.trades[:, engine.T_SYM].astype(int))
    faults = data_checks(p, traded)
    wrong = [r for r in faults if not r["ok"]]
    add("data", len(wrong), f"{wrong[0]['check'].lower()} in {wrong[0]['names']} of {len(traded)} names, worst {wrong[0]['worst']}" if wrong else f"no fault found in {len(traded)} names")
    tables["data"] = faults
    add("sample", len(closed), f"{len(closed):,} closed trades over {years:.0f} years")
    if len(closed) >= 2:
        rest = float((pnl.sum() - pnl.max()) / cap)
        add("one_trade", rest, f"without its best trade it returns {rest:.1%}")
    add("reason", 1 if len(spec.hypothesis.strip()) >= 20 else 0, "the reason it should work is written down" if len(spec.hypothesis.strip()) >= 20 else "no reason why it should work is written in Build")
    tables["sanity"] = look
    if own_world and sid:
        tables["peers"] = _peers(sid, prep, settings, daily, skill, market)
    held_years = dates[1:].year.to_numpy()
    tables["concentration"] = edge.concentration(skill, held_years, pnl, closed[:, engine.T_SYM].astype(int), p.symbols)
    detail["fading"] = edge.fading(skill, dates)

    # What breaks it, and what to expect ------------------------------------------------------------------------------
    half = lambda v: level > 0.05 and v < 0.5 * level
    sizes = {0.5: None, 1.0: None, 2.0: None}
    if level > 0.05:
        for z in sizes:
            sizes[z] = float(np.nanmedian([read(e) for e in hazy(z, 6)]))
        point = lambda what, at, most: {"what": what, "at": at, "tested_to": most}
        tables["breaking"] = [point("Entering late", next((f"{n} bar{'s' if n > 1 else ''}" for n, v in late.items() if half(v)), None), "10 bars"), point("Costs", next((f"{x['multiple']:g} times" for x in ladder if x["multiple"] >= 1 and half(x[on])), None), "8 times"),
                              point("Entries missed", next((f"{n:.0%}" for n, v in missed.items() if half(v)), None), "50%"), point("Prices altered by", "a quarter of daily volatility" if half(float(np.nanmedian(after))) else next((f"{z:g} times daily volatility" for z, v in sizes.items() if half(v)), None), "2 times daily volatility"),
                              *(point(k, next((f"{r['move']:+.0%} ({r['value']:g})" for r in sorted((r for r in tables.get("sensitivity", []) if r["parameter"] == k and r["move"]), key=lambda r: abs(r["move"])) if half(r["sharpe"])), None), "30% either way") for k in list(moving)[:6])]
    detail["expect"] = {"tested": base_sr, "skill": skill_sr, "after_tries": lk["sharpe_after_haircut"], "typical_loss": 0.73}
    from .live import band  # Live draws the same line from the same seed

    ahead = [band(daily, 252, seed)] if len(daily) > 60 else []
    detail["alarm"] = [{"day": d, "low": float(lo_[d - 1]), "middle": float(mid[d - 1]), "high": float(hi_[d - 1])} for lo_, mid, hi_ in ahead for d in (21, 63, 126, 252)]

    grade_ = verdict.judge(tests, few)
    stage("hold-out", 97)
    looks = holdout_looks(sid)
    hold = {"status": "sealed", "from": prep.holdout_from, "looks": looks}
    if show_holdout and prep.holdout_from:
        looks = open_holdout(sid, version, actor)
        full = prepare(settings, include_holdout=True)
        eq = simulate(spec, full, settings).equity
        cut = int(full.panel.dates.searchsorted(pd.Timestamp(prep.holdout_from)))
        after_ = _daily(eq[cut:])
        lo_, mid, hi_ = band(daily, len(after_), seed) if len(after_) > 5 else (np.zeros(1),) * 3
        got = np.cumprod(1 + after_) if len(after_) else np.ones(1)
        hold = {"status": "open", "from": prep.holdout_from, "looks": looks, "sharpe": _sharpe(eq[cut:]), "dev_sharpe": base_sr, "return": float(eq[-1] / eq[cut] - 1), "skill": edge.sharpe(edge.split(after_, edge.universe_return(full.panel.close)[cut:])[0]),
                "held": bool(len(after_) and got[-1] - 1 >= lo_[-1])}
        every = max(1, len(after_) // 250)
        charts["holdout"] = [{"date": str(full.panel.dates[cut + 1 + i].date()), "actual": float(got[i]), "low": float(1 + lo_[i]), "high": float(1 + hi_[i]), "middle": float(1 + mid[i])} for i in range(0, len(after_), every)]

    skipped = next((x for x in tests if x["status"] == "skipped"), None)
    change = []
    if few:
        change.append(f"{FEW_TRADES - len(closed)} more closed trades")
    if lk["track_record_years"] and lk["track_record_years"] > years:
        change.append(f"{lk['track_record_years'] - years:.0f} more years at this skill to rule out chance")
    if not spec.hypothesis.strip():
        change.append("a written reason in Build")
    if own_world and years > 3 and np.isfinite(p.close[-1]).all():
        change.append("names that stopped trading, since every name here survived to the last day")
    if not searched:
        change.append("ranges on the parameters, so the search can be tested")
    tile_hash = hashlib.sha256(repr([(x["test"], x["status"], None if x["value"] is None else round(x["value"], 6)) for x in tests]).encode()).hexdigest()[:16]
    run_hash = hashlib.sha256(f"st03:{spec.hash()}:{settings.hash()}:{profile}:{sims}:{sorted(rules.items(), key=str)}".encode()).hexdigest()[:16]
    passed, done = sum(x["status"] == "pass" for x in tests), sum(x["status"] != "skipped" for x in tests)
    hurdle_sr = 1.645 / math.sqrt(max(years, 0.25))
    return {
        "feature_id": "st03", "status": "ok",
        "summary_cards": [{"label": "Grade", "value": grade_["grade"]}, {"label": "Tests passed", "value": f"{passed} of {done}"}, {"label": "Skill Sharpe", "value": skill_sr}, {"label": "Effective trials", "value": lk["effective_trials"], "unit": "trials"}],
        "charts": charts,
        "tables": {"tiles": tests, "verdict": [{k: x[k] for k in ("name", "question", "status", "value", "threshold", "finding")} for x in tests], "luck": [{"measure": k, "value": v} for k, v in lk.items() if not isinstance(v, list)], **tables},
        "meta": {"headline": f"{grade_['grade']}: {grade_['reason']}", "grade": grade_, "tiles": tests, "luck": {k: v for k, v in lk.items() if not isinstance(v, list)}, "holdout": hold, **detail,
                 "power": power(len(dates), len(closed), float(np.mean(np.array(perm) >= hurdle_sr)) if perm else None), "cpcv": cp, "related": rel, "walk_forward_mode": {"anchored": anchored, "purge": purge, "reopt": reopt},
                 "next_test": f"Run: {skipped['name']} ({skipped['reason']})" if skipped else None, "what_would_change": change, "walk_forward": wf, "stress": detail["noise"], "profile": profile, "sims": sims, "seed": seed, "cost_breakeven": breakeven, "policy": rules,
                 "total_return": float(base.equity[-1] / cap - 1), "metrics": {"sharpe": base_sr, "trades": len(base.trades)},
                 "run_hash": run_hash, "result_hash": tile_hash, "verdict_chip": f"Grade {grade_['grade']}", "freshness": limits.freshness(),
                 "period": [str(dates[0].date()), str(dates[-1].date())], "spec": spec.model_dump(), "settings": settings.model_dump(), "few_trades": few},
    }


def _peers(sid: str, prep, settings: Settings, daily: np.ndarray, skill: np.ndarray, market: np.ndarray, most: int = 12) -> list[dict]:
    """How closely the strategy moves with the others saved here, on the same names and days: two of a kind are one bet."""
    out = []
    for s in store.list_strategies():
        if s["id"] == sid or len(out) >= most:
            continue
        try:
            other = Strategy(**store.get(s["id"])["spec"])
            if other.code.strip():
                continue
            d = _daily(simulate(other, prep, settings).equity)
        except (KeyError, ValueError, Refusal):
            continue
        if d.std() < 1e-12 or daily.std() < 1e-12:
            continue
        k = edge.split(d, market)[0]
        out.append({"id": s["id"], "name": s["name"], "together": float(np.corrcoef(daily, d)[0, 1]), "skill_together": float(np.corrcoef(skill, k)[0, 1]) if k.std() > 1e-12 and skill.std() > 1e-12 else None})
    return sorted(out, key=lambda r: -abs(r["skill_together"] or 0))


def grade_the_grade(spec: Strategy, settings: Settings, worlds: int = 40, rules: dict | None = None, progress=None) -> dict:
    """The same grade given to the same rule on shuffled prices, where it cannot have skill. A or B there is a mistake."""
    prep, rng, got = prepare(settings), np.random.default_rng([settings.seed, 99]), []
    for i in range(worlds):
        if progress:
            progress(f"shuffled market {i + 1} / {worlds}", 100 * i / worlds)
            if getattr(progress, "cancelled", lambda: False)():
                break
        bars = edge.shuffled(prep.sig_bars, rng)
        world = replace(prep, sig_bars=bars, panel=_panel_from(prep.panel, bars))
        try:
            got.append(run_validate(spec, settings.model_copy(update={"seed": settings.seed + i}), profile="check", rules=rules, prep=world, sims=200)["meta"]["grade"]["grade"])
        except Refusal:
            continue
    return {"worlds": len(got), "grades": {g: got.count(g) for g in "ABCDF"}, "wrong": sum(g in "AB" for g in got) / len(got) if got else None}


def _panel_from(p, bars: dict[str, np.ndarray]):
    from . import data

    return data.Panel(p.dates, p.symbols, *(bars[f] if f in bars else getattr(p, f) for f in data.FIELDS))


def wf_matrix(curves, dates, anchored: bool, purge: int, reopt: bool) -> list[dict]:
    """Walk-forward across window counts × in-sample lengths: which combinations pass (efficiency ≥ 50% and OOS Sharpe > 0)."""
    out = []
    for w in (3, 4, 5, 6, 8):
        for mult in (1, 2, 3, 4, 5):
            if len(dates) // (w + mult) < 40:
                out.append({"windows": w, "in_sample_x": mult, "pass": None, "wfe": None})
                continue
            s, _, _ = walk_forward(curves, dates, w, anchored, purge, reopt, mult)
            out.append({"windows": w, "in_sample_x": mult, "wfe": s["wfe"], "oos_sharpe": s["oos_sharpe"], "pass": bool(s["wfe"] is not None and s["wfe"] >= 0.5 and s["oos_sharpe"] > 0)})
    return out


def cpcv(curves, dates, groups: int = 6, test: int = 2, purge: int = 5) -> dict | None:
    """Combinatorial purged cross-validation (López de Prado): choose the best cell on the training groups (purged next to each test group),
    keep its test-group returns, and stitch the splits into paths. Returns the out-of-sample Sharpe of each path."""
    from itertools import combinations

    if len(curves) < 2 or len(dates) < groups * 40:
        return None
    rets = np.array([_daily(eq) for _, eq in curves])  # cells × days
    bounds = np.array_split(np.arange(rets.shape[1]), groups)
    splits = list(combinations(range(groups), test))
    taken: dict[int, list[np.ndarray]] = {g: [] for g in range(groups)}
    for tg in splits:
        keep = np.ones(rets.shape[1], bool)
        for g in tg:
            lo, hi = bounds[g][0], bounds[g][-1]
            keep[max(0, lo - purge):hi + purge + 1] = False
        tr = rets[:, keep]
        sd = tr.std(1)
        k = int(np.argmax(np.where(sd > 1e-12, tr.mean(1) / np.where(sd > 1e-12, sd, 1), -np.inf)))
        for g in tg:
            taken[g].append(rets[k, bounds[g]])
    n_paths = len(splits) * test // groups
    paths = [np.concatenate([taken[g][j] for g in range(groups)]) for j in range(n_paths)]
    sharpes = [float(M.sharpe(p) or 0.0) for p in paths]
    step = max(1, rets.shape[1] // 400)
    eq = [np.cumprod(1 + p) for p in paths]
    curve = [{"date": str(dates[i + 1].date()), **{f"p{j}": float(e[i]) for j, e in enumerate(eq)}} for i in range(0, rets.shape[1], step)]
    return {"splits": len(splits), "paths": n_paths, "sharpes": sharpes, "median": float(np.median(sharpes)), "share_positive": float(np.mean([s > 0 for s in sharpes])), "curve": curve}


def power(days: int, trades: int, false_pos: float | None) -> dict:
    """Chance a one-sided 5% test on this many days of returns detects a true annual Sharpe of 0.25, 0.5, 1.0."""
    from scipy.stats import norm

    years = days / 252
    rows = [{"true_sharpe": s, "detected": float(1 - norm.cdf(1.645 - s * math.sqrt(years)))} for s in (0.25, 0.5, 0.75, 1.0)]
    need = {s: (1.645 + 0.842) ** 2 / s**2 for s in (0.5, 1.0)}  # years for 80% power
    return {"rows": rows, "years": years, "trades": trades, "false_positive": false_pos, "years_for_80pct": need}


def shocks(spec, prep, settings, base, mine: list[dict] | None = None) -> list[dict]:
    """The three ready shocks and the reader's own, each on the day it asks for."""
    run, out = tryout.Tested(prep, base, _daily(base.equity), edge.universe_return(prep.panel.close)), []
    for d in [*tryout.READY, *(mine or [])]:
        try:
            r = tryout.shock(spec, settings, d, run)
        except (Refusal, ValueError):  # a kept date can lie outside this run
            continue
        out.append({"shock": d["name"], "mine": d in (mine or []), **r["worst"]})
    return out


def moved_stops(spec, prep, settings, sig: C.Signals | None, runs: int, seed: int, reach: float = 0.3) -> list[engine.Result]:
    """Every stop moved at random for each entry, and target, trailing stop, break-even and longest holding time for each run, by up to `reach` either way; the whole account
    is traded again each time. Python carries no signals to hang a stop on, so its stop moves for each run too."""
    x, rng = spec.exits, np.random.default_rng([seed, 13])
    dist = None if sig is None else sig.stop_dist if x.stop_atr else prep.panel.close * x.stop if x.stop else None
    moving = {k: getattr(x, k) for k in ("target", "trail", "breakeven", "time_stop", *(("stop", "stop_atr") if sig is None else ())) if getattr(x, k)}
    if dist is None and not moving:
        return []

    def run():
        for _ in range(runs):
            moved = {k: v * (1 + rng.uniform(-reach, reach)) for k, v in moving.items()}
            if "time_stop" in moved:
                moved["time_stop"] = max(1, round(moved["time_stop"]))
            yield spec.model_copy(update={"exits": x.model_copy(update={k: min(v, 0.99) if k in ("trail", "stop") else v for k, v in moved.items()})}), None if dist is None else np.nan_to_num(dist * (1 + rng.uniform(-reach, reach, dist.shape)))

    return cores(lambda at: simulate(at[0], prep, settings, sig=None if sig is None else C.Signals(sig.entries, sig.exits, sig.score, sig.stop_dist if at[1] is None else at[1], sig.size_vol)), run())


def shifted_starts(spec, prep, settings, months=(0, 3, 6, 9, 12)) -> list[dict]:
    """The same rule started later: drops the first k months, nothing else changes."""
    out = []
    for k in months:
        lo = k * 21
        if lo >= len(prep.panel.dates) - 252:
            break
        eq = simulate(spec, prep, settings, lo=lo).equity
        out.append({"start": str(prep.panel.dates[lo].date()), "months_later": k, "sharpe": _sharpe(eq), "total_return": float(eq[-1] / eq[0] - 1)})
    return out


def related(spec, settings) -> dict:
    """The same rule on other names: the next band of liquid names (or the top names not in the list)."""
    from .backtest import _universe

    if settings.symbols:
        alt = [s for s in _universe(settings.model_copy(update={"symbols": [], "top_n": 100})) if s not in set(_universe(settings))][:50]
    else:
        wide = _universe(settings.model_copy(update={"top_n": settings.top_n * 2}))
        alt = wide[settings.top_n:]
    if len(alt) < 5:
        return {"status": "skipped", "reason": "no other names held"}
    st = settings.model_copy(update={"symbols": alt})
    try:
        pr = prepare(st)
        eq = simulate(spec, pr, st).equity
    except Refusal as e:
        return {"status": "skipped", "reason": e.reason}
    return {"status": "ok", "names": len(alt), "sharpe": _sharpe(eq), "total_return": float(eq[-1] / eq[0] - 1), "first": alt[0], "last": alt[-1]}
