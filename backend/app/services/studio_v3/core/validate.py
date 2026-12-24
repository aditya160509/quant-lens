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
from . import edge, engine, limits, store, tryout, verdict
from .backtest import FEW_TRADES, Refusal, _simulate_python, prepare, simulate
from .formula import History
from .spec import Settings, Strategy

PROFILES = {"check": {"noise": 8, "mcpt": 39, "search": 39, "random": 300, "windows": 4, "cells": 16, "splits": 200, "nudge": 8, "fills": 8, "steady": 24, "redrawn": 8, "stops": 8, "halves": 3},  # for testing the grade
            "quick": {"noise": 30, "mcpt": 99, "search": 39, "random": 500, "windows": 4, "cells": 16, "splits": 300, "nudge": 30, "fills": 10, "steady": 60, "redrawn": 40, "stops": 20, "halves": 5},
            "standard": {"noise": 100, "mcpt": 199, "search": 99, "random": 1000, "windows": 6, "cells": 25, "splits": 1000, "nudge": 100, "fills": 15, "steady": 120, "redrawn": 100, "stops": 60, "halves": 10},
            "full": {"noise": 300, "mcpt": 499, "search": 199, "random": 5000, "windows": 8, "cells": 49, "splits": 2000, "nudge": 200, "fills": 30, "steady": 300, "redrawn": 200, "stops": 120, "halves": 25}}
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


def played(spec, prep, settings, sig: C.Signals | None, seed: int, late: int = 0, missed: float = 0.0) -> engine.Result:
    """The account traded again with every decision late, or with a share of the entries never filled. Rules have their signals changed, Python (sig is None) its orders."""
    if sig is None:
        return _simulate_python(spec, prep, settings, orders={"late": late, "missed": missed, "seed": seed})
    if missed:
        sig = C.Signals(np.where(np.random.default_rng([seed, 14]).random(sig.entries.shape) < missed, 0, sig.entries).astype(sig.entries.dtype), sig.exits, sig.score, sig.stop_dist, sig.size_vol)
    return simulate(spec, prep, settings, sig=_shift(sig, late) if late else sig)


_POOL = ThreadPoolExecutor(max_workers=os.cpu_count() or 2, thread_name_prefix="validate")  # the engine and the Python children let go of the interpreter


def cores(work, items) -> list:
    """`work` over items, a few at a time, so worlds made one after another are never all in memory. The order, and so every random draw, stays the same."""
    items, out = iter(items), []
    while chunk := list(itertools.islice(items, 2 * (os.cpu_count() or 2))):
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
    fan = [{"date": str(dates[i].date()), "original": float(base[i] / cap), **{k: float(q[j, n]) for j, k in enumerate(("p5", "p25", "p50", "p75", "p95"))},
            **{f"{k}_gap": float(q[j, n] * cap / base[i] - 1) for j, k in ((0, "low"), (2, "middle"), (4, "high"))}} for n, i in enumerate(idx)]
    sr, b = np.array([_sharpe(e) for e in equities]), _sharpe(base)
    return fan, {"runs": len(equities), "profitable": float((eq[:, -1] > 1).mean()), "half_sharpe": float((sr >= 0.5 * b).mean()) if b > 0 else 0.0}


def vs_random(r: engine.Result, close: np.ndarray, n: int, seed: int, states: np.ndarray | None = None) -> dict:
    """Random entries with the strategy's own trade count, sides and holding times: where does the real mean trade return rank? With `states` (a label for each bar) each
    random entry falls in the same market state as the real one it stands for."""
    t = r.trades[r.trades[:, engine.T_REASON] != engine.R_OPEN]
    if len(t) < 10:
        return {"status": "skipped", "reason": "fewer than 10 closed trades"}
    rng = np.random.default_rng(seed)
    hold = np.maximum(1, (t[:, engine.T_EXIT_BAR] - t[:, engine.T_ENTRY_BAR]).astype(int))
    side = np.sign(t[:, engine.T_DIR])
    T, S = close.shape
    means, last = np.empty(n), T - hold.max() - 1
    like = None
    if states is not None:
        own, bars = states[t[:, engine.T_ENTRY_BAR].astype(int)], {lab: np.flatnonzero(states[:last] == lab) for lab in set(states)}
        like = [(np.flatnonzero(own == lab), at) for lab, at in bars.items() if (own == lab).any() and len(at)]
    for i in range(n):
        e = rng.integers(0, last, len(t))
        for mine, at in like or []:
            e[mine] = at[rng.integers(0, len(at), len(mine))]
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
    return {"status": "pass" if beat >= 0.95 else "fail", "beats": beat, "real": real, "random_median": float(np.median(means)), "means": means}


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


