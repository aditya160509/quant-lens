"""Plan, continued: a life in phases, each with its own mix and money, and several goals with days and an order of importance."""

from __future__ import annotations

import json

import numpy as np
from numba import njit

from ..core import plan
from .base import COUNT, MONEY, PCT, TEXT, Answer, Ctx, Opt, card, out
from .history import yardstick
from .plan import future


@njit(cache=True, nogil=True)
def _life(mixes, which, flow, start, paths, block, seed, inflation, fee):
    """Months drawn in blocks, the same month for every mix. `which` and `flow` say what is held and what goes in or out in each month."""
    np.random.seed(seed)
    n, months = mixes.shape[0], len(which)
    value, short = np.empty((paths, months + 1)), np.zeros(paths)
    out_at = np.full(paths, -1)
    for p in range(paths):
        v = start
        value[p, 0] = v
        at = np.random.randint(n)
        for m in range(months):
            v += flow[m]
            if v < 0:
                short[p] -= v
                if out_at[p] < 0:
                    out_at[p] = m
                v = 0.0
            v *= (1 + mixes[at, which[m]]) / (1 + inflation / 12) * (1 - fee / 12)
            value[p, m + 1] = v
            at = np.random.randint(n) if np.random.random() < 1 / block else (at + 1) % n
    return value, short, out_at


def _read(text: str, first: list[dict], what: str) -> list[dict]:
    try:
        rows = json.loads(text) if text.strip() else first
        assert isinstance(rows, list) and all(isinstance(r, dict) for r in rows)
    except (ValueError, AssertionError):
        raise ValueError(f"Could not read the {what}") from None
    if not 1 <= len(rows) <= 12:
        raise ValueError(f"Give one to twelve {what}")
    return rows


def _months(c: Ctx, name: str, past: np.ndarray) -> np.ndarray:
    """Months of a mix, given a return paid for its risk where the page assumes one, as the page does for the portfolio."""
    if not name.strip():
        return past
    _, line = yardstick(c, name)
    line = np.nan_to_num(line[c.start :])
    got = plan.months_of(plan.steady(line, c.cash, c.p["sharpe"]) if c.p["returns"] == "steady" else line)
    return got[: len(past)]


@card("plan", "phases", {"plan_phases": out("Your life in phases", "pfPhases", name=("Phase", TEXT, "group"), years=("Years", COUNT, "value"), mix=("Holds", TEXT, "group"), monthly=("A month", MONEY, "value"), low=("At its end, 1 in 20 worse", MONEY, "low"), middle=("Middle", MONEY, "value"), high=("1 in 20 better", MONEY, "high"), broke=("Run out by then", PCT, "value")),
                          "phase_paths": out("Through all of them", "pfPhasePaths", year=("Year", COUNT, "x"), low=("Low", MONEY, "low"), lower=("Lower quarter", MONEY, "low"), middle=("Middle", MONEY, "value"), upper=("Upper quarter", MONEY, "high"), high=("High", MONEY, "high"))},
      (Opt("rows", "Phases", "", kind="text"), Opt("paths", "Futures drawn", 4000, 500, 20000, 500)))
def phases(c: Ctx, o: dict) -> Answer:
    """One pot of money through all phases, in the same futures. The month drawn is the same for every mix, so a bad month is bad for each as it was. Everything is in today's money."""
    a, f = Answer(), future(c)
    first = [{"name": "Saving", "years": 20, "monthly": 1500, "mix": ""}, {"name": "Waiting", "years": 5, "monthly": 0, "mix": "60 SPY 40 AGG"}, {"name": "Spending", "years": 25, "monthly": -4000, "mix": "40 SPY 60 AGG"}]
    rows = [{"name": str(r.get("name") or f"Phase {i + 1}")[:40], "years": min(max(int(r.get("years") or 1), 1), 60), "monthly": float(r.get("monthly") or 0), "mix": str(r.get("mix") or "")[:120]} for i, r in enumerate(_read(o["rows"], first, "phases"))]
    if sum(r["years"] for r in rows) > 80:
        raise ValueError("The phases last more than 80 years together")
    names = list(dict.fromkeys(r["mix"] for r in rows))
    mixes = np.column_stack([_months(c, m, f.mix) for m in names])
    which = np.concatenate([np.full(r["years"] * 12, names.index(r["mix"])) for r in rows])
    flow = np.concatenate([np.full(r["years"] * 12, r["monthly"]) for r in rows])
    value, short, out_at = _life(np.ascontiguousarray(mixes), which, flow, float(f.plan.start), int(o["paths"]), 12.0, 7, f.plan.inflation, f.plan.fee)
    end = 0
    for r in rows:
        end += r["years"] * 12
        q = np.quantile(value[:, end], [0.05, 0.5, 0.95])
        a.tables.setdefault("plan_phases", []).append({**r, "mix": r["mix"] or c.book.doc.name, "own": r["mix"], "low": float(q[0]), "middle": float(q[1]), "high": float(q[2]), "broke": float(((out_at >= 0) & (out_at < end)).mean())})
    at = np.arange(0, end + 1, 12)
    q = np.quantile(value[:, at], [0.05, 0.25, 0.5, 0.75, 0.95], axis=0)
    a.tables["phase_paths"] = [{"year": i, **dict(zip(("low", "lower", "middle", "upper", "high"), map(float, q[:, i]), strict=True))} for i in range(len(at))]
    bad = out_at >= 0
    a.detail = {"rows": rows, "fails": float(bad.mean()), "gap": float(short[bad].mean()) if bad.any() else 0.0, "turns": np.cumsum([r["years"] for r in rows]).tolist(), "start": f.plan.start}
    return a


