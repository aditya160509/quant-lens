"""What a result is worth: how often luck does as well, the years still needed, ideas written before the test, and a hold-out that says only yes or no."""

from __future__ import annotations

import hashlib
import math
import time

import numba as nb
import numpy as np
import pandas as pd
from scipy.stats import norm

from app.services.shared.cores import every_core
from app.services.shared.stats import deflated_sharpe_hurdle

from . import engine, store
from .backtest import Refusal

QUESTIONS, FOR_AGENTS = 5, 3
SURE, CATCH = 1.645, 0.842  # one-sided 95%, seen four times in five
SEARCHED = 3.0  # what is found by searching needs a t of 3, not 1.65 (Harvey, Liu and Zhu 2016)
METRICS = {"sharpe": "Sharpe", "return": "Return", "drawdown": "Drawdown"}


@every_core
def _traded(moves: np.ndarray, real: np.ndarray, enter: np.ndarray, hold: np.ndarray, side: np.ndarray, sym: np.ndarray, start: int, cut: int, pool: int, seed: int) -> np.ndarray:
    """Sharpe of the real trades (first) and of `pool` sets of the same trades on random days and names, every trade the same size."""
    out = np.zeros(pool + 1)
    n, names = len(hold), moves.shape[1]
    for k in nb.prange(pool + 1):
        np.random.seed(seed + k)
        day = np.zeros(cut)
        for i in range(n):
            e, s = enter[i], sym[i]
            if k:
                for _ in range(20):  # a day on which that name had a price
                    e, s = np.random.randint(start, max(start + 1, cut - hold[i])), np.random.randint(0, names)
                    if real[e, s]:
                        break
            for t in range(e + 1, min(cut, e + hold[i] + 1)):
                day[t] += side[i] * moves[t, s]
        d = day[start:cut]
        sd = d.std()
        out[k] = d.mean() / sd * math.sqrt(252) if sd > 0 else 0.0
    return out


