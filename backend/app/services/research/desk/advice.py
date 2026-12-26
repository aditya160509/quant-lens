"""Which test, and what next. Rules a good guide would use, each with its reason in words."""

from __future__ import annotations

from typing import Any

import pandas as pd

from ..studies.base import Cannot, Frame
from . import faults, store

GOALS = (
    ("describe", "Show what people answered"), ("compare", "Compare groups"), ("change", "Compare the same people twice or more"), ("link", "See if two things go together"),
    ("explain", "Explain or predict one thing by others"), ("scale", "Check that questions measure one idea"), ("model", "Test a whole model of ideas"), ("rank", "Find what matters most"),
)


def which(f: Frame, goal: str, main: str | None, others: list[str]) -> dict[str, Any]:
    """The study for this aim and these columns, filled in, with the reason for the viva and what else would do."""
    for c in [main, *others]:
        if c and c not in f.df:
            raise Cannot(f"The data has no column {c}")
    k = f.kind(main) if main else ""
    plain = k in ("number", "scale", "yesno")
    n = lambda c: int(f.df[c].nunique())  # noqa: E731

    def give(study: str, settings: dict[str, Any], why: str, other: str = "", other_why: str = "") -> dict[str, Any]:
        # What would make the same question say more than "goes with".
        stronger, go = "", ""
        if goal == "explain" and faults.shape(f)["kind"] == "panel":
            stronger, go = "This shows what goes together. If something changed for some units at a known date, comparing them with the others before and after comes closer to a cause.", "cause_did"
        elif goal in ("explain", "link"):
            stronger, go = "This shows what goes together, not what causes what. Draw what leads to what first, and it tells you what to hold constant.", "drawn"
        elif goal == "compare" and study in ("two_groups", "two_groups_ranks"):
            stronger, go = "If people chose their own group, the groups differ in other ways too. Comparing only people who are alike is fairer.", "cause_match"
        elif goal == "change":
            stronger, go = "Without people who had no change in between, you cannot tell it from time passing. Add a group that was left alone.", ""
        return {"study": study, "settings": settings, "why": why, "other": other, "other_why": other_why, "stronger": stronger, "go": go}

    if goal == "describe":
        cols = [c for c in [main, *others] if c]
        if not cols:
            raise Cannot("Choose what to show")
        if len(cols) > 1 and all(f.kind(c) == "scale" for c in cols):
            return give("agreement", {"cols": cols}, "These are scale questions, so one table can show the share of each answer, the average and the order.", "answers", "One table for each question, as project reports ask.")
        if len(cols) > 1 and all(f.kind(c) == "yesno" for c in cols):
            return give("ticked", {"cols": cols}, "People could tick more than one, so shares are out of people and add to more than 100%.")
        if all(f.kind(c) == "number" for c in cols):
            return give("first_table", {"cols": cols}, "These are plain numbers, so their average, spread and quartiles say most.")
        return give("answers", {"col": cols[0]}, "One question with a few answers is shown by counts and shares.")
    if goal == "rank":
        return give("ranking", {"cols": [c for c in [main, *others] if c]}, "People put things in order, and Garrett's method turns places into scores that can be averaged.")
    if goal == "scale":
        cols = [c for c in [main, *others] if c]
        return give("reliability", {"cols": cols}, "Cronbach's alpha says if questions meant for one idea are answered alike.", "factors_found", "When you do not yet know which questions belong together.")
    if goal == "model":
        return give("whole_model", {}, "Several ideas, each measured by questions, with arrows between them, are tested together by a structural model.", "predictive_model", "With fewer than about 200 people, or when the aim is to predict.")
    if not main:
        raise Cannot("Choose what you measured")
    if goal == "compare":
        if not others:
            raise Cannot("Choose the groups")
        by = others[0]
        if not plain or (k == "yesno" and f.kind(by) != "number"):
            return give("two_answers", {"row": by, "col": main}, f"{f.label(main)} is itself a set of groups, so shares are compared, not averages.")
        small = int(f.df.dropna(subset=[main]).groupby(by)[main].size().min()) if n(by) < 60 else 0
        skew = abs(float(f.number(main).skew() or 0))
        ranks = small < 30 and (skew > 1 or k == "scale")
        if len(others) > 1:
            return give("two_ways", {"y": main, "a": by, "b": others[1]}, "Two groupings at once show if the effect of one depends on the other.")
        two = n(by) == 2
        pair = ("two_groups", "two_groups_ranks") if two else ("more_groups", "more_groups_ranks")
        names = ("the t-test", "Mann-Whitney") if two else ("ANOVA", "Kruskal-Wallis")
        s = {"y": main, "by": by}
        head = f"{f.label(by)} has {n(by)} separate groups and {f.label(main)} is a number"
        if ranks:
            return give(pair[1], s, f"{head}, but the smallest group has only {small} and the answers are not a normal curve, so {names[1]}, which uses order, is safer than {names[0]}.", pair[0], f"If your guide asks for {names[0]}. Report the normality check beside it.")
        return give(pair[0], s, f"{head}, with at least {small} in each group, so {names[0]} compares the averages.", pair[1], f"{names[1]} needs no normal curve and is asked for when answers are on a scale of 1 to 5.")
    if goal == "change":
        if not others:
            raise Cannot("Choose the second measure")
        if len(others) > 1:
            return give("many_times", {"cols": [main, *others]}, "The same people answered three or more times, so their answers are compared by order within each person.")
        d = f.number(others[0]) - f.number(main)
        small = d.notna().sum() < 30 and abs(float(d.skew() or 0)) > 1
        s = {"before": main, "after": others[0]}
        return give("before_after_ranks" if small else "before_after", s, "The same people answered twice, so each is compared with themselves." + (" The sample is small and lopsided, so order is used." if small else ""), "before_after" if small else "before_after_ranks", "The version " + ("with averages." if small else "that needs no normal curve."))
    if goal == "link":
        if not others:
            raise Cannot("Choose the second thing")
        kinds = {k, *(f.kind(c) for c in others)}
        if kinds <= {"group", "yesno"} or (len(others) == 1 and "group" in kinds and kinds & {"scale", "yesno"}):
            return give("two_answers", {"row": others[0], "col": main}, "Both are groups, so the chi-square test asks if the share of one depends on the other.")
        if "group" in kinds:
            return give("more_groups", {"y": main if k != "group" else others[0], "by": main if k == "group" else others[0]}, "One is a number and the other a set of groups, so averages are compared between groups.")
        way = "their order is used (Spearman), because at least one is an ordered answer" if "scale" in kinds else "a straight-line link is measured (Pearson)"
        return give("together", {"cols": [main, *others]}, f"Both are numbers, and {way}.")
    if goal == "explain":
        if not others:
            raise Cannot("Choose what may explain it")
        shape = faults.shape(f)
        if k == "yesno":
            return give("yes_no", {"y": main, "x": others}, f"{f.label(main)} is yes or no, so the chance of a yes is explained (logistic regression).")
        if k == "group":
            raise Cannot(f"{f.label(main)} is a set of groups. Turn it into yes or no on the Data page, for the group you care about")
        s = {"y": main, "x": others[:1], "controls": others[1:]}
        if shape["kind"] == "panel":
            return give("regression", {**s, "unit": shape["unit"], "time": shape["time"], "fe": [shape["unit"], shape["time"]]}, f"The same {f.label(shape['unit'])} appears on many dates, so each is compared with itself, and rows of one are not counted as separate.", "panel", "To choose between fixed and random effects with a test.")
        if shape["kind"] == "series":
            return give("regression", {**s, "time": shape["time"]}, "This is one series over time, so the error bars allow for memory.")
        return give("regression", s, f"{f.label(main)} is a number and several things may explain it, so each effect is measured with the others held the same.", "yes_no" if k == "scale" else "", "Ordered logit, which does not treat 1 to 5 as a plain number." if k == "scale" else "")
    raise Cannot("Choose what you want to do")