@njit(cache=True, nogil=True)
def _aims(mix, start, pay, pay_months, when, amount, rank, paths, block, seed, inflation, fee, grow):
    """Goals are paid on their day, in order of days. One that matters less is paid only if what is then left covers the more important ones still to come, were it to grow at `grow` a year until then."""
    np.random.seed(seed)
    n, k = len(mix), len(when)
    months = int(when.max()) + 1
    met, left = np.zeros((paths, k)), np.empty(paths)
    for p in range(paths):
        v = start
        at = np.random.randint(n)
        for m in range(months):
            if m < pay_months:
                v += pay
            for g in range(k):
                if when[g] == m:
                    keep = 0.0
                    for h in range(k):
                        if when[h] > m and rank[h] < rank[g]:
                            keep += amount[h] / (1 + grow) ** ((when[h] - m) / 12)
                    give = min(max(v - keep, 0.0), amount[g])
                    met[p, g] = give / amount[g]
                    v -= give
            v *= (1 + mix[at]) / (1 + inflation / 12) * (1 - fee / 12)
            at = np.random.randint(n) if np.random.random() < 1 / block else (at + 1) % n
        left[p] = v
    return met, left


@card("plan", "goals", {"plan_goals": out("Your goals", "pfGoals", name=("Goal", TEXT, "group"), year=("In years", COUNT, "x"), amount=("Costs today", MONEY, "value"), rank=("Importance", COUNT, "group"), chance=("Paid in full", PCT, "value"), part=("Of it paid, on average", PCT, "value"), need=("Pay in for 80%", MONEY, "value"))},
      (Opt("rows", "Goals", "", kind="text"), Opt("monthly", "Paid in each month", 1000, 0, 1e7, 100, unit="$"), Opt("grow", "Growth counted on for later goals, a year above prices", 0.03, 0, 0.15, 0.005, kind="share"), Opt("paths", "Futures drawn", 4000, 500, 20000, 500)))
def goals(c: Ctx, o: dict) -> Answer:
    """All goals share the portfolio. In each future every goal is paid on its day, unless that would leave too little for a more important one still to come."""
    a, f = Answer(), future(c)
    first = [{"name": "House", "year": 5, "amount": 100_000, "rank": 2}, {"name": "Studies", "year": 12, "amount": 80_000, "rank": 1}, {"name": "Retire", "year": 25, "amount": 1_000_000, "rank": 1}]
    rows = [{"name": str(r.get("name") or f"Goal {i + 1}")[:40], "year": min(max(float(r.get("year") or 1), 0.25), 60.0), "amount": max(float(r.get("amount") or 0), 1.0), "rank": min(max(int(r.get("rank") or 1), 1), 9)} for i, r in enumerate(_read(o["rows"], first, "goals"))]
    when, amount, rank = (np.array([r[k] for r in rows], float) for k in ("year", "amount", "rank"))
    when = np.round(when * 12).astype(np.int64)
    last = int(when.max())
    go = lambda pay, paths: _aims(f.mix, float(f.plan.start), float(pay), last, when, amount, rank, paths, 12.0, 7, f.plan.inflation, f.plan.fee, o["grow"])
    met, left = go(o["monthly"], int(o["paths"]))
    full = met >= 1 - 1e-9

    def need(j: int) -> float | None:
        chance = lambda pay: float((go(pay, 1500)[0][:, j] >= 1 - 1e-9).mean())
        if chance(0) >= 0.8:
            return 0.0
        lo, hi = 0.0, float(amount.sum() / max(when[j], 1) * 3)
        if chance(hi) < 0.8:
            return None
        for _ in range(12):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if chance(mid) >= 0.8 else (mid, hi)
        return hi

    a.tables["plan_goals"] = [{**r, "chance": float(full[:, j].mean()), "part": float(met[:, j].mean()), "need": need(j)} for j, r in enumerate(rows)]
    a.detail = {"rows": rows, "all": float(full.all(axis=1).mean()), "left": float(np.median(left)), "start": f.plan.start, "monthly": o["monthly"]}
    return a
