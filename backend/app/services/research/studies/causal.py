"""Causal: did this cause that. Designs over time are here, designs on single rows in `_cross.py`."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from math import comb, floor, log10
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from threadpoolctl import threadpool_limits

from . import _synth
from ._did import PANEL, _when, Panel, average, bar, cells, events, freedom, imputed, old_way, panel, possible, stacked, whole_path
from .base import NUMERIC, Answer, Cannot, Frame, In, hand, num, p_text, study

FEW = 6  # below this many treated or untreated units a clustered error bar means nothing
CS = "Callaway, B., & Sant'Anna, P. H. C. (2021). Difference-in-differences with multiple time periods. Journal of Econometrics, 225(2), 200-230."
RR = "Rambachan, A., & Roth, J. (2023). A more credible approach to parallel trends. Review of Economic Studies, 90(5), 2555-2591."
ROTH = "Roth, J. (2022). Pretest with caution: Event-study estimates after testing for parallel trends. American Economic Review: Insights, 4(3), 305-322."
ABADIE = "Abadie, A. (2021). Using synthetic controls: Feasibility, data requirements, and methodological aspects. Journal of Economic Literature, 59(2), 391-425."
ROMANO = "Romano, J. P., & Wolf, M. (2005). Stepwise multiple testing as formalized data snooping. Econometrica, 73(4), 1237-1282."
MISTAKES = ("Choosing the untreated group after seeing the result.", "Using units that felt the change too, such as rivals or neighbours, as the untreated group.", "Counting rows instead of treated units. Ten firms over 100 months are ten cases, not 1,000.")


def fig(v: float | None) -> str:
    """Three figures that count, whatever the size of the number."""
    if v is None or not np.isfinite(v) or v == 0:
        return num(v, 0 if v == 0 else 2)
    return num(v, int(np.clip(2 - floor(log10(abs(v))), 0, 6)))


def more(v: float) -> str:
    return f"{fig(abs(v))} {'more' if v >= 0 else 'less'}"


def between(lo: float, hi: float) -> str:
    return f"likely between {fig(lo)} and {fig(hi)}"


def chance(p: float) -> str:
    return "Chance alone would rarely give this." if p <= 0.05 else "This could be chance, so it is not evidence of an effect. It is not proof of none either."


def lines(a: Answer, id: str, title: str, p: Panel, rows: dict[str, np.ndarray], ylabel: str, start: int | None = None) -> None:
    """Series over time, on a calendar when the times are dates."""
    if p.dates:
        a.chart(id, title, "line", rows=[{"date": t} | {f"s{i}": v[k] for i, v in enumerate(rows.values())} for k, t in enumerate(p.times)], series=[{"key": f"s{i}", "label": n, "dash": i > 0} for i, n in enumerate(rows)], ylabel=ylabel, **({"marks": [{"date": p.times[start], "label": "Start"}]} if start else {}))
    else:
        x = [float(t) for t in p.times]
        a.chart(id, title, "xy", points=[], xlabel="Time", ylabel=ylabel, lines=[{"label": n, "points": [{"x": u, "y": float(w)} for u, w in zip(x, v, strict=True) if np.isfinite(w)], "dash": i > 0} for i, (n, v) in enumerate(rows.items())], **({"refx": [{"x": x[start], "label": "Start"}]} if start else {}))


def _who(a: Answer, p: Panel) -> tuple[int, int]:
    n1, n0 = int(p.treated.sum()), int((~p.treated).sum())
    if p.off:
        a.check("Treatment stays on", False, f"In {p.off} units the treatment stops again. Here a unit counts as treated from its first treated time on.", "If it switches on and off often, these methods do not fit. Ask only about the first start.")
    gone = float(np.isnan(p.y).mean())
    if gone:
        a.check("Few gaps", gone < 0.1, f"{gone:.0%} of unit and time pairs have no outcome.", "" if gone < 0.1 else "Look at who is missing. If the treated leave the data because of the treatment, the answer is bent.")
    return n1, n0


@study("cause_design", "causal", "Before anything", "Can my data show a cause at all?", "Design check", PANEL, mistakes=MISTAKES, words="identification feasibility treated control group cohorts")
def cause_design(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Counts who was treated, when, and against whom, then says which designs can work with these data and which cannot, with the reason. Start here."""
    p = panel(f, s)
    possible(p)
    n1, n0 = _who(a, p)
    periods = p.y.shape[1]
    starts = p.starts
    g = p.g[p.treated]
    late = starts[starts > 0]
    before = int(late.max())
    always = int((g == 0).sum())
    use = n1 - always
    others = n0 if n0 else use  # units not treated yet stand in when nobody stays untreated
    plan = [
        ("Difference in differences", use >= FEW and others >= FEW, f"{use} treated and {others} others, with a before and an after" if use >= FEW and others >= FEW else f"Needs {FEW} or more on each side for an error bar that means something. Here {use} against {others}", "cause_did"),
        ("Honest look at the time before", before >= 3 and use >= FEW and others >= FEW, f"Up to {before} periods before the start" if before >= 3 else f"Needs three periods before. Here {before}", "cause_pretrends"),
        ("Few treated units, judged by fake ones", n0 >= max(10, use + 5), f"{n0} untreated units can play the treated" if n0 >= max(10, use + 5) else f"Needs {max(10, use + 5)} or more units that are never treated. Here {n0}", "cause_few"),
        ("Synthetic control", len(late) == 1 and before >= 8 and n0 >= 5, f"{before} periods before and {n0} donors" if len(late) == 1 and before >= 8 and n0 >= 5 else "Units start at different times. Study one of them" if len(late) > 1 else f"Needs 8 periods before and 5 untreated units. Here {before} and {n0}", "cause_synthetic"),
    ]
    good = [q for q in plan if q[1]]
    a.said = f"{n1} unit{'s are' if n1 > 1 else ' is'} treated, starting at {len(starts)} time{'s' if len(starts) > 1 else ''}, and {n0} never {'are' if n0 != 1 else 'is'}. " + ("The data can carry these designs: " + "; ".join(q[0][0].lower() + q[0][1:] for q in good) + "." if good else "No design over time can work with this. More untreated units or more periods before would change that.")
    a.write = f"The panel holds {len(p.g)} units over {periods} periods ({p.times[0]} to {p.times[-1]}); {n1} were treated, in {len(starts)} cohort{'s' if len(starts) > 1 else ''}, and {n0} were never treated."
    a.table("designs", "Which designs can work", [("design", "Design", "text"), ("ok", "Can it work", "text"), ("why", "Why", "text")], [{"design": d, "ok": "yes" if ok else "no", "why": w, "to": to} for d, ok, w, to in plan])
    a.table("starts", "Who started when", [("when", "First treated time", "text"), ("n", "Units", "n"), ("before", "Periods before", "n"), ("after", "Periods after", "n"), ("against", "Units not treated by then", "n")], [{"when": p.times[k], "n": int((g == k).sum()), "before": int(k), "after": int(periods - k), "against": int((p.g > k).sum())} for k in starts])
    with np.errstate(all="ignore"):
        groups = {"Treated at some time": np.nanmean(p.y[p.treated], axis=0)} | ({"Never treated": np.nanmean(p.y[~p.treated], axis=0)} if n0 else {})
    lines(a, "means", f"Average {f.label(s['y'])}", p, groups, f.label(s["y"]), int(starts[0]) if len(starts) == 1 else None)
    a.check("Somebody stays untreated", n0 > 0, f"{n0} units are never treated." if n0 else "Every unit is treated in the end. Only those treated later can be compared with, and only until they start.", "" if n0 else "Add units that were never treated.")
    if always:
        a.check("A before for every treated unit", False, f"{always} units are treated from the first time on and cannot be used.", "Add earlier periods if you can.")
    a.check("Were they treated for a reason that has to do with the outcome?", None, "No number can tell. Firms that change their boss after a bad year would have changed anyway.", "Write down who decided and why. If the reason is the outcome itself, look for a cut-off or an outside push.")
    a.check("Can the untreated feel it?", None, "Rivals, suppliers and neighbours of the treated may be moved too, and then they are no clean comparison.", "Leave out those that are close, or show them apart.")
    a.fact("treated", "Treated units", n1, "n")
    a.fact("never", "Units never treated", n0, "n")
    a.fact("starts", "Start times", len(starts), "n")
    a.limits = ["This counts. It cannot say whether the treated would have moved like the others, which is what every design here has to assume."]
    a.code = "import pandas as pd\nd = pd.read_csv('data.csv')\nprint(d.groupby('unit')['treated'].max().value_counts())\nprint(d[d.treated == 1].groupby('unit')['time'].min().value_counts())"
    a.sources = ["Roth, J., Sant'Anna, P. H. C., Bilinski, A., & Poe, J. (2023). What's trending in difference-in-differences? Journal of Econometrics, 235(2), 2218-2244.", ABADIE]


