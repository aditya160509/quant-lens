"""Many candidates put through rounds, each on its own part of the past with its own bars. Only survivors go on, every one that falls keeps its reason, and all of them count as tries."""

from __future__ import annotations

import hashlib
import re

import numpy as np

from . import data, edge, engine, goals, levers, store, tryout, verdict
from . import validate as V
from .backtest import Refusal, prepare, simulate
from .spec import Settings, Strategy

READY = [{"name": "Screening", "from": 0, "to": 50, "needs": "trades >= 20, sharpe > 0.3, max_drawdown > -0.4", "tests": []}, {"name": "Skill", "from": 0, "to": 75, "needs": "", "tests": ["skill", "vs_random"]},
         {"name": "Out-of-sample", "from": 75, "to": 100, "needs": "sharpe > 0, trades >= 5", "tests": []}, {"name": "Robustness", "from": 0, "to": 100, "needs": "", "tests": ["noise", "delay", "costs", "fills"]}]
KNOWN = (*goals.NAMES, "skill")
MOST = 300


def checked(plan: list[dict]) -> list[dict]:
    if not 1 <= len(plan) <= 8:
        raise ValueError("A plan has 1 to 8 rounds")
    out = []
    for i, r in enumerate(plan):
        lo, hi, needs = float(r.get("from") or 0), float(r.get("to") if r.get("to") is not None else 100), goals.split(str(r.get("needs") or ""))
        if not 0 <= lo < hi <= 100:
            raise ValueError(f"Round {i + 1} needs a stretch between 0% and 100% of the past")
        for rule in needs:
            goals.check_expr(rule, KNOWN)
        tests = [t for t in r.get("tests") or [] if t in verdict.TESTS]
        if not needs and not tests:
            raise ValueError(f"Round {i + 1} asks nothing")
        out.append({"name": str(r.get("name") or f"Round {i + 1}")[:40], "from": lo, "to": hi, "needs": needs, "tests": tests})
    return out


def candidates(spec: Strategy, sid: str | None, settings_of: int, others: list[str]) -> list[dict]:
    """The strategy as saved, settings spread evenly over its ranges, and other saved strategies."""
    out = [{"name": spec.name, "strategy": sid, "params": {}, "spec": spec}]
    if settings_of:
        for p in V._cells(spec, settings_of)[:MOST]:
            if any(p[k] != float(spec.values()[k]) for k in p):
                out.append({"name": ", ".join(f"{k} {v:g}" for k, v in p.items()), "strategy": sid, "params": p, "spec": levers.written(spec, p)})
    out += [{"name": (s := store.get(o))["name"], "strategy": o, "params": {}, "spec": Strategy(**s["spec"])} for o in others if o != sid]
    if len(out) > MOST:
        raise ValueError(f"At most {MOST} candidates")
    return out


