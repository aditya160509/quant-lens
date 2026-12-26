"""How far a result can be trusted: other choices, luck, the number of tries, and the questions an examiner will ask."""

from __future__ import annotations

import re
import time
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .. import studies
from ..studies.base import STUDIES, Answer, Cannot, Frame, clean, p_text
from . import store

LIMIT = 6.0  # seconds all other versions may take together

# The number each study is judged by, and the column that is shuffled to see what luck gives.
MAIN = {"regression": ("b", "y"), "two_groups": ("diff", "by"), "two_groups_ranks": ("r", "by"), "before_after": ("diff", None), "more_groups": ("eta", "by"), "more_groups_ranks": ("h", "by"), "two_answers": ("v", "col"), "together": ("r", "cols"), "yes_no": ("b", "y"), "panel": ("b", "y"), "each_date": ("b", "y"), "through": ("indirect", "y"), "depends": ("interaction", "y"), "reliability": ("alpha", None), "quantiles": ("median", "y"), "until": ("hr", None), "many_controls": ("b", "y"), "past_matters": ("b", None)}
OTHER = {"two_groups": "two_groups_ranks", "more_groups": "more_groups_ranks", "before_after": "before_after_ranks"}


def _part(f: Frame, keep: np.ndarray) -> Frame:
    return Frame(f.df[keep].reset_index(drop=True), f.info)


def _trimmed(f: Frame, cols: list[str], share: float) -> Frame:
    d = f.df.copy(deep=False)
    for c in cols:
        x = f.number(c)
        d[c] = x.clip(x.quantile(share), x.quantile(1 - share))
    return Frame(d, f.info)