def random_search(trades: np.ndarray, close: np.ndarray, tries: float, start: int = 0, cut: int | None = None, seed: int = 7, pool: int = 1000) -> dict | None:
    """Search among strategies that trade at random as often, as long and on the same sides, with as many separate tries. How often does the best of them do as well as ours?
    Ours is measured the same way as they are, close to close, one size and no costs, so neither side starts ahead."""
    cut = cut or len(close)
    t = trades[(trades[:, engine.T_ENTRY_BAR] >= start) & (trades[:, engine.T_ENTRY_BAR] < cut - 1)] if len(trades) else trades
    if len(t) < 10:
        return None
    enter = t[:, engine.T_ENTRY_BAR].astype(np.int64)
    hold = np.clip(np.minimum(t[:, engine.T_EXIT_BAR].astype(np.int64), cut - 1) - enter, 1, max(1, (cut - start) // 2))
    moves = np.zeros_like(close)
    with np.errstate(all="ignore"):
        moves[1:] = np.nan_to_num(close[1:] / close[:-1] - 1, nan=0.0, posinf=0.0, neginf=0.0)
    pool = int(max(200, min(pool, 4e8 // max(1, int(hold.sum())))))
    got = _traded(moves, np.isfinite(close), enter, hold, np.sign(t[:, engine.T_DIR]), t[:, engine.T_SYM].astype(np.int64), start, cut, pool, seed)
    ours, luck, n = float(got[0]), got[1:], max(1.0, float(tries))
    mid, wide = float(luck.mean()), float(luck.std()) or 1e-9
    share = float((luck >= ours).mean())
    one = share if share * pool >= 10 else float(norm.sf((ours - mid) / wide))  # beyond the pool, its tail
    best = 0.5 ** (1 / n)
    return {"tries": round(n, 1), "ours": ours, "best": float(np.quantile(luck, best)) if (1 - best) * pool >= 10 else mid + wide * float(norm.ppf(best)), "one": mid, "as_good": float(-math.expm1(n * math.log1p(-min(one, 1 - 1e-12)))), "pool": pool}


# Ideas ---------------------------------------------------------------------------------------------------------------

def ideas(sid: str) -> list[dict]:
    return store.kv_get(f"ideas:{sid}", [])


def write_idea(sid: str, text: str, metric: str, op: str, value: float, actor: str) -> list[dict]:
    """An idea and what would prove it wrong. It cannot be changed afterwards, only followed by another."""
    if metric not in METRICS or op not in ("below", "above") or not math.isfinite(value):
        raise Refusal("Say what would prove it wrong.", ["for example a Sharpe below 0.3"])
    if len(text.strip()) < 20:
        raise Refusal("Say in a sentence why it should work.", [])
    kept = [*ideas(sid), {"text": text.strip()[:2000], "metric": metric, "op": op, "value": value, "at": time.time(), "tries": store.ledger(sid, detail=False)["raw"], "actor": actor}]
    store.kv_set(f"ideas:{sid}", kept)
    store.log(actor, "idea", sid, {"metric": metric, "op": op, "value": value})
    return kept


def judged(idea: dict, got: dict[str, float | None]) -> bool | None:
    """True while the idea stands, false when the result it named has come."""
    v = got.get(idea["metric"])
    return None if v is None else not (v < idea["value"] if idea["op"] == "below" else v > idea["value"])


# Evidence ------------------------------------------------------------------------------------------------------------

def evidence(sid: str | None, sharpe: float | None, days: int, ledger: dict, got: dict[str, float | None] | None = None) -> dict | None:
    """How much a result proves: tries behind it, years of new days needed to be sure of it, and what was seen of the hold-out."""
    if sharpe is None or days < 60:
        return None
    years, kept, looks = days / 252, ideas(sid) if sid else [], store.kv_get(f"holdout:{sid}", []) if sid else []
    first = bool(kept and kept[0]["tries"] == 0)
    tries = max(1.0, float(ledger.get("effective") or 1))
    luck = deflated_sharpe_hurdle(max(2, round(tries)), 1 / years) if tries >= 1.5 else 0.0
    left = sharpe - luck  # what is there once the best of so many tries is taken off
    bar = SURE if first else SEARCHED if tries >= 1.5 else SURE
    asked = [x for x in looks if x.get("asked")]
    return {"tries": ledger.get("raw", 1), "separate": round(tries, 1), "luck": luck, "left": left, "years": years, "years_needed": ((SURE + CATCH) / left) ** 2 if left > 0.05 else None,
            "first": first, "t": sharpe * math.sqrt(years), "bar": bar, "proven": left * math.sqrt(years) >= SURE and sharpe * math.sqrt(years) >= bar,
            "idea": {**kept[-1], "stands": judged(kept[-1], got or {"sharpe": sharpe})} if kept else None,
            "holdout": {"state": "seen" if len(asked) < len(looks) else "asked" if asked else "sealed", "asked": len(asked), "left": max(0, QUESTIONS - len(asked))}}


# The hold-out --------------------------------------------------------------------------------------------------------

def ask(spec, settings, sid: str | None, version: int | None, actor: str, metric: str = "expected", at: float = 0.0) -> dict:
    """One yes or no about the sealed days. Five questions for each strategy, three of them for agents. The answer never carries a number."""
    from . import validate as V
    from .backtest import prepare, simulate
    from .live import band

    if not sid:
        raise Refusal("Save the strategy before asking about its hold-out.", ["questions are counted for each saved strategy"])
    if metric != "expected" and metric not in METRICS:
        raise Refusal("That cannot be asked.", ["expected", *METRICS])
    prep = prepare(settings)
    if not prep.holdout_from:
        raise Refusal("No days were held back.", ["set a hold-out"])
    looks = V.holdout_looks(sid)
    asked = [x for x in looks if x.get("asked")]
    same = hashlib.sha256(f"{spec.hash()}:{settings.hash()}:{metric}:{round(float(at), 4) if metric != 'expected' else ''}".encode()).hexdigest()[:16]
    done = next((x for x in asked if x.get("hash") == same), None)
    if done is None:
        if len(asked) >= QUESTIONS:
            raise Refusal(f"All {QUESTIONS} questions about this hold-out are used.", ["new days answer new questions"])
        if actor.startswith("agent") and sum(x["actor"].startswith("agent") for x in asked) >= FOR_AGENTS:
            raise Refusal(f"Agents have used their {FOR_AGENTS} questions.", ["a person can still ask from Validate"])
        eq = simulate(spec, prepare(settings, include_holdout=True), settings).equity
        cut = int(prep.panel.dates.searchsorted(pd.Timestamp(prep.holdout_from)))
        eq, seen = eq[max(0, min(cut, len(prep.panel.dates)) - 1):], V._daily(simulate(spec, prep, settings).equity)
        after = V._daily(eq)
        if len(after) < 20:
            raise Refusal("The hold-out is too short to ask about.", ["hold back more days"])
        got = {"return": float(eq[-1] / eq[0] - 1), "sharpe": V._sharpe(eq), "drawdown": float((eq / np.maximum.accumulate(eq) - 1).min())}
        passed = got["return"] >= float(band(seen, len(after), settings.seed)[0][-1]) if metric == "expected" else got[metric] >= (-abs(at) if metric == "drawdown" else at)
        done = {"actor": actor, "version": version, "at": time.time(), "asked": metric, "limit": None if metric == "expected" else at, "passed": bool(passed), "hash": same}
        looks = [*looks, done]
        store.kv_set(f"holdout:{sid}", looks)
        store.log(actor, "ask_holdout", sid, {"version": version, "asked": metric, "limit": at})
        asked = [*asked, done]
    mine = sum(x["actor"].startswith("agent") for x in asked)
    left = QUESTIONS - len(asked)
    return {"passed": done["passed"], "asked": metric, "limit": done["limit"], "left": min(left, FOR_AGENTS - mine) if actor.startswith("agent") else left, "from": prep.holdout_from, "seen": len(asked) < len(looks)}
