"""The verdict: four questions asked in order, each answered by its own tests. A later question cannot buy back an earlier one.

The old grade was a weighted average. On shuffled prices, where no rule can have skill, it gave B or better to 21 of 24 strategies, because most tests asked only
whether money was made. Here a strategy that shows no skill stops at D however many other tests it passes."""

from __future__ import annotations

import math

from . import store

QUESTIONS = {"edge": "Is there an edge", "luck": "Is it more than luck", "stress": "Does it survive small changes", "trust": "Can this test be trusted"}
# key: (name, question, decides, pass bar, warn bar, higher is better, unit). `decides`: a fail here fails the question; others need a majority.
TESTS = {
    "skill": ("Beyond the market", "edge", True, 0.05, 0.15, False, "p"),
    "mcpt": ("Shuffled prices", "edge", True, 0.05, 0.15, False, "p"),
    "vs_random": ("Random entries", "edge", False, 0.95, 0.80, True, "pct"),
    "dsr": ("After every try", "luck", True, 0.95, 0.80, True, "pct"),
    "search": ("Same search on shuffled prices", "luck", False, 0.05, 0.15, False, "p"),
    "spa": ("Best of the settings", "luck", False, 0.10, 0.25, False, "p"),
    "walk_forward": ("Walk-forward", "luck", False, 0.50, 0.25, True, "pct"),
    "splits": ("Random unseen parts", "luck", False, 0.80, 0.60, True, "pct"),
    "noise": ("Altered prices", "stress", False, 0.60, 0.30, True, "pct"),
    "parameters": ("Nearby settings", "stress", False, 0.70, 0.50, True, "pct"),
    "nudge": ("Settings nudged", "stress", False, 0.60, 0.30, True, "pct"),
    "delay": ("One bar late", "stress", False, 0.50, 0.25, True, "pct"),
    "costs": ("Costs it can bear", "stress", False, 2.0, 1.25, True, "x"),
    "fills": ("Missed and worse fills", "stress", False, 0.60, 0.30, True, "pct"),
    "stops": ("Stops and targets moved", "stress", False, 0.60, 0.30, True, "pct"),
    "exits": ("Exits moved", "stress", False, 0.60, 0.30, True, "pct"),
    "skip_trades": ("Trades skipped", "stress", False, 0.0, -0.25, True, "num"),
    "regimes": ("Every market state", "stress", False, 0.0, -0.3, True, "num"),
    "unseen": ("Other half of the names", "stress", False, 0.50, 0.0, True, "pct"),
    "redrawn": ("Redrawn history", "stress", False, 0.80, 0.60, True, "pct"),
    "members": ("Without its best member", "stress", False, 0.50, 0.25, True, "pct"),
    "together": ("Members stay apart", "stress", False, 0.50, 0.70, False, "num"),
    "invariants": ("Your own rules", "trust", True, 0, 0, False, "int"),
    "lookahead": ("No peeking ahead", "trust", True, 0, 0, False, "int"),
    "data": ("Price data", "trust", False, 0, 3, False, "int"),
    "sample": ("Enough trades", "trust", False, 100, 30, True, "int"),
    "one_trade": ("Without the best trade", "trust", False, 0.0, -0.02, True, "pct"),
    "reason": ("A written reason", "trust", False, 1, 0, True, "bool"),
}
NAMES = {k: v[0] for k, v in TESTS.items()}
GRADES = "ABCDF"


def policy() -> dict:
    """The reader's own bars, which tests decide, tests left out, and the grade needed to go live."""
    p = store.kv_get("validation_policy", {}) or {}
    return {"bars": dict(p.get("bars") or {}), "decides": dict(p.get("decides") or {}), "off": [k for k in p.get("off") or [] if k in TESTS], "gate": p.get("gate") if p.get("gate") in tuple(GRADES) else None,
            "holdout": min(0.5, max(0.0, float(p.get("holdout") or 0)))}


def save_policy(new: dict) -> dict:
    bars = {}
    for k, v in (new.get("bars") or {}).items():
        if k not in TESTS:
            raise ValueError(f"There is no test called {k}")
        good, warn = float(v[0]), float(v[1])
        if (good < warn) if TESTS[k][5] else (good > warn):
            raise ValueError(f"{NAMES[k]}: the warning bar must be easier than the pass bar")
        bars[k] = [good, warn]
    store.kv_set("validation_policy", {**new, "bars": bars})
    return policy()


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
            "threshold": f"{'at least' if up else 'at most'} {show(good)}", "finding": finding, "reason": reason, "weight": 1, **more}


def judge(tests: list[dict], few: bool) -> dict:
    """Grade, the four answers, and the reasons. F: it loses or the test is broken. D: no edge shown. C: an edge that luck can explain, or too little to go on.
    B: an edge that breaks easily. A: all four hold."""
    said = {}
    for q, label in QUESTIONS.items():
        mine = [t for t in tests if t["question"] == q and t["status"] != "skipped"]
        broken = [t for t in mine if t["decides"] and t["status"] == "fail"]
        rest = [t for t in mine if not t["decides"]]
        points = sum({"pass": 1, "warn": 0.5}.get(t["status"], 0) for t in rest)
        weak = [t for t in mine if t["decides"] and t["status"] == "warn"]
        state = "none" if not mine else "no" if broken or (rest and points < len(rest) / 2) else "maybe" if weak or (rest and points < len(rest) * 0.75) else "yes"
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
