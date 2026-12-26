"""What causes what, drawn by the reader: which controls the drawing asks for, which it forbids, and what in the data speaks against it."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import Answer, Cannot, Frame, In, num, study
from .regression import digits

Arrows = set[tuple[str, str]]


def _before(arrows: Arrows, names: set[str]) -> set[str]:
    """These and everything that leads to them."""
    seen, todo = set(names), list(names)
    while todo:
        v = todo.pop()
        for a, b in arrows:
            if b == v and a not in seen:
                seen.add(a)
                todo.append(a)
    return seen


def _after(arrows: Arrows, name: str) -> set[str]:
    return _before({(b, a) for a, b in arrows}, {name}) - {name}


def cut(arrows: Arrows, x: str, y: str, given: set[str]) -> bool:
    """True when nothing links x and y once `given` is known. By the moral graph of what leads to them."""
    keep = _before(arrows, {x, y} | given)
    part = {(a, b) for a, b in arrows if a in keep and b in keep}
    near: dict[str, set[str]] = {v: set() for v in keep}
    for a, b in part:
        near[a].add(b)
        near[b].add(a)
    for v in keep:
        for a, b in combinations([a for a, b in part if b == v], 2):
            near[a].add(b)
            near[b].add(a)
    seen, todo = {x}, [x]
    while todo:
        for v in near[todo.pop()] - seen - given:
            if v == y:
                return False
            seen.add(v)
            todo.append(v)
    return True


def _loop(arrows: Arrows) -> list[str]:
    left = set(arrows)
    while left:
        ends = {b for _, b in left}
        gone = {(a, b) for a, b in left if a not in ends}
        if not gone:
            return sorted({a for a, _ in left} & ends)
        left -= gone
    return []


def _partial(d: pd.DataFrame, a: str, b: str, given: list[str]) -> tuple[float, float, int]:
    q = d[[a, b, *given]].dropna()
    M = np.column_stack([np.ones(len(q)), q[given]])
    e, g = (q[c].to_numpy() - M @ np.linalg.lstsq(M, q[c].to_numpy(), rcond=None)[0] for c in (a, b))
    r = float((e * g).sum() / max(np.sqrt((e**2).sum() * (g**2).sum()), 1e-300))
    df = len(q) - 2 - len(given)
    # robust to unequal spread: the t of e on g with its own error
    t = (e * g).sum() / max(np.sqrt(((e * g) ** 2).sum()), 1e-300)
    return r, float(2 * stats.t.sf(abs(t), max(df, 1))), len(q)


@study("drawn", "causal", "Before you start", "What must I hold constant, and what must I not?", "Causal diagram, back-door rule", (
    In("arrows", "Arrows", "text", help="One on each line: Size -> Return"), In("x", "Cause", "text"), In("y", "Result", "text")), needs_data=False,
    words="dag directed acyclic graph confounder collider mediator bad control back door adjustment set pearl causal diagram controls", mistakes=("Drawing only the arrows you can measure. Draw the others too.", "Holding constant something the cause itself changes.", "Adding every column as a control."))
def drawn(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """You draw what leads to what, also what you cannot measure. It says which controls make the comparison fair, which would spoil it, and where your own data disagree with the drawing."""
    arrows: Arrows = set()
    for line in (o["arrows"] or "").splitlines():
        parts = [p.strip() for p in line.replace("→", "->").split("->")]
        if len(parts) >= 2 and all(parts):
            arrows |= set(zip(parts, parts[1:]))
    x, y = (o["x"] or "").strip(), (o["y"] or "").strip()
    names = sorted({v for e in arrows for v in e})
    if not arrows:
        raise Cannot("Draw at least one arrow")
    if any(p == q for p, q in arrows):
        raise Cannot("An arrow must go from one thing to another")
    if x not in names or y not in names or x == y:
        raise Cannot("Choose the cause and the result from the names in your drawing")
    if back := _loop(arrows):
        raise Cannot(f"The arrows go in a circle through {', '.join(back)}. Give each its own time, such as {back[0]} last year and {back[0]} this year")
    if len(names) > 30:
        raise Cannot(f"{len(names)} names are too many to work through. Keep the 30 that matter")
    by = {f.label(c).lower(): c for c in f.df} | {c.lower(): c for c in f.df}
    has = {v: by[v.lower()] for v in names if v.lower() in by} if len(f.df) else {}
    seen = set(has) if has else set(names)
    down = _after(arrows, x)
    if y not in down:
        a.check("The cause leads to the result", False, f"In this drawing no path of arrows goes from {x} to {y}, so any link between them is not its effect.", "Add the arrow you want to test.")
    open_ = {(p, q) for p, q in arrows if p != x}  # what links them besides the arrows out of x
    may = sorted((_before(arrows, {x, y}) - down - {x, y}) & seen)
    sets: list[tuple[str, ...]] = []
    for k in range(len(may) + 1):
        if len(may) > 14 and k > 4:
            break
        for c in combinations(may, k):
            if not any(set(s) <= set(c) for s in sets) and cut(open_, x, y, set(c)):
                sets.append(c)
        if len(sets) >= 8:
            break
    others = [v for v in names if v not in (x, y)]
    middle = {v for v in down if y in _after(arrows, v)}
    say, best_ = {}, bool(sets)
    needed = set(sets[0]) if sets else set()
    for v in others:
        both = {p for p, q in arrows if q == v}
        if v in middle:
            say[v] = ("Leave out", f"{x} works through it. Holding it constant takes away part of the effect.")
        elif v in down:
            say[v] = ("Leave out", f"It is a result of {x}, so holding it constant bends the comparison.")
        elif v in needed:
            say[v] = ("Hold constant", f"It lies behind both {x} and {y}.")
        elif sets and not cut(open_, x, y, needed | {v}):
            say[v] = ("Leave out", f"{' and '.join(sorted(both)[:2])} both lead to it. Holding it constant links things that are not linked.")
        elif v not in seen:
            say[v] = ("Not measured", "It is not in your data.")
        elif v in _before(arrows, {y}) - _before(arrows, {x}):
            say[v] = ("May be added", f"It moves {y} and not {x}. It makes the answer more exact, not fairer.")
        elif cut(open_ | set(), v, y, needed) and v in _before(arrows, {x}):
            say[v] = ("Leave out", f"It moves {x} only. Holding it constant makes the answer less exact, and worse if something is missing.")
        else:
            say[v] = ("Not needed", "The controls above already take care of it.") if best_ else ("Does not repair it", "Holding it constant leaves another way open.")
    rank = {"Hold constant": 0, "Leave out": 1, "May be added": 2, "Not needed": 3, "Does not repair it": 3, "Not measured": 4}
    a.table("roles", "What to do with each", [("what", "", "text"), ("do", "", "text"), ("why", "Why", "text")], [{"what": v, "do": s, "why": w} for v, (s, w) in sorted(say.items(), key=lambda q: (rank[q[1][0]], q[0]))] or [{"what": "Nothing else is drawn", "do": "", "why": ""}])
    a.chart("drawing", "The drawing", "model", nodes=[{"id": v, "label": v} for v in names], edges=[{"from": p, "to": q, "value": None, "p": 0.0 if (p, q) == (x, y) or {p, q} <= middle | {x, y} else 1.0} for p, q in sorted(arrows)])
    best = sets[0] if sets else None
    if best is None:
        push = [v for v in others if v in seen and v not in down and not cut(arrows, v, x, set()) and cut(open_, v, y, set())]
        hidden = [v for v in others if v not in seen and x in _after(arrows, v) and y in _after({e for e in arrows if e[0] != x}, v)]
        a.said = f"No set of controls makes this fair{f', because {', '.join(hidden[:3])} {'lie' if len(hidden) > 1 else 'lies'} behind both and is not in your data' if hidden else ''}." + (f" But {push[0]} moves {x} and touches {y} only through it, so it can serve as a push from outside." if push else " Another design is needed: a rule change, a line, or a push from outside.")
        a.check("Controls are enough", False, "They are not, in this drawing.", f"Use {push[0]} as a push from outside." if push else "Look for a date, a line or a push from outside.", "cause_push" if push else "cause_did", **({"y": has[y], "x": has[x], "z": [has[push[0]]]} if push and {x, y, push[0]} <= set(has) else {}))
    else:
        a.said = f"To see what {x} does to {y}, hold {' and '.join(best) if len(best) < 3 else ', '.join(best)} constant." if best else f"Nothing needs to be held constant to see what {x} does to {y}, if the drawing is right."
        if middle or [v for v, s in say.items() if s[0] == "Leave out"]:
            out = [v for v, s in say.items() if s[0] == "Leave out"]
            a.said += f" Do not hold {', '.join(out[:4])} constant."
        ready = {x, y, *best} <= set(has)
        a.check("Controls are enough", True, f"{len(sets)} set{'s' if len(sets) > 1 else ''} of controls would do.", "Run it with these." if ready else "", "regression" if ready else "", **({"y": has[y], "x": [has[x]], "controls": [has[v] for v in best]} if ready else {}))
        if len(sets) > 1:
            a.table("sets", "Any one of these is enough", [("n", "", "n"), ("set", "Hold constant", "text")], [{"n": i + 1, "set": ", ".join(s) or "Nothing"} for i, s in enumerate(sets[:8])])
    a.write = f"The causal diagram ({len(names)} variables, {len(arrows)} arrows) " + (f"is identified by the back-door criterion with the adjustment set {{{', '.join(best)}}}." if best is not None else "has no back-door adjustment set among the measured variables.")
    # what the drawing says must not be linked, asked of the data
    if has:
        d = pd.DataFrame({v: f.number(c) for v, c in has.items() if f.kind(c) in ("number", "scale", "yesno")})
        rows, order = [], names
        for p, q in combinations([v for v in order if v in d], 2):
            if (p, q) in arrows or (q, p) in arrows:
                continue
            late, early = (q, p) if q not in _before(arrows, {p}) else (p, q)
            pa = {u for u, w in arrows if w == late}
            given = next((g for g in ([], sorted(pa), sorted({u for u, w in arrows if w in (p, q)} - {p, q})) if set(g) <= set(d) and cut(arrows, p, q, set(g))), None)
            if given is None:
                continue
            r, pv, n = _partial(d, p, q, given)
            rows.append({"what": f"{p} and {q}", "given": ", ".join(given) or "Nothing", "r": r, "p": pv, "n": n})
        if rows:
            ps = np.array([r["p"] for r in rows])
            at, high = np.argsort(ps), 0.0
            for i, j in enumerate(at):
                high = max(high, min(1.0, float(ps[j]) * (len(ps) - i)))
                rows[j]["holm"] = high
            rows.sort(key=lambda r: r["p"])
            bad = [r for r in rows if r["holm"] < 0.05]
            a.table("asks", "What the drawing says is not linked", [("what", "", "text"), ("given", "Once this is known", "text"), ("r", "Link in the data", "d2"), ("p", "p", "p"), ("holm", "p, all allowed for", "p"), ("n", "Rows", "n")], rows[:30])
            a.check("The data agree with the drawing", not bad, f"{len(rows)} link{'s' if len(rows) > 1 else ''} the drawing rules out {'were' if len(rows) > 1 else 'was'} looked for. {'None was found' if not bad else f'{len(bad)} {'was' if len(bad) == 1 else 'were'} found: ' + '; '.join(r['what'] for r in bad[:3])}.", "" if not bad else "An arrow is missing between them, or something behind both is not drawn.")
            a.fact("p_drawing", "p of the drawing, all allowed for", rows[0]["holm"], "p")
        # the effect under each set, for a first look
        if {x, y} <= set(d) and sets:
            tries = [("Nothing held constant", ()), *((", ".join(s), s) for s in sets[:6] if s and set(s) <= set(d)), *([("With what should stay out", tuple(best) + tuple(sorted(v for v, s in say.items() if s[0] == "Leave out" and v in d))[:4])] if [v for v, s in say.items() if s[0] == "Leave out" and v in d] else [])]
            import statsmodels.api as sm

            got = []
            for w, s in tries:
                q = d[[y, x, *s]].dropna()
                if len(q) > len(s) + 10 and q[x].nunique() > 1:
                    m = sm.OLS(q[y], sm.add_constant(q[[x, *s]])).fit(cov_type="HC3", use_t=True)
                    got.append({"label": w, "estimate": float(m.params[x]), "lo": float(m.conf_int().loc[x, 0]), "hi": float(m.conf_int().loc[x, 1])})
            if got:
                a.chart("effects", f"{x} on {y}, by what is held constant", "forest", rows=got, ref=0, xlabel=f"{y}, for one more {x}")
                right = got[1] if len(got) > 1 and best else got[0]
                a.said += f" Done that way, one more {x} goes with {num(abs(right['estimate']), digits(right['estimate']))} {'more' if right['estimate'] >= 0 else 'less'} {y}."
    lost = [v for v in names if v not in seen]
    if lost:
        a.check("All that is needed is measured", None if best is not None else False, f"Not in your data: {', '.join(lost[:6])}.")
    a.fact("sets", "Sets of controls that do", len(sets), "n")
    a.limits = ["It is as right as the drawing. A missing arrow is a claim that there is no effect, so defend those too.", "The data can speak against a drawing. They can never prove it."]
    a.sources = ["Pearl, J. (2009). Causality (2nd ed.). Cambridge University Press.", "Cinelli, C., Forney, A., & Pearl, J. (2024). A crash course in good and bad controls. Sociological Methods & Research, 53(3), 1071-1104."]