CONTROLS = In("controls", "Holding constant", "columns", takes=NUMERIC, optional=True, more=True, help="Their value in the last period before the start is used, so the treatment cannot have changed them")
AGAINST = In("against", "Compare with", "choice", "notyet", (("notyet", "Units not treated yet, or never"), ("never", "Only units never treated")), more=True)


def _controls(f: Frame, s: dict[str, Any], p: Panel) -> np.ndarray | None:
    cols = s.get("controls")
    if not cols:
        return None
    unit, order = f.df[s["unit"]], pd.Index(p.units)
    time = pd.factorize(f.df[s["time"]], sort=True)[0]
    out = np.full((*p.y.shape, len(cols)), np.nan)
    row = order.get_indexer(unit)
    ok = (row >= 0) & (time >= 0)
    for k, c in enumerate(cols):
        out[row[ok], time[ok], k] = f.number(c).to_numpy()[ok]
    return out


@study("cause_did", "causal", "Before and after, treated and not", "Did the change move the outcome of those it hit?", "Difference in differences (Callaway and Sant'Anna, with six others)", (
    *PANEL, CONTROLS, AGAINST,
    In("others", "Other outcomes tried on the same change", "columns", takes=NUMERIC, optional=True, more=True, help="Each look is one more chance to find something by luck. All are corrected together"),
    In("close", "Close to a treated unit", takes=("yesno", "number", "scale"), optional=True, more=True, help="Yes for rivals, suppliers or neighbours. They leave the comparison and are shown apart")), mistakes=(*MISTAKES, "Reading the old two-way regression when units start at different times. It uses units already treated as a comparison."), words="DiD diff-in-diff staggered two-way fixed effects TWFE event study Sun Abraham Borusyak Gardner did2s stacked")