def stress(run: dict[str, Any]) -> dict[str, Any]:
    """The same question asked in other sensible ways: other rows, other error bars, other controls, without the extremes. Then the same with the answers shuffled, to see what luck alone gives."""
    id, o = run["study"], run["options"]
    if id not in MAIN or not run["tab"]:
        raise Cannot("There is no set of other versions for this kind of study yet")
    f, _ = store.frame(run["tab"])
    s, (key, mix) = STUDIES[id], MAIN[id]
    used = [c for i in s.inputs if i.kind in ("column", "columns") for c in (o.get(i.key) if isinstance(o.get(i.key), list) else [o.get(i.key)]) if c]
    nums = [c for c in dict.fromkeys(used) if f.kind(c) == "number" and f.df[c].nunique() > 10]
    until, n = time.perf_counter() + LIMIT, len(f.df)
    out: list[dict[str, Any]] = []

    def ask(rows: str, what: dict[str, str], frame: Frame, opt: dict[str, Any], study: str = id) -> None:
        if time.perf_counter() > until:
            return
        try:
            a = studies.run(study, frame, opt)
        except (Cannot, np.linalg.LinAlgError, ValueError, KeyError):
            return
        v, p, se = a["facts"].get(key, {}).get("value"), a["facts"].get("p", {}).get("value"), a["facts"].get("se", {}).get("value")
        if v is None:
            return
        out.append({"id": str(len(out)), "estimate": v, "lo": v - 1.96 * se if se else None, "hi": v + 1.96 * se if se else None, "significant": p is not None and p < 0.05, "p": p, "choices": {"rows": rows, **what}})

    base = {"extremes": "As they are", "method": "As run"}
    ask("All", base, f, o)
    if not out:
        raise Cannot("The result could not be made again, so it cannot be tried in other ways")
    data = {"All": f}
    half = np.arange(n) < n // 2
    data |= {"First half": _part(f, half), "Second half": _part(f, ~half)}
    # Without one group at a time, for the largest grouping not in use.
    by = [c for c in f.df if f.kind(c) in ("group", "yesno") and c not in used and 2 <= f.df[c].nunique() <= 8]
    for c in by[:3]:
        g = f.groups(c)
        for k in g.value_counts().index[:6]:
            data[f"Without {f.label(c)}: {k}"] = _part(f, (g != k).to_numpy())
    unit, when = o.get("unit"), o.get("time")
    if when and f.df[when].nunique() <= 60:
        for t in sorted(f.df[when].dropna().unique()):
            name = pd.Timestamp(t).strftime("%Y-%m-%d") if pd.api.types.is_datetime64_any_dtype(f.df[when]) else f"{t:g}" if isinstance(t, (int, float, np.number)) else str(t)
            data[f"Without {name}"] = _part(f, (f.df[when] != t).to_numpy())
    for name, d in data.items():
        if name != "All":
            ask(name, base, d, o)
    if nums:
        for share, word in ((0.01, "1% pulled in"), (0.05, "5% pulled in")):
            ask("All", {**base, "extremes": word}, _trimmed(f, nums, share), o)
    controls = o.get("controls") or []
    if id == "regression":
        ways = ["plain", "robust", *(["cluster"] if unit else []), *(["dk"] if unit and when else [])]
        sets = [controls, [], *([[c for c in controls if c != x] for x in controls] if len(controls) > 1 else [])]
        if 2 < len(controls) <= 5:
            sets += [list(c) for k in range(1, len(controls) - 1) for c in combinations(controls, k)]
        for cs in sets[:32]:
            for w in ways:
                for d, word in ((f, "As they are"), *([(_trimmed(f, nums, 0.01), "1% pulled in")] if nums else [])):
                    held = "All" if cs == controls else "None" if not cs else ", ".join(f.label(c) for c in cs) if len(cs) < 3 else f"Without {', '.join(f.label(c) for c in controls if c not in cs)}"
                    ask("All", {"extremes": word, "method": "As run", "controls": held, "errors": {"plain": "Plain", "robust": "Robust", "cluster": "Clustered", "dk": "Driscoll-Kraay"}[w]}, d, {**o, "controls": cs, "errors": w, "steps": False})
    elif controls:
        for x in controls:
            ask("All", {**base, "controls": f"Without {f.label(x)}"}, f, {**o, "controls": [c for c in controls if c != x]})
    seen, specs = set(), []
    for q in out:
        k = (tuple(sorted(q["choices"].items())), round(q["estimate"], 12))
        if k not in seen:
            seen.add(k)
            specs.append(q)
    v = np.array([q["estimate"] for q in specs])
    first = specs[0]["estimate"]
    # The first version is the reader's own; ties to 0 count as no sign.
    same, sig = float((np.sign(v) == np.sign(first)).mean()), float(np.mean([q["significant"] for q in specs]))
    a = Answer()
    dims = [{"key": k, "label": n} for k, n in (("rows", "Rows"), ("extremes", "Extremes"), ("controls", "Held constant"), ("errors", "Error bars")) if any(k in q["choices"] for q in specs)]
    a.chart("specs", "Every version, in order", "specs", specs=specs, dimensions=dims, ylabel=run["answer"]["facts"][key]["label"])
    luck = None
    if mix:
        luck = _luck(f, id, o, key, mix, first)
        if luck:
            a.chart("luck", "What shuffled answers give", "hist", values=luck["values"], xlabel=run["answer"]["facts"][key]["label"], mark=first)
    fair = [q for q in specs if q["choices"]["rows"] != "All"]
    swing = max(fair, key=lambda q: abs(q["estimate"] - first), default=None)
    a.table("sum", "In numbers", [("what", "", "text"), ("v", "", "text")], [
        {"what": "Versions", "v": str(len(specs))}, {"what": "Yours", "v": _g(first)}, {"what": "The middle one", "v": _g(np.median(v))}, {"what": "From lowest to highest", "v": f"{_g(v.min())} to {_g(v.max())}"},
        {"what": "Same direction as yours", "v": f"{same:.0%}"}, *([{"what": "p below .05", "v": f"{sig:.0%}"}] if any(q["p"] is not None for q in specs) else []),
        *([{"what": "Shuffled answers that reach yours", "v": f"{luck['share']:.1%} of {len(luck['values'])}"}] if luck else [])])
    was = run["answer"]["facts"].get("p", {}).get("value")
    clear = was is None or was < 0.05
    if swing and clear:
        a.check("No single group decides", bool(np.sign(swing["estimate"]) == np.sign(first) and abs(swing["estimate"] - first) < 0.5 * abs(first)), f"The largest move comes with \"{swing['choices']['rows']}\": {_g(first)} becomes {_g(swing['estimate'])}.", "" if abs(swing["estimate"] - first) < 0.5 * abs(first) else "Say in the paper that the result leans on this group")
    if luck and clear:
        a.check("More than luck", luck["share"] < 0.05, f"With the answers shuffled, {luck['share']:.1%} of tries came out as large.", "" if luck["share"] < 0.05 else "A result like this turns up by luck. Do not build on it")
    if not clear:
        a.said = f"Nothing clear was found, and that holds: {1 - sig:.0%} of {len(specs)} versions find nothing clear either."
    else:
        a.said = f"{'It holds up' if same > 0.95 and sig > 0.8 else 'It mostly holds' if same > 0.85 and sig > 0.5 else 'It depends on the choices made'}: {same:.0%} of {len(specs)} versions point the same way" + (f" and {sig:.0%} have p below .05." if any(q["p"] is not None for q in specs) else ".")
    a.write = f"Across {len(specs)} alternative specifications the estimate ranged from {_g(v.min())} to {_g(v.max())} (median {_g(np.median(v))}), with the same sign in {same:.0%}." + (f" In {len(luck['values'])} random permutations, {luck['share']:.1%} produced an estimate at least as large." if luck else "")
    a.limits = ["Versions made from the same rows are not separate proofs.", "A control that is itself a result of the cause asks a different question. Do not count that version against you."]
    a.sources = ["Simonsohn, Simmons and Nelson (2020), Specification curve analysis"]
    return a.out()


