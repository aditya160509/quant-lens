"""Do groups differ, do two answers go together: the everyday tests, computed as SPSS prints them."""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import GROUPS, NUMERIC, Answer, Cannot, Frame, In, num, p_text, size_word, study, sure


def split(f: Frame, y: str, by: str, least: int = 3) -> list[tuple[str, np.ndarray]]:
    """The numbers of each group, in the order of the groups."""
    if y == by:
        raise Cannot("The number and the groups must be two different columns")
    d = pd.DataFrame({"y": f.number(y), "g": f.groups(by)}).dropna()
    order = list(dict.fromkeys(f.words(by).get(k, k) for k in f.levels(by)))
    got = [(k, d.loc[d["g"] == k, "y"].to_numpy()) for k in order if (d["g"] == k).any()]
    small = [k for k, v in got if len(v) < least]
    if small:
        raise Cannot(f"{small[0]} has fewer than {least} answers. Join small groups on the Data page")
    if len(got) < 2:
        raise Cannot(f"{f.label(by)} has only one group in the rows that also have {f.label(y)}")
    return got


def levene(*groups: np.ndarray) -> tuple[float, float]:
    r = stats.levene(*groups, center="mean")
    return float(r.statistic), float(r.pvalue)


def normal(a: Answer, groups: list[tuple[str, np.ndarray]], to: str, **settings: Any) -> None:
    """Shapiro-Wilk in each group, judged by what it would change: with 30 or more in each group the averages are close to normal anyway."""
    bad, n = [], min(len(v) for _, v in groups)
    for k, v in groups:
        if 3 <= len(v) <= 5000 and np.ptp(v) > 0 and stats.shapiro(v).pvalue < 0.05:
            bad.append(k)
    skew = max(abs(stats.skew(v)) for _, v in groups if np.ptp(v) > 0) if any(np.ptp(v) > 0 for _, v in groups) else 0
    if not bad:
        a.check("Shape of the answers", True, "The answers are close enough to a normal curve (Shapiro-Wilk).")
    elif n >= 30 and skew < 2:
        a.check("Shape of the answers", True, f"Not a perfect normal curve (Shapiro-Wilk, {', '.join(bad[:3])}), but with {n} or more in each group the test holds.")
    else:
        a.check("Shape of the answers", False, f"Far from a normal curve in {', '.join(bad[:3])}, and the smallest group has {n}.", "Use the version based on ranks", to=to, **settings)