def run(spec: Strategy, settings: Settings, sid: str | None, plan: list[dict], settings_of: int = 16, others: list[str] | None = None, actor: str = "human", progress=None) -> dict:
    stage, plan = progress or (lambda *_: None), checked(plan)
    stopped = getattr(progress, "cancelled", lambda: False)
    field = candidates(spec, sid, settings_of, others or [])
    if len(field) < 2:
        raise Refusal("There is nothing to choose between.", ["give a parameter a range in Build", "or add another saved strategy"])
    whole = prepare(settings)  # the hold-out is not in it, and no round goes past its last day
    days = whole.panel.dates
    seen, trades_of, tries = np.zeros(len(days), bool), {}, []
    for c in field:  # every candidate is a try from the first round on, however early it falls
        try:
            r = simulate(c["spec"], whole, settings)
            daily = np.diff(r.equity) / r.equity[:-1]
        except Refusal as exc:
            c["out"] = {"round": 0, "reason": exc.reason}
            continue
        trades_of[id(c)] = len(r.trades)
        key = hashlib.sha256(f"rounds:{c['spec'].hash()}:{settings.hash()}:{data.data_version()}".encode()).hexdigest()[:16]
        tries.append((c["strategy"], {"hash": key, "sharpe": edge.sharpe(daily), "returns": daily[:: max(1, len(daily) // 500)]}))
    for owner in {o for o, _ in tries if o}:
        store.record_trials(owner, [t for o, t in tries if o == owner], actor, "rounds")
    counted = {"raw": len(field), "effective": store.effective_trials([t["returns"] for _, t in tries]) if len(tries) > 1 else 1.0, "trials": [{"sharpe": t["sharpe"]} for _, t in tries]}
    if sid:
        before = store.ledger(sid)
        counted = {**counted, "raw": max(counted["raw"], before["raw"]), "effective": max(counted["effective"], before["effective"])}

    left, rows = [c for c in field if "out" not in c], []
    for i, r in enumerate(plan):
        a, b = int(len(days) * r["from"] / 100), min(len(days) - 1, int(len(days) * r["to"] / 100) - 1)
        part = settings.model_copy(update={"start": str(days[a].date()), "end": str(days[b].date()), "holdout": 0.0})
        fresh, entered, prep = float(1 - seen[a:b + 1].mean()), len(left), None
        seen[a:b + 1] = True
        try:
            prep = prepare(part)
        except Refusal as exc:
            raise Refusal(f"{r['name']}: {exc.reason}", exc.causes) from exc
        market, dates = edge.universe_return(prep.panel.close), prep.panel.dates
        frame = goals.Frame(dates, 0, len(dates), prep.benchmark)
        for k, c in enumerate(left):
            if stopped():
                raise Refusal("Stopped.", ["it was cancelled"])
            stage(f"{r['name']}: {k + 1} of {entered}", 100 * (i + k / max(entered, 1)) / len(plan))
            try:
                got = simulate(c["spec"], prep, part)
                closed = got.trades[got.trades[:, engine.T_REASON] != engine.R_OPEN]
                m = goals.measure(got.equity, closed[:, engine.T_PNL], frame)
                m["skill"] = edge.sharpe(edge.split(np.diff(got.equity) / got.equity[:-1], market)[0])
                c.setdefault("marks", []).append({"round": r["name"], "sharpe": m["sharpe"], "skill": m["skill"], "trades": m["trades"], "max_drawdown": m["max_drawdown"]})
                fell = next((f"{_text(m, rule)}, needs {rule}" for rule in r["needs"] if not goals.arith(rule, m)), None)
                if not fell and r["tests"]:
                    v = V.run_validate(c["spec"], part, profile="check", prep=prep, sims=200, ledger=counted, only=r["tests"])
                    bad = next((t for t in v["meta"]["tiles"] if t["status"] != "pass"), None)
                    fell = (f"{bad['name']} {verdict.shown(bad['value'], bad['unit'])}, needs {bad['threshold']}" if bad["value"] is not None else f"{bad['name']} could not run: {bad['reason']}") if bad else None
            except Refusal as exc:
                fell = exc.reason
            if fell:
                c["out"] = {"round": i + 1, "reason": fell}
        left = [c for c in left if "out" not in c]
        rows.append({"round": r["name"], "from": str(days[a].date()), "to": str(days[b].date()), "entered": entered, "left": len(left), "fresh": fresh, "asks": [*r["needs"], *(verdict.NAMES[t] for t in r["tests"])]})
    show = [{"name": c["name"], "strategy": c["strategy"], "params": c["params"], "spec": c["spec"].model_dump(), "fell_in": plan[c["out"]["round"] - 1]["name"] if c.get("out", {}).get("round") else "Could not run" if "out" in c else None, "round": c["out"]["round"] if "out" in c else len(plan) + 1, "reason": c.get("out", {}).get("reason"),
             "last": (c.get("marks") or [None])[-1]} for c in field]
    return {"rounds": rows, "candidates": sorted(show, key=lambda c: (-c["round"], -((c["last"] or {}).get("skill") or -9))), "tries": len(field), "survived": len(left), "by_luck": _by_luck(plan, len(field))}


def _by_luck(plan: list[dict], n: int) -> float | None:
    """How many would come through by chance alone, from the tests whose pass bar is a known error rate; None when no round has one."""
    share, bars = 1.0, verdict.policy()["bars"]
    asked = {t for r in plan for t in r["tests"]}
    for key, chance in (("skill", None), ("mcpt", None), ("vs_random", "up")):
        if key in asked:
            good = float((bars.get(key) or [verdict.TESTS[key][3]])[0])
            share = min(share, 1 - good if chance else good)  # they ask much the same thing, so the strictest one is counted, not their product
    return n * share if share < 1 else None


def _text(m: dict, rule: str) -> str:
    """What the statistics a rule names really were: `sharpe 0.21`."""
    named = [(rule.find(k), k) for k in sorted(KNOWN, key=len, reverse=True) if re.search(rf"\b{k}\b", rule)]
    return " and ".join(f"{k} " + ("has no value" if (v := m.get(k)) is None else f"{v:,.0f}" if float(v).is_integer() else f"{v:.2f}") for _, k in sorted(named)) or "not met"


def kept_plans() -> list[dict]:
    return [{"name": "Four rounds", "rounds": READY}, *tryout.own("rounds")]