def _turns_on(f: Frame, c: str, unit: str, time: str) -> bool:
    d = pd.DataFrame({"u": f.df[unit], "t": f.df[time], "v": f.number(c)}).dropna().sort_values(["u", "t"])
    g = d.groupby("u")["v"]
    ever, first = g.max() == 1, g.first() == 0
    return bool((ever & first).any() and (~ever).any() and not (g.diff() < 0).any())


def objectives(f: Frame) -> list[dict[str, Any]]:
    """Aims this data can answer, for someone who does not know where to begin."""
    kinds = {c: f.kind(c) for c in f.df}
    by = [c for c, k in kinds.items() if k in ("group", "yesno") and 2 <= f.df[c].nunique() <= 8]
    nums = [c for c, k in kinds.items() if k in ("number", "scale")]
    scores = [c for c in nums if f.info[c].get("from")] or nums
    sh = faults.shape(f)
    out: list[dict[str, Any]] = []

    def add(said: str, study: str, **settings: Any) -> None:
        out.append({"said": said, "study": study, "settings": settings})

    scales = [c for c, k in kinds.items() if k == "scale"]
    if len(scales) > 1:
        add("How much do people agree with each statement?", "agreement", cols=scales[:12])
    if len(scales) >= 6:
        add("Which questions belong together?", "factors_found", cols=scales)
    if by and scores:
        c = next((b for b in by if f.df[b].nunique() == 2), None)
        if c:
            add(f"Does {f.label(scores[-1])} differ by {f.label(c)}?", "two_groups", y=scores[-1], by=c)
        c = next((b for b in by if f.df[b].nunique() > 2), None)
        if c:
            add(f"Does {f.label(scores[-1])} differ between {f.label(c)} groups?", "more_groups", y=scores[-1], by=c)
    if len(by) > 1:
        add(f"Does {f.label(by[1])} depend on {f.label(by[0])}?", "two_answers", row=by[0], col=by[1])
    if len(scores) > 1:
        add(f"What explains {f.label(scores[-1])}?", "regression", y=scores[-1], x=scores[:1], controls=scores[1:-1][:5], **({"unit": sh["unit"], "time": sh["time"], "fe": [sh["unit"], sh["time"]]} if sh["kind"] == "panel" else {}))
    if sh["kind"] == "panel":
        values = [c for c in nums if c not in (sh["unit"], sh["time"])]
        # A yes or no that turns on for some units and stays on is a treatment.
        on = next((c for c in f.df if kinds[c] == "yesno" and _turns_on(f, c, sh["unit"], sh["time"])), None)
        if on and values:
            out.insert(0, {"said": f"Did {f.label(on)} change {f.label(values[0])}?", "study": "cause_did", "settings": {"y": values[0], "unit": sh["unit"], "time": sh["time"], "treat": on}})
    if sh["kind"] == "panel" and nums:
        add("Compare units with each other, or each with itself?", "panel", y=nums[-1], x=nums[:1], unit=sh["unit"], time=sh["time"])
    return out[:6]