def _g(v: float) -> str:
    return f"{v:.3g}" if abs(v) < 1000 else f"{v:,.0f}"


def _luck(f: Frame, id: str, o: dict[str, Any], key: str, mix: str, first: float) -> dict[str, Any] | None:
    """The same study with one column shuffled. Rows of one unit keep their order, so slow series stay slow."""
    c = o.get(mix)
    col = (c[0] if isinstance(c, list) else c) if c else None
    if not col:
        return None
    rng, out, until = np.random.default_rng(0), [], time.perf_counter() + 4.0
    unit, d = o.get("unit"), f.df
    groups = [np.asarray(ix) for ix in d.groupby(unit).indices.values()] if unit and unit in d and d[unit].nunique() < len(d) else None
    values = d[col].to_numpy(dtype=object)
    light = {**o, "steps": False} if id == "regression" else o
    while len(out) < 500 and time.perf_counter() < until:
        if groups:  # whole histories change hands between units
            new, take = values.copy(), rng.permutation(len(groups))
            for a, b in zip(groups, take, strict=True):
                src = groups[b]
                new[a] = values[src[np.arange(len(a)) % len(src)]]
        else:
            new = values[rng.permutation(len(values))]
        try:
            got = studies.run(id, Frame(d.assign(**{col: pd.Series(new, index=d.index).astype(d[col].dtype)}), f.info), light)["facts"].get(key, {}).get("value")
        except (Cannot, ValueError, KeyError, np.linalg.LinAlgError):
            continue
        if got is not None:
            out.append(got)
    if len(out) < 50:
        return None
    return {"values": out, "share": (1 + sum(abs(x) >= abs(first) for x in out)) / (1 + len(out))}


# --- how many times did we look ------------------------------------------------------


