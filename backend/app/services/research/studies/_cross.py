"""Causal designs on single rows: a cut-off, an outside push, comparable groups, hidden causes and many controls."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from linearmodels.iv import IV2SLS
from scipy import stats
from scipy.optimize import brentq, minimize
from threadpoolctl import threadpool_limits

from . import _rd
from .base import NUMERIC, Answer, Cannot, Frame, In, num, p_text, study
from .causal import between, chance, fig, more
from .regression import design

COVARIATES = (*NUMERIC, "group")
CCT = "Calonico, S., Cattaneo, M. D., & Titiunik, R. (2014). Robust nonparametric confidence intervals for regression-discontinuity designs. Econometrica, 82(6), 2295-2326."


def _twice(cols: list[str], f: Frame) -> None:
    if len(set(cols)) < len(cols):
        again = next(c for c in cols if cols.count(c) > 1)
        raise Cannot(f"{f.label(again)} is used in two places. Each column can have one role")


def _rows(f: Frame, main: list[str], controls: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    """The rows with every value: the main columns as numbers, the controls as columns of numbers, and their names."""
    _twice([*main, *controls], f)
    x, names, _ = design(f, controls)
    d = pd.DataFrame({c: f.number(c) for c in main}, index=f.df.index)
    ok = d.notna().all(axis=1) & (x.notna().all(axis=1) if controls else True)
    if not ok.any():
        raise Cannot("No row has a value in all of these columns")
    d, x = d[ok], x[ok]
    flat = [c for c in x if x[c].nunique() < 2]
    return d, x.drop(columns=flat), names


def _yes(d: pd.Series, name: str) -> np.ndarray:
    if not d.isin([0, 1]).all():
        raise Cannot(f"{name} must be yes or no (1 or 0), and it holds other values")
    if d.nunique() < 2:
        raise Cannot(f"All rows have the same value in {name}, so there is nobody to compare with")
    return d.to_numpy(float)


@study("cause_cutoff", "causal", "A cut-off decided", "Does crossing the line change the outcome?", "Regression discontinuity (robust, bias-corrected)", (
    In("y", "Outcome", takes=NUMERIC), In("x", "The score that decided", takes=("number", "scale")), In("cut", "The line", "number", 0, help="Rows at or above it were treated"),
    In("width", "How near counts", "choice", "best", (("best", "Best for these data (Calonico, Cattaneo and Titiunik)"), ("ik", "The older rule (Imbens and Kalyanaraman)"), ("own", "My own")), more=True), In("own", "Distance from the line", "number", 1, lo=0, more=True, when=("width", ("own",))),
    In("balance", "Things set before, that should not jump", "columns", takes=NUMERIC, optional=True, help="Age, size last year")),
    mistakes=("Fitting high-order curves over all the data. They swing at the edge.", "Trying widths until one is significant.", "Using a line that people could aim for."), words="RDD RD discontinuity threshold bandwidth McCrary density running variable")
def cause_cutoff(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Compares rows just past the line with rows just short of it. It fits when a score with a fixed line decided who was treated, such as a pass mark, a size limit or a vote share."""
    balance = s["balance"] or []
    _twice([s["y"], s["x"], *balance], f)
    d = pd.DataFrame({"y": f.number(s["y"]), "x": f.number(s["x"]) - s["cut"]}).dropna()
    x, y = d["x"].to_numpy(), d["y"].to_numpy()
    if not ((x < 0).any() and (x >= 0).any()):
        raise Cannot(f"All rows are on one side of {fig(s['cut'])}. The score runs from {fig(x.min() + s['cut'])} to {fig(x.max() + s['cut'])}")
    h = _rd.ik(x, y) if s["width"] == "ik" else s["own"] if s["width"] == "own" else None
    r = _rd.jump(x, y, h, h)
    h, b, out, score = r["h"], r["b"], f.label(s["y"]), f.label(s["x"])
    dens = _rd.density(x)
    a.said = f"Just past the line {out} is {fig(abs(r['est']))} {'higher' if r['est'] > 0 else 'lower'} than just short of it, {between(r['lo'], r['hi'])}. It compares {r['left']} rows below with {r['right']} at or above, within {fig(h)} of the line. " + ("Rows pile up on one side of the line, so people may have aimed for it, and then this is no fair comparison." if dens and dens["p"] < 0.05 else chance(r["p"]))
    a.write = f"The regression discontinuity estimate at {fig(s['cut'])} was {fig(r['est'])}, robust 95% CI [{fig(r['lo'])}, {fig(r['hi'])}], {p_text(r['p'])}, from local linear regression with a triangular kernel and a bandwidth of {fig(h)} ({r['left']} and {r['right']} effective observations; Calonico et al., 2014)."
    a.table("jump", "The jump at the line", [("what", "", "text"), ("est", "Jump", "d3"), ("se", "Error", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p")], [
        {"what": "Lines on both sides, with a robust range", "est": r["est"], "se": r["se"], "lo": r["lo"], "hi": r["hi"], "p": r["p"]},
        {"what": "With the bend taken out", "est": r["fixed"], "se": r["se"], "lo": r["lo"], "hi": r["hi"], "p": r["p"]},
        {"what": "Plain range, too narrow", "est": r["est"], "se": r["se_plain"], "lo": r["est"] - 1.96 * r["se_plain"], "hi": r["est"] + 1.96 * r["se_plain"], "p": float(2 * stats.norm.sf(abs(r["est"]) / r["se_plain"]))}], f"Width {fig(h)} for the lines and {fig(b)} for the bend. The robust range is set around the second row, so it need not have the first in its middle.")

    def tried(cases: list[tuple[str, Any]]) -> list[dict[str, Any]]:
        got = []
        for label, run in cases:
            try:
                q = run()
                got.append({"what": label, "est": q["est"], "lo": q["lo"], "hi": q["hi"], "p": q["p"], "n": q["left"] + q["right"]})
            except Cannot:
                got.append({"what": label, "est": None, "lo": None, "hi": None, "p": None, "n": None})
        return got

    cols = [("what", "", "text"), ("est", "Jump", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p"), ("n", "Rows near", "n")]
    wide = tried([(f"{m:g} times the width ({fig(h * m)})", lambda m=m: _rd.jump(x, y, h * m, b * m)) for m in (0.5, 0.75, 1, 1.25, 1.5, 2)])
    hole = tried([(f"Without rows within {fig(h * m)} of the line", lambda m=m: _rd.jump(x[np.abs(x) >= h * m], y[np.abs(x) >= h * m], h, b)) for m in (0.05, 0.1, 0.2)])
    fake = []
    for name, side in (("below", x < 0), ("above", x >= 0)):  # the real jump must not be inside a fake one
        for q in (0.35, 0.5, 0.65):
            c = float(np.quantile(x[side], q))
            fake.append((f"Fake line at {fig(c + s['cut'])}, {name}", lambda side=side, c=c: _rd.jump(x[side] - c, y[side])))
    fake = tried(fake)
    a.table("widths", "Other widths", cols, wide)
    a.table("hole", "Without the rows next to the line", cols, hole)
    a.table("fake", "Fake lines, where nothing should jump", cols, fake)
    before = []
    for c in balance:
        z = f.number(c).loc[d.index].to_numpy()
        ok = np.isfinite(z)
        before += tried([(f.label(c), lambda z=z, ok=ok: _rd.jump(x[ok], z[ok]))])
    if before:
        a.table("balance", "Things set before, which should not jump", cols, before)
    near = np.abs(x) <= 3 * h
    pts = _rd.bins(x[near], y[near])
    fit = [{"label": n, "points": [{"x": s["cut"] + u, "y": float(v)} for u, v in zip(g, np.polyval(np.polyfit(x[m], y[m], 1, w=np.sqrt(1 - np.abs(x[m]) / h)), g), strict=True)]} for n, m, g in (("Below", (x < 0) & (np.abs(x) < h), np.linspace(-h, 0, 2)), ("Above", (x >= 0) & (x < h), np.linspace(0, h, 2)))]
    a.chart("picture", f"{out} on both sides of the line", "xy", points=[q | {"x": q["x"] + s["cut"]} for q in pts], xlabel=score, ylabel=out, lines=fit, refx=[{"x": s["cut"], "label": "The line"}])
    a.chart("widths", "The jump at other widths", "forest", rows=[{"label": q["what"], "estimate": q["est"], "lo": q["lo"], "hi": q["hi"]} for q in wide if q["est"] is not None], ref=0, xlabel=out)
    edge = np.linspace(-min(3 * h, np.abs(x[x < 0]).max()), min(3 * h, x.max()), 41)
    edge = np.unique(np.r_[edge[edge < 0], 0.0, edge[edge > 0]])
    count = np.histogram(x, edge)[0] / np.diff(edge) / len(x)
    a.chart("density", "How many rows there are at each score", "xy", points=[{"x": float(m + s["cut"]), "y": float(c), "group": "Below" if m < 0 else "Above"} for m, c in zip((edge[1:] + edge[:-1]) / 2, count, strict=True)], xlabel=score, ylabel="Share of rows for one point of the score", refx=[{"x": s["cut"], "label": "The line"}])
    values = len(np.unique(x[np.abs(x) <= h]))
    if dens and len(np.unique(x)) > 0.5 * len(x):
        a.check("Nobody aimed for the line", dens["p"] >= 0.05, f"Rows are {'about as common' if dens['p'] >= 0.05 else 'not as common'} on both sides ({p_text(dens['p'])}, Cattaneo, Jansson and Ma).", "" if dens["p"] >= 0.05 else "Find out who could change the score. If people could aim, this design does not work.")
    else:
        k = int((np.sort(np.abs(x))[min(40, len(x) - 1)] >= np.abs(x)).sum())
        close = np.argsort(np.abs(x), kind="stable")[:k]
        up = int((x[close] >= 0).sum())
        pb = float(stats.binomtest(up, k).pvalue)
        a.check("Nobody aimed for the line", None if pb >= 0.05 else False, f"Of the {k} rows nearest to the line {up} are at or above it ({p_text(pb)}). The score takes few values, so the finer test does not fit.")
    a.check("The score takes many values", values >= 20, f"{values} different scores lie within the width.", "" if values >= 20 else "With few values the range is too narrow. Compare the nearest values on each side and say so.")
    bad = [q["what"] for q in before if q["p"] is not None and q["p"] < 0.05]
    if before:
        a.check("Things set before do not jump", not bad, "None of them does." if not bad else f"These do: {', '.join(bad)}.", "" if not bad else "Then the two sides differ in more than the treatment.")
    else:
        a.check("Things set before do not jump", None, "Not looked at. Choose columns that were fixed before the score was known.")
    loud = [q for q in fake if q["p"] is not None and q["p"] < 0.05]
    ran = sum(q["p"] is not None for q in fake)
    a.check("Fake lines show nothing", len(loud) <= 1, f"{len(loud)} of {ran} fake lines show a jump. One can happen by chance.", "" if len(loud) <= 1 else "The outcome bends or jumps elsewhere too, so a jump here is less special.")
    ok = [q for q in wide if q["est"] is not None]
    same = all(np.sign(q["est"]) == np.sign(r["est"]) for q in ok)
    a.check("Other widths say the same", same, f"The jump runs from {fig(min(q['est'] for q in ok))} to {fig(max(q['est'] for q in ok))}.", "" if same else "The direction hangs on the width. Do not claim an effect.")
    a.fact("jump", "Jump at the line", r["est"], "d3")
    a.fact("lo", "Low end", r["lo"], "d3")
    a.fact("hi", "High end", r["hi"], "d3")
    a.fact("p", "p", r["p"], "p")
    a.fact("h", "Width", h, "d3")
    a.limits = ["It speaks only for rows near the line, not for those far from it.", "Anything else that changes at the same line is in the jump too.", "If crossing the line only makes the treatment more likely, this is the effect of crossing, not of the treatment. Use crossing as an outside push for that."]
    a.code = f"""import pandas as pd, numpy as np, statsmodels.api as sm
d = pd.read_csv("data.csv")[["{s['x']}", "{s['y']}"]].dropna()
x, y, h = d["{s['x']}"] - {s['cut']!r}, d["{s['y']}"], {h!r}
w, up = np.maximum(1 - x.abs() / h, 0), (x >= 0).astype(float)
print(sm.WLS(y, np.column_stack([np.ones(len(x)), up, x, x * up]), weights=w).fit().params.iloc[1])  # the jump
# robust range: rdrobust(y, x, h={h:.6g}, b={b:.6g}) in R, Stata or Python"""
    a.sources = [CCT, "Calonico, S., Cattaneo, M. D., & Farrell, M. H. (2020). Optimal bandwidth choice for robust bias-corrected inference in regression discontinuity designs. Econometrics Journal, 23(2), 192-210.", "Imbens, G., & Kalyanaraman, K. (2012). Optimal bandwidth choice for the regression discontinuity estimator. Review of Economic Studies, 79(3), 933-959.", "Cattaneo, M. D., Jansson, M., & Ma, X. (2020). Simple local polynomial density estimators. Journal of the American Statistical Association, 115(531), 1449-1455.", "Gelman, A., & Imbens, G. (2019). Why high-order polynomials should not be used in regression discontinuity designs. Journal of Business & Economic Statistics, 37(3), 447-456."]


@lru_cache(maxsize=1)
def _t_needed() -> tuple[np.ndarray, np.ndarray]:
    """How large t must be at each first-stage F for 5% false alarms at most (Lee, McCrary, Moreira and Porter 2022). In the worst case t is (f - m) f / m, with f the first-stage t drawn around m. From weak pushes up, the bar at the next f is what leaves 5% beyond it, once the negative f already past the bar are counted. From F = 104.67 on it is the usual 1.96."""
    f, c = [1.959964], [1e6]
    for m in np.r_[np.linspace(0.002, 0.5, 250), np.linspace(0.51, 9, 300)]:
        x = np.linspace(1.96, f[-1], 200)
        past = x[(x + m) * x / m > np.interp(x, f, c)]
        top = m + stats.norm.ppf(0.95 + (stats.norm.cdf(-past[0] - m) if len(past) else stats.norm.cdf(-f[-1] - m)))
        if top > f[-1]:
            f.append(top)
            c.append((top - m) * top / m)
    return np.array(f) ** 2, np.maximum(c, 1.96)


@study("cause_push", "causal", "An outside push", "Something from outside moved X. What did X then do to Y?", "Instrumental variables (two-stage least squares, Anderson-Rubin, tF)", (
    In("y", "Outcome", takes=NUMERIC), In("x", "What is meant to cause it", takes=NUMERIC), In("z", "The outside push", "columns", takes=NUMERIC, help="The instrument: moves X, and Y only through X"), In("controls", "Holding constant", "columns", takes=COVARIATES, optional=True), In("cluster", "Rows that belong together", optional=True, more=True, help="Firm, state or school")),
    mistakes=("Calling an instrument strong because F is above 10. Ten was made for another case.", "Testing that the push moves Y only through X. With one push that cannot be tested, only argued.", "Reading the result as the effect on everybody."), words="IV 2SLS instrument endogeneity weak instruments LATE effective F Olea Pflueger")
def cause_push(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Uses only the part of X that an outside push moved, so that causes shared by X and Y drop out. It fits when there is such a push: a lottery, a rule, a distance, the weather."""
    zs, controls = s["z"], s["controls"] or []
    d, w, _ = _rows(f, [s["y"], s["x"], *zs], controls)
    n = len(d)
    k = len(zs)
    who = f.df.loc[d.index, s["cluster"]] if s["cluster"] else None
    if who is not None and who.isna().any():
        keep = who.notna()
        d, w, who, n = d[keep], w[keep], who[keep], int(keep.sum())
    if n < 20 + 2 * (k + w.shape[1]):
        raise Cannot(f"{n} rows are too few for this")
    group = pd.factorize(who)[0] if who is not None else np.arange(n)
    g = len(np.unique(group))
    if g < 10:
        raise Cannot(f"Rows belong to only {g} groups. Ten or more are needed to judge the spread between them")
    c = np.column_stack([np.ones(n), w.to_numpy(float)])
    if np.linalg.matrix_rank(np.column_stack([c, d[zs]])) < c.shape[1] + k:
        raise Cannot("The push never changes, or it can be worked out from the controls, so it says nothing of its own")
    clear = lambda m: m - c @ np.linalg.lstsq(c, m, rcond=None)[0]  # noqa: E731
    y, x, z = clear(d[s["y"]].to_numpy(float)), clear(d[s["x"]].to_numpy(float)), clear(d[zs].to_numpy(float))
    if x.std() < 1e-10 * (d[s["x"]].std() + 1):
        raise Cannot(f"{f.label(s['x'])} never changes once the controls are held constant")
    free = n - c.shape[1] - k
    fix = g / (g - 1) * ((n - 1) / free if who is not None else 1) if who is not None else n / free
    df = g - 1 if who is not None else free
    ones = pd.Series(1.0, index=d.index, name="const")
    kind = {"cov_type": "clustered", "clusters": pd.Series(group, index=d.index), "debiased": True} if who is not None else {"cov_type": "robust", "debiased": True}
    exog = pd.concat([ones, w], axis=1)
    iv = IV2SLS(d[s["y"]], exog, d[[s["x"]]], d[zs]).fit(**kind)
    ols = IV2SLS(d[s["y"]], pd.concat([exog, d[[s["x"]]]], axis=1), None, None).fit(**kind)
    beta, se = float(iv.params[s["x"]]), float(iv.std_errors[s["x"]])
    crit = stats.t.ppf(0.975, df)

    def meat(u: np.ndarray, v: np.ndarray) -> np.ndarray:
        """Spread of the sums of push times error, group by group."""
        su, sv = (np.stack([np.bincount(group, z[:, j] * e, g) for j in range(k)]) for e in (u, v))
        return su @ sv.T * fix

    zz = np.linalg.inv(z.T @ z)
    first = zz @ (z.T @ x)
    u = x - z @ first
    var1 = zz @ meat(u, u) @ zz
    root = np.linalg.cholesky(z.T @ z)
    lump = root.T @ var1 @ root
    strong = float(first @ (z.T @ z) @ first / np.trace(lump))  # Olea and Pflueger; with one push the usual robust F
    eff = np.trace(lump) ** 2 * 21 / (np.trace(lump @ lump) + 20 * np.trace(lump) * np.linalg.eigvalsh(lump)[-1])
    need = float(stats.ncx2.ppf(0.95, eff, 10 * eff) / eff)
    # the range that holds however weak the push: every effect for which what is left of Y has nothing to do with the push
    red = zz @ (z.T @ y)
    v = y - z @ red
    syy, sxx, sxy = meat(v, v), meat(u, u), meat(v, u)
    zy, zx = z.T @ y, z.T @ x

    def ar(b: float) -> float:
        m = zy - b * zx
        return float(m @ np.linalg.solve(syy - b * (sxy + sxy.T) + b * b * sxx, m)) / k

    limit = float(stats.f.ppf(0.95, k, df))
    scale = max(se, 1e-300)
    grid = beta + scale * np.tan(np.linspace(-np.pi / 2 + 1e-4, np.pi / 2 - 1e-4, 1201))
    inside = np.array([ar(b) <= limit for b in grid])
    edges = [float(brentq(lambda b: ar(b) - limit, grid[i], grid[i + 1])) for i in np.flatnonzero(inside[1:] != inside[:-1])]
    if not inside.any():
        shape, words = "empty", "no value at all, which means the pushes contradict each other"
    elif inside.all():
        shape, words = "all", "any number, so these data say nothing about the size"
    elif inside[0] or inside[-1]:
        shape, words = "open", ((f"below {fig(edges[0])}" if inside[0] else "") + (" or " if inside[0] and inside[-1] else "") + (f"above {fig(edges[-1])}" if inside[-1] else "")) + ", without an end"
    else:
        shape, words = "closed", f"between {fig(edges[0])} and {fig(edges[-1])}" + (", with a gap inside" if len(edges) > 2 else "")
    p_ar = float(stats.f.sf(ar(0.0), k, df))
    ff, cc = _t_needed()
    bar = float(np.interp(strong, ff, cc)) if k == 1 and strong > ff[1] else (np.inf if k == 1 else None)
    good = strong >= need
    out, cause = f.label(s["y"]), f.label(s["x"])
    a.said = f"One more of {cause} moves {out} by {fig(beta)}, for those whom the push moved. The range that holds even for a weak push is {words}. " + (chance(p_ar) if shape != "all" else "") + ("" if good else f" The push is weak (F = {num(strong, 1)}, and about {num(need, 0)} is needed), so do not lean on the single number.")
    a.write = f"Two-stage least squares gave b = {fig(beta)}, SE = {fig(se)}, Anderson-Rubin 95% confidence set {f'[{fig(edges[0])}, {fig(edges[-1])}]' if shape == 'closed' else 'unbounded' if shape in ('open', 'all') else 'empty'}, {p_text(p_ar)}; effective first-stage F = {num(strong, 1)} (critical value {num(need, 1)}; Montiel Olea & Pflueger, 2013), N = {n}" + (f", errors clustered in {g} groups." if who is not None else ".") + f" The OLS estimate was {fig(float(ols.params[s['x']]))}."
    rows = [{"what": "Outside push (2SLS), weak-proof range", "est": beta, "se": None, "lo": edges[0] if shape == "closed" else None, "hi": edges[-1] if shape == "closed" else None, "p": p_ar}, {"what": "Outside push (2SLS), usual range", "est": beta, "se": se, "lo": beta - crit * se, "hi": beta + crit * se, "p": float(iv.pvalues[s["x"]])}]
    if k == 1:
        rows.append({"what": f"Outside push, t held to {num(bar) if np.isfinite(bar) else 'no limit'} (tF)", "est": beta, "se": se * bar / 1.96 if np.isfinite(bar) else None, "lo": beta - bar * se if np.isfinite(bar) else None, "hi": beta + bar * se if np.isfinite(bar) else None, "p": None})
    rows.append({"what": "Plain regression beside it", "est": float(ols.params[s["x"]]), "se": float(ols.std_errors[s["x"]]), "lo": float(ols.params[s["x"]] - crit * ols.std_errors[s["x"]]), "hi": float(ols.params[s["x"]] + crit * ols.std_errors[s["x"]]), "p": float(ols.pvalues[s["x"]])})
    a.table("effect", f"The effect of {cause} on {out}", [("what", "", "text"), ("est", "Effect", "d3"), ("se", "Error", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p")], rows, f"The weak-proof range is {words}.")
    s1 = np.sqrt(np.diag(var1))
    s2 = np.sqrt(np.diag(zz @ syy @ zz))
    a.table("first", "What the push does", [("z", "Push", "text"), ("b1", "To the cause", "d3"), ("t1", "t", "d2"), ("b2", "To the outcome", "d3"), ("t2", "t ", "d2")], [{"z": f.label(q), "b1": first[j], "t1": first[j] / s1[j], "b2": red[j], "t2": red[j] / s2[j]} for j, q in enumerate(zs)], f"Effective F = {num(strong, 1)}. Above {num(need, 1)} the bias is at most a tenth of the worst case.")
    a.chart("effect", f"The effect of {cause} on {out}", "forest", rows=[{"label": q["what"], "estimate": q["est"], "lo": q["lo"], "hi": q["hi"]} for q in rows], ref=0, xlabel=out)
    fit = z @ first
    order = np.array_split(np.argsort(fit), min(30, len(np.unique(fit)), n // 5))
    a.chart("first", "The push moves the cause", "xy", points=[{"x": float(fit[q].mean()), "y": float(x[q].mean())} for q in order], xlabel="What the push predicts", ylabel=f"{cause}, controls taken out", lines=[{"label": "First stage", "points": [{"x": float(q), "y": float(q)} for q in (fit.min(), fit.max())]}])
    a.check("The push is strong", good, f"Effective F is {num(strong, 1)}. About {num(need, 1)} is needed.", "" if good else "Report the weak-proof range and the direct effect of the push on the outcome.")
    a.check("The push moves the outcome only through the cause", None, "No number can show this. Write down every other way the push could reach the outcome, and why each is closed.")
    a.check("The push is as good as random", None, "Look at whether things fixed before differ between rows with and without the push.")
    if k > 1:
        try:
            j = iv.wooldridge_overid
            a.check("The pushes agree with each other", j.pval >= 0.05, f"{p_text(float(j.pval))}.", "" if j.pval >= 0.05 else "They point to different effects. At least one is not clean, or they move different people.")
        except (ValueError, np.linalg.LinAlgError):
            pass
    a.check("Same direction as the plain regression", np.sign(beta) == np.sign(ols.params[s["x"]]) or None, f"The plain regression gives {fig(float(ols.params[s['x']]))}.")
    a.fact("b", "Effect", beta, "d3")
    a.fact("p", "p, weak-proof", p_ar, "p")
    a.fact("f", "Effective F", strong, "d1")
    a.fact("ols", "Plain regression", float(ols.params[s["x"]]), "d3")
    a.fact("n", "Rows", n, "n")
    a.limits = ["It speaks for those whom the push moved, not for those who would have acted the same anyway.", "If the push reaches the outcome in any other way, the number is wrong, and a weak push makes a small leak large."]
    a.code = f"""import pandas as pd, statsmodels.api as sm
from linearmodels.iv import IV2SLS
d = pd.read_csv("data.csv")[{[s['y'], s['x'], *zs, *controls, *([s['cluster']] if who is not None else [])]!r}].dropna()
fit = IV2SLS(d["{s['y']}"], sm.add_constant({f'pd.get_dummies(d[{controls!r}], drop_first=True, dtype=float)' if controls else 'pd.DataFrame(index=d.index)'}), d[["{s['x']}"]], d[{zs!r}]).fit({f'cov_type="clustered", clusters=d["{s["cluster"]}"].astype("category").cat.codes' if who is not None else 'cov_type="robust"'}, debiased=True)
print(fit, fit.first_stage)"""
    a.sources = ["Montiel Olea, J. L., & Pflueger, C. (2013). A robust test for weak instruments. Journal of Business & Economic Statistics, 31(3), 358-369.", "Anderson, T. W., & Rubin, H. (1949). Estimation of the parameters of a single equation in a complete system of stochastic equations. Annals of Mathematical Statistics, 20(1), 46-63.", "Lee, D. S., McCrary, J., Moreira, M. J., & Porter, J. (2022). Valid t-ratio inference for IV. American Economic Review, 112(10), 3260-3290.", "Imbens, G. W., & Angrist, J. D. (1994). Identification and estimation of local average treatment effects. Econometrica, 62(2), 467-475."]


def _even_weights(x: np.ndarray, target: np.ndarray) -> np.ndarray | None:
    """Hainmueller (2012): the weights closest to equal that give the untreated the averages of the treated. None when no weights can."""
    def f(q: np.ndarray) -> tuple[float, np.ndarray]:
        e = (x - target) @ q
        top = e.max()
        w = np.exp(e - top)
        total = w.sum()
        return top + np.log(total), (x - target).T @ w / total

    r = minimize(f, np.zeros(x.shape[1]), jac=True, method="BFGS", options={"gtol": 1e-9, "maxiter": 500})
    e = (x - target) @ r.x
    w = np.exp(e - e.max())
    w /= w.sum()
    return w if np.abs(w @ x - target).max() < 1e-4 else None


@study("cause_match", "causal", "Comparable groups", "The groups differ to begin with. What if they were made alike?", "Matching, weighting and doubly robust estimation", (In("y", "Outcome", takes=NUMERIC), In("treat", "Treated (yes or no)", takes=NUMERIC), In("controls", "Make them alike in", "columns", takes=COVARIATES, help="Only things fixed before the treatment")), mistakes=("Matching on things the treatment changed.", "Checking balance with p-values. Look at the size of the gaps.", "Believing it removes differences that were not measured."), words="propensity score matching PSM entropy balancing IPW AIPW doubly robust ATT nearest neighbour")
def cause_match(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Picks or weighs untreated rows so that they look like the treated ones, then compares outcomes, in five ways. It fits when everything that decided the treatment and also moves the outcome was measured."""
    d, x, names = _rows(f, [s["y"], s["treat"]], s["controls"])
    t = _yes(d[s["treat"]], f.label(s["treat"])) == 1
    if x.empty:
        raise Cannot("All rows have the same value in every column chosen, so there is nothing to make alike")
    y = d[s["y"]].to_numpy(float)
    n, n1, n0, k = len(y), int(t.sum()), int((~t).sum()), x.shape[1]
    if min(n1, n0) < max(10, k + 5):
        raise Cannot(f"{n1} treated and {n0} untreated rows are too few for {k} columns to be alike in")
    raw = x.to_numpy(float)
    v = (raw - raw[t].mean(0)) / np.maximum(raw.std(0), 1e-12)
    c = np.column_stack([np.ones(n), v])
    if np.linalg.matrix_rank(c) < k + 1:
        raise Cannot("Two of the columns say the same thing. Leave one out")
    q = np.zeros(k + 1)
    for _ in range(60):  # the chance of being treated, by logit
        e = 1 / (1 + np.exp(-np.clip(c @ q, -35, 35)))
        step = np.linalg.pinv(c.T @ (c * (e * (1 - e))[:, None])) @ (c.T @ (t - e))
        q = q + step * min(1, 5 / max(np.abs(step).max(), 1e-12))
        if np.abs(step).max() < 1e-10:
            break
    if np.abs(q).max() > 30:
        raise Cannot("The columns tell the treated and the untreated apart perfectly, so no untreated row is comparable. Drop the column that decides it, or look for a cut-off design")
    score = c @ q
    outside = float((score[t] > score[~t].max()).mean() + (score[t] < score[~t].min()).mean())
    ipw = np.exp(score[~t] - score[~t].max())
    ipw /= ipw.sum()
    even = _even_weights(v[~t], np.zeros(k))
    # nearest untreated row for each treated one, used again when needed, not further than a fifth of the usual gap
    order = np.argsort(score[~t], kind="stable")
    line = score[~t][order]
    i = np.clip(np.searchsorted(line, score[t]), 1, n0 - 1)
    pick = np.where(score[t] - line[i - 1] <= line[i] - score[t], i - 1, i)
    near = np.abs(line[pick] - score[t]) <= 0.2 * score.std()
    mate = order[pick[near]]
    if near.sum() < 5:
        raise Cannot("Fewer than five treated rows have an untreated one that is at all like them")
    used = np.bincount(mate, minlength=n0)
    y1, y0 = y[t], y[~t]

    def bar(est: float, se: float) -> dict[str, float]:
        return {"est": float(est), "se": float(se), "lo": float(est - 1.96 * se), "hi": float(est + 1.96 * se), "p": float(2 * stats.norm.sf(abs(est / se)))}

    def weighted(w: np.ndarray, line_: np.ndarray | None) -> dict[str, float]:
        """Treated less weighted untreated, both after the line for the untreated is taken out, if one is given."""
        b = np.linalg.lstsq(c[~t] * np.sqrt(line_)[:, None], y0 * np.sqrt(line_), rcond=None)[0] if line_ is not None else np.r_[w @ y0, np.zeros(k)]
        r1, r0 = y1 - c[t] @ b, y0 - c[~t] @ b
        est = r1.mean() - w @ r0
        return bar(est, (((r1 - r1.mean()) ** 2).sum() / n1 / (n1 - 1) + (w**2 * (r0 - w @ r0) ** 2).sum() * n0 / max(n0 - (k + 1 if line_ is not None else 1), 1)) ** 0.5)

    gaps = y1[near] - y0[mate]
    pairs = np.argsort(np.argsort(score[~t], kind="stable"), kind="stable")
    other = order[np.where(pairs + 1 < n0, pairs + 1, pairs - 1)]
    s2 = (y0 - y0[other]) ** 2 / 2  # the spread between untreated rows that look the same (Abadie and Imbens 2006)
    m = int(near.sum())
    ways = [
        ("Doubly robust", weighted(ipw, np.ones(n0)), ipw, "Weighs and draws a line. Right if either the weights or the line is right"),
        *([("Even weights (entropy balance)", weighted(even, even), even, "Averages are made exactly alike")] if even is not None else []),
        ("Weights by chance of treatment", weighted(ipw, None), ipw, "Leans on the chance of treatment alone. Its range is wider than it needs to be: 1 false alarm in 100 in our checks"),
        ("Nearest match", bar(gaps.mean(), (((gaps - gaps.mean()) ** 2).sum() / m**2 + ((used**2 - used) * s2).sum() / m**2) ** 0.5), used / m, f"{m} of {n1} treated rows have a match near enough"),
        ("Nothing done", bar(y1.mean() - y0.mean(), (y1.var(ddof=1) / n1 + y0.var(ddof=1) / n0) ** 0.5), np.full(n0, 1 / n0), "The raw gap, for comparison"),
    ]
    rows = [{"way": w, **r, "alone": float(1 / (u**2).sum()), "why": why} for w, r, u, why in ways]
    main, plain = rows[0], rows[-1]
    sd = np.sqrt((v[t].var(0, ddof=1) + v[~t].var(0, ddof=1)) / 2)
    gap = {"before": (v[t].mean(0) - v[~t].mean(0)) / sd, "match": (v[t][near].mean(0) - (used / m) @ v[~t]) / sd, "ipw": -(ipw @ v[~t]) / sd, "even": -(even @ v[~t]) / sd if even is not None else np.full(k, np.nan)}
    out = f.label(s["y"])
    left = float(np.abs(gap["ipw"]).max())
    a.said = f"Once the groups are made alike, {out} is {fig(abs(main['est']))} {'higher' if main['est'] > 0 else 'lower'} for the treated, {between(main['lo'], main['hi'])}. Before that the gap was {fig(plain['est'])}. {chance(main['p'])} It holds only if nothing that matters was left out of the columns."
    a.write = f"The doubly robust estimate of the average effect on the treated was {fig(main['est'])}, 95% CI [{fig(main['lo'])}, {fig(main['hi'])}], {p_text(main['p'])}, with {n1} treated and {n0} untreated observations. The largest standardised mean difference fell from {num(float(np.abs(gap['before']).max()))} to {num(left)} after weighting."
    a.table("ways", "The effect, five ways", [("way", "Way", "text"), ("est", "Effect", "d3"), ("se", "Error", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p"), ("alone", "Untreated rows it is worth", "d1"), ("why", "How", "text")], rows)
    label = [names[q_] for q_ in x.columns]
    a.table("balance", "Gaps between the groups", [("what", "", "text"), ("t", "Treated", "d2"), ("c", "Untreated", "d2"), ("before", "Gap before", "d2"), ("match", "After matching", "d2"), ("ipw", "After weights", "d2"), ("even", "After even weights", "d2")], [{"what": l, "t": raw[t][:, j].mean(), "c": raw[~t][:, j].mean(), **{g: float(w[j]) for g, w in gap.items()}} for j, l in enumerate(label)], "Gaps are in standard deviations. Under 0.10 is small.")
    a.chart("ways", "The effect, five ways", "forest", rows=[{"label": r["way"], "estimate": r["est"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=out)
    a.chart("balance", "Gaps before and after", "xy", points=[{"x": float(abs(gap[g][j])), "y": j, "label": l, "group": w} for g, w in (("before", "Before"), ("ipw", "After weights"), ("match", "After matching")) for j, l in enumerate(label)], xlabel="Gap in standard deviations", ylabel="", refx=[{"x": 0.1, "label": "Small"}])
    a.chart("overlap", "How likely each row was to be treated", "spread", groups=[{"label": w, "values": np.round(1 / (1 + np.exp(-score[g_][:1000])), 4).tolist()} for w, g_ in (("Treated", t), ("Untreated", ~t))], xlabel="Chance of treatment")
    a.check("The groups are alike after weighting", left < 0.1, f"The largest gap is {num(left)} standard deviations.", "" if left < 0.1 else "Use even weights, or add squares of the columns that are off.")
    a.check("There are comparable rows for all treated", outside < 0.05 and near.mean() > 0.9, f"{outside:.0%} of treated rows are more or less likely to be treated than any untreated one, and {near.mean():.0%} have a near match.", "" if outside < 0.05 and near.mean() > 0.9 else "Say for whom the answer holds, or leave out those without a match.")
    a.check("Not a few rows carry it all", main["alone"] > 0.1 * n0 or main["alone"] > 100, f"The weighted untreated rows are worth {main['alone']:.0f} of {n0}.", "" if main["alone"] > 0.1 * n0 or main["alone"] > 100 else "A few heavy rows decide the result.")
    signs = {np.sign(r["est"]) for r in rows[:-1]}
    a.check("The ways agree on the direction", len(signs) == 1 or None, "They do." if len(signs) == 1 else "They do not.", "" if len(signs) == 1 else "The answer hangs on the method. Say so.")
    a.check("Nothing important is missing", None, "No number can show this. See how strong a missing cause would have to be.", "", "cause_hidden")
    a.fact("att", "Effect", main["est"], "d3")
    a.fact("lo", "Low end", main["lo"], "d3")
    a.fact("hi", "High end", main["hi"], "d3")
    a.fact("p", "p", main["p"], "p")
    a.fact("raw", "Raw gap", plain["est"], "d3")
    a.fact("gap", "Largest gap left, SD", left)
    a.limits = ["It makes the groups alike only in the columns chosen. Differences nobody measured stay.", "It is the effect on those who were treated."]
    a.code = f"""import pandas as pd, numpy as np, statsmodels.api as sm
d = pd.read_csv("data.csv")[{[s['y'], s['treat'], *s['controls']]!r}].dropna()
t, y = d["{s['treat']}"].to_numpy() == 1, d["{s['y']}"].to_numpy(float)  # treated is 1
X = sm.add_constant(pd.get_dummies(d[{s['controls']!r}], drop_first=True, dtype=float)).to_numpy()
w = np.exp(X @ sm.Logit(t.astype(float), X).fit(disp=0).params)[~t]; w /= w.sum()
b = np.linalg.lstsq(X[~t], y[~t], rcond=None)[0]
print((y[t] - X[t] @ b).mean() - w @ (y[~t] - X[~t] @ b))  # doubly robust"""
    a.sources = ["Rosenbaum, P. R., & Rubin, D. B. (1983). The central role of the propensity score in observational studies for causal effects. Biometrika, 70(1), 41-55.", "Hainmueller, J. (2012). Entropy balancing for causal effects. Political Analysis, 20(1), 25-46.", "Robins, J. M., Rotnitzky, A., & Zhao, L. P. (1994). Estimation of regression coefficients when some regressors are not always observed. Journal of the American Statistical Association, 89(427), 846-866.", "Abadie, A., & Imbens, G. W. (2006). Large sample properties of matching estimators for average treatment effects. Econometrica, 74(1), 235-267.", "Austin, P. C. (2009). Balance diagnostics for comparing the distribution of baseline covariates. Statistics in Medicine, 28(25), 3083-3107."]


def oster(b0: float, r0: float, b1: float, r1: float, vy: float, vx: float, left: float, top: float) -> tuple[float, float]:
    """Oster (2019). How much stronger the unseen must be than the seen to bring the slope to 0, and the slope if they were equally strong. `b0`, `r0` without controls, `b1`, `r1` with; `left` is the variance of the cause once controls are out."""
    d, more, seen = b0 - b1, (top - r1) * vy, (r1 - r0) * vy
    up = b1 * seen * left + b1 * vx * left * d**2 + 2 * b1**2 * left * d * vx + b1**3 * (left * vx - left**2)
    down = more * d * vx + b1 * more * (vx - left) + b1**2 * left * d * vx + b1**3 * (left * vx - left**2)
    part = more * (vx - left) - seen * left - vx * left * d**2
    if abs(d) < 1e-12 * (abs(b1) + 1e-300):
        return up / down if down else np.inf, b1
    root = np.sqrt(part**2 + 4 * more * d**2 * vx**2 * left)
    both = [(-part + q * root) / (-2 * left * d * vx) for q in (1, -1)]
    return up / down if down else np.inf, b1 - min(both, key=abs)


@study("cause_hidden", "causal", "Comparable groups", "How strong would a hidden cause have to be to undo this?", "Sensitivity to omitted variables (Cinelli and Hazlett; Oster)", (In("y", "Outcome", takes=NUMERIC), In("x", "What is meant to cause it", takes=NUMERIC), In("controls", "Already held constant", "columns", takes=COVARIATES)), mistakes=("Reading a stable slope as proof. Controls that explain little say little.", "Leaving out the comparison with a known cause. The number means nothing alone."), words="omitted variable bias robustness value sensemakr psacalc delta unobserved confounding")
def cause_hidden(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Works out how much of the cause and of the outcome something unmeasured would have to explain to bring the link to 0, and sets it beside the causes you did measure."""
    d, w, names = _rows(f, [s["y"], s["x"]], s["controls"])
    if w.empty:
        raise Cannot("None of the controls changes. Choose at least one that does, to measure the hidden cause against")
    y, x = d[s["y"]], d[s["x"]].rename("cause")
    n = len(y)
    if n < w.shape[1] + 20:
        raise Cannot(f"{n} rows are too few for {w.shape[1]} controls")
    full = sm.add_constant(pd.concat([x, w], axis=1))
    if np.linalg.matrix_rank(full) < full.shape[1]:
        raise Cannot("Two of the columns say the same thing. Leave one out")
    fit = sm.OLS(y, full).fit()
    if fit.rsquared > 1 - 1e-10:
        raise Cannot("The columns give the outcome exactly, so nothing is left for a hidden cause")
    b, se, t, df = float(fit.params["cause"]), float(fit.bse["cause"]), float(fit.tvalues["cause"]), int(fit.df_resid)

    def needed(q: float) -> float:
        return float((np.sqrt(q**4 + 4 * q**2) - q**2) / 2) if q > 0 else 0.0

    size = abs(t) / df**0.5
    crit = stats.t.ppf(0.975, df - 1) / (df - 1) ** 0.5
    rv = needed(size)
    fa = size - crit
    rva = 0.0 if fa <= 0 else needed(fa) if fa < 1 / crit else float((size**2 - crit**2) / (1 + size**2))
    first = sm.OLS(x, sm.add_constant(w)).fit()
    r2 = lambda m, cols: float((v := m.f_test(np.eye(len(m.params))[[list(m.params.index).index(q) for q in cols]])).fvalue * len(cols) / (float(v.fvalue) * len(cols) + m.df_resid))  # noqa: E731
    marks = []
    for c in s["controls"]:
        cols = [q for q in w if q == c or q.startswith(f"{c}__")]
        if not cols:
            continue
        rd, ry = r2(first, cols), r2(fit, cols)
        for times in (1, 2, 3):
            if times * rd >= 1 or times * rd / (1 - rd) >= 1:
                continue
            hd = times * rd / (1 - rd)
            link = times * rd**2 / ((1 - times * rd) * (1 - rd))
            hy = min(1.0, ((times**0.5 + link**0.5) / (1 - link) ** 0.5) ** 2 * ry / (1 - ry))
            shift = se * (hy * hd / (1 - hd) * df) ** 0.5
            new = np.sign(b) * (abs(b) - shift)
            nse = se * ((1 - hy) / (1 - hd) * df / (df - 1)) ** 0.5
            half = stats.t.ppf(0.975, df - 1) * nse
            marks.append({"what": f"{times if times > 1 else 'As strong as'}{' times' if times > 1 else ''} {f.label(c)}", "times": times, "d": hd, "y": hy, "est": new, "lo": new - half, "hi": new + half, "zero": "yes" if (new - half) * (new + half) > 0 and np.sign(new) == np.sign(b) else "no"})
    short = sm.OLS(y, sm.add_constant(x)).fit()
    top = min(1.0, 1.3 * fit.rsquared)
    delta, same = oster(float(short.params["cause"]), short.rsquared, b, fit.rsquared, float(y.var()), float(x.var()), float(first.resid.var()), top)
    out, cause = f.label(s["y"]), f.label(s["x"])
    one = [q for q in marks if q["times"] == 1]
    worst = min(one, key=lambda q: abs(q["est"]) if np.sign(q["est"]) == np.sign(b) else -abs(q["est"])) if one else None
    sig = fit.pvalues["cause"] < 0.05
    a.said = (f"Something unmeasured would have to explain {rv:.1%} of what is left of both {cause} and {out} to bring the link of {fig(b)} to 0" + (f", and {rva:.1%} to make it no longer clear of chance" if sig else ". The link is not clear of chance as it is") + ". " + (f"A hidden cause as strong as {worst['what'].removeprefix('As strong as ')} would {'leave ' + fig(worst['est']) if np.sign(worst['est']) == np.sign(b) else 'be more than enough to wipe it out'}." if worst else ""))
    a.write = f"The coefficient of {cause} was {fig(b)}, SE = {fig(se)}, t({df}) = {num(t)}, partial R2 = {num(size**2 / (1 + size**2), 3)}. The robustness value was {rv:.1%} for a zero estimate and {rva:.1%} for losing significance at the 5% level (Cinelli & Hazlett, 2020). Oster's (2019) delta was {num(delta)} with R2max = {num(top)}."
    a.table("hidden", "If there were a hidden cause", [("what", "Strong as", "text"), ("d", "Explains of the cause", "pct"), ("y", "Explains of the outcome", "pct"), ("est", "Link left", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("zero", "Still clear of 0", "text")], [{"what": "Nothing hidden", "d": 0.0, "y": 0.0, "est": b, "lo": b - stats.t.ppf(0.975, df) * se, "hi": b + stats.t.ppf(0.975, df) * se, "zero": "yes" if sig else "no"}, *marks], "Shares are of what is left after the controls.")
    a.table("numbers", "The numbers a paper gives", [("what", "", "text"), ("v", "Value", "d3")], [{"what": "Robustness value, link of 0", "v": rv}, {"what": "Robustness value, no longer clear of chance", "v": rva}, {"what": "Share of the outcome the cause explains alone", "v": size**2 / (1 + size**2)}, {"what": "Oster's delta: times stronger than the controls", "v": delta}, {"what": "Link if the hidden were as strong as the controls (Oster)", "v": same}, {"what": "Highest R2 allowed for (Oster)", "v": top}])
    h = np.linspace(0.001, min(0.99, max(0.3, 2 * rv, *(1.2 * q["d"] for q in marks))), 80)
    edge = np.minimum(size**2 * (1 - h) / h, 1)
    a.chart("edge", "How strong it would have to be", "xy", points=[{"x": q["d"], "y": q["y"], "label": q["what"], "group": "Like a known cause"} for q in marks], xlabel=f"Share of {cause} the hidden cause explains", ylabel=f"Share of {out} it explains", lines=[{"label": "Enough to bring the link to 0", "points": [{"x": float(u), "y": float(v)} for u, v in zip(h, edge, strict=True)]}])
    a.check("A cause as strong as the known ones would not undo it", all(q["zero"] == "yes" for q in one) if sig and one else False if one else None, "None of the controls, doubled up as a hidden cause, takes the link away." if sig and one and all(q["zero"] == "yes" for q in one) else "The link was not clear to begin with." if not sig else "At least one would.", "" if sig and one and all(q["zero"] == "yes" for q in one) else "Say what such a cause could be, and whether you can measure it.")
    a.check("Unseen causes would have to outweigh the seen (Oster)", delta > 1 or delta < 0, f"Delta is {num(delta)}. Above 1 the unseen must matter more than all the controls together" + (". Below 0 the controls made the link stronger, not weaker." if delta < 0 else "."), "" if delta > 1 or delta < 0 else "Unseen causes weaker than the controls would be enough.")
    a.check("The controls say something", fit.rsquared - short.rsquared > 0.02, f"They raise the share explained from {short.rsquared:.0%} to {fit.rsquared:.0%}.", "" if fit.rsquared - short.rsquared > 0.02 else "Controls that explain nothing cannot show that hidden causes would not matter either.")
    a.fact("b", "Link", b, "d3")
    a.fact("rv", "Robustness value", rv, "pct")
    a.fact("rva", "Robustness value for significance", rva, "pct")
    a.fact("delta", "Oster's delta", delta)
    a.fact("p", "p", float(fit.pvalues["cause"]), "p")
    a.limits = ["It says how strong a hidden cause must be, not whether there is one.", "It takes the plain errors of the regression. When rows belong together, fewer rows count and less is enough."]
    a.code = f"""import pandas as pd, statsmodels.api as sm
d = pd.read_csv("data.csv")[{[s['y'], s['x'], *s['controls']]!r}].dropna()
X = sm.add_constant(pd.get_dummies(d.drop(columns="{s['y']}"), drop_first=True, dtype=float))
m = sm.OLS(d["{s['y']}"], X).fit()
f2 = m.tvalues["{s['x']}"]**2 / m.df_resid
print(((f2**2 + 4 * f2)**.5 - f2) / 2)  # robustness value"""
    a.sources = ["Cinelli, C., & Hazlett, C. (2020). Making sense of sensitivity: Extending omitted variable bias. Journal of the Royal Statistical Society: Series B, 82(1), 39-67.", "Oster, E. (2019). Unobservable selection and coefficient stability: Theory and evidence. Journal of Business & Economic Statistics, 37(2), 187-204."]


@study("cause_many", "causal", "Comparable groups", "What is left of the effect with many controls of any shape?", "Double machine learning, cross-fitted", (In("y", "Outcome", takes=NUMERIC), In("x", "What is meant to cause it", takes=NUMERIC), In("controls", "Holding constant", "columns", takes=COVARIATES), In("cluster", "Rows that belong together", optional=True, more=True, help="Kept in the same part, so that nobody learns from their own rows")), mistakes=("Adding results of the treatment as controls. More controls are not always better.", "Believing a clever learner makes a cause out of a link.", "Reporting the learner that gave the best p."), words="DML double debiased machine learning Chernozhukov partially linear lasso random forest boosting")
def cause_many(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Lets a learner predict the outcome and the cause from the controls, in whatever shape, each time on rows it has not seen, and relates what is left. It fits when there are many controls or their shape is not a straight line."""
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LassoCV, RidgeCV
    from sklearn.model_selection import GroupKFold, KFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import SplineTransformer, StandardScaler

    d, w, _ = _rows(f, [s["y"], s["x"]], s["controls"])
    if w.empty:
        raise Cannot("None of the controls changes, so there is nothing to hold constant")
    y, x, z = d[s["y"]].to_numpy(float), d[s["x"]].to_numpy(float), w.to_numpy(float)
    n = len(y)
    if n < 100:
        raise Cannot(f"{n} rows are too few to learn from one part and test on another. 100 or more are needed. Use a plain regression")
    if x.std() == 0 or y.std() == 0:
        raise Cannot("All rows have the same value in the outcome or in the cause")
    group = pd.factorize(f.df.loc[d.index, s["cluster"]])[0] if s["cluster"] else np.arange(n)
    if len(np.unique(group)) < 20:
        raise Cannot(f"Rows belong to only {len(np.unique(group))} groups. 20 or more are needed")
    learners = {"Straight line": None, "Lasso": lambda: make_pipeline(StandardScaler(), LassoCV(cv=5, alphas=30)), "Smooth curves": lambda: make_pipeline(SplineTransformer(n_knots=6, extrapolation="linear"), StandardScaler(), RidgeCV(np.logspace(-2, 4, 13))), "Forest": lambda: RandomForestRegressor(40, min_samples_leaf=5, max_samples=0.7, random_state=1), "Boosting": lambda: HistGradientBoostingRegressor(max_iter=80, learning_rate=0.12, max_leaf_nodes=6, min_samples_leaf=15, random_state=1)}
    parts = [list((GroupKFold(5, shuffle=True, random_state=r) if s["cluster"] else KFold(5, shuffle=True, random_state=r)).split(z, groups=group)) for r in range(2 if n <= 1000 else 1)]
    c = np.column_stack([np.ones(n), z])
    jobs = [(name, k, tr, te) for name in learners for k, split in enumerate(parts) for tr, te in split]

    def left_over(job: tuple) -> np.ndarray:
        make, tr, te = learners[job[0]], job[2], job[3]
        return np.column_stack([v[te] - (c[te] @ np.linalg.lstsq(c[tr], v[tr], rcond=None)[0] if make is None else make().fit(z[tr], v[tr]).predict(z[te])) for v in (y, x)])

    with threadpool_limits(1), ThreadPoolExecutor(4) as crew:  # many small fits: one thread each, four at a time
        done = list(crew.map(left_over, jobs))
    rows = []
    for name in learners:
        got = []
        for k in range(len(parts)):
            left = np.empty((n, 2))
            for job, out_ in zip(jobs, done, strict=True):
                if job[:2] == (name, k):
                    left[job[3]] = out_
            ry, rx = left.T
            b = float(rx @ ry / (rx @ rx))
            pull = np.bincount(group, rx * (ry - b * rx))
            g = len(pull)
            got.append((b, float((pull**2).sum() * g / (g - 1)) ** 0.5 / float(rx @ rx), 1 - (ry**2).mean() / y.var(), 1 - (rx**2).mean() / x.var()))
        b = float(np.median([q[0] for q in got]))
        se = float(np.median([(q[1] ** 2 + (q[0] - b) ** 2) ** 0.5 for q in got]))  # the spread between random splits counts too
        half = stats.t.ppf(0.975, g - 1) * se
        rows.append({"way": name, "est": b, "se": se, "lo": b - half, "hi": b + half, "p": float(2 * stats.t.sf(abs(b / se), g - 1)), "ry": float(np.median([q[2] for q in got])), "rx": float(np.median([q[3] for q in got]))})
    if max(r["rx"] for r in rows) > 0.99:
        raise Cannot(f"The controls give {f.label(s['x'])} almost exactly, so nothing of it is left to study")
    best = max(rows, key=lambda r: r["ry"] + r["rx"])
    raw = float(np.cov(x, y)[0, 1] / x.var(ddof=1))
    low, high = min(r["est"] for r in rows), max(r["est"] for r in rows)
    out, cause = f.label(s["y"]), f.label(s["x"])
    near = high - low < 2 * best["se"]
    a.said = f"With the controls held constant in any shape, one more of {cause} goes with {more(best['est'])} of {out}, a change {between(best['lo'], best['hi'])}. Without them it was {fig(raw)}. {chance(best['p'])} " + ("The learners agree." if near else f"The learners do not agree: they run from {fig(low)} to {fig(high)}.")
    a.write = f"Double machine learning with five-fold cross-fitting ({best['way'].lower()}, {len(parts)} random split{'s' if len(parts) > 1 else ''}) gave {fig(best['est'])}, 95% CI [{fig(best['lo'])}, {fig(best['hi'])}], {p_text(best['p'])}, N = {n}. Across five learners the estimate ranged from {fig(low)} to {fig(high)}."
    a.table("ways", "The effect under each learner", [("way", "Learner", "text"), ("est", "Effect", "d3"), ("se", "Error", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p", "p"), ("ry", "Outcome explained, unseen rows", "pct"), ("rx", "Cause explained, unseen rows", "pct")], rows, "The one that predicts unseen rows best leads. It is chosen by how well it predicts, never by the effect.")
    a.chart("ways", "The effect under each learner", "forest", rows=[{"label": r["way"], "estimate": r["est"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=out)
    a.check("The learners agree", near, f"They run from {fig(low)} to {fig(high)}.", "" if near else "The shape of the controls matters here. Lead with the best predictor and show all.")
    a.check("Something of the cause is left", best["rx"] < 0.9, f"The controls explain {max(best['rx'], 0):.0%} of {cause}.", "" if best["rx"] < 0.9 else "Almost nothing is left to learn from.")
    a.check("The controls came before the cause", None, "No number can tell. A control that the cause itself changed takes away part of the effect.")
    a.check("Nothing important is missing", None, "No number can show this. See how strong a missing cause would have to be.", "", "cause_hidden")
    a.fact("b", "Effect", best["est"], "d3")
    a.fact("lo", "Low end", best["lo"], "d3")
    a.fact("hi", "High end", best["hi"], "d3")
    a.fact("p", "p", best["p"], "p")
    a.fact("learner", "Learner", best["way"], "text")
    a.limits = ["It handles controls of any shape. It does nothing about causes that were not measured.", "It gives one average effect, the same for everybody.", "What the learners miss of a hard shape stays in the effect. On made-up data with 500 rows and strongly bent shapes it cried wolf about 8 times in 100, not 5."]
    a.code = f"""import pandas as pd, numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import KFold, cross_val_predict
d = pd.read_csv("data.csv")[{[s['y'], s['x'], *s['controls']]!r}].dropna()
Z = pd.get_dummies(d[{s['controls']!r}], drop_first=True, dtype=float)
m = RandomForestRegressor(40, min_samples_leaf=5, max_samples=0.7, random_state=1)
k = KFold(5, shuffle=True, random_state=0)
ry, rx = (d[v] - cross_val_predict(m, Z, d[v], cv=k) for v in ("{s['y']}", "{s['x']}"))
b = rx @ ry / (rx @ rx)
print(b, np.sqrt((rx**2 * (ry - b * rx)**2).sum()) / (rx @ rx))  # the forest, first split"""
    a.sources = ["Chernozhukov, V., Chetverikov, D., Demirer, M., Duflo, E., Hansen, C., Newey, W., & Robins, J. (2018). Double/debiased machine learning for treatment and structural parameters. Econometrics Journal, 21(1), C1-C68.", "Robinson, P. M. (1988). Root-N-consistent semiparametric regression. Econometrica, 56(4), 931-954."]