def next_step(project: dict[str, Any]) -> dict[str, Any]:
    """One line: what to do now and why. `go` is a page and `do` what to open there."""
    id = project["id"]
    tables = store.rows("SELECT * FROM tables WHERE project = ? ORDER BY created", id)
    if not tables:
        return {"said": "Add your data", "why": "Everything else is made from it.", "go": "data"}
    runs = store.rows("SELECT id, study, tab, print, created FROM runs WHERE project = ? ORDER BY created", id)
    prints = {t["id"]: store.print_of(t) for t in tables}
    old = [r for r in runs if r["tab"] in prints and r["print"] != prints[r["tab"]]]
    t = tables[-1]
    f, _ = store.frame(t["id"])
    bad = [x for x in faults.find(f) if x["level"] == 3]
    if bad and not project["state"].get("passed", {}).get(t["id"]):
        return {"said": f"Look at {len(bad)} fault{'s' if len(bad) > 1 else ''} in {t['name']}", "why": bad[0]["said"] + ".", "go": "data", "do": t["id"]}
    if old:
        return {"said": f"Run {len(old)} result{'s' if len(old) > 1 else ''} again", "why": "The data has changed since.", "go": "again"}
    sh = faults.shape(f)
    if not runs:
        return {"said": "See what people answered" if sh["kind"] == "survey" else "Look at your numbers", "why": "Describe before you test.", "go": sh["pages"][0], "do": "agreement" if sh["kind"] == "survey" else "first_table"}
    paper = store.rows("SELECT doc FROM papers WHERE project = ?", id)
    used = _exhibits(paper[0]["doc"]) if paper and paper[0]["doc"] else set()
    if len(runs) < 3:
        goal = objectives(f)
        done = {r["study"] for r in runs}
        q = next((g for g in goal if g["study"] not in done), None)
        if q:
            return {"said": q["said"], "why": "Your data can answer this.", "go": "study", "do": q["study"], "settings": q["settings"]}
    if not used:
        return {"said": "Put your results in the paper", "why": "Tables and charts stay linked, so they change when the data does.", "go": "paper"}
    if not project["state"].get("shown"):
        return {"said": "Show it to your guide", "why": "They open a link, read, see how each number was made, and comment.", "go": "share"}
    return {"said": "Read it once more, aloud", "why": "Then hand it in.", "go": "paper"}


def _exhibits(doc: dict[str, Any]) -> set[str]:
    out = {doc["attrs"]["run"]} if doc.get("type") == "exhibit" and doc.get("attrs", {}).get("run") else set()
    for c in doc.get("content") or []:
        out |= _exhibits(c)
    return out