def cause_did(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Compares how the outcome changed for treated units with how it changed for units not treated at that time. It fits when some units are hit, at one date or at several, and others are not. Seven estimators are shown, because when they disagree the design is in trouble."""
    looks = [(c, panel(f, {**s, "y": c})) for c in s["others"] or []]  # before the main panel, which is the one the code reads
    near = set()
    if s["close"]:
        whole = panel(f, s)
        said_ = f.number(s["close"]).groupby(f.df[s["unit"]]).max().reindex(whole.units) == 1
        near = set(whole.units[said_.to_numpy() & ~whole.treated])
        if not near:
            raise Cannot(f"No untreated unit is marked in {f.label(s['close'])}. Treated ones count as treated, whatever it says")
    p = panel(f, s, near)
    possible(p)
    n1, n0 = _who(a, p)
    n1 -= int((p.g == 0).sum())
    against, x = s["against"], _controls(f, s, p)
    if against == "never" and n0 < 2:
        raise Cannot(f"{n0} units are never treated. Compare with units not treated yet instead")
    c = cells(p, x, against)
    few = min(n1, n0 or n1) < FEW
    known = None if few else p.g
    post = c["t"] >= c["g"]
    if not post.any():
        raise Cannot("No treated period has an untreated unit beside it")
    y = f.label(s["y"])
    main = bar(*average(c, post, p.g), known)
    old = old_way(p)
    rows = [{"name": "Callaway and Sant'Anna (2021)", **main, "why": "Leads. Each group of starters against units not treated at that time"}]
    if n0 >= 2:
        never = cells(p, None, "never")
        rows.append({"name": "Sun and Abraham (2021)", **bar(*average(never, never["t"] >= never["g"], p.g), known), "why": "Only units never treated as the comparison"})
    for name, run in (("Borusyak, Jaravel and Spiess (2024)", "borusyak"), ("Gardner (2022)", "gardner")):
        try:
            r = imputed(p)
            rows.append({"name": name, **bar(r["est"], r[run], known), "why": "Learns units and times from untreated periods, then fills in" if run == "borusyak" else "The same number, reached in two steps, with its own error bar"})
        except Cannot as e:
            a.check(name, None, f"Could not be run. {e}")
    try:
        r = stacked(p)
        rows.append({"name": "Stacked", **bar(r["est"], r["psi"], known), "why": f"Each group of starters beside clean units, {r['before']} periods before and {r['after']} after"})
    except Cannot as e:
        a.check("Stacked", None, f"Could not be run. {e}")
    rows.append({"name": "Two-way fixed effects (the old way)", **bar(old["est"], old["psi"], known), "why": "Shown only to explain a difference" + (f". {old['negative']:.0%} of treated periods count with the wrong sign in it" if old["negative"] > 0 else "")})
    signs = {np.sign(r["est"]) for r in rows}
    clear = [r for r in rows if r["p"] is not None and r["p"] < 0.05]
    failed = len(signs) > 1 and (few or bool(clear))
    if failed:
        a.said = f"The design has failed: the estimators do not even agree on the direction. They run from {fig(min(r['est'] for r in rows))} to {fig(max(r['est'] for r in rows))}. Do not pick the one you like."
    elif few:
        a.said = f"The outcome {y} grew by {more(main['est'])} for the treated than for the others. With {n1} treated and {n0} untreated units no error bar means anything, so none is shown. Judge it with fake units and dates."
    else:
        a.said = f"The change moved {y} by {fig(main['est'])} for those it hit, {between(main['lo'], main['hi'])}, if they would otherwise have moved like the rest. {chance(main['p'])}"
    a.write = f"The average treatment effect on the treated was {fig(main['est'])}" + ("" if few else f", 95% CI [{fig(main['lo'])}, {fig(main['hi'])}], t({num(main['df'], 0)}) = {num(main['t'])}, {p_text(main['p'])}") + f" (Callaway & Sant'Anna, 2021; {n1} treated units in {len(p.starts[p.starts > 0])} cohorts, compared with {'never-treated' if against == 'never' else 'not-yet-treated'} units{', standard errors clustered by unit' if not few else ''})."
    a.table("estimates", "The effect, seven ways", [("name", "Estimator", "text"), ("est", "Effect", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("se", "Error", "d3"), ("t", "t", "d2"), ("p", "p", "p"), ("why", "What it does", "text")], rows, ("Errors by unit. Degrees of freedom follow the number of units on each side." if not few else f"No error bars: fewer than {FEW} units on one side.") + (" Only the first uses the controls." if x is not None else ""))
    when, est, psi = events(c, p)
    sd = np.sqrt((psi**2).sum(1))
    df = 0 if few else int(freedom(psi[len(when) - 1], p.g))
    wide = whole_path(psi) * (stats.t.ppf(0.975, df) / 1.96 if df else 1)
    points = [{"x": int(k), "y": e, "lo": None if few else e - wide * v, "hi": None if few else e + wide * v} for k, e, v in zip(when, est, sd, strict=True)] + [{"x": -1, "y": 0.0, "lo": None if few else 0.0, "hi": None if few else 0.0}]
    a.table("path", "By time since the start", [("e", "Periods since the start", "n"), ("est", "Effect", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("n", "Treated units", "n")], [{"e": int(k), "est": e, "lo": None if few else e - wide * v, "hi": None if few else e + wide * v, "n": int(c["n"][(c["t"] - c["g"]) == k].sum())} for k, e, v in zip(when, est, sd, strict=True)], "Measured from the last period before the start. The ranges hold for the whole path at once.")
    if len(p.starts) > 1:
        by = []
        for g in np.unique(c["g"]):
            m = post & (c["g"] == g)
            if m.any():
                k = int((p.g == g).sum())
                by.append({"g": p.times[g], "n": k, **bar(*average(c, m, p.g), None if few or k < FEW else p.g)})
        a.table("cohorts", "By start", [("g", "First treated time", "text"), ("n", "Units", "n"), ("est", "Effect", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p")], by)
    if near:
        g = whole.g.copy()
        g[np.isin(whole.units, list(near))] = whole.starts[whole.starts > 0].min()
        g[whole.treated] = 0  # out of the way: only the close ones against those left alone
        there = cells(Panel(whole.y, g, whole.units, whole.times, whole.dates, 0), None, "never" if n0 >= 2 else "notyet")
        spill = bar(*average(there, there["t"] >= there["g"], g), g if min(len(near), n0) >= FEW else None)
        kept = cells(whole, None, against)
        both = bar(*average(kept, kept["t"] >= kept["g"], whole.g), None if few else whole.g)
        a.table("close", "Rivals and neighbours", [("what", "", "text"), ("est", "Effect", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p"), ("n", "Units", "n")], [{"what": w, **{k: q[k] for k in ("est", "lo", "hi", "p")}, "n": n} for w, q, n in (("The treated, against units far away", main, n1), ("The close ones, against units far away", spill, len(near)), ("The treated, had the close ones stayed in the comparison", both, n1))], "The close ones count from the first start of any treated unit. If they moved too, comparing with them hides a part of the effect, or adds to it.")
        moved = spill["p"] is not None and spill["p"] < 0.05
        a.check("The change did not spill over", None if spill["p"] is None else not moved, f"Units close to the treated changed by {fig(spill['est'])}" + (f" ({p_text(spill['p'])})." if spill["p"] is not None else ". Too few of them for an error bar."), "Then the whole effect is wider than the one on the treated. Report both." if moved else "")
    if looks and not few:
        got = [(f.label(c), *average(q, q["t"] >= q["g"], z.g), z) for c, z in looks for q in [cells(z, None, against)]]
        got.insert(0, (y, *average(c, post, p.g), p))
        order = pd.Index(sorted({u for *_, z in got for u in z.units}, key=str))
        pull = np.zeros((len(got), len(order)))
        for i, (_, _, v, z) in enumerate(got):
            pull[i, order.get_indexer(z.units)] = v
        alone = [bar(e, v, z.g) for _, e, v, z in got]
        ts = np.array([abs(q["t"]) if q["t"] is not None else 0.0 for q in alone])
        sd = np.sqrt((pull**2).sum(1))
        luck = np.abs(np.random.default_rng(1).multivariate_normal(np.zeros(len(got)), (pull / sd[:, None]) @ (pull / sd[:, None]).T, 9999, method="eigh"))
        luck = np.abs(stats.t.ppf(stats.norm.cdf(luck), min(q["df"] or 1 for q in alone)))
        fixed, last = {}, 0.0
        down = np.argsort(-ts)
        for k, i in enumerate(down):  # the largest against the largest of all, the next against the largest of the rest (Romano and Wolf 2005)
            last = max(last, float((1 + (luck[:, down[k:]].max(1) >= ts[i]).sum()) / 10000))
            fixed[i] = last
        rows_ = [{"what": n, "est": q["est"], "lo": q["lo"], "hi": q["hi"], "p": q["p"], "all": fixed[i]} for i, ((n, *_), q) in enumerate(zip(got, alone, strict=True))]
        a.table("others", "All outcomes tried on this change", [("what", "Outcome", "text"), ("est", "Effect", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p alone", "p"), ("all", "p for all tried", "p")], rows_, f"{len(got)} outcomes. The last column keeps the chance of even one false find at 5%, and knows that outcomes move together (Romano and Wolf).")
        gone = [r["what"] for r in rows_ if r["p"] is not None and r["p"] < 0.05 <= r["all"]]
        a.check("It holds after counting every outcome tried", not gone, "Nothing that looked clear by itself is lost." if not gone else f"No longer clear: {', '.join(gone)}.", "" if not gone else "Report the last column. Others may have used the same change before you too, and those looks count as well.")
        a.fact("p_all", f"p for all {len(got)} outcomes", fixed[0], "p")
    a.chart("path", "Effect by time since the start", "path", series=[{"label": "Effect", "points": sorted(points, key=lambda q: q["x"])}], xlabel="Periods since the start", ylabel=y, event={"x": 0, "label": "Start"}, ribbon=True)
    a.chart("estimates", "The same question to each estimator", "forest", rows=[{"label": r["name"], "estimate": r["est"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=y)
    a.check("Enough units on each side", not few, f"{n1} treated and {n0} never treated.", "" if not few else "Use fake units and fake dates instead of an error bar.", "cause_few")
    a.check("The estimators agree on the direction", len(signs) == 1 or None if not failed else False, "All have the same sign." if len(signs) == 1 else "They do not, and at least one says it is sure." if failed and not few else "They do not, but none is far from 0." if not failed else "They do not.", "" if len(signs) == 1 or not failed else "Look at who is compared with whom. Units already treated, a changing mix of units or other events are the usual reasons.")
    pre = when < 0
    if pre.any() and not few:
        k = min(pre.sum(), max(1, df // 3))  # with few units a long list of zeros cannot be tested at once
        near = np.flatnonzero(pre)[-k:]
        v = psi[near] @ psi[near].T
        wald = float(est[near] @ np.linalg.pinv(v) @ est[near]) / k
        pp = float(stats.f.sf(wald * (df - k + 1) / df, k, max(df - k + 1, 1)))
        a.check("They moved alike before", pp >= 0.05, f"Differences in the {k} period{'s' if k > 1 else ''} before are {'no larger than chance' if pp >= 0.05 else 'larger than chance'} ({p_text(pp)}).", "Not seeing a difference is not the same as there being none. See how large a drift could hide." if pp >= 0.05 else "The groups were already drifting apart. The effect above holds that drift too.", "cause_pretrends")
    elif not pre.any():
        a.check("They moved alike before", None, "There is only one period before, so nobody can tell.", "Add earlier periods.")
    a.check("Nothing else hit the treated at the same time", None, "No number can tell. Look at what else changed for them then.")
    a.fact("att", "Effect", main["est"], "d3")
    a.fact("lo", "Low end", main["lo"], "d3")
    a.fact("hi", "High end", main["hi"], "d3")
    a.fact("p", "p", main["p"], "p")
    a.fact("treated", "Treated units", n1, "n")
    a.fact("never", "Never treated units", n0, "n")
    a.limits = ["It holds only if the treated would have moved like the others without the change. That cannot be proved.", "It is the effect on those who were treated, not on everybody."]
    a.code = """import pandas as pd, numpy as np
d = pd.read_csv("data.csv")  # unit, time, y, g (first treated time, empty if never)
w, g = d.pivot(index="unit", columns="time", values="y"), d.groupby("unit")["g"].first()
effect, n = [], []
for start in sorted(g.dropna().unique()):
    base = w.columns[w.columns < start]
    if len(base) == 0: continue
    for t in w.columns[w.columns >= start]:
        change = w[t] - w[base[-1]]
        others = g.isna()""" + (" | (g > t)" if against == "notyet" else "") + """
        if others.sum() < 2: continue
        effect.append(change[g == start].mean() - change[others].mean()); n.append((g == start).sum())
print(np.average(effect, weights=n))  # Callaway and Sant'Anna, without controls and gaps"""
    a.sources = [CS, "Sun, L., & Abraham, S. (2021). Estimating dynamic treatment effects in event studies with heterogeneous treatment effects. Journal of Econometrics, 225(2), 175-199.", "Borusyak, K., Jaravel, X., & Spiess, J. (2024). Revisiting event-study designs: Robust and efficient estimation. Review of Economic Studies, 91(6), 3253-3285.", "Gardner, J. (2022). Two-stage differences in differences. arXiv:2207.05943.", "Cengiz, D., Dube, A., Lindner, A., & Zipperer, B. (2019). The effect of minimum wages on low-wage jobs. Quarterly Journal of Economics, 134(3), 1405-1454.", "de Chaisemartin, C., & D'Haultfoeuille, X. (2020). Two-way fixed effects estimators with heterogeneous treatment effects. American Economic Review, 110(9), 2964-2996."] + ([ROMANO] if looks else [])


@study("cause_amount", "causal", "Before and after, treated and not", "The treatment came in amounts, or went on and off. What did one more of it do?", "Switchers against stayers (de Chaisemartin and D'Haultfoeuille)", (PANEL[0], PANEL[1], PANEL[2], In("amount", "Amount of treatment", takes=NUMERIC, help="Any number, or 1 and 0 when it goes on and off")), mistakes=("Turning an amount into yes or no at a line chosen after looking.", "Reading the two-way regression with amounts as an average effect. Some units can count with the wrong sign."), words="continuous treatment dose response intensity on off switching exposure shift tax rate dividend")
def cause_amount(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """From one time to the next, compares units whose amount changed with units whose amount stayed the same and had been alike before. It fits taxes, prices, ratings, or anything that goes up and down, when the effect shows by the next time."""
    y, unit, time, amount = s["y"], s["unit"], s["time"], s["amount"]
    if len({y, unit, time, amount}) < 4:
        raise Cannot("The outcome, the unit, the time and the amount must be four different columns")
    t = pd.DataFrame({"unit": f.df[unit], "time": _when(f, f.df[time], time), "y": f.number(y), "amount": f.number(amount)}).dropna(subset=["unit", "time"])
    if t.duplicated(["unit", "time"]).any():
        raise Cannot("A unit has more than one row for the same time. Keep one row for each unit and time")
    Y, D = (t.pivot(index="unit", columns="time", values=c).to_numpy(float) for c in ("y", "amount"))
    n, periods = Y.shape
    if n < 10 or periods < 2:
        raise Cannot(f"The data hold {n} units and {periods} times. Ten units and two times are the least")
    dy, dd, was = np.diff(Y, axis=1), np.diff(D, axis=1), D[:, :-1]
    ok = np.isfinite(dy) & np.isfinite(dd)
    if not (np.abs(dd[ok]) > 0).any():
        raise Cannot(f"{f.label(amount)} never changes within a unit, so no change can be compared. If units differ from the start, compare them as groups with matching")
    levels = np.unique(was[ok])
    exact = len(levels) <= 20
    still = np.abs(dd) <= (0 if exact or (dd[ok] == 0).mean() > 0.05 else 0.1 * np.std(dd[ok]))  # with amounts that always move a little, a tenth of the usual change counts as staying
    kind = np.searchsorted(levels, was) if exact else np.searchsorted(np.quantile(was[ok], [0.2, 0.4, 0.6, 0.8]), was)

    def switch(change: np.ndarray, use: np.ndarray) -> tuple[float, np.ndarray, int, int]:
        """The change of switchers less that of stayers who stood at the same amount, for one more of it, and each unit's pull."""
        top, size, pull, own, count, left = 0.0, 0.0, np.zeros(n), np.zeros(n), 0, 0
        for j in range(change.shape[1]):
            for k in np.unique(kind[use[:, j], j]):
                here = use[:, j] & (kind[:, j] == k)
                move, stay = here & ~still[:, j], here & still[:, j]
                if not move.any():
                    continue
                if stay.sum() < 2:
                    left += int(move.sum())
                    continue
                sg = np.sign(dd[move, j])
                m = change[stay, j].mean()
                top += (sg * (change[move, j] - m)).sum()
                size += np.abs(dd[move, j]).sum()
                pull[move] += sg * (change[move, j] - m)
                own[move] += np.abs(dd[move, j])
                pull[stay] -= sg.sum() / stay.sum() * (change[stay, j] - m) * np.sqrt(stay.sum() / (stay.sum() - 1))
                count += int(move.sum())
        if not size:
            raise Cannot("No unit that changed its amount has units beside it that stood at the same amount and kept it. Then nobody shows what would have happened")
        est = top / size
        return est, (pull - est * own) / size, count, left

    moved = (ok & ~still).any(1)
    est, psi, count, lost = switch(dy, ok)
    main = bar(est, psi * np.sqrt(n / (n - 1)), moved.astype(int))
    few = min(moved.sum(), n) < FEW
    # the plain way: changes on changes within each time
    def plain(change: np.ndarray, use: np.ndarray) -> dict[str, Any]:
        x, z = (np.where(use, v, 0.0) - np.where(use, v, 0.0).sum(0) / np.maximum(use.sum(0), 1) for v in (dd, change))
        x, z = np.where(use, x, 0.0), np.where(use, z, 0.0)
        b = float((x * z).sum() / (x**2).sum())
        return bar(b, (x * (z - b * x)).sum(1) / (x**2).sum() * np.sqrt(n / (n - 1)), moved.astype(int))

    rows = [{"what": "Those that changed against those that stayed", **main}, {"what": "Changes on changes, a straight line", **plain(dy, ok)}]
    for name, sign in (("Only when it went up", 1), ("Only when it went down", -1)):
        use = ok & (still | (np.sign(dd) == sign))
        try:
            e, v, c, _ = switch(dy, use)
        except Cannot:
            continue
        if c >= 5:
            rows.append({"what": name, **bar(e, v * np.sqrt(n / (n - 1)), moved.astype(int))})
    before = None
    if periods >= 3:  # the change of the outcome one step earlier, for units whose amount had not moved then
        use = ok & np.column_stack([np.zeros(n, bool), ok[:, :-1] & still[:, :-1]])
        try:
            e, v, c, _ = switch(np.column_stack([np.full(n, np.nan), dy[:, :-1]]), use)
            before = bar(e, v * np.sqrt(n / (n - 1)), moved.astype(int)) | {"count": c}
            rows.append({"what": "The step before the change, where nothing should show", **before})
        except Cannot:
            pass
    out, what = f.label(y), f.label(amount)
    a.said = f"One more of {what} moved {out} by {fig(est)} by the next time" + (f", {between(main['lo'], main['hi'])}, if units that changed would otherwise have moved like those that stood at the same amount and stayed. {chance(main['p'])}" if not few else f". Only {int(moved.sum())} units ever changed, too few for an error bar.")
    a.write = f"Comparing switchers with stayers at the same baseline level (de Chaisemartin & D'Haultfoeuille), a one-unit increase in {what} changed {out} by {fig(est)}" + ("" if few else f", 95% CI [{fig(main['lo'])}, {fig(main['hi'])}], {p_text(main['p'])}") + f" ({count} switches in {int(moved.sum())} of {n} units, standard errors clustered by unit)."
    if few:
        rows = [{**r, "se": None, "lo": None, "hi": None, "p": None} for r in rows]
    a.table("effect", f"What one more of {what} did by the next time", [("what", "", "text"), ("est", "Effect", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p")], [{k: r[k] for k in ("what", "est", "lo", "hi", "p")} for r in rows], f"{count} changes of the amount have stayers to compare with" + (f", {lost} have none and are left out" if lost else "") + ("." if exact else ". Units are alike when they stood in the same fifth of the amounts."))
    net = np.where(ok, dy, 0.0) - np.where(ok, dy, 0.0).sum(0) / np.maximum(ok.sum(0), 1)
    v, z = dd[ok & ~still], net[ok & ~still]
    base = net[ok & still].mean() if (ok & still).any() else 0.0
    cuts = np.array_split(np.argsort(v, kind="stable"), min(20, max(1, len(v) // 5)))
    a.chart("amounts", "By how much the amount changed", "xy", points=[{"x": float(v[c].mean()), "y": float(z[c].mean() - base)} for c in cuts] + [{"x": 0.0, "y": 0.0}], xlabel=f"Change of {what}", ylabel=f"Change of {out}, against those that stayed", lines=[{"label": "One more of it", "points": [{"x": float(u), "y": float(est * u)} for u in (min(v.min(), 0), max(v.max(), 0))]}])
    a.chart("effect", f"One more of {what}", "forest", rows=[{"label": r["what"], "estimate": r["est"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=out)
    a.check("Enough units changed", not few and moved.sum() >= 20, f"{int(moved.sum())} of {n} units changed their amount at least once.", "" if not few and moved.sum() >= 20 else "The range rests on few units.")
    a.check("Most changes have somebody to compare with", count >= lost, f"{count} have, {lost} have not." + ("" if exact or not lost else " Amounts here nearly always move, so few units stay where they were."), "" if count >= lost else "Read the straight line beside it, which uses all of them but needs the effect to be the same everywhere.")
    a.check("Nothing showed one step before", None if before is None or before["p"] is None else before["p"] >= 0.05, "There is no earlier step to look at." if before is None or before["p"] is None else f"One step before the change the outcome moved by {fig(before['est'])} ({p_text(before['p'])}).", "" if before is None or before["p"] is None or before["p"] >= 0.05 else "Units that were about to change were already moving. The effect holds that too.")
    ups = [r for r in rows if r["what"].startswith("Only")]
    if len(ups) == 2:
        same = np.sign(ups[0]["est"]) == np.sign(ups[1]["est"])
        a.check("Up and down do the same in reverse", same or None, f"One more on the way up: {fig(ups[0]['est'])}. On the way down: {fig(ups[1]['est'])}.", "" if same else "What is done may not come undone. Report both.")
    a.check("The effect shows by the next time", None, "A slower effect is counted as part of what later changes meet, and bends the answer. Use longer steps if it takes time.")
    a.check("Nobody was moved for a reason tied to the outcome", None, "No number can tell. Write down who set the amount, and why it changed then.")
    a.fact("b", "Effect of one more", est, "d3")
    a.fact("lo", "Low end", main["lo"] if not few else None, "d3")
    a.fact("hi", "High end", main["hi"] if not few else None, "d3")
    a.fact("p", "p", main["p"] if not few else None, "p")
    a.fact("units", "Units that changed", int(moved.sum()), "n")
    a.limits = ["It is the effect on units that changed, at the times they changed.", "It takes each more of the amount to do the same. The picture shows whether that is so."]
    hand("data", lambda: t[["unit", "time", "y", "amount"]].assign(alike=t["amount"] if exact else np.nan).dropna(subset=["y", "amount"]))
    a.code = f"""import pandas as pd, numpy as np
d = pd.read_csv("data.csv")
y, m = (d.pivot(index="unit", columns="time", values=c).to_numpy(float) for c in ("y", "amount"))
dy, dm, was = np.diff(y), np.diff(m), m[:, :-1]
ok = np.isfinite(dy) & np.isfinite(dm)
still = np.abs(dm) <= {"0" if exact or (dd[ok] == 0).mean() > 0.05 else "0.1 * np.std(dm[ok])"}
kind = {"was" if exact else "np.searchsorted(np.quantile(was[ok], [.2, .4, .6, .8]), was)"}
top = size = 0
for j in range(dy.shape[1]):
    for k in np.unique(kind[ok[:, j], j]):
        here = ok[:, j] & (kind[:, j] == k); move, stay = here & ~still[:, j], here & still[:, j]
        if move.any() and stay.sum() > 1:
            top += (np.sign(dm[move, j]) * (dy[move, j] - dy[stay, j].mean())).sum(); size += np.abs(dm[move, j]).sum()
print(top / size)  # what one more of it did"""
    a.sources = ["de Chaisemartin, C., & D'Haultfoeuille, X. (2020). Two-way fixed effects estimators with heterogeneous treatment effects. American Economic Review, 110(9), 2964-2996.", "de Chaisemartin, C., D'Haultfoeuille, X., Pasquier, F., Sow, D., & Vazquez-Bare, G. (2024). Difference-in-differences for continuous treatments and instruments with stayers. Working paper.", "Callaway, B., Goodman-Bacon, A., & Sant'Anna, P. H. C. (2024). Difference-in-differences with a continuous treatment. NBER Working Paper 32117."]


@study("cause_pretrends", "causal", "Before and after, treated and not", "Were they already drifting apart before?", "Honest pre-trends (Roth; Rambachan and Roth)", (*PANEL, AGAINST), mistakes=("Writing that the test for equal trends was passed. With few units it passes almost anything.", "Dropping the test when it fails."), words="parallel trends pre-trend test HonestDiD sensitivity relative magnitudes power")
def cause_pretrends(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Asks not whether a test for equal trends was passed but how large a drift it would have missed, and what is left of the effect if such a drift had gone on. It fits after a difference in differences with two or more periods before the start."""
    p = panel(f, s)
    possible(p)
    n1, n0 = _who(a, p)
    n1 -= int((p.g == 0).sum())
    if min(n1, n0 or n1) < FEW:
        raise Cannot(f"With {n1} treated and {n0} untreated units the spread cannot be known, so neither can the drift that would hide in it. Use fake units and dates")
    if s["against"] == "never" and n0 < 2:
        raise Cannot(f"{n0} units are never treated. Compare with units not treated yet instead")
    df = min(n1, n0 or n1) - 1
    when, est, psi = events(cells(p, None, s["against"]), p)
    pre, post = np.flatnonzero(when < 0), np.flatnonzero(when >= 0)
    if len(pre) < 1:
        raise Cannot("There is only one period before the start, so a drift before cannot be seen. Add earlier periods")
    if not len(post):
        raise Cannot("There is no period after the start with units to compare with")
    if len(pre) > 12:
        pre = pre[-12:]  # far periods say little about the drift at the start and rest on few starters
    v = psi @ psi.T
    sd, crit = np.sqrt(np.diag(v)), stats.t.ppf(0.975, df)
    use = np.r_[pre, post]
    hand("steps", lambda: pd.DataFrame({"e": when[use], "b": est[use], **{f"v{i}": v[use, k] for i, k in enumerate(use)}}))
    y = f.label(s["y"])
    # the straight drift a period that the pre-test would find four times in five
    back = when[pre] + 1  # periods away from the one all is measured from
    r = v[np.ix_(pre, pre)] / np.outer(sd[pre], sd[pre])
    z = np.random.default_rng(1).multivariate_normal(np.zeros(len(pre)), r, 4000, method="eigh")
    far = whole_path(psi[pre]) * crit / 1.96  # several periods are looked at, so each may stray a little further
    seen = bool((np.abs(est[pre]) > far * sd[pre]).any())
    found = lambda slope: (np.abs(z + slope * back / sd[pre]) > far).any(1).mean()  # noqa: E731
    lo, hi = 0.0, 1.0 * sd[pre].max()
    while found(hi) < 0.8:
        hi *= 2
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if found(mid) < 0.8 else (lo, mid)
    drift = hi
    ahead = when[post] + 1
    steps = np.zeros((len(pre), len(when)))  # each step of the difference before the start, as a mix of the estimates
    for i, k in enumerate(pre):
        steps[i, k] = -1
        if i + 1 < len(pre):
            steps[i, pre[i + 1]] = 1

    def bounds(l: np.ndarray, m: float) -> tuple[float, float]:
        """The range of the effect when a step after the start can be up to `m` times the largest step before (Rambachan and Roth 2023). For each step that could be the largest the end of the range is a mix of the estimates, so its error is known. The widest over all steps is taken, which is a little wider than theirs."""
        reach = m * float(l[post] @ ahead)
        out = []
        for a_ in steps:
            for sign in (1, -1):
                low, high = l - sign * reach * a_, l + sign * reach * a_
                if sign * (a_ @ est) >= 0:
                    out.append((low @ est - crit * (low @ v @ low) ** 0.5, high @ est + crit * (high @ v @ high) ** 0.5))
        return min(q[0] for q in out), max(q[1] for q in out)

    first, whole = np.zeros(len(when)), np.zeros(len(when))
    first[post[0]], whole[post] = 1, 1 / len(post)

    def breaks(l: np.ndarray) -> float:
        """How many times the largest step before a later step may be until 0 is no longer ruled out."""
        inside = lambda m: bounds(l, m)[0] <= 0 <= bounds(l, m)[1]  # noqa: E731
        if inside(0):
            return 0.0
        lo, hi = 0.0, 1.0
        while not inside(hi):
            hi *= 2
            if hi > 64:
                return hi
        for _ in range(30):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if inside(mid) else (mid, hi)
        return lo

    rows = []
    for l, name in ((first, "First period"), (whole, f"Average of {len(post)} periods")):
        for m in (0, 0.5, 1, 2):
            b = bounds(l, m)
            rows.append({"what": name, "drift": "No drift at all" if m == 0 else f"Steps up to {m:g} times the largest before", "est": float(l @ est), "lo": b[0], "hi": b[1], "zero": "no" if b[0] <= 0 <= b[1] else "yes"})
        # a straight drift carried on: the best line through the periods before, taken off
        w = np.linalg.pinv(v[np.ix_(pre, pre)])
        slope = np.zeros(len(when))
        slope[pre] = w @ back / (back @ w @ back)
        mix = l - float(l[post] @ ahead) * slope
        c, e = float(mix @ est), crit * float(mix @ v @ mix) ** 0.5
        rows.append({"what": name, "drift": "The drift before goes on in a straight line", "est": c, "lo": c - e, "hi": c + e, "zero": "no" if c - e <= 0 <= c + e else "yes"})
    b1, b2 = breaks(first), breaks(whole)
    size, hidden = float(whole @ est), drift * float(ahead.mean())
    a.said = ("The groups were already moving apart before the start. " if seen else "No drift is seen before the start, but ") + f"{'A' if seen else 'a'} drift of {fig(drift)} a period would have been missed one time in five, and it would add up to {fig(hidden)} in the effect of {fig(size)}. " + (f"The effect in the first period stays clear of 0 until later steps are {num(b1, 1)} times the largest one before." if b1 > 0 else "The effect in the first period is not clear of 0 even with no drift.")
    a.write = f"{'At least one pre-treatment coefficient' if seen else 'No pre-treatment coefficient'} differed from zero at the 5% level, allowing for their number. A linear violation of parallel trends of {fig(drift)} per period would be detected with 80% power (Roth, 2022). Under relative-magnitude bounds (Rambachan & Roth, 2023) the first-period effect remains significant up to M = {num(b1)}, the average effect up to M = {num(b2)}."
    a.table("bounds", "What is left of the effect if they drift", [("what", "Effect", "text"), ("drift", "If the drift after is", "text"), ("est", "Middle", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("zero", "Clear of 0", "text")], rows, "Our ranges are a little wider than those of the authors' program, never narrower.")
    a.table("before", "The periods before", [("e", "Periods since the start", "n"), ("est", "Difference", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3")], [{"e": int(when[k]), "est": est[k], "lo": est[k] - far * sd[k], "hi": est[k] + far * sd[k]} for k in pre], "The ranges hold for all of them at once.")
    a.chart("path", "The path, and the drift that would have been missed", "xy", points=[{"x": int(k), "y": float(e)} for k, e in zip(when, est, strict=True)] + [{"x": -1, "y": 0.0}], xlabel="Periods since the start", ylabel=y, lines=[{"label": "Drift missed one time in five", "points": [{"x": int(k), "y": float(np.copysign(drift, size) * (k + 1))} for k in when[[pre[0], -1]]], "dash": True}], refx=[{"x": 0, "label": "Start"}])
    a.chart("bounds", "The effect under each drift", "forest", rows=[{"label": f"{q['what']}. {q['drift']}", "estimate": q["est"], "lo": q["lo"], "hi": q["hi"]} for q in rows], ref=0, xlabel=y)
    a.check("No single period before stands out", not seen, "None is further from 0 than chance allows." if not seen else "At least one is.", "" if not seen else "Lead with the rows that let the drift go on.")
    a.check("A drift that mattered would have been seen", abs(hidden) < abs(size), f"The drift that could hide adds up to {fig(hidden)}, the effect is {fig(size)}.", "" if abs(hidden) < abs(size) else "The look at the time before cannot protect this result. Say so.")
    a.check("It survives a drift as large as before", b1 >= 1, f"The first period breaks at {num(b1, 1)} times the largest step before.", "" if b1 >= 1 else "A reader who believes in a drift like the one before need not believe the effect.")
    a.fact("drift", "Drift missed one time in five, a period", drift, "d3")
    a.fact("breaks", "Breaks at, first period", b1)
    a.fact("breaks_all", "Breaks at, average", b2)
    a.limits = ["It shows what a drift would do. It cannot say whether there was one after the start.", "A shock that hits the treated exactly at the start looks like an effect in every row."]
    a.code = """import pandas as pd, numpy as np
d = pd.read_csv("steps.csv")  # e: time since the start, b: the estimate, then their covariance
e, b, V = d["e"].to_numpy(), d["b"].to_numpy(), d.iloc[:, 2:].to_numpy()
pre = e < 0; k = e[pre] + 1; W = np.linalg.inv(V[np.ix_(pre, pre)])
slope = k @ W @ b[pre] / (k @ W @ k)              # straight drift before the start
print(b[~pre] - slope * (e[~pre] + 1))             # what is left if it goes on"""
    a.sources = [ROTH, RR]


def _change(y: np.ndarray, start: int, before: int, after: int) -> np.ndarray:
    """Each unit's average over some periods from the start, less its average over some before."""
    with np.errstate(all="ignore"):
        return np.nanmean(y[:, start : start + after], axis=1) - np.nanmean(y[:, max(start - before, 0) : start], axis=1)


@study("cause_few", "causal", "Before and after, treated and not", "Only one or a few units were hit. Is the effect real?", "Randomisation inference with few treated units", PANEL, mistakes=("Clustering errors with one treated unit. The bar looks tiny and means nothing.", MISTAKES[2]), words="randomization inference permutation few clusters wild bootstrap cluster jackknife single treated unit placebo")
def cause_few(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Pretends that other units, or other dates, were the treated ones, and counts how often that gives an effect as large. It needs no error bar, so it works with a single treated unit, where the usual ones are far too sure."""
    p = panel(f, s)
    possible(p)
    use = p.g > 0
    n0 = int((~p.treated).sum())
    n1, _ = _who(a, p)
    n1 -= int((~use).sum())
    if n0 < 10:
        raise Cannot(f"{n0} units are never treated. Ten or more are needed to stand in for the treated ones, else the smallest p that can come out is above 0.05")
    if n0 - n1 < 5:
        raise Cannot(f"There are {n1} treated and {n0} untreated units. Playing the treated ones leaves too few to compare with. This is not a case of few treated units: use difference in differences")
    periods, y = p.y.shape[1], f.label(s["y"])
    starts = p.starts[p.starts > 0]
    others = ~p.treated
    d = {int(g): _change(p.y, g, g, periods - g) for g in starts}
    ok = np.logical_and.reduce([np.isfinite(d[int(g)][others]) for g in starts])
    pool = np.flatnonzero(others)[ok]
    who = [(int(p.g[i]), i) for i in np.flatnonzero(p.treated & use) if np.isfinite(d[int(p.g[i])][i])]
    if not who:
        raise Cannot("The treated units have no outcome before or after their start")
    m, k = len(pool), len(who)
    mean = {g: v[pool].mean() for g, v in d.items()}
    single = np.array([d[g][i] - mean[g] for g, i in who])
    est = float(single.mean())
    # fake units: untreated ones are given the starts of the treated, and are compared with the rest
    rng = np.random.default_rng(1)
    ways = comb(m, k)
    if k == 1:
        picks = np.arange(m)[:, None]
    else:
        picks = np.argsort(rng.random((4999, m)), axis=1)[:, :k]
    table = np.stack([d[g][pool] for g, _ in who])  # one row a treated unit, by its own start
    chosen = np.stack([table[j][picks[:, j]] for j in range(k)], axis=1)
    rest = np.stack([(table[j].sum() - table[j][picks].sum(1)) / (m - k) for j in range(k)], axis=1)
    fake = (chosen - rest).mean(1)
    p_unit = float((1 + (np.abs(fake) >= abs(est) * (1 - 1e-12)).sum()) / (1 + len(fake)))
    # half the difference is the 97.5% point on each side, turned around the estimate
    cut = np.sort(np.abs(fake))[min(len(fake) - 1, int(np.ceil(0.95 * (len(fake) + 1))) - 1)]
    lo, hi = est - cut, est + cut
    enough = 1 / (1 + len(fake)) < 0.05
    rows = [{"test": "Fake units", "p": p_unit, "tried": len(fake), "ways": f"{ways:,}" if ways < 10**9 else "over a billion", "why": f"Untreated units take the place of the {k} treated"}]
    # fake dates: the treated units themselves, at earlier dates, over the same short spans
    first = int(starts.min())
    span = max(1, min(periods - int(starts.max()), first // 4))
    same = lambda shift: np.mean([_change(p.y, g - shift, span, span)[i] - np.nanmean(_change(p.y, g - shift, span, span)[pool]) for g, i in who])  # noqa: E731
    tries = [same(k_) for k_ in range(span, first - span + 1)]  # no fake window may reach into the real one
    dates = np.array([v for v in tries if np.isfinite(v)])
    real = same(0)
    p_date = float((1 + (np.abs(dates) >= abs(real)).sum()) / (1 + len(dates))) if len(dates) >= 10 else None
    rows.append({"test": "Fake dates", "p": p_date, "tried": len(dates), "ways": str(len(dates)), "why": f"The treated units at earlier dates, {span} period{'s' if span > 1 else ''} before against {span} after" if p_date is not None else "Too few earlier dates to try"})
    # with a few treated the change of each is one number, and two groups of numbers can be compared
    if k >= 2 and len(starts) == 1:
        x0, x1 = table[0], single + mean[who[0][0]]
        jack = np.sqrt((k - 1) / k * ((np.delete(np.tile(x1, (k, 1)), np.arange(k) * (k + 1)).reshape(k, -1).mean(1) - x1.mean()) ** 2).sum() + (m - 1) / m * (((x0.sum() - x0) / (m - 1) - x0.mean()) ** 2).sum())
        t = est / jack
        df = (x1.var(ddof=1) / k + x0.var(ddof=1) / m) ** 2 / ((x1.var(ddof=1) / k) ** 2 / (k - 1) + (x0.var(ddof=1) / m) ** 2 / (m - 1))
        rows.append({"test": "Cluster jackknife", "p": float(2 * stats.t.sf(abs(t), df)), "tried": k + m, "ways": "", "why": f"Leaves out one unit at a time. {num(df, 1)} degrees of freedom"})
        both = np.r_[x1, x0]
        hit = np.r_[np.ones(k), np.zeros(m)]
        z = hit - hit.mean()
        e0 = both - both.mean()
        flips = rng.choice([-1.0, 1.0], (4999, k + m))

        def tstat(v: np.ndarray) -> np.ndarray:
            b = v @ z / (z @ z)
            left = v - v.mean(-1, keepdims=True) - b[..., None] * z
            return b / np.sqrt(((left * z) ** 2).sum(-1))

        wild = float((1 + (np.abs(tstat(flips * e0)) >= abs(tstat(both))).sum()) / 5000)
        rows.append({"test": "Wild bootstrap", "p": wild, "tried": 4999, "ways": f"{2 ** min(k, 40):,} for the treated", "why": "Flips the sign of whole units" + (f". With {k} treated units it hardly ever finds anything, so a large p says little" if k < FEW else "")})
    agree = p_unit < 0.05 and (p_date is None or p_date < 0.05)
    a.said = f"The outcome {y} grew by {more(est)} for the {'treated unit' if k == 1 else f'{k} treated units'} than for the {m} others. Played by untreated units, an effect as large comes out {(np.abs(fake) >= abs(est)).mean():.0%} of the time" + (f", and at earlier dates {(np.abs(dates) >= abs(real)).mean():.0%} of the time" if p_date is not None else "") + ". " + ("That is rare, so the effect is hard to put down to chance." if agree else "So chance can make an effect like this.")
    a.write = f"The effect on the {'treated unit' if k == 1 else f'{k} treated units'} was {fig(est)}, 95% range by inverting the placebo test [{fig(lo)}, {fig(hi)}], randomisation {p_text(p_unit)} over {len(fake):,} placebo assignments among {m} untreated units" + (f", and {p_text(p_date)} over {len(dates)} placebo dates." if p_date is not None else ".")
    a.table("tests", "How often chance does as much", [("test", "Pretend", "text"), ("p", "p", "p"), ("tried", "Tried", "n"), ("ways", "Ways there are", "text"), ("why", "How", "text")], rows, "No clustered error bar is shown. With few treated units it is far too small.")
    a.table("units", "Each treated unit", [("unit", "Unit", "text"), ("start", "First treated time", "text"), ("est", "Effect", "d3"), ("p", "p against untreated units", "p")], [{"unit": str(p.units[i]), "start": p.times[g], "est": e, "p": float((1 + (np.abs(d[g][pool] - mean[g]) >= abs(e)).sum()) / (1 + m))} for (g, i), e in zip(who, single, strict=True)])
    a.chart("fake", "Effects when untreated units play the treated", "hist", values=np.round(fake[:2000], 6).tolist(), xlabel=y, normal=False, mark=est)
    with np.errstate(all="ignore"):
        lines(a, "means", f"Average {y}", p, {"Treated": np.nanmean(p.y[[i for _, i in who]], axis=0), "Not treated": np.nanmean(p.y[pool], axis=0)}, y, int(starts[0]) if len(starts) == 1 else None)
    a.check("Enough ways to pretend", enough and ways >= 20, f"There are {ways:,} ways to choose {k} of {m} units, so p can go down to {num(1 / (1 + len(fake)), 4)}." if ways < 10**9 else "There are more ways than could be tried.", "" if enough else "More untreated units are needed before p can fall below 0.05.")
    spread = np.nanstd(np.diff(p.y[pool], axis=1), axis=1)
    mine = np.nanmean([np.nanstd(np.diff(p.y[i, : g])) for g, i in who])
    place = float((spread < mine).mean())
    a.check("The treated are as calm as those who play them", place < 0.9, f"Before the start the treated moved more than {place:.0%} of the others from one period to the next.", "" if place < 0.9 else "Wild units give large effects by nature, so p is too small. Compare with units that move as much.")
    if len(dates) >= 10 or first < 8:
        a.check("Fake dates say the same", None if p_date is None else (p_date < 0.05) == (p_unit < 0.05), "Too few earlier periods to try." if p_date is None else f"Fake units give {p_text(p_unit)}, fake dates {p_text(p_date)}.")
    a.fact("att", "Effect", est, "d3")
    a.fact("p", "p, fake units", p_unit, "p")
    a.fact("p_date", "p, fake dates", p_date, "p")
    a.fact("treated", "Treated units", k, "n")
    a.fact("others", "Untreated units", m, "n")
    a.limits = ["It assumes that any of the units could have been the treated one. If this one was chosen for a reason that moves the outcome, a small p is not a cause.", f"With {k} treated unit{'s' if k > 1 else ''} the result says little about others."]
    a.code = f"""import pandas as pd, numpy as np
d = pd.read_csv("data.csv")  # unit, time, y, g (first treated time, empty if never)
w, g = d.pivot(index="unit", columns="time", values="y"), d.groupby("unit")["g"].first()
start = g.min()
x = w.loc[:, w.columns >= start].mean(axis=1) - w.loc[:, w.columns < start].mean(axis=1)
c = x[g.isna()]
effect = x[g.notna()].mean() - c.mean()
rng, k = np.random.default_rng(1), {k}
fake = [(lambda i: c.iloc[i[:k]].mean() - c.iloc[i[k:]].mean())(rng.permutation(len(c))) for _ in range(4999)]
print(effect, (1 + (np.abs(fake) >= abs(effect)).sum()) / 5000)""" if len(starts) == 1 else ""
    a.sources = ["Conley, T. G., & Taber, C. R. (2011). Inference with \"difference in differences\" with a small number of policy changes. Review of Economics and Statistics, 93(1), 113-125.", "MacKinnon, J. G., & Webb, M. D. (2020). Randomization inference for difference-in-differences with few treated clusters. Journal of Econometrics, 218(2), 435-450.", "MacKinnon, J. G., Nielsen, M. O., & Webb, M. D. (2023). Cluster-robust inference: A guide to empirical practice. Journal of Econometrics, 232(2), 272-299."]


METHODS = (("classic", "Classic mix of donors"), ("level", "Mix with a free level"), ("ridge", "Ridge-corrected mix"), ("did", "Synthetic difference in differences"), ("fill", "Matrix completion"))


@study("cause_synthetic", "causal", "One treated unit", "What would this unit have done without the change?", "Synthetic control family", (*PANEL, In("who", "Which treated unit", "text", optional=True, help="Needed only when units start at different times. Several with one start are averaged"), In("kind", "Which one leads", "choice", "classic", METHODS, more=True)), mistakes=("Trusting a close fit before the start. With many donors anything fits.", "Fitting prices or other running totals. Long rising lines fit each other by accident.", "Making the treated unit with one method and its placebos with another."), words="synthetic control Abadie augmented SCM SDID matrix completion donor pool placebo")
def cause_synthetic(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Mixes untreated units into a twin of the treated one, from the time before, and takes the gap afterwards as the effect. Every untreated unit goes through the same method as if it were treated, which shows how large a gap chance makes. It fits one treated unit with many periods before."""
    p = panel(f, s)
    possible(p)
    _who(a, p)
    treated = np.flatnonzero(p.treated & (p.g > 0))
    if s["who"]:
        treated = np.array([i for i in treated if str(p.units[i]) == str(s["who"]).strip()])
        if not len(treated):
            raise Cannot(f"{s['who']} is not among the treated units with a time before their start")
    if len(np.unique(p.g[treated])) > 1:
        raise Cannot(f"{len(treated)} units are treated, at {len(np.unique(p.g[treated]))} different times. Name one of them, such as {p.units[treated[0]]}")
    pre = int(p.g[treated[0]])
    name = str(p.units[treated[0]]) if len(treated) == 1 else f"the {len(treated)} treated units"
    y = p.y[treated].mean(0)
    seen = np.isfinite(y)  # a missing time is left out, never filled in
    donors = np.flatnonzero(~p.treated)
    whole = np.isfinite(p.y[donors][:, seen]).all(1)
    lost, donors = int((~whole).sum()), donors[whole]
    y, x, times, pre = y[seen], np.ascontiguousarray(p.y[donors][:, seen].T), [t for t, k in zip(p.times, seen, strict=True) if k], int(seen[:pre].sum())
    after = len(y) - pre
    if pre < 8:
        raise Cannot(f"There are {pre} periods before the start. Synthetic control needs 8 or more to learn the twin and to check it on some it has not seen")
    if after < 1:
        raise Cannot("The treated unit has no outcome after its start")
    if len(donors) < 5:
        raise Cannot(f"Only {len(donors)} untreated units have an outcome at every time. Five or more are needed" + (f". {lost} were left out because of gaps" if lost else ""))
    if y[:pre].std() == 0:
        raise Cannot(f"{f.label(s['y'])} of {name} never changes before the start, so no twin can be learned")
    cut = pre - max(2, pre // 4)
    with threadpool_limits(1):  # many small problems: one thread each is far faster
        fits = {k: fn for k, (_, fn) in _synth.KINDS.items()} | {"fill": _synth.completer(x, pre)}

        def run(unit: np.ndarray, pool: np.ndarray, kinds: Any = fits) -> dict[str, tuple[np.ndarray, float]]:
            """For each method the gap over time, and the miss on the last quarter before the start when it is held back."""
            out = {}
            early, pool = np.ascontiguousarray(pool[:pre, _synth.alike(unit, pool, cut)]), np.ascontiguousarray(pool[:, _synth.alike(unit, pool, pre)])
            for k in kinds:
                held = unit[cut:pre] - fits[k](unit[:pre], early, cut)[cut:]
                out[k] = unit - fits[k](unit, pool, pre), float(np.sqrt((held**2).mean()))
            return out

        play = np.sort(np.random.default_rng(1).permutation(len(donors))[:100])
        with ThreadPoolExecutor(4) as crew:
            fake = list(crew.map(lambda j: run(x[:, j].copy(), np.delete(x, j, 1)), play))
            mine = run(y, x)
            w, near = np.zeros(len(donors)), _synth.alike(y, x, pre)
            w[near] = _synth.weights(np.ascontiguousarray(x[:pre, near]), y[:pre], 0.0)
            big = [j for j in np.argsort(-w)[:8] if w[j] > 0.01]
            without = list(crew.map(lambda j: run(y, np.delete(x, j, 1), [s["kind"]])[s["kind"]][0][pre:].mean(), big))
    plain = float(np.sqrt(((y[cut:pre] - y[:cut].mean()) ** 2).mean()))
    tiny = 1e-9 * (np.abs(y).max() + 1)
    rows = []
    for k, label in METHODS:
        gap, miss = mine[k]
        est = float(gap[pre:].mean())
        ratios = np.array([abs(q[k][0][pre:].mean()) / (q[k][1] + tiny) for q in fake])  # each gap against how well its own twin was doing
        at = np.sort(ratios)[min(len(ratios) - 1, int(np.ceil(0.95 * (len(ratios) + 1))) - 1)] * miss
        rows.append({"id": k, "method": label, "est": est, "lo": est - at, "hi": est + at, "p": float((1 + (ratios >= abs(est) / (miss + tiny)).sum()) / (1 + len(ratios))), "miss": miss, "typical": float(np.median([q[k][1] for q in fake]))})
    r = next(q for q in rows if q["id"] == s["kind"])
    gap = mine[s["kind"]][0]
    fits_well = r["miss"] < plain and r["miss"] <= 2 * r["typical"]
    outcome = f.label(s["y"])
    many = len(play) >= 20
    a.said = f"After the start {outcome} of {name} was {fig(abs(r['est']))} {'above' if r['est'] > 0 else 'below'} its twin on average, {between(r['lo'], r['hi'])}. {round(r['p'] * (1 + len(play))) - 1} of {len(play)} untreated units put through the same method have a gap as large for their fit. " + ("" if fits_well else "But the twin does not follow the unit well on times it had not seen, so do not lean on it. ") + (chance(r["p"]) if many else f"With {len(play)} units to compare with, p cannot fall below {num(1 / (1 + len(play)))}, so this cannot settle it.")
    a.write = f"The average gap between {name} and its synthetic control after {times[pre]} was {fig(r['est'])}, 95% range from placebos [{fig(r['lo'])}, {fig(r['hi'])}], placebo {p_text(r['p'])} ({len(play)} donors, {pre} pre-treatment periods, {r['method'].lower()}). The root mean squared error on {pre - cut} held-back pre-treatment periods was {fig(r['miss'])}."
    a.table("methods", "The effect, five ways", [("method", "Method", "text"), ("est", "Average gap", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p by placebo", "p"), ("miss", "Miss on held-back times", "d3"), ("typical", "The same for untreated units", "d3")], rows, "Each placebo goes through the same method as the treated unit. A gap is judged against how well its own twin did on the last quarter before the start, which was held back." + (" Of the donors each unit gets the 100 whose path before the start is closest." if len(donors) > 100 else ""))
    a.table("weights", "Who is in the classic mix", [("unit", "Unit", "text"), ("w", "Share", "pct")], [{"unit": str(p.units[donors[j]]), "w": float(w[j])} for j in np.argsort(-w)[:15] if w[j] > 0.001])
    if without:
        a.table("without", "The effect without each of the main donors", [("unit", "Left out", "text"), ("est", "Average gap", "d3")], [{"unit": str(p.units[donors[j]]), "est": float(v)} for j, v in zip(big, without, strict=True)])
    q = Panel(np.empty((0, 0)), p.g, p.units, times, p.dates, 0)
    lines(a, "paths", f"{outcome}: the unit and its twin", q, {name[0].upper() + name[1:]: y, "Twin": y - gap}, outcome, pre)
    lines(a, "gaps", "The gap, and the gaps of untreated units", q, {name[0].upper() + name[1:]: gap} | {f"Untreated {i + 1}": v[s["kind"]][0] for i, v in enumerate(fake[:25])}, outcome, pre)
    if p.dates:
        for k in a.charts[-1]["series"][1:]:
            k["muted"] = True
    a.check("The twin follows on times it had not seen", fits_well, f"It missed by {fig(r['miss'])} on the {pre - cut} held-back periods. Guessing the unit's own average misses by {fig(plain)}, and the twins of untreated units miss by {fig(r['typical'])}.", "" if fits_well else "Use donors that are more alike, or changes instead of levels.")
    a.check("Enough donors to judge chance", many, f"{len(play)} untreated units were used as placebos.", "" if many else "With fewer than 20 p cannot fall below 0.05.")
    signs = {np.sign(q["est"]) for q in rows}
    a.check("The five methods agree on the direction", len(signs) == 1 or None if r["p"] >= 0.05 else len(signs) == 1, "They do." if len(signs) == 1 else "They do not.", "" if len(signs) == 1 else "Say so. The finding hangs on the method.")
    if without:
        same = all(np.sign(v) == np.sign(r["est"]) and abs(v - r["est"]) < 0.5 * abs(r["est"]) for v in without)
        a.check("No single donor makes the result", same, f"Leaving out one of the main donors gives {fig(min(without))} to {fig(max(without))}.", "" if same else "Look at that donor. Something may have happened to it.")
    step = np.diff(y[:pre])
    total = abs(np.corrcoef(y[1:pre], y[: pre - 1])[0, 1]) > 0.95 and abs(y[pre - 1] - y[0]) > 3 * step.std()
    a.check("The outcome is not a running total", not total, "It does not climb steadily." if not total else "It climbs like a price or a running total. Lines like that fit each other by accident.", "" if not total else "Run it on changes or returns and show both.")
    if lost:
        a.check("No gaps in the donors", None, f"{lost} untreated units had missing times and were left out. Nothing was filled in.")
    a.fact("att", "Average gap", r["est"], "d3")
    a.fact("p", "p by placebo", r["p"], "p")
    a.fact("miss", "Miss on held-back times", r["miss"], "d3")
    a.fact("donors", "Donors", len(donors), "n")
    a.limits = ["It holds only if nothing else hit the unit after the start, and the change did not touch the donors.", "The range comes from how untreated units miss their own twins. It assumes the treated one would have missed in the same way."]
    a.code = f"""import pandas as pd, numpy as np
from scipy.optimize import nnls
w = pd.read_csv("data.csv", dtype={{"unit": str}}).pivot(index="time", columns="unit", values="y").dropna(axis=1)
y, x, pre = w.pop({str(name)!r}).to_numpy(), w.to_numpy(), {pre}
big = 1e4 * np.abs(y).max()
share, _ = nnls(np.vstack([x[:pre], np.full(x.shape[1], big)]), np.r_[y[:pre], big], maxiter=100 * x.shape[1])
print((y - x @ share)[pre:].mean())  # the classic mix"""
    a.sources = [ABADIE, "Abadie, A., Diamond, A., & Hainmueller, J. (2010). Synthetic control methods for comparative case studies. Journal of the American Statistical Association, 105(490), 493-505.", "Ben-Michael, E., Feller, A., & Rothstein, J. (2021). The augmented synthetic control method. Journal of the American Statistical Association, 116(536), 1789-1803.", "Ferman, B., & Pinto, C. (2021). Synthetic controls with imperfect pretreatment fit. Quantitative Economics, 12(4), 1197-1221.", "Arkhangelsky, D., Athey, S., Hirshberg, D. A., Imbens, G. W., & Wager, S. (2021). Synthetic difference-in-differences. American Economic Review, 111(12), 4088-4118.", "Athey, S., Bayati, M., Doudchenko, N., Imbens, G., & Khosravi, K. (2021). Matrix completion methods for causal panel data models. Journal of the American Statistical Association, 116(536), 1716-1730."]


from . import _cross  # noqa: E402, F401  the designs on single rows register themselves here, after those over time