def trade_mc(pnl: np.ndarray, costs: np.ndarray, cap: float, mode: str, sims: int, seed: int, years: float, skip: float = 0.10) -> dict[str, np.ndarray]:
    """Vectorised Monte Carlo over the closed-trade pnl array (no re-simulation): final return, max drawdown (positive share) and trade Sharpe per run.
    Modes: shuffle, resample (with replacement), skip (drop a share at random), slip (extra 0-2x cost per trade). Chunked to bound memory."""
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
            keep = (rng.random((b, n)) >= skip).astype(float)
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
    return {"sharpe": sr, "effective_trials": n_eff, "raw_trials": ledger.get("raw", 1), "hurdle": hurdle, "dsr": dsr, "lottery_p95": float(np.percentile(noise_best, 95)), "best": noise_best,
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


def data_checks(panel, traded: np.ndarray, stuck: int = 5, jumped: float = 0.5, holed: float = 0.02, leaning: float = 6.0) -> list[dict]:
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
    rows = [("Prices outside the day's range", outside > 5, outside, "days"), ("Opens lean to one side of the day", np.abs(lean) > leaning, np.abs(lean), "standard errors"), (f"Price stuck for {stuck} days or more", longest >= stuck, longest, "days"),
            (f"A move above {jumped:.0%} in a day", (jump > jumped).sum(0) > 0, (jump > jumped).sum(0), "days"), ("Missing days", holes > holed, holes * 100, "% of days"), ("Days without volume", (live & ~(v > 0)).sum(0) > 0.01 * live.sum(0), (live & ~(v > 0)).sum(0), "days")]
    return [{"check": label, "ok": not bad.any(), "names": int(bad.sum()), "worst": names[int(np.nanargmax(size))] if bad.any() else None, "size": float(np.nanmax(size)) if bad.any() else 0.0, "unit": unit} for label, bad, size, unit in rows]


def moved_exits(trades: np.ndarray, close: np.ndarray, sims: int, seed: int, far: float = 0.3) -> tuple[float, np.ndarray]:
    """Entries kept, every exit moved at random by up to `far` of the time held (at least a day): the mean trade before, and in each run."""
    e, x, s = (trades[:, k].astype(int) for k in (engine.T_ENTRY_BAR, engine.T_EXIT_BAR, engine.T_SYM))
    side, reach = np.sign(trades[:, engine.T_DIR]), np.maximum(1, np.ceil(far * (x - e))).astype(int)
    filled = pd.DataFrame(close).ffill().to_numpy()
    cost = float(trades[:, engine.T_COSTS].sum() / max(np.abs(trades[:, engine.T_SHARES] * trades[:, engine.T_ENTRY_PX]).sum(), 1e-9))
    mean = lambda at: np.nanmean(side * (filled[at, s] / filled[e, s] - 1), axis=-1) - cost
    rng = np.random.default_rng([seed, 11])
    return float(mean(x)), np.concatenate([mean(np.clip(x + rng.integers(-reach, reach + 1, (min(500, sims - a), len(x))), e + 1, len(close) - 1)) for a in range(0, sims, 500)])


def fewer_wins(pnl: np.ndarray, cap: float, seed: int, sims: int = 1000, step: float = 0.05) -> dict | None:
    """The same trades winning less often: the middle and the near-worst return, and the win rate at which the profit is gone."""
    won, lost = pnl[pnl > 0], pnl[pnl <= 0]
    if len(won) < 5 or len(lost) < 5:
        return None
    n, rate, rng = len(pnl), len(won) / len(pnl), np.random.default_rng([seed, 12])
    rows = []
    for drop in (0, step, 2 * step, 3 * step):
        hits = rng.random((sims, n)) < max(0.0, rate - drop)
        total = np.where(hits, won[rng.integers(0, len(won), (sims, n))], lost[rng.integers(0, len(lost), (sims, n))]).sum(1) / cap
        rows.append({"win_rate": rate - drop, "median": float(np.median(total)), "p5": float(np.percentile(total, 5))})
    even = -lost.mean() / (won.mean() - lost.mean())
    return {"rows": rows, "win_rate": rate, "break_even": float(even)}


def run_validate(spec: Strategy, settings: Settings, sid: str | None = None, version: int | None = None, profile: str = "quick", weights: dict | None = None,
                 show_holdout: bool = False, actor: str = "human", progress=None, anchored: bool = False, purge: int = 5, reopt: bool = True, volume_cap: float = 0.01, sims: int = 1000,
                 rules: dict | None = None, prep=None, ledger: dict | None = None, only: list[str] | None = None) -> dict:
    """Every check of suite.CHECKS, then the verdict. `rules`: the reader's policy (verdict.policy). `prep`: other prices than the settings', used to test the grade itself.
    `ledger`: the tries to count, where they are not the strategy's own. `only`: the tests to run and grade; the rest are not run at all."""
    from . import suite

    stage = progress or (lambda *_: None)
    sims = max(1, min(int(sims or 1000), MAX_SIMS))
    rules = {**verdict.policy(), "shocks": tryout.own("shocks"), "markets": tryout.own("markets")} if rules is None else rules
    off = set(rules.get("off") or []) if only is None else set(verdict.TESTS) - set(only)
    if not C.compile_spec(spec)["ok"]:
        raise Refusal("The strategy does not compile.", ["fix the rule in Build"])
    if settings.holdout < rules.get("holdout", 0) and prep is None:
        settings = settings.model_copy(update={"holdout": rules["holdout"]})
    stage("load", 3)
    case = suite.Case(spec, settings, prep, sid=sid, ledger=ledger, prof=PROFILES.get(profile, PROFILES["quick"]))
    case.made["kept_shocks"], case.made["kept_markets"] = rules.get("shocks"), rules.get("markets")
    form = {"walk": {"anchored": anchored, "purge": purge, "reopt": reopt}, "matrix": {"anchored": anchored, "purge": purge, "reopt": reopt}, "execution": {"volume": volume_cap}, "trades": {"runs": sims}}
    asked = {k: {**form.get(k, {}), **((rules.get("options") or {}).get(k) or {})} for k in suite.CHECKS}
    todo = list(suite.CHECKS) if only is None else suite.wanted(only)
    tests, tables, charts, detail, took = [], {}, {}, {}, {}
    for n, key in enumerate(todo):
        stage(suite.CHECKS[key].stage.lower(), 5 + 90 * n / len(todo))
        a = suite.answer(case, key, asked[key], rules)
        tests += [t for t in a.tests if t["test"] not in off]
        tables.update(a.tables)
        charts.update(a.charts)
        detail.update(a.detail)
        took[key] = a.took
    dates, cap, daily, seed, years, few = case.dates, case.cap, case.daily, case.seed, case.years, case.few
    if only is None and case.own_world and sid:
        tables["peers"] = _peers(sid, case.prep, settings, daily, case.skill, case.market)

    grade_ = verdict.judge(tests, few)
    stage("hold-out", 97)
    looks = holdout_looks(sid)
    hold = {"status": "sealed", "from": case.prep.holdout_from, "looks": looks}
    if show_holdout and case.prep.holdout_from:
        from .live import band

        looks = open_holdout(sid, version, actor)
        full = prepare(settings, include_holdout=True)
        eq = simulate(spec, full, settings).equity
        cut = int(full.panel.dates.searchsorted(pd.Timestamp(case.prep.holdout_from)))
        after_ = _daily(eq[cut:])
        lo_, mid, hi_ = band(daily, len(after_), seed) if len(after_) > 5 else (np.zeros(1),) * 3
        got = np.cumprod(1 + after_) if len(after_) else np.ones(1)
        hold = {"status": "open", "from": case.prep.holdout_from, "looks": looks, "sharpe": _sharpe(eq[cut:]), "dev_sharpe": case.sharpe, "return": float(eq[-1] / eq[cut] - 1), "skill": edge.sharpe(edge.split(after_, edge.universe_return(full.panel.close)[cut:])[0]),
                "held": bool(len(after_) and got[-1] - 1 >= lo_[-1])}
        every = max(1, len(after_) // 250)
        charts["holdout"] = [{"date": str(full.panel.dates[cut + 1 + i].date()), "actual": float(got[i]), "low": float(1 + lo_[i]), "high": float(1 + hi_[i]), "middle": float(1 + mid[i])} for i in range(0, len(after_), every)]

    skipped = next((x for x in tests if x["status"] == "skipped"), None)
    lk, searched, change = detail.get("luck") or {}, len(case.grid(case.prof["cells"])[0]) > 1 if only is None else True, []
    if few:
        change.append(f"{FEW_TRADES - len(case.closed)} more closed trades")
    if (lk.get("track_record_years") or 0) > years:
        change.append(f"{lk['track_record_years'] - years:.0f} more years at this skill to rule out chance")
    if not spec.hypothesis.strip():
        change.append("a written reason in Build")
    if any(t["test"] == "survivors" and t["status"] in ("fail", "warn") for t in tests):
        change.append("names that stopped trading")
    if not searched:
        change.append("ranges on the parameters, so the search can be tested")
    tile_hash = hashlib.sha256(repr([(x["test"], x["status"], None if x["value"] is None else round(x["value"], 6)) for x in tests]).encode()).hexdigest()[:16]
    run_hash = hashlib.sha256(f"st03:{spec.hash()}:{settings.hash()}:{profile}:{sims}:{sorted(rules.items(), key=str)}".encode()).hexdigest()[:16]
    passed, done = sum(x["status"] == "pass" for x in tests), sum(x["status"] != "skipped" for x in tests)
    return {
        "feature_id": "st03", "status": "ok",
        "summary_cards": [{"label": "Grade", "value": grade_["grade"]}, {"label": "Tests passed", "value": f"{passed} of {done}"}, {"label": "Skill Sharpe", "value": case.skill_sharpe}, {"label": "Effective trials", "value": lk.get("effective_trials"), "unit": "trials"}],
        "charts": charts,
        "tables": {"tiles": tests, "verdict": [{k: x[k] for k in ("name", "question", "status", "value", "threshold", "finding")} for x in tests], **tables},
        "meta": {"headline": f"{grade_['grade']}: {grade_['reason']}", "grade": grade_, "tiles": tests, "holdout": hold, **detail,
                 "walk_forward_mode": {"anchored": anchored, "purge": purge, "reopt": reopt}, "options": {k: suite.options(k, asked[k], case.prof) for k in suite.CHECKS}, "took": took, "next_test": f"Run: {skipped['name']} ({skipped['reason']})" if skipped else None, "what_would_change": change,
                 "stress": detail.get("noise"), "profile": profile, "sims": sims, "seed": seed, "cost_breakeven": (detail.get("costs") or {}).get("break_even"), "policy": rules,
                 "total_return": float(case.base.equity[-1] / cap - 1), "metrics": {"sharpe": case.sharpe, "trades": len(case.base.trades)},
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


PLANTED = {"none": 0.0, "small": 0.0011, "clear": 0.0022}  # daily push of a planted edge


def planted(prep, rng: np.random.Generator, push: float = 0.0):
    """Real days in random order, so no rule can have skill there. With a push, each name is also carried up or down for about 80 days at a time, so a trend rule does."""
    bars = edge.shuffled(prep.sig_bars, rng)
    if push:
        flips = rng.random(bars["close"].shape) < 1 / 80
        drift = np.exp(np.cumsum(push * np.where(np.cumsum(flips, 0) % 2, -1, 1), 0))
        bars = bars.like({k: v * drift if k in ("open", "high", "low", "close") else v for k, v in bars.items()})
    return replace(prep, sig_bars=bars, panel=_panel_from(prep.panel, bars))


def grade_the_grade(spec: Strategy, settings: Settings, worlds: int = 40, rules: dict | None = None, progress=None, edge_there: str = "none") -> dict:
    """The same grade given to the same rule on markets made so that the answer is known. Without a planted edge, A or B is a mistake; with one, anything else may be."""
    prep, rng, got = prepare(settings), np.random.default_rng([settings.seed, 99]), []
    for i in range(worlds):
        if progress:
            progress(f"made market {i + 1} / {worlds}", 100 * i / worlds)
            if getattr(progress, "cancelled", lambda: False)():
                break
        try:
            got.append(run_validate(spec, settings.model_copy(update={"seed": settings.seed + i}), profile="check", rules=rules, prep=planted(prep, rng, PLANTED[edge_there]), sims=200, only=list(verdict.TESTS))["meta"]["grade"]["grade"])
        except Refusal:
            continue
    return {"worlds": len(got), "edge": edge_there, "grades": {g: got.count(g) for g in "ABCDF"}, "good": sum(g in "AB" for g in got) / len(got) if got else None}


def _panel_from(p, bars: dict[str, np.ndarray]):
    from . import data

    return data.Panel(p.dates, p.symbols, *(bars[f] if f in bars else getattr(p, f) for f in data.FIELDS))


def wf_matrix(curves, dates, anchored: bool, purge: int, reopt: bool, windows=(3, 4, 5, 6, 8), lengths=(1, 2, 3, 4, 5), need: float = 0.5) -> list[dict]:
    """Walk-forward across window counts × in-sample lengths: which combinations keep at least `need` of the earlier skill and stay above zero."""
    out = []
    for w in windows:
        for mult in lengths:
            if len(dates) // (w + mult) < 40:
                out.append({"windows": w, "in_sample_x": mult, "pass": None, "wfe": None})
                continue
            s, _, _ = walk_forward(curves, dates, w, anchored, purge, reopt, mult)
            out.append({"windows": w, "in_sample_x": mult, "wfe": s["wfe"], "oos_sharpe": s["oos_sharpe"], "pass": bool(s["wfe"] is not None and s["wfe"] >= need and s["oos_sharpe"] > 0)})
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


def power(days: int, trades: int, false_pos: float | None, wrong: float = 0.05, own: float | None = None) -> dict:
    """Chance a one-sided test that is wrong `wrong` of the time detects a true annual Sharpe on this many days, and the years it needs to be 80% sure."""
    from scipy.stats import norm

    years, bar = days / 252, float(norm.ppf(1 - wrong))
    asked = sorted({0.25, 0.5, 0.75, 1.0, *([round(own, 2)] if own else [])})
    rows = [{"true_sharpe": s, "detected": float(1 - norm.cdf(bar - s * math.sqrt(years))), "years_needed": float((bar + 0.842) ** 2 / s**2)} for s in asked]
    curve = [{"years": y, **{f"sharpe_{s:g}": float(1 - norm.cdf(bar - s * math.sqrt(y))) for s in asked}} for y in range(1, 41)]
    return {"rows": rows, "curve": curve, "years": years, "trades": trades, "false_positive": false_pos, "wrong": wrong, "years_for_80pct": {0.5: (bar + 0.842) ** 2 / 0.25, 1.0: (bar + 0.842) ** 2}}


def shocks(case, mine: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """The three ready shocks and the reader's own, each on the day it asks for, and the account around each."""
    out, lines = [], []
    for d in [*tryout.READY, *(mine or [])]:
        try:
            r = tryout.shock(case.spec, case.settings, d, case)
        except (Refusal, ValueError):  # a kept date can lie outside this run
            continue
        out.append({"shock": d["name"], "mine": d in (mine or []), **r["worst"]})
        lines += [{"shock": d["name"], **{k: x[k] for k in ("date", "tested", "shocked")}} for x in r["line"]]
    return out, lines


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