def tries(project: str) -> dict[str, Any]:
    """Every test with a p-value, counted by idea and not by click, with what is left after allowing for how many there were."""
    ideas: dict[str, dict[str, Any]] = {}
    for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", project):
        p = r["answer"]["facts"].get("p", {}).get("value")
        s = STUDIES.get(r["study"])
        if p is None or not s or r["mark"] in ("check", "control", "mistake"):
            continue
        # One idea: the same things put in relation, however often and with whichever settings.
        cols = sorted({str(c) for i in s.inputs if i.kind in ("column", "columns", "names") and i.key in ("y", "x", "by", "row", "col", "cols", "before", "after", "m", "w", "a", "b", "name", "unit") for c in (r["options"].get(i.key) if isinstance(r["options"].get(i.key), list) else [r["options"].get(i.key)]) if c})
        k = "|".join(cols)
        old = ideas.get(k)
        ideas[k] = {"id": r["id"], "study": r["study"], "p": p if old is None else min(p, old["p"]), "versions": 1 if old is None else old["versions"] + 1, "said": r["answer"]["said"], "title": r["title"], "main": r["mark"] == "main" or bool(old and old["main"])}
    rows = sorted(ideas.values(), key=lambda x: x["p"])
    n, low, high = len(rows), 0.0, 1.0
    for i, r in enumerate(rows):  # Holm going down, Benjamini and Hochberg coming up
        low = max(low, min(1.0, r["p"] * (n - i)))
        r["holm"] = low
    for i in range(n - 1, -1, -1):
        high = min(high, rows[i]["p"] * n / (i + 1))
        rows[i]["bh"] = high
    hit = sum(r["p"] < 0.05 for r in rows)
    said = "No tests yet." if not n else f"{n} idea{'s' if n > 1 else ''} tested. By luck alone about {0.05 * n:.1f} would have p below .05, and {hit} {'does' if hit == 1 else 'do'}. {sum(r['holm'] < 0.05 for r in rows)} of them hold after allowing for the number of tries."
    # The chance that a clear result is false, under three starting beliefs (power 80%).
    false = [{"belief": w, "prior": q, "chance": 0.05 * (1 - q) / (0.05 * (1 - q) + 0.8 * q)} for w, q in (("Hopeful, half of such ideas are true", 0.5), ("Middle, one in five", 0.2), ("Hostile, one in twenty", 0.05))]
    return clean({"said": said, "rows": rows, "n": n, "bar": 0.05 / max(n, 1), "false": false})


# --- what the examiner will ask --------------------------------------------------------------


