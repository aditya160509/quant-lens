"""The verdict: four questions asked in order, each answered by its own tests. A later question cannot buy back an earlier one.

The old grade was a weighted average. On shuffled prices, where no rule can have skill, it gave B or better to 21 of 24 strategies, because most tests asked only
whether money was made. Here a strategy that shows no skill stops at D however many other tests it passes."""

from __future__ import annotations

import json
import math
from pathlib import Path

from . import store

QUESTIONS = {"edge": "Is there an edge", "luck": "Is it more than luck", "stress": "Does it survive small changes", "trust": "Can this test be trusted"}
# key: (name, question, decides, pass bar, warn bar, higher is better, unit). `decides`: a fail here fails the question; others need a majority.
TESTS = {
    "skill": ("Skill beyond the market", "edge", True, 0.05, 0.15, False, "p"),
    "mcpt": ("Shuffled prices", "edge", True, 0.05, 0.15, False, "p"),
    "vs_random": ("Random entries", "edge", False, 0.95, 0.80, True, "pct"),
    "dsr": ("Luck, after every try", "luck", True, 0.95, 0.80, True, "pct"),
    "search": ("Shuffled prices, whole search", "luck", False, 0.05, 0.15, False, "p"),
    "spa": ("Luck, best setting", "luck", False, 0.10, 0.25, False, "p"),
    "walk_forward": ("Walk-forward", "luck", False, 0.50, 0.25, True, "pct"),
    "splits": ("Random out-of-sample", "luck", False, 0.80, 0.60, True, "pct"),
    "noise": ("Altered price history", "stress", False, 0.60, 0.30, True, "pct"),
    "parameters": ("Parameter range", "stress", False, 0.70, 0.50, True, "pct"),
    "nudge": ("Parameters nudged", "stress", False, 0.60, 0.30, True, "pct"),
    "delay": ("Late entry", "stress", False, 0.50, 0.25, True, "pct"),
    "costs": ("Break-even costs", "stress", False, 2.0, 1.25, True, "x"),
    "fills": ("Missed and poor fills", "stress", False, 0.60, 0.30, True, "pct"),
    "stops": ("Stops and targets moved", "stress", False, 0.60, 0.30, True, "pct"),
    "exits": ("Exits moved", "stress", False, 0.60, 0.30, True, "pct"),
    "skip_trades": ("Trades skipped", "stress", False, 0.0, -0.25, True, "num"),
    "regimes": ("Weakest market regime", "stress", False, 0.0, -0.3, True, "num"),
    "unseen": ("Halves of the names", "stress", False, 0.50, 0.0, True, "pct"),
    "redrawn": ("Redrawn price history", "stress", False, 0.80, 0.60, True, "pct"),
    "members": ("Without the best member", "stress", False, 0.50, 0.25, True, "pct"),
    "together": ("Risk cut by holding together", "stress", False, 0.10, 0.05, True, "pct"),
    "invariants": ("Strategy invariants", "trust", True, 0, 0, False, "int"),
    "lookahead": ("No look-ahead", "trust", True, 0, 0, False, "int"),
    "data": ("Data quality", "trust", False, 0, 3, False, "int"),
    "survivors": ("Names that stopped trading", "trust", True, 0.15, 0.05, True, "pct"),
    "sample": ("Enough trades", "trust", False, 100, 30, True, "int"),
    "one_trade": ("Without the best trade", "trust", False, 0.0, -0.02, True, "pct"),
    "reason": ("A written reason", "trust", False, 1, 0, True, "bool"),
}
NAMES = {k: v[0] for k, v in TESTS.items()}
MEASURED = json.loads(Path(__file__).with_name("grade_measured.json").read_text())  # written by scripts/measure_grades.py: how often the grade is wrong, and how much each test adds to the others
GRADES = "ABCDF"


def policy() -> dict:
    """The reader's own bars, which tests decide, tests left out, and the grade needed to go live."""
    p = store.kv_get("validation_policy", {}) or {}
    return {"bars": dict(p.get("bars") or {}), "options": {k: dict(v) for k, v in (p.get("options") or {}).items()}, "decides": dict(p.get("decides") or {}), "off": [k for k in p.get("off") or [] if k in TESTS], "gate": p.get("gate") if p.get("gate") in tuple(GRADES) else None,
            "holdout": min(0.5, max(0.0, float(p.get("holdout") or 0)))}


def checked(new: dict) -> dict:
    """A policy with every bar and setting known and in reach."""
    bars = {}
    for k, v in (new.get("bars") or {}).items():
        if k not in TESTS:
            raise ValueError(f"There is no test called {k}")
        good, warn = float(v[0]), float(v[1])
        if (good < warn) if TESTS[k][5] else (good > warn):
            raise ValueError(f"{NAMES[k]}: the warning bar must be easier than the pass bar")
        bars[k] = [good, warn]
    options = {k: o for k, given in (new.get("options") or {}).items() if (o := changed(k, given))}
    return {"bars": bars, "decides": dict(new.get("decides") or {}), "off": [t for t in new.get("off") or [] if t in TESTS], "gate": new.get("gate"), "holdout": float(new.get("holdout") or 0), "options": options}


def save_policy(new: dict) -> dict:
    store.kv_set("validation_policy", checked({**new, "options": new.get("options") if new.get("options") is not None else policy()["options"]}))
    return policy()