@study("two_groups", "survey", "Compare", "Do two groups differ?", "Independent samples t-test", (In("y", "What is measured", takes=NUMERIC), In("by", "The two groups", takes=GROUPS), In("groups", "Which two, if there are more", "text", optional=True, more=True, help="Two names with a comma between")), words="independent t test male female welch levene cohen", mistakes=("The same people measured twice need the paired test, not this one", "Comparing many questions one by one will find a difference by chance in 1 of 20"))
def two_groups(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Compares the averages of two separate groups. The version that does not assume equal spread (Welch) leads, because it is right in both cases."""
    g = split(f, o["y"], o["by"], 2)
    if o["groups"]:
        want = [w.strip().lower() for w in o["groups"].split(",")]
        g = [x for x in g if x[0].lower() in want]
    if len(g) != 2:
        raise Cannot(f"{f.label(o['by'])} has {len(g)} groups. Use the test for three or more groups, or name two of them")
    (ka, x), (kb, y) = g
    lev, lev_p = levene(x, y)
    same, welch = stats.ttest_ind(x, y), stats.ttest_ind(x, y, equal_var=False)
    diff, n1, n2 = x.mean() - y.mean(), len(x), len(y)
    sp = np.sqrt(((n1 - 1) * x.var(ddof=1) + (n2 - 1) * y.var(ddof=1)) / (n1 + n2 - 2))
    if sp == 0:
        raise Cannot(f"Everyone in both groups gave the same {f.label(o['y'])}")
    d = diff / sp
    label = f.label(o["y"])
    a.table("groups", f"{label} by {f.label(o['by'])}", [("group", "Group", "text"), ("n", "N", "n"), ("mean", "Mean", "d2"), ("sd", "SD", "d2"), ("se", "Std. error", "d3")], [{"group": k, "n": len(v), "mean": v.mean(), "sd": v.std(ddof=1), "se": v.std(ddof=1) / np.sqrt(len(v))} for k, v in g])
    rows = [{"way": w, "t": r.statistic, "df": r.df, "p": r.pvalue, "diff": diff, "lo": r.confidence_interval().low, "hi": r.confidence_interval().high} for w, r in (("Equal spread assumed", same), ("Equal spread not assumed (Welch)", welch))]
    a.table("test", "Independent samples t-test", [("way", "", "text"), ("t", "t", "d3"), ("df", "df", "d1"), ("p", "Sig. (2-tailed)", "p"), ("diff", "Difference", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3")], rows, note=f"Levene's test for equal spread: F = {lev:.3f}, {p_text(lev_p)}. Cohen's d = {d:.2f}.")
    a.chart("groups", f"{label} by {f.label(o['by'])}", "bars", items=[{"label": k, "value": v.mean(), "lo": v.mean() - 1.96 * v.std(ddof=1) / np.sqrt(len(v)), "hi": v.mean() + 1.96 * v.std(ddof=1) / np.sqrt(len(v))} for k, v in g], **{"as": "d2"}, ylabel=f"Mean {label}")
    a.chart("spread", "Every answer", "spread", groups=[{"label": k, "values": v.tolist()} for k, v in g], xlabel=label)
    w, p = rows[1], welch.pvalue
    hi, lo = (ka, kb) if diff > 0 else (kb, ka)
    size = size_word(d, 0.2, 0.5, 0.8)
    if p < 0.05:
        a.said = f"{hi} scored {num(abs(diff))} higher than {lo} on {label}, a {size} difference. {sure(p)}"
    else:
        a.said = f"No clear difference in {label} between {ka} and {kb}. The data fits anything from {num(w['lo'])} to {num(w['hi'])}. {sure(p)}"
    verb = "differed" if p < 0.05 else "did not differ significantly"
    a.write = f"{ka} (M = {x.mean():.2f}, SD = {x.std(ddof=1):.2f}) and {kb} (M = {y.mean():.2f}, SD = {y.std(ddof=1):.2f}) {verb} in {label}, t({welch.df:.1f}) = {welch.statistic:.2f}, {p_text(p)}, d = {d:.2f}, 95% CI [{w['lo']:.2f}, {w['hi']:.2f}]."
    a.check("Equal spread", lev_p >= 0.05, f"Levene's test: F = {lev:.2f}, {p_text(lev_p)}.", "" if lev_p >= 0.05 else "Read the second row, which does not need it")
    normal(a, g, "two_groups_ranks", y=o["y"], by=o["by"])
    power_note(a, d, n1, n2)
    for k, name, v, form in (("t", "t", welch.statistic, "d2"), ("p", "p-value", p, "p"), ("d", "Cohen's d", d, "d2"), ("diff", "Difference", diff, "d2")):
        a.fact(k, name, v, form)
    a.limits = ["It shows that the groups differ, not why. Something else may differ between them too."]
    a.code = f"from scipy import stats\na, b = (g['{o['y']}'].dropna() for _, g in df.groupby('{o['by']}'))\nstats.ttest_ind(a, b, equal_var=False)"
    a.sources = ["Delacre, Lakens and Leys (2017), Why psychologists should by default use Welch's t-test"]


def power_note(a: Answer, d: float, n1: int, n2: int) -> None:
    """The smallest difference this many people could show four times in five."""
    see = 2.802 * np.sqrt(1 / n1 + 1 / n2)
    a.check("Could it be seen?", see <= 0.5, f"With {n1} and {n2} people, only a difference of {see:.2f} standard deviations or more would usually be found.", "" if see <= 0.5 else "A smaller real difference would be missed. If nothing was found, write that the sample was too small to tell")


@study("two_groups_ranks", "survey", "Compare", "Do two groups differ, without needing a normal curve?", "Mann-Whitney U test", (In("y", "What is measured", takes=NUMERIC), In("by", "The two groups", takes=GROUPS)), words="mann whitney wilcoxon rank sum non parametric")
def two_groups_ranks(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Compares two separate groups by the order of their answers, not the averages. For small or lopsided samples and for ordered answers."""
    g = split(f, o["y"], o["by"], 2)
    if len(g) != 2:
        raise Cannot(f"{f.label(o['by'])} has {len(g)} groups. Use Kruskal-Wallis for three or more")
    (ka, x), (kb, y) = g
    ranks = stats.rankdata(np.concatenate([x, y]))
    r1, r2 = ranks[: len(x)], ranks[len(x) :]
    m = stats.mannwhitneyu(x, y, use_continuity=False, method="asymptotic")
    u = min(m.statistic, len(x) * len(y) - m.statistic)
    z = -abs(stats.norm.ppf(m.pvalue / 2))
    share, r = m.statistic / (len(x) * len(y)), abs(z) / np.sqrt(len(ranks))
    label = f.label(o["y"])
    a.table("ranks", f"{label} by {f.label(o['by'])}", [("group", "Group", "text"), ("n", "N", "n"), ("mean", "Mean rank", "d2"), ("sum", "Sum of ranks", "d1"), ("median", "Median", "d2")], [{"group": k, "n": len(v), "mean": q.mean(), "sum": q.sum(), "median": np.median(v)} for (k, v), q in zip(g, (r1, r2), strict=True)])
    a.table("test", "Mann-Whitney U test", [("u", "U", "d1"), ("z", "Z", "d3"), ("p", "Sig. (2-tailed)", "p"), ("r", "Effect size r", "d2")], [{"u": u, "z": z, "p": m.pvalue, "r": r}])
    a.chart("spread", "Every answer", "spread", groups=[{"label": k, "values": v.tolist()} for k, v in g], xlabel=label)
    hi, lo, s = (ka, kb, share) if share > 0.5 else (kb, ka, 1 - share)
    a.said = f"Take one person from each group: the one from {hi} has the higher {label} {s:.0%} of the time. {sure(m.pvalue)}"
    a.write = f"A Mann-Whitney test showed {'a significant' if m.pvalue < 0.05 else 'no significant'} difference in {label} between {ka} (Mdn = {np.median(x):.2f}) and {kb} (Mdn = {np.median(y):.2f}), U = {u:.1f}, z = {z:.2f}, {p_text(m.pvalue)}, r = {r:.2f}."
    for k, name, v, form in (("u", "U", u, "d1"), ("p", "p-value", m.pvalue, "p"), ("r", "Effect size r", r, "d2")):
        a.fact(k, name, v, form)
    a.limits = ["It is not a test of medians unless both groups have the same shape."]
    a.code = f"from scipy import stats\na, b = (g['{o['y']}'].dropna() for _, g in df.groupby('{o['by']}'))\nstats.mannwhitneyu(a, b, use_continuity=False)"


@study("before_after", "survey", "Compare", "Did the same people change?", "Paired samples t-test", (In("before", "First measure", takes=NUMERIC), In("after", "Second measure", takes=NUMERIC)), words="paired dependent t test pre post before after")
def before_after(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Compares two answers of the same people, before and after or two questions on the same scale."""
    d = pd.DataFrame({"x": f.number(o["before"]), "y": f.number(o["after"])}).dropna()
    if len(d) < 3 or o["before"] == o["after"]:
        raise Cannot("Choose two different columns with at least three people in both")
    x, y = d["x"].to_numpy(), d["y"].to_numpy()
    diff = y - x
    if np.ptp(diff) == 0:
        raise Cannot("Every person changed by exactly the same amount, so there is nothing to test")
    r, ci = stats.ttest_rel(y, x), stats.ttest_rel(y, x).confidence_interval()
    dz, la, lb = diff.mean() / diff.std(ddof=1), f.label(o["before"]), f.label(o["after"])
    a.table("pairs", "Both measures", [("what", "", "text"), ("n", "N", "n"), ("mean", "Mean", "d2"), ("sd", "SD", "d2")], [{"what": k, "n": len(d), "mean": v.mean(), "sd": v.std(ddof=1)} for k, v in ((la, x), (lb, y))], note=f"The two go together with r = {np.corrcoef(x, y)[0, 1]:.2f}.")
    a.table("test", "Paired samples t-test", [("diff", "Mean change", "d3"), ("sd", "SD of change", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3"), ("t", "t", "d3"), ("df", "df", "n"), ("p", "Sig. (2-tailed)", "p")], [{"diff": diff.mean(), "sd": diff.std(ddof=1), "lo": ci.low, "hi": ci.high, "t": r.statistic, "df": len(d) - 1, "p": r.pvalue}], note=f"Cohen's d for pairs = {dz:.2f}.")
    a.chart("change", "Change of each person", "hist", values=diff.tolist(), xlabel=f"{lb} less {la}", normal=True, mark=0)
    a.said = (f"{lb} is {num(abs(diff.mean()))} {'higher' if diff.mean() > 0 else 'lower'} than {la} for the same people, a {size_word(dz, 0.2, 0.5, 0.8)} change." if r.pvalue < 0.05 else f"No clear change from {la} to {lb}. The data fits anything from {num(ci.low)} to {num(ci.high)}.") + f" {sure(r.pvalue)}"
    a.write = f"{lb} (M = {y.mean():.2f}, SD = {y.std(ddof=1):.2f}) {'differed' if r.pvalue < 0.05 else 'did not differ significantly'} from {la} (M = {x.mean():.2f}, SD = {x.std(ddof=1):.2f}), t({len(d) - 1}) = {r.statistic:.2f}, {p_text(r.pvalue)}, d = {dz:.2f}."
    normal(a, [("the changes", diff)], "before_after_ranks", before=o["before"], after=o["after"])
    for k, name, v, form in (("diff", "Mean change", diff.mean(), "d2"), ("t", "t", r.statistic, "d2"), ("p", "p-value", r.pvalue, "p"), ("d", "Cohen's d", dz, "d2")):
        a.fact(k, name, v, form)
    a.limits = ["Without a group that did not get the treatment, a change may only be time passing or people answering twice."]
    a.code = f"from scipy import stats\nd = df[['{o['before']}', '{o['after']}']].dropna()\nstats.ttest_rel(d['{o['after']}'], d['{o['before']}'])"


@study("before_after_ranks", "survey", "Compare", "Did the same people change, without needing a normal curve?", "Wilcoxon signed-rank test", (In("before", "First measure", takes=NUMERIC), In("after", "Second measure", takes=NUMERIC)), words="wilcoxon signed rank non parametric paired")
def before_after_ranks(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Compares two answers of the same people by the order of the changes. For small samples and ordered answers."""
    d = pd.DataFrame({"x": f.number(o["before"]), "y": f.number(o["after"])}).dropna()
    diff = (d["y"] - d["x"]).to_numpy()
    moved = diff[diff != 0]
    if len(moved) < 5:
        raise Cannot(f"Only {len(moved)} people changed. The test needs at least five")
    ranks = stats.rankdata(np.abs(moved))
    up, down = ranks[moved > 0].sum(), ranks[moved < 0].sum()
    n = len(moved)
    ties = np.unique(np.abs(moved), return_counts=True)[1]
    z = (min(up, down) - n * (n + 1) / 4) / np.sqrt(n * (n + 1) * (2 * n + 1) / 24 - (ties**3 - ties).sum() / 48)
    p, r = 2 * stats.norm.cdf(z), abs(z) / np.sqrt(len(d))
    la, lb = f.label(o["before"]), f.label(o["after"])
    a.table("ranks", "Changes", [("what", "", "text"), ("n", "N", "n"), ("sum", "Sum of ranks", "d1")], [{"what": f"{lb} higher", "n": int((diff > 0).sum()), "sum": up}, {"what": f"{lb} lower", "n": int((diff < 0).sum()), "sum": down}, {"what": "The same", "n": int((diff == 0).sum()), "sum": None}])
    a.table("test", "Wilcoxon signed-rank test", [("z", "Z", "d3"), ("p", "Sig. (2-tailed)", "p"), ("r", "Effect size r", "d2")], [{"z": z, "p": p, "r": r}])
    a.chart("change", "Change of each person", "hist", values=diff.tolist(), xlabel=f"{lb} less {la}", mark=0)
    a.said = f"{int((diff > 0).sum())} people went up from {la} to {lb}, {int((diff < 0).sum())} went down and {int((diff == 0).sum())} stayed. {sure(p)}"
    a.write = f"A Wilcoxon signed-rank test showed {'a significant' if p < 0.05 else 'no significant'} change from {la} (Mdn = {d['x'].median():.2f}) to {lb} (Mdn = {d['y'].median():.2f}), z = {z:.2f}, {p_text(p)}, r = {r:.2f}."
    a.fact("z", "Z", z)
    a.fact("p", "p-value", p, "p")
    a.code = f"from scipy import stats\nd = df[['{o['before']}', '{o['after']}']].dropna()\nstats.wilcoxon(d['{o['after']}'], d['{o['before']}'], correction=False, mode='approx')"


@study("one_value", "survey", "Compare", "Is the average different from a known value?", "One sample t-test", (In("cols", "Questions", "columns", takes=NUMERIC), In("value", "The value to compare with", "number", 3)), words="one sample t test neutral test value")
def one_value(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Is the average answer really above or below a value, such as 3 for neutral on a scale of 1 to 5?"""
    rows, v = [], o["value"]
    for c in o["cols"]:
        x = f.number(c).dropna()
        if len(x) < 3 or np.ptp(x) == 0:
            raise Cannot(f"{f.label(c)} has too few different answers to test")
        r = stats.ttest_1samp(x, v)
        ci = r.confidence_interval()
        rows.append({"name": f.label(c), "n": len(x), "mean": x.mean(), "sd": x.std(), "t": r.statistic, "df": len(x) - 1, "p": r.pvalue, "diff": x.mean() - v, "lo": ci.low - v, "hi": ci.high - v})
    a.table("test", f"Against {v:g}", [("name", "", "text"), ("n", "N", "n"), ("mean", "Mean", "d2"), ("sd", "SD", "d2"), ("t", "t", "d3"), ("p", "Sig. (2-tailed)", "p"), ("diff", "Difference", "d2"), ("lo", "95% low", "d2"), ("hi", "95% high", "d2")], rows)
    a.chart("means", f"Distance from {v:g}", "forest", rows=[{"label": r["name"], "estimate": r["diff"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=f"Mean less {v:g}")
    up, down = [r for r in rows if r["p"] < 0.05 and r["diff"] > 0], [r for r in rows if r["p"] < 0.05 and r["diff"] < 0]
    r = rows[0]
    if len(rows) == 1:
        a.said = f"The average of {r['name']} is {r['mean']:.2f}, {num(abs(r['diff']))} {'above' if r['diff'] > 0 else 'below'} {v:g}. {sure(r['p'])}"
    else:
        a.said = f"Of {len(rows)} questions, {len(up)} are clearly above {v:g}, {len(down)} clearly below, and {len(rows) - len(up) - len(down)} cannot be told from it."
    a.write = "; ".join(f"{r['name']} (M = {r['mean']:.2f}, SD = {r['sd']:.2f}), t({r['df']}) = {r['t']:.2f}, {p_text(r['p'])}" for r in rows) + "."
    if len(rows) > 4:
        a.check("Many tests at once", None, f"With {len(rows)} tests, about {0.05 * len(rows):.1f} would look significant by chance.", "Count only those with p below " + f"{0.05 / len(rows):.4f}".lstrip("0"))
    a.fact("t", "t", r["t"])
    a.fact("p", "p-value", r["p"], "p")
    a.code = f"from scipy import stats\nstats.ttest_1samp(df['{o['cols'][0]}'].dropna(), {v:g})"


@study("more_groups", "survey", "Compare", "Do three or more groups differ?", "One-way ANOVA", (In("y", "What is measured", takes=NUMERIC), In("by", "The groups", takes=GROUPS), In("post", "Which pairs differ", "choice", "auto", (("auto", "Chosen from the data"), ("tukey", "Tukey"), ("games", "Games-Howell"), ("bonferroni", "Bonferroni")), more=True)), words="anova f test tukey post hoc analysis of variance", mistakes=("A significant result says that some groups differ, not which. Read the table of pairs", "Do not run a t-test for each pair"))
def more_groups(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Compares the averages of three or more separate groups at once, then says which pairs differ."""
    g = split(f, o["y"], o["by"], 2)
    vals = [v for _, v in g]
    n, k, label = sum(map(len, vals)), len(g), f.label(o["y"])
    grand = np.concatenate(vals).mean()
    ssb, ssw = sum(len(v) * (v.mean() - grand) ** 2 for v in vals), sum(((v - v.mean()) ** 2).sum() for v in vals)
    if ssw == 0:
        raise Cannot("Everyone inside each group gave the same answer, so there is nothing to compare with")
    F = (ssb / (k - 1)) / (ssw / (n - k))
    p, eta = stats.f.sf(F, k - 1, n - k), ssb / (ssb + ssw)
    omega = max(0.0, (ssb - (k - 1) * ssw / (n - k)) / (ssb + ssw + ssw / (n - k)))
    lev, lev_p = levene(*vals)
    w = np.array([len(v) / v.var(ddof=1) if v.var(ddof=1) > 0 else np.nan for v in vals])
    m = np.array([v.mean() for v in vals])
    if np.isfinite(w).all():
        mw = (w * m).sum() / w.sum()
        lam = sum((1 - wi / w.sum()) ** 2 / (len(v) - 1) for wi, v in zip(w, vals, strict=True))
        Fw = ((w * (m - mw) ** 2).sum() / (k - 1)) / (1 + 2 * (k - 2) / (k**2 - 1) * lam)
        dfw = (k**2 - 1) / (3 * lam)
        pw = stats.f.sf(Fw, k - 1, dfw)
    else:
        Fw = dfw = pw = np.nan
    a.table("groups", f"{label} by {f.label(o['by'])}", [("group", "Group", "text"), ("n", "N", "n"), ("mean", "Mean", "d2"), ("sd", "SD", "d2")], [{"group": q, "n": len(v), "mean": v.mean(), "sd": v.std(ddof=1)} for q, v in g])
    a.table("anova", "ANOVA", [("what", "", "text"), ("ss", "Sum of squares", "d3"), ("df", "df", "n"), ("ms", "Mean square", "d3"), ("f", "F", "d3"), ("p", "Sig.", "p")], [{"what": "Between groups", "ss": ssb, "df": k - 1, "ms": ssb / (k - 1), "f": F, "p": p}, {"what": "Within groups", "ss": ssw, "df": n - k, "ms": ssw / (n - k)}, {"what": "Total", "ss": ssb + ssw, "df": n - 1}], note=f"Levene: F = {lev:.3f}, {p_text(lev_p)}. Welch, which does not need equal spread: F({k - 1}, {num(dfw, 1)}) = {num(Fw)}, {p_text(pw)}. Eta squared = {eta:.3f}, omega squared = {omega:.3f}.")
    uneven = lev_p < 0.05 and np.isfinite(pw)
    way = {"auto": "games" if uneven else "tukey"}.get(o["post"], o["post"])
    pairs = pair_tests(g, way)
    a.table("pairs", {"tukey": "Pairs, Tukey", "games": "Pairs, Games-Howell", "bonferroni": "Pairs, Bonferroni"}[way], [("a", "Group", "text"), ("b", "Against", "text"), ("diff", "Difference", "d2"), ("lo", "95% low", "d2"), ("hi", "95% high", "d2"), ("p", "Sig.", "p")], pairs)
    a.chart("groups", f"{label} by {f.label(o['by'])}", "bars", items=[{"label": q, "value": v.mean(), "lo": v.mean() - 1.96 * v.std(ddof=1) / np.sqrt(len(v)), "hi": v.mean() + 1.96 * v.std(ddof=1) / np.sqrt(len(v))} for q, v in g], **{"as": "d2"}, ylabel=f"Mean {label}")
    lead, stat = (pw, f"Welch's F({k - 1}, {dfw:.1f}) = {Fw:.2f}") if uneven else (p, f"F({k - 1}, {n - k}) = {F:.2f}")
    hit = [q for q in pairs if q["p"] < 0.05]
    if lead < 0.05:
        a.said = f"{label} differs between the groups, a {size_word(np.sqrt(eta / (1 - eta)), 0.1, 0.25, 0.4)} effect ({eta:.0%} of the differences between people). " + (f"The clearest pair is {hit[0]['a']} and {hit[0]['b']}." if (hit := sorted(hit, key=lambda q: q["p"])) else "No single pair stands out by itself.")
    else:
        a.said = f"No clear difference in {label} between the {k} groups. {sure(lead)}"
    a.write = f"A one-way ANOVA showed {'a significant' if lead < 0.05 else 'no significant'} effect of {f.label(o['by'])} on {label}, {stat}, {p_text(lead)}, η² = {eta:.2f}." + (" " + "; ".join(f"{q['a']} and {q['b']} differed by {num(q['diff'])} ({p_text(q['p'])})" for q in hit[:4]) + "." if hit and lead < 0.05 else "")
    a.check("Equal spread", lev_p >= 0.05, f"Levene's test: F = {lev:.2f}, {p_text(lev_p)}.", "" if lev_p >= 0.05 else "The sentence uses Welch's version and Games-Howell pairs, which do not need it")
    normal(a, g, "more_groups_ranks", y=o["y"], by=o["by"])
    if min(map(len, vals)) < 10:
        a.check("Group size", False, f"The smallest group has {min(map(len, vals))} people.", "Join small groups on the Data page")
    for key, name, v, form in (("f", "F", Fw if uneven else F, "d2"), ("p", "p-value", lead, "p"), ("eta", "Eta squared", eta, "d3")):
        a.fact(key, name, v, form)
    a.limits = ["It shows that groups differ, not why."]
    a.code = f"from scipy import stats\nstats.f_oneway(*[g['{o['y']}'].dropna() for _, g in df.groupby('{o['by']}')])\nfrom statsmodels.stats.multicomp import pairwise_tukeyhsd\nd = df[['{o['y']}', '{o['by']}']].dropna()\nprint(pairwise_tukeyhsd(d['{o['y']}'], d['{o['by']}']))"


@lru_cache(maxsize=4096)
def _far(k: int, df: float) -> float:
    """How far apart the largest of k averages lie by chance, in errors. Slow to work out, and the same for every pair of equal spread."""
    return float(stats.studentized_range.ppf(0.95, k, df))


def pair_tests(g: list[tuple[str, np.ndarray]], way: str) -> list[dict[str, Any]]:
    """Each pair of groups with a p-value and a range that allow for the number of pairs."""
    k, n = len(g), sum(len(v) for _, v in g)
    msw, m = sum(((v - v.mean()) ** 2).sum() for _, v in g) / (n - k), k * (k - 1) / 2
    out = []
    for (ka, x), (kb, y) in combinations(g, 2):
        diff = x.mean() - y.mean()
        va, vb = x.var(ddof=1) / len(x), y.var(ddof=1) / len(y)
        if way == "games":
            se, df = np.sqrt(va + vb), (va + vb) ** 2 / (va**2 / (len(x) - 1) + vb**2 / (len(y) - 1))
        else:
            se, df = np.sqrt(msw * (1 / len(x) + 1 / len(y))), n - k
        if way == "bonferroni":
            p, half = min(1, m * 2 * stats.t.sf(abs(diff / se), df)), stats.t.ppf(1 - 0.025 / m, df) * se
        else:
            p, half = stats.studentized_range.sf(abs(diff / se) * np.sqrt(2), k, df), _far(k, round(float(df), 2)) / np.sqrt(2) * se
        out.append({"a": ka, "b": kb, "diff": diff, "lo": diff - half, "hi": diff + half, "p": p})
    return out


@study("more_groups_ranks", "survey", "Compare", "Do three or more groups differ, without needing a normal curve?", "Kruskal-Wallis test", (In("y", "What is measured", takes=NUMERIC), In("by", "The groups", takes=GROUPS)), words="kruskal wallis dunn non parametric")
def more_groups_ranks(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Compares three or more separate groups by the order of their answers, then each pair with Dunn's test."""
    g = split(f, o["y"], o["by"], 2)
    vals, label = [v for _, v in g], f.label(o["y"])
    allv = np.concatenate(vals)
    ranks, n, k = stats.rankdata(allv), len(allv), len(g)
    at = np.split(ranks, np.cumsum([len(v) for v in vals])[:-1])
    h = stats.kruskal(*vals)
    eps = max(0.0, (h.statistic - k + 1) / (n - k))
    ties = np.unique(allv, return_counts=True)[1]
    base = n * (n + 1) / 12 - (ties**3 - ties).sum() / (12 * (n - 1))
    pairs, m = [], k * (k - 1) / 2
    for i, j in combinations(range(k), 2):
        z = (at[i].mean() - at[j].mean()) / np.sqrt(base * (1 / len(vals[i]) + 1 / len(vals[j])))
        pairs.append({"a": g[i][0], "b": g[j][0], "diff": at[i].mean() - at[j].mean(), "z": z, "p": min(1.0, m * 2 * stats.norm.sf(abs(z)))})
    a.table("ranks", f"{label} by {f.label(o['by'])}", [("group", "Group", "text"), ("n", "N", "n"), ("rank", "Mean rank", "d2"), ("median", "Median", "d2")], [{"group": q, "n": len(v), "rank": r.mean(), "median": np.median(v)} for (q, v), r in zip(g, at, strict=True)], note=f"Kruskal-Wallis H = {h.statistic:.3f}, df = {k - 1}, {p_text(h.pvalue)}. Epsilon squared = {eps:.3f}.")
    a.table("pairs", "Pairs, Dunn with Bonferroni", [("a", "Group", "text"), ("b", "Against", "text"), ("diff", "Difference in rank", "d1"), ("z", "Z", "d3"), ("p", "Sig.", "p")], pairs)
    a.chart("spread", "Every answer", "spread", groups=[{"label": q, "values": v.tolist()} for q, v in g], xlabel=label)
    hit = sorted((q for q in pairs if q["p"] < 0.05), key=lambda q: q["p"])
    a.said = (f"{label} differs between the groups." + (f" The clearest pair is {hit[0]['a']} and {hit[0]['b']}." if hit else " No single pair stands out by itself.") if h.pvalue < 0.05 else f"No clear difference in {label} between the {k} groups.") + f" {sure(h.pvalue)}"
    a.write = f"A Kruskal-Wallis test showed {'a significant' if h.pvalue < 0.05 else 'no significant'} difference in {label} between groups, H({k - 1}) = {h.statistic:.2f}, {p_text(h.pvalue)}, ε² = {eps:.2f}."
    a.fact("h", "H", h.statistic)
    a.fact("p", "p-value", h.pvalue, "p")
    a.code = f"from scipy import stats\nstats.kruskal(*[g['{o['y']}'].dropna() for _, g in df.groupby('{o['by']}')])"


@study("two_ways", "survey", "Compare", "Do two things together change the result?", "Two-way ANOVA", (In("y", "What is measured", takes=NUMERIC), In("a", "First grouping", takes=GROUPS), In("b", "Second grouping", takes=GROUPS)), words="two way anova interaction factorial")
def two_ways(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Two groupings at once, and whether the effect of one depends on the other."""
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    d = pd.DataFrame({"y": f.number(o["y"]), "a": f.groups(o["a"]), "b": f.groups(o["b"])}).dropna()
    cells = d.groupby(["a", "b"])["y"].agg(["size", "mean"])
    if len(cells) < d["a"].nunique() * d["b"].nunique() or cells["size"].min() < 2:
        raise Cannot("Some combinations of the two groupings have fewer than two people. Join groups on the Data page")
    t = sm.stats.anova_lm(smf.ols("y ~ C(a, Sum) * C(b, Sum)", d).fit(), typ=3)
    la, lb, ly = f.label(o["a"]), f.label(o["b"]), f.label(o["y"])
    names = {"C(a, Sum)": la, "C(b, Sum)": lb, "C(a, Sum):C(b, Sum)": f"{la} with {lb}", "Residual": "Error"}
    err = t.loc["Residual", "sum_sq"]
    rows = [{"what": names[i], "ss": r["sum_sq"], "df": r["df"], "f": r["F"], "p": r["PR(>F)"], "eta": r["sum_sq"] / (r["sum_sq"] + err) if i != "Residual" else None} for i, r in t.iterrows() if i in names]
    a.table("anova", "Tests of effects", [("what", "", "text"), ("ss", "Sum of squares (type III)", "d3"), ("df", "df", "n"), ("f", "F", "d3"), ("p", "Sig.", "p"), ("eta", "Partial eta squared", "d3")], rows)
    lines = cells["mean"].unstack("b")
    a.chart("lines", f"Mean {ly}", "path", series=[{"label": str(c), "points": [{"x": i, "y": v, "lo": None, "hi": None} for i, v in enumerate(lines[c])]} for c in lines], xlabel=", ".join(f"{i} = {k}" for i, k in enumerate(lines.index)), ylabel=f"Mean {ly}", ribbon=False)
    a.table("cells", "Averages", [("a", la, "text"), *((f"c{i}", str(c), "d2") for i, c in enumerate(lines))], [{"a": k, **{f"c{i}": lines.loc[k, c] for i, c in enumerate(lines)}} for k in lines.index])
    x = rows[2]
    a.said = (f"The effect of {la} on {ly} depends on {lb}. Read the averages of each combination, not the two effects alone." if x["p"] < 0.05 else f"The effect of {la} looks the same for every {lb}.") + f" {sure(x['p'])}"
    a.write = "; ".join(f"{r['what']}: F({r['df']:.0f}, {rows[3]['df']:.0f}) = {r['f']:.2f}, {p_text(r['p'])}, partial η² = {r['eta']:.2f}" for r in rows[:3]) + "."
    a.fact("p", "p-value of the combination", x["p"], "p")
    a.code = f"import statsmodels.api as sm, statsmodels.formula.api as smf\nsm.stats.anova_lm(smf.ols('{o['y']} ~ C({o['a']}, Sum) * C({o['b']}, Sum)', df).fit(), typ=3)"


@study("many_times", "survey", "Compare", "Do answers of the same people differ across three or more questions?", "Friedman test", (In("cols", "The questions or times", "columns", takes=NUMERIC),), words="friedman repeated measures")
def many_times(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """The same people measured three or more times, or on three or more questions with the same scale, compared by order."""
    d = pd.DataFrame({c: f.number(c) for c in o["cols"]}).dropna()
    k = d.shape[1]
    if k < 3 or len(d) < 5:
        raise Cannot("Choose at least three columns with five people who answered all of them")
    r, ranks = stats.friedmanchisquare(*d.T.to_numpy()), d.rank(axis=1)
    w = r.statistic / (len(d) * (k - 1))
    rows = sorted(({"name": f.label(c), "rank": ranks[c].mean(), "mean": d[c].mean(), "median": d[c].median()} for c in d), key=lambda x: -x["rank"])
    a.table("ranks", "Average place of each", [("name", "", "text"), ("rank", "Mean rank", "d2"), ("mean", "Mean", "d2"), ("median", "Median", "d2")], rows, note=f"N = {len(d)}. Friedman chi-square = {r.statistic:.3f}, df = {k - 1}, {p_text(r.pvalue)}. Kendall's W = {w:.2f}.")
    a.chart("ranks", "Average place of each", "bars", items=[{"label": x["name"], "value": x["rank"]} for x in rows], **{"as": "d2"}, ylabel="Mean rank")
    a.said = (f"The answers differ. {rows[0]['name']} is highest and {rows[-1]['name']} lowest." if r.pvalue < 0.05 else "No clear difference between them.") + f" {sure(r.pvalue)}"
    a.write = f"A Friedman test showed {'a significant' if r.pvalue < 0.05 else 'no significant'} difference, χ²({k - 1}, N = {len(d)}) = {r.statistic:.2f}, {p_text(r.pvalue)}, W = {w:.2f}."
    a.fact("chi2", "Chi-square", r.statistic)
    a.fact("p", "p-value", r.pvalue, "p")
    a.code = f"from scipy import stats\nstats.friedmanchisquare(*df[{o['cols']}].dropna().T.values)"


@study("two_answers", "survey", "Link", "Do two answers go together?", "Chi-square test of independence", (In("row", "First question", takes=GROUPS), In("col", "Second question", takes=GROUPS)), words="chi square crosstab cramer association fisher contingency", mistakes=("It needs counts of people, not averages", "It says that two answers go together, not that one causes the other"))
def two_answers(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Counts of people by two questions, and whether the answers to one depend on the other."""
    if o["row"] == o["col"]:
        raise Cannot("Choose two different questions")
    d = pd.DataFrame({"r": f.groups(o["row"]), "c": f.groups(o["col"])}).dropna()
    t = pd.crosstab(d["r"], d["c"])
    t = t.reindex([x for x in dict.fromkeys(f.words(o["row"]).get(k, k) for k in f.levels(o["row"])) if x in t.index])
    t = t[[x for x in dict.fromkeys(f.words(o["col"]).get(k, k) for k in f.levels(o["col"])) if x in t.columns]]
    if min(t.shape) < 2:
        raise Cannot("One of the questions has only one answer")
    if t.size > 200:
        raise Cannot("There are too many different answers to cross. Put them in groups on the Data page")
    x = t.to_numpy()
    chi, p, df, ex = stats.chi2_contingency(x, correction=False)
    g = stats.chi2_contingency(x, correction=False, lambda_="log-likelihood")
    n, v = x.sum(), np.sqrt(chi / (x.sum() * (min(x.shape) - 1)))
    adj = (x - ex) / np.sqrt(ex * (1 - x.sum(1, keepdims=True) / n) * (1 - x.sum(0, keepdims=True) / n))
    lr, lc, few = f.label(o["row"]), f.label(o["col"]), float((ex < 5).mean())
    a.table("cross", f"{lr} by {lc}", [("r", lr, "text"), *((f"c{j}", str(c), "n") for j, c in enumerate(t.columns)), ("total", "Total", "n")], [{"r": str(k), **{f"c{j}": int(x[i, j]) for j in range(x.shape[1])}, "total": int(x[i].sum())} for i, k in enumerate(t.index)] + [{"r": "Total", **{f"c{j}": int(x[:, j].sum()) for j in range(x.shape[1])}, "total": int(n), "_total": True}])
    rows = [{"what": "Pearson chi-square", "v": chi, "df": df, "p": p}, {"what": "Likelihood ratio", "v": g[0], "df": df, "p": g[1]}]
    fisher = None
    if x.shape == (2, 2):
        yates = stats.chi2_contingency(x, correction=True)
        fisher = stats.fisher_exact(x).pvalue
        rows += [{"what": "Continuity correction", "v": yates[0], "df": 1, "p": yates[1]}, {"what": "Fisher's exact test", "v": None, "df": None, "p": fisher}]
    elif few > 0.2 and n <= 2000:
        fisher = float(stats.chi2_contingency(x, correction=False, method=stats.PermutationMethod(n_resamples=9999, rng=np.random.default_rng(0))).pvalue)
        rows.append({"what": "By shuffling (Monte Carlo)", "v": chi, "df": None, "p": fisher})
    a.table("test", "Chi-square tests", [("what", "", "text"), ("v", "Value", "d3"), ("df", "df", "n"), ("p", "Sig. (2-sided)", "p")], rows, note=f"{int((ex < 5).sum())} cells ({few:.1%}) expect fewer than 5. The least expected is {ex.min():.2f}. Cramér's V = {v:.3f}.")
    a.chart("cross", f"{lc} within each {lr}", "stacked", rows=[{"label": str(k), "parts": {str(c): x[i, j] / x[i].sum() for j, c in enumerate(t.columns)}} for i, k in enumerate(t.index)], order=[str(c) for c in t.columns])
    lead = fisher if fisher is not None and few > 0.2 else p
    i, j = np.unravel_index(np.abs(adj).argmax(), adj.shape)
    if lead < 0.05:
        a.said = f"{lr} and {lc} go together, a {size_word(v * np.sqrt(min(x.shape) - 1), 0.1, 0.3, 0.5)} link. It stands out most for {t.index[i]} and {t.columns[j]}: {x[i, j]} people where {ex[i, j]:.0f} would be expected."
    else:
        a.said = f"No clear link between {lr} and {lc}. {sure(lead)}"
    a.write = f"A chi-square test showed {'a significant' if lead < 0.05 else 'no significant'} association between {lr} and {lc}, χ²({df}, N = {n}) = {chi:.2f}, {p_text(p)}, V = {v:.2f}." + (f" Because {few:.0%} of cells expect fewer than 5, {'Fisher' + chr(39) + 's exact test' if x.shape == (2, 2) else 'the test by shuffling'} is reported too, {p_text(fisher)}." if fisher is not None and few > 0.2 else "")
    a.check("Enough people in each cell", few <= 0.2, f"{few:.0%} of the cells expect fewer than 5 people. Up to 20% is accepted.", "" if few <= 0.2 else "The sentence uses the exact test. Joining small groups is better still")
    for k, name, val, form in (("chi2", "Chi-square", chi, "d2"), ("p", "p-value", lead, "p"), ("v", "Cramér's V", v, "d2")):
        a.fact(k, name, val, form)
    a.limits = ["Going together is not causing. A third thing may lie behind both answers."]
    a.code = f"from scipy import stats\nstats.chi2_contingency(pd.crosstab(df['{o['row']}'], df['{o['col']}']), correction=False)"


@study("together", "survey", "Link", "Do numbers rise and fall together?", "Correlation", (In("cols", "Columns", "columns", takes=NUMERIC), In("how", "Method", "choice", "auto", (("auto", "Chosen from the data"), ("pearson", "Pearson"), ("spearman", "Spearman"), ("kendall", "Kendall"))), In("holding", "Holding constant", "columns", takes=NUMERIC, optional=True, more=True)), words="correlation pearson spearman relationship partial")
def together(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """How closely two or more numbers move together, from -1 to 1. Ordered answers use ranks (Spearman)."""
    cols = o["cols"]
    if len(cols) < 2:
        raise Cannot("Choose at least two columns")
    how = o["how"]
    if how == "auto":
        how = "spearman" if any(f.kind(c) == "scale" for c in cols) or any(abs(f.number(c).skew()) > 2 for c in cols) else "pearson"
    d = pd.DataFrame({c: f.number(c) for c in [*cols, *o["holding"]]})
    if o["holding"]:
        d = d.dropna()
        base = d.rank() if how == "spearman" else d
        z = np.column_stack([np.ones(len(d)), base[o["holding"]]])
        d = base[cols] - z @ np.linalg.lstsq(z, base[cols].to_numpy(), rcond=None)[0]
    fn = {"pearson": stats.pearsonr, "spearman": stats.spearmanr, "kendall": stats.kendalltau}[how if not o["holding"] else "pearson"]
    r, p, n = np.eye(len(cols)), np.zeros((len(cols),) * 2), np.zeros((len(cols),) * 2, int)
    for i, j in combinations(range(len(cols)), 2):
        x = d[[cols[i], cols[j]]].dropna()
        if len(x) < 4 or (x.nunique() < 2).any():
            raise Cannot(f"{f.label(cols[i])} and {f.label(cols[j])} have too few rows with both, or one never changes")
        got = fn(x.iloc[:, 0], x.iloc[:, 1])
        r[i, j] = r[j, i] = got[0]
        n[i, j] = n[j, i] = len(x)
        df = len(x) - 2 - len(o["holding"])
        p[i, j] = p[j, i] = got[1] if not o["holding"] else 2 * stats.t.sf(abs(got[0]) * np.sqrt(df / max(1e-12, 1 - got[0] ** 2)), df)
    names, sign = [f.label(c) for c in cols], {"pearson": "r", "spearman": "rho", "kendall": "tau"}[how]
    a.table("corr", f"Correlations, {how.capitalize()}", [("name", "", "text"), *((f"c{j}", f"({j + 1})", "coef") for j in range(len(cols)))], [{"name": f"({i + 1}) {names[i]}", **{f"c{j}": {"b": r[i, j], "p": p[i, j] if i != j else None} for j in range(i + 1)}} for i in range(len(cols))], note=f"N = {n[n > 0].min()}" + (f" to {n.max()}" if n[n > 0].min() != n.max() else "") + ". * p < .05, ** p < .01, *** p < .001." + (f" Holding constant {', '.join(f.label(c) for c in o['holding'])}." if o["holding"] else ""), kind="coef")
    if len(cols) > 2:
        a.chart("corr", "Correlations", "heat", rows=names, cols=names, values=r.tolist(), centered=True, **{"as": "d2"})
    x = d[cols[:2]].dropna().iloc[:2000]
    b = np.polyfit(x.iloc[:, 0], x.iloc[:, 1], 1)
    ends = [float(x.iloc[:, 0].min()), float(x.iloc[:, 0].max())]
    a.chart("points", f"{names[1]} against {names[0]}", "xy", points=[{"x": u, "y": v} for u, v in x.to_numpy()], xlabel=names[0], ylabel=names[1], lines=[{"label": "Straight line", "points": [{"x": e, "y": float(np.polyval(b, e))} for e in ends]}])
    pairs = sorted(((r[i, j], p[i, j], n[i, j], names[i], names[j]) for i, j in combinations(range(len(cols)), 2)), key=lambda q: -abs(q[0]))
    v, pv, nn, na, nb = pairs[0]
    held = min(1.0, float(pv) * len(pairs))  # the strongest of many has had many chances
    a.said = f"{'The strongest link is between ' if len(pairs) > 1 else ''}{na} and {nb}{': they' if len(pairs) > 1 else ''} move {'together' if v > 0 else 'in opposite directions'}, a {size_word(v, 0.1, 0.3, 0.5)} link ({sign} = {v:.2f}). {sure(held)}"
    a.write = "; ".join(f"{q[3]} and {q[4]}, {sign}({q[2] - 2}) = {q[0]:.2f}, {p_text(q[1])}" for q in pairs[:6]) + "."
    a.check("Straight line", None, "Look at the picture. One number cannot show a curve or one far point that makes the link.")
    if len(pairs) > 5:
        a.check("Many pairs at once", None, f"With {len(pairs)} pairs, about {0.05 * len(pairs):.1f} would look significant by chance.")
    a.fact("r", f"Strongest {sign}", v)
    a.fact("p", "Its p-value" if len(pairs) == 1 else f"Its p-value, all {len(pairs)} pairs allowed for", held, "p")
    a.limits = ["Moving together is not causing."]
    a.code = f"df[{cols}].corr(method='{how}')"


@study("shape", "survey", "Check", "Do my numbers follow a normal curve?", "Shapiro-Wilk and Kolmogorov-Smirnov tests", (In("cols", "Columns", "columns", takes=NUMERIC),), words="normality shapiro kolmogorov lilliefors skewness kurtosis")
def shape(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Whether the numbers are close to a normal curve, and whether it matters for the tests that need it."""
    from statsmodels.stats.diagnostic import lilliefors

    rows = []
    for c in o["cols"]:
        x = f.number(c).dropna().to_numpy()
        if len(x) < 4 or np.ptp(x) == 0:
            raise Cannot(f"{f.label(c)} has too few different values")
        sw = stats.shapiro(x if len(x) <= 5000 else np.random.default_rng(0).choice(x, 5000, replace=False))
        ks = lilliefors(x)
        se = np.sqrt(6 * len(x) * (len(x) - 1) / ((len(x) - 2) * (len(x) + 1) * (len(x) + 3)))
        rows.append({"name": f.label(c), "n": len(x), "ks": ks[0], "ksp": ks[1], "sw": sw.statistic, "swp": sw.pvalue, "skew": stats.skew(x, bias=False), "sez": stats.skew(x, bias=False) / se, "kurt": stats.kurtosis(x, bias=False), "matters": len(x) < 30 or abs(stats.skew(x)) > 2 or abs(stats.kurtosis(x)) > 7})
    a.table("normal", "Tests of normality", [("name", "", "text"), ("n", "N", "n"), ("ks", "Kolmogorov-Smirnov", "d3"), ("ksp", "Sig.", "p"), ("sw", "Shapiro-Wilk", "d3"), ("swp", "Sig.", "p"), ("skew", "Skewness", "d2"), ("kurt", "Kurtosis", "d2")], rows, note="Kolmogorov-Smirnov with Lilliefors's correction. Its p-value is not computed above .200 in SPSS.")
    x = f.number(o["cols"][0]).dropna()
    a.chart("hist", f.label(o["cols"][0]), "hist", values=x.tolist(), xlabel=f.label(o["cols"][0]), normal=True)
    q = stats.probplot(x, dist="norm")
    a.chart("qq", "Against a normal curve", "xy", points=[{"x": u, "y": v} for u, v in zip(q[0][0], q[0][1], strict=True)][:: max(1, len(x) // 1500)], xlabel="Expected if normal", ylabel=f.label(o["cols"][0]), lines=[{"label": "Normal", "points": [{"x": float(e), "y": float(q[1][0] * e + q[1][1])} for e in (q[0][0][0], q[0][0][-1])]}])
    off, bad = [r for r in rows if r["swp"] < 0.05], [r for r in rows if r["swp"] < 0.05 and r["matters"]]
    a.said = "All of them are close to a normal curve." if not off else f"{len(off)} of {len(rows)} are not a normal curve, " + (f"and for {', '.join(r['name'] for r in bad[:3])} it matters: use tests based on ranks." if bad else "but not by enough to matter with this many people. The usual tests hold.")
    a.write = "; ".join(f"{r['name']}: W = {r['sw']:.3f}, {p_text(r['swp'])}, skewness {r['skew']:.2f}, kurtosis {r['kurt']:.2f}" for r in rows) + "."
    a.limits = ["With many people even a harmless bend is significant. Skewness within 2 and kurtosis within 7 are usually fine.", "Answers on a scale of 1 to 5 can never be exactly normal."]
    a.fact("w", "Shapiro-Wilk W", rows[0]["sw"], "d3")
    a.fact("p_normal", "Its p-value", rows[0]["swp"], "p")
    a.code = f"from scipy import stats\nstats.shapiro(df['{o['cols'][0]}'].dropna())"