def questions(project: str) -> list[dict[str, Any]]:
    """The likely questions on this work, each with the answer that is already in it."""
    from . import work

    runs = [r for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", project) if r["mark"] not in ("mistake", "check")]
    out: list[dict[str, Any]] = []

    def ask(q: str, a: str, run: dict[str, Any] | None = None, do: str = "", settings: dict[str, Any] | None = None) -> None:
        out.append({"q": q, "a": a, "run": run["id"] if run else None, "study": do or (run["study"] if run else None), "settings": settings})

    for t in store.rows("SELECT * FROM tables WHERE project = ?", project):
        f, log = store.frame(t["id"])
        n = len(f.df)
        ask(f"How did you choose the {n:,} rows in {t['name']}, and to whom do the results apply?", "Say where, when and how they were reached. The results describe them, and others only as far as they are alike.")
        lost = sum(max(0, s.get("lost") or 0) for s in log)
        if lost:
            ask(f"You left out {lost} rows. Would the results change with them?", "The rules were: " + "; ".join(s["said"] for s in log if (s.get("lost") or 0) > 0) + ". The Stress tab shows the result in other sets of rows.")
        filled = [s["said"] for s in log if "missing filled" in (s.get("said") or "")]
        if filled:
            ask("You filled in missing answers. Is that not making up data?", "; ".join(filled) + ". Show the result without it as well.")
    done = set()
    for r in runs:
        s, a = STUDIES.get(r["study"]), r["answer"]
        if not s or r["study"] in ("answers", "first_table", "ticked"):
            continue
        name = work.shown(r)["name"]
        if r["study"] not in done:
            done.add(r["study"])
            ask(f"Why this method: {s.method}?", s.about, r)
        for c in a["checks"]:
            if c["ok"] is False:
                ask(f"{name}. {c['name']}: {c['said']} What did you do about it?", (c["instead"] or "Say that it is a limit of the study").rstrip(".") + ".", r, c["to"], c["settings"])
        p = a["facts"].get("p", {}).get("value")
        if p is not None and p >= 0.05:
            ask(f"{name} found nothing clear. Does that mean there is no effect?", a["more"].get("nothing") or "No. It means that this data cannot tell it from zero. Give the range that is left.", r)
        elif p is not None and 0.01 < p < 0.05:
            ask(f"{name} has {p_text(p)}. How sure are you?", "It is not strong. Say so, and show the Stress tab, where it is tried in other ways.", r)
        if r["study"] in ("regression", "panel", "together", "yes_no", "through") and "cause" not in done:
            done.add("cause")
            ask("Does your main result show a cause?", "No, a link. " + (a["limits"][0] if a["limits"] else "") + " Name what could lie behind both.", r)
    t = tries(project)
    if t["n"] > 4:
        ask("How many tests did you run, and how many of the good ones are luck?", t["said"])
    return out[:40]


# --- paragraphs written from what was done -------------------------------------------------------


def paragraphs(project: str) -> dict[str, list[str]]:
    """The method and the limits, plain and exact, for the reader to edit."""
    from . import work

    method, limits = [], []
    for t in store.rows("SELECT * FROM tables WHERE project = ? ORDER BY created", project):
        f, log = store.frame(t["id"])
        did = [s["said"] for s, x in zip(log, t["steps"], strict=True) if s.get("said") and x.get("why") != "read"]
        raw = len(store.raw(t["id"]))
        method.append(f"The data in {t['name']} {'come from ' + t['source'] + ' and ' if t['source'] and '.' not in t['source'] else ''}hold {raw:,} rows" + (f", of which {len(f.df):,} are used" if len(f.df) != raw else "") + "." + (" Before the analysis: " + "; ".join(d[0].lower() + d[1:] if not d[:2].isupper() and d.split()[0].islower() else d for d in did) + "." if did else " No row or value was changed."))
        scores = [(i["label"], len(i["from"])) for i in f.info.values() if i.get("from")]
        if scores:
            method.append("Scores were made from several questions each: " + ", ".join(f"{n} ({k} questions)" for n, k in scores) + ".")
    runs = [r for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", project) if r["mark"] not in ("mistake",)]
    used = {}
    for r in runs:
        used.setdefault(r["study"], []).append(r)
    for id, rs in used.items():
        if s := STUDIES.get(id):
            names = list(dict.fromkeys(work.shown(r)["name"].partition(": ")[2] for r in rs))
            method.append(f"{s.method} was used" + (f" for {'; '.join(n for n in names[:4] if n)}" if any(names) and id != "answers" else "") + ".")
        for r in rs:
            for c in r["answer"]["checks"]:
                if c["ok"] is False:
                    limits.append(f"{work.shown(r)['name']}: {c['said']}")
    if runs:
        method.append("A result with p below .05 is called clear. All sums were done in Python with statsmodels, SciPy and pyfixest, and the code for each result is given.")
    common = pd.Series([x for r in runs for x in r["answer"]["limits"]]).value_counts() if any(r["answer"]["limits"] for r in runs) else pd.Series(dtype=int)
    limits += [str(x) for x in common.index[:5]]
    t = tries(project)
    if t["n"] > 1:
        limits.append(t["said"])
    tidy = lambda t: re.sub(r"\?([.;,])", r"\1", t)  # noqa: E731  a question used as a name keeps no mark
    return {"method": [tidy(m) for m in method], "limits": list(dict.fromkeys(map(tidy, limits)))}


def sees(table: str) -> dict[str, Any]:
    """What this data could show at all, before any result."""
    f, _ = store.frame(table)
    n = len(f.df)
    return {"rows": n, "difference": float(2.802 * np.sqrt(4 / max(n, 4))), "link": float(np.tanh(2.802 / np.sqrt(max(n - 3, 1)))), "share": float(1.96 * np.sqrt(0.25 / max(n, 1))), "strict": float(np.tanh((3 + stats.norm.ppf(0.8)) / np.sqrt(max(n - 3, 1))))}