def changed(key: str, given: dict) -> dict:
    """The settings of one check that differ from their start."""
    from . import suite
    from .validate import PROFILES

    if key not in suite.CHECKS:
        raise ValueError(f"There is no check called {key}")
    known, start = {o.key: o for o in suite.CHECKS[key].opts}, PROFILES["quick"]
    if strange := set(given) - set(known):
        raise ValueError(f"{key} has no setting called {', '.join(sorted(strange))}")
    return {k: now for k, v in given.items() if v is not None and (now := known[k].read(v, start)) != known[k].read(None, start)}


def save_options(key: str, given: dict) -> dict:
    """Keeps the reader's settings for one check, so every validation from now on uses them. Nothing that differs from the start clears them."""
    now, kept = policy(), changed(key, given)
    store.kv_set("validation_policy", {**now, "options": {k: v for k, v in {**now["options"], key: kept}.items() if v}})
    return policy()


def shown(value: float | None, unit: str) -> str:
    """A test's number in its own unit."""
    return "no value" if value is None else {"pct": lambda v: f"{v:.0%}", "p": lambda v: f"p {v:.2f}", "x": lambda v: f"{v:g} times", "int": lambda v: f"{v:,.0f}", "bool": lambda v: "yes" if v else "no"}.get(unit, lambda v: f"{v:.2f}")(value)


def answer(key: str, value: float | None, finding: str = "", reason: str = "", rules: dict | None = None, **more) -> dict:
    """One test's result: pass, warn or fail against its bars, or skipped with the reason."""
    name, question, decides, good, warn, up, unit = TESTS[key]
    rules = rules or {}
    good, warn = rules.get("bars", {}).get(key, (good, warn))
    if value is None or math.isnan(value):
        status = "skipped"
    else:
        ok = lambda bar: value >= bar if up else value <= bar
        status = "pass" if ok(good) else "warn" if ok(warn) and warn != good else "fail"
    show = {"pct": lambda v: f"{v:.0%}", "p": lambda v: f"p {v:g}", "x": lambda v: f"{v:g}x"}.get(unit, lambda v: f"{v:g}")
    return {"test": key, "name": name, "question": question, "decides": rules.get("decides", {}).get(key, decides), "status": status, "value": None if status == "skipped" else float(value), "good": good, "warn": warn, "up": up, "unit": unit,
            "threshold": f"{'at least' if up else 'at most'} {show(good)}", "finding": finding, "reason": reason, "weight": MEASURED["weights"].get(key, 1.0), **more}


def judge(tests: list[dict], few: bool) -> dict:
    """Grade, the four answers, and the reasons. F: it loses or the test is broken. D: no edge shown. C: an edge that luck can explain, or too little to go on.
    B: an edge that breaks easily. A: all four hold."""
    said = {}
    for q, label in QUESTIONS.items():
        mine = [t for t in tests if t["question"] == q and t["status"] != "skipped"]
        broken = [t for t in mine if t["decides"] and t["status"] == "fail"]
        rest = [t for t in mine if not t["decides"]]
        points, most = sum(t["weight"] * {"pass": 1, "warn": 0.5}.get(t["status"], 0) for t in rest), sum(t["weight"] for t in rest)  # tests that say the same thing share one vote
        weak = [t for t in mine if t["decides"] and t["status"] == "warn"]
        state = "none" if not mine else "no" if broken or (rest and points < most / 2) else "maybe" if weak or (rest and points < most * 0.75) else "yes"
        worst = sorted((t for t in mine if t["status"] in ("fail", "warn")), key=lambda t: (t["status"] != "fail", not t["decides"]))
        said[q] = {"question": label, "state": state, "passed": sum(t["status"] == "pass" for t in mine), "of": len(mine), "why": worst[0]["finding"] if worst else ""}
    state = {q: s["state"] for q, s in said.items()}
    dead = [t for t in tests if t["test"] in ("invariants", "lookahead") and t["status"] == "fail"]
    if dead:
        letter, reason = "F", dead[0]["finding"]
    elif state["edge"] in ("no", "none"):
        skill = next((t for t in tests if t["test"] == "skill"), None)
        letter = "F" if skill and skill["status"] == "fail" and skill.get("sharpe", 0) <= 0 else "D"
        reason = said["edge"]["why"] or "no test of the edge could run"
    elif state["luck"] == "no" or state["edge"] == "maybe":
        q = "luck" if state["luck"] == "no" else "edge"
        letter, reason = "C", said[q]["why"]
    elif state["stress"] == "no" or state["trust"] == "no" or state["luck"] != "yes":
        q = next(k for k in ("stress", "trust", "luck") if state[k] in (("no",) if k != "luck" else ("maybe", "none")))
        letter, reason = "B", said[q]["why"] or "the luck tests could not run"
    else:
        letter, reason = "A", "an edge that luck does not explain and small changes do not break"
    cap = "C" if few else None
    if cap and letter < cap:
        letter, reason = cap, "too few trades to say more"
    done = [t for t in tests if t["status"] != "skipped"]
    weight = lambda t: (not t["decides"], list(QUESTIONS).index(t["question"]))
    speaks = lambda states, order: [{"test": t["name"], "finding": t["finding"], "status": t["status"]} for t in sorted((t for t in done if t["status"] in states and t["finding"] and t["test"] not in ("sample", "reason", "lookahead", "invariants")), key=order)[:3]]
    return {"for": speaks(("pass",), weight), "against": speaks(("fail", "warn"), lambda t: (t["status"] != "fail", *weight(t))), "grade": letter, "score": sum(t["status"] == "pass" for t in done) / len(done) if done else None, "reason": reason, "cap": cap, "questions": said}
