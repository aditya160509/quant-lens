"""Several results taken together: the findings of many studies, and one cause looked for in many results."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import optimize, stats

from .base import GROUPS, NUMERIC, Answer, Cannot, Frame, In, hand, num, p_text, study
from .regression import digits


def _fit(y: np.ndarray, v: np.ndarray) -> dict[str, float]:
    """The average of studies that differ, REML, with the range of Hartung, Knapp, Sidik and Jonkman."""
    def loss(t: float) -> float:
        w = 1 / (v + t)
        m = (w * y).sum() / w.sum()
        return 0.5 * (np.log(v + t).sum() + np.log(w.sum()) + (w * (y - m) ** 2).sum())

    top = max(10 * y.var(ddof=1), 10 * v.max(), 1e-12)
    grid = np.r_[0, np.geomspace(top * 1e-7, top, 60)]
    k = int(np.argmin([loss(t) for t in grid]))
    t = float(optimize.minimize_scalar(loss, bounds=(grid[max(k - 1, 0)], grid[min(k + 1, len(grid) - 1)]), method="bounded", options={"xatol": top * 1e-10}).x)
    t = 0.0 if loss(0) <= loss(t) else t
    w, n = 1 / (v + t), len(y)
    m = float((w * y).sum() / w.sum())
    # The factor below 1 would make the range narrower than that of alike studies, so it is not used then.
    q = max(1.0, float((w * (y - m) ** 2).sum() / (n - 1)))
    se = float(np.sqrt(q / w.sum()))
    f = 1 / v
    fixed = (f * y).sum() / f.sum()
    Q = float((f * (y - fixed) ** 2).sum())
    crit = stats.t.ppf(0.975, n - 1)
    wide = stats.t.ppf(0.975, max(n - 2, 1)) * np.sqrt(t + se**2)
    return {"m": m, "se": se, "lo": m - crit * se, "hi": m + crit * se, "p": float(2 * stats.t.sf(abs(m / se), n - 1)), "tau": float(np.sqrt(t)), "Q": Q, "pq": float(stats.chi2.sf(Q, n - 1)), "i2": max(0.0, 1 - (n - 1) / Q) if Q > 0 else 0.0, "from": m - wide, "to": m + wide, "w": w / w.sum()}


def _chosen(y: np.ndarray, s: np.ndarray) -> dict[str, float] | None:
    """The three-number selection model: studies with p above .05 in the direction found come out only a share of the time. Vevea and Hedges, 1995."""
    way = 1.0 if (y / s**2).sum() >= 0 else -1.0
    y = y * way
    cut = stats.norm.ppf(0.975) * s
    if not 2 <= (y > cut).sum() <= len(y) - 2:
        return None  # nothing on one side of the line, so the share cannot be told

    def loss(q: np.ndarray, free: bool = True) -> float:
        m, t, w = q[0], np.exp(q[1]), np.exp(q[2]) if free else 1.0
        sd = np.sqrt(s**2 + t)
        seen = stats.norm.sf(cut, m, sd)
        return -float((np.log(np.where(y > cut, 1.0, w)) + stats.norm.logpdf(y, m, sd) - np.log(seen + w * (1 - seen))).sum())

    start = [float(np.average(y, weights=1 / s**2)), float(np.log(max(y.var(), 1e-6) / 2)), 0.0]
    lim = [(None, None), (np.log(max(y.var(), 1e-9)) - 14, np.log(max(y.var(), 1e-9)) + 3), (-6, 4)]
    got = optimize.minimize(loss, start, method="L-BFGS-B", bounds=lim)
    none = optimize.minimize(lambda q: loss(q, False), start[:2], method="L-BFGS-B", bounds=lim[:2])
    return {"m": float(got.x[0] * way), "share": float(np.exp(got.x[2])), "p": float(stats.chi2.sf(max(0.0, 2 * (none.fun - got.fun)), 1))}


@study("many_studies", "regression", "Many results at once", "What do several studies say together?", "Meta-analysis, random effects", (
    In("effect", "Effect found by each study", takes=("number", "scale")),
    In("known", "How sure each one was", "choice", "se", (("se", "Standard error"), ("ci", "Low and high end"), ("t", "t-value"), ("n", "A correlation, with the number of people"))),
    In("se", "Standard error", takes=("number", "scale"), when=("known", ("se",))), In("lo", "Low end, 95%", takes=("number", "scale"), when=("known", ("ci",))), In("hi", "High end, 95%", takes=("number", "scale"), when=("known", ("ci",))),
    In("t", "t-value", takes=("number", "scale"), when=("known", ("t",))), In("n", "Number of people", takes=("number", "scale"), when=("known", ("n",))),
    In("name", "Name of the study", takes=("text", "group", "id"), optional=True), In("by", "Compare kinds of study", takes=GROUPS, optional=True)),
    words="meta analysis funnel plot publication bias forest i2 tau heterogeneity egger pet peese systematic review effect size", mistakes=("Mixing studies that do not measure the same thing.", "Taking several numbers from one paper as if they were separate studies.", "Leaving out studies that found nothing."))
def many_studies(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Weighs each study by how sure it was and asks three things: the average, how much studies differ, and whether those that found nothing seem to be missing."""
    d = pd.DataFrame({"y": f.number(o["effect"])})
    corr = o["known"] == "n"
    if corr:
        if d["y"].abs().max() >= 1:
            raise Cannot("A correlation lies between -1 and 1")
        n = f.number(o["n"])
        if (n.dropna() <= 3).any():
            raise Cannot("Each study needs more than three people")
        d["y"], d["s"] = np.arctanh(d["y"]), 1 / np.sqrt(n - 3)
    elif o["known"] == "ci":
        d["s"] = (f.number(o["hi"]) - f.number(o["lo"])) / (2 * 1.959964)
    elif o["known"] == "t":
        d["s"] = (d["y"] / f.number(o["t"])).abs()
    else:
        d["s"] = f.number(o["se"])
    d["name"] = f.groups(o["name"]).astype(str).to_numpy() if o["name"] else [f"Study {i + 1}" for i in range(len(d))]
    d["by"] = f.groups(o["by"]).to_numpy() if o["by"] else ""
    d = d.replace([np.inf, -np.inf], np.nan).dropna(subset=["y", "s"]).reset_index(drop=True)
    if (d["s"] <= 0).any():
        raise Cannot(f"{d.loc[d['s'] <= 0, 'name'].iloc[0]} has no spread. A standard error must be above zero, and a low end below the high end")
    if len(d) < 3:
        raise Cannot(f"There are {len(d)} studies with both numbers. At least 3 are needed, better 10")
    y, s, k = d["y"].to_numpy(), d["s"].to_numpy(), len(d)
    back = np.tanh if corr else (lambda x: x)
    r, sel = _fit(y, s**2), _chosen(y, s) if k >= 10 else None
    what = f.label(o["effect"])
    e = digits(back(r["m"]))
    clear = r["p"] < 0.05
    differ = "hardly" if r["i2"] < 0.25 else "somewhat" if r["i2"] < 0.6 else "a lot"
    a.said = f"Together the {k} studies put {what} at {num(back(r['m']), e)}, likely between {num(back(r['lo']), e)} and {num(back(r['hi']), e)}{'' if clear else ', so nothing clear'}. They differ {differ}: the next study could find anything from {num(back(r['from']), e)} to {num(back(r['to']), e)}."
    a.write = f"A random-effects meta-analysis (REML, Hartung-Knapp) of {k} studies gave an average effect of {num(back(r['m']), e)}, 95% CI [{num(back(r['lo']), e)}, {num(back(r['hi']), e)}], {p_text(r['p'])}. Heterogeneity: Q({k - 1}) = {num(r['Q'])}, {p_text(r['pq'])}, I² = {r['i2']:.0%}, tau = {num(r['tau'], digits(r['tau']))}; 95% prediction interval [{num(back(r['from']), e)}, {num(back(r['to']), e)}]."
    order = np.argsort(-s) if k > 40 else np.arange(k)
    one = [{"what": d["name"][i], "est": back(y[i]), "lo": back(y[i] - 1.96 * s[i]), "hi": back(y[i] + 1.96 * s[i]), "w": r["w"][i]} for i in order]
    a.table("studies", "Each study and all together", [("what", "Study", "text"), ("est", "Effect", "g"), ("lo", "Low", "g"), ("hi", "High", "g"), ("w", "Weight", "pct")], [*one, {"what": "All together", "est": back(r["m"]), "lo": back(r["lo"]), "hi": back(r["hi"]), "w": 1.0, "_total": True}], "Correlations are joined on Fisher's scale." if corr else "")
    a.chart("forest", "Each study and all together", "forest", rows=[*({"label": q["what"], "estimate": q["est"], "lo": q["lo"], "hi": q["hi"]} for q in one[:60]), {"label": "All together", "estimate": back(r["m"]), "lo": back(r["lo"]), "hi": back(r["hi"])}], ref=0, xlabel=what)
    tall = float(s.max())
    a.chart("funnel", "Are small studies with weak results missing?", "xy", points=[{"x": float(back(y[i])), "y": 1 / float(s[i]), "label": d["name"][i]} for i in range(k)], xlabel=what, ylabel="How sure the study was (1 / SE)",
            lines=[{"label": "Where 95 in 100 should lie", "dash": True, "points": [{"x": float(back(r["m"] + q * 1.96 / z)), "y": float(z)} for z in np.linspace(1 / tall * 0.9, 1 / s.min(), 40)]} for q in (-1, 1)])
    # Small studies: does the effect grow as studies get less sure?
    w = 1 / s**2
    if k >= 10 and s.std() > 0:
        fits = {}
        for word, x in (("PET", s), ("PEESE", s**2)):
            X = np.column_stack([np.ones(k), x])
            A = np.linalg.inv(X.T @ (w[:, None] * X))
            b = A @ (X.T @ (w * y))
            sc = max(1.0, float((w * (y - X @ b) ** 2).sum() / (k - 2)))
            se = np.sqrt(np.diag(A) * sc)
            fits[word] = b[0], se[0], 2 * stats.t.sf(np.abs(b / se), k - 2), b[1]
        lean = float(fits["PET"][2][1])
        big = fits["PEESE" if fits["PET"][2][0] < 0.1 and fits["PET"][0] * r["m"] > 0 else "PET"]
        rows = [{"what": "All studies, as they are", "est": back(r["m"]), "p": r["p"]}, {"what": "What a very large study would find (PET-PEESE)", "est": back(big[0]), "p": float(big[2][0])}]
        if sel:
            rows.append({"what": "If weak results come out less often (selection model)", "est": back(sel["m"]), "p": None})
        a.table("missing", "If studies that found nothing are missing", [("what", "", "text"), ("est", "Average", "g"), ("p", "p", "p")], rows, "These guess at studies nobody has seen. When they differ, give the range.")
        toward = fits["PET"][3] * r["m"] > 0
        a.check("Small studies agree with large ones", lean >= 0.05 or not toward, f"Egger's test: {p_text(lean)}.", "" if lean >= 0.05 or not toward else "Small studies find more. Weak ones may have stayed in the drawer. Lead with what a large study would find.")
        a.fact("large", "What a very large study would find", back(big[0]), "g")
        if sel:
            a.check("Weak results come out as often as clear ones", sel["p"] >= 0.02 or sel["share"] >= 1, f"The best guess is that a weak result comes out {'as often as' if sel['share'] >= 1 else f'{sel['share']:.0%} as often as'} a clear one ({p_text(sel['p'])}).", "" if sel["p"] >= 0.02 or sel["share"] >= 1 else f"With that put right the average is {num(back(sel['m']), e)}.")
    else:
        a.check("Enough studies to look for missing ones", False, f"With {k} nothing can be said about it.", "Ten or more are needed.")
    out = [_fit(np.delete(y, i), np.delete(s, i) ** 2) for i in range(k)] if 4 <= k <= 200 else []
    if out:
        far = max(range(k), key=lambda i: abs(out[i]["m"] - r["m"]))
        flips = [d["name"][i] for i in range(k) if (out[i]["p"] < 0.05) != clear]
        a.check("No single study decides", not flips, f"Leaving out {d['name'][far]} moves it most, to {num(back(out[far]['m']), e)}." if not flips else f"Whether the result is clear depends on {', '.join(flips[:4])}.", "" if not flips else "Say so, and look at how these differ.")
    a.check("Studies agree", r["pq"] >= 0.05, f"I² = {r['i2']:.0%}: that share of the differences is real and not luck.", "" if r["pq"] >= 0.05 else "Lead with the range for the next study, and look for what makes them differ.")
    if o["by"]:
        got = {g: _fit(q["y"].to_numpy(), q["s"].to_numpy() ** 2) for g, q in d.groupby("by") if len(q) >= 2}
        if len(got) > 1:
            m, v = np.array([q["m"] for q in got.values()]), np.array([q["se"] ** 2 for q in got.values()])
            apart = float((((m - (m / v).sum() / (1 / v).sum()) ** 2) / v).sum())
            p = float(stats.chi2.sf(apart, len(got) - 1))
            a.table("kinds", f"By {f.label(o['by'])}", [("what", "", "text"), ("k", "Studies", "n"), ("est", "Average", "g"), ("lo", "Low", "g"), ("hi", "High", "g")], [{"what": g, "k": int((d["by"] == g).sum()), "est": back(q["m"]), "lo": back(q["lo"]), "hi": back(q["hi"])} for g, q in got.items()], f"Do the kinds differ? {p_text(p)}.")
    a.fact("m", "Average effect", back(r["m"]), "g")
    a.fact("p", "p", r["p"], "p")
    a.fact("i2", "Real differences (I²)", r["i2"], "pct")
    a.fact("k", "Studies", k, "n")
    a.limits = ["An average of weak studies is still weak. It adds up their faults too.", "It can only hold the studies you found."]
    hand("studies", lambda: d[["name", "y", "s"]])
    a.code = """import pandas as pd, numpy as np
from scipy.optimize import minimize_scalar
d = pd.read_csv("studies.csv"); y, v = d.y, d.s**2
def loss(t):
    w = 1 / (v + t); m = (w * y).sum() / w.sum()
    return np.log(v + t).sum() + np.log(w.sum()) + (w * (y - m)**2).sum()
tau2 = minimize_scalar(loss, bounds=(0, 10 * y.var()), method="bounded", options={"xatol": 1e-12}).x
w = 1 / (v + tau2)
print((w * y).sum() / w.sum(), tau2)  # """ + ("on Fisher's scale" if corr else "the average and the spread between studies")
    a.sources = ["Hartung, J., & Knapp, G. (2001). A refined method for the meta-analysis of controlled clinical trials. Statistics in Medicine, 20(24), 3875-3889.", "Stanley, T. D., & Doucouliagos, H. (2014). Meta-regression approximations to reduce publication selection bias. Research Synthesis Methods, 5(1), 60-78.", "Vevea, J. L., & Hedges, L. V. (1995). A general linear model for estimating effect size in the presence of publication bias. Psychometrika, 60(3), 419-435."]


@study("many_results", "regression", "Many results at once", "I looked for one cause in many results. Which hold?", "Multiple outcomes, Romano-Wolf step-down", (
    In("x", "Cause or treatment", takes=NUMERIC), In("ys", "Results looked at", "columns", takes=NUMERIC), In("controls", "Holding constant", "columns", takes=NUMERIC, optional=True), In("unit", "Unit, if rows repeat it", optional=True)),
    words="multiple testing family wise error bonferroni holm false discovery romano wolf index anderson outcomes experiment", mistakes=("Showing only the results that came out clear.", "Leaving out results that were measured."))
def many_results(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Runs one regression for each result, then asks how often luck alone would give the best of them. Results that move together are allowed for, so it is less strict than dividing by their number. Then all are joined in one score, which is one test."""
    x, ys, cs = o["x"], [c for c in o["ys"] if c != o["x"] and c not in o["controls"]], o["controls"]
    if len(ys) < 2:
        raise Cannot("Choose at least two results")
    if len(ys) > 60:
        raise Cannot(f"{len(ys)} results are more than the 60 this takes at once")
    X = pd.DataFrame({c: f.number(c) for c in [x, *(c for c in cs if c != x)]}).assign(const=1.0)
    unit = f.df[o["unit"]] if o["unit"] else pd.Series(np.arange(len(f.df)), index=f.df.index)
    ok = X.notna().all(axis=1) & unit.notna()
    Y = pd.DataFrame({c: f.number(c) for c in ys})
    codes, _ = pd.factorize(unit.where(ok))
    G = int(codes.max()) + 1
    if G < 10:
        raise Cannot(f"There are {G} separate {'units' if o['unit'] else 'rows'}. At least 10 are needed")
    # Each result's slope as a sum over rows, so that luck can be redrawn for all at once.
    psi, rows = np.zeros((G, len(ys))), []
    for j, c in enumerate(ys):
        use = (ok & Y[c].notna()).to_numpy()
        M, v = X[use].to_numpy(), Y.loc[use, c].to_numpy()
        n, k = M.shape
        if n <= k + 5 or np.ptp(M[:, 0]) == 0 or np.ptp(v) == 0:
            raise Cannot(f"{f.label(c)} has too few rows, or never changes")
        rest, *_ = np.linalg.lstsq(M[:, 1:], M[:, 0], rcond=None)
        z = M[:, 0] - M[:, 1:] @ rest
        if (z**2).sum() < 1e-10 * (M[:, 0] ** 2).sum():
            raise Cannot(f"{f.label(x)} can be worked out from what is held constant")
        b, *_ = np.linalg.lstsq(M, v, rcond=None)
        e = v - M @ b
        g = codes[use]
        q = np.bincount(g, z * e / (z**2).sum(), G)
        own = len(np.unique(g))
        q *= np.sqrt(own / (own - 1) * (n - 1) / (n - k)) if o["unit"] else np.sqrt(n / (n - k))
        psi[:, j] = q
        se = float(np.sqrt((q**2).sum()))
        rows.append({"what": f.label(c), "b": float(b[0]), "se": se, "t": float(b[0] / se), "n": n, "p": float(2 * stats.t.sf(abs(b[0] / se), own - 1 if o["unit"] else n - k)), "d": float(b[0] / v.std(ddof=1))})
    rng = np.random.default_rng(1)
    signs = rng.integers(0, 2, (4999, G)).astype(np.int8) * 2 - 1
    luck = np.abs(signs.astype(np.float32) @ (psi / np.sqrt((psi**2).sum(0))).astype(np.float32))
    t = np.abs([r["t"] for r in rows])
    order, high = np.argsort(-t), 0.0
    left = np.maximum.accumulate(luck[:, order][:, ::-1], axis=1)[:, ::-1]  # the best of those not yet judged
    m = len(rows)
    ps = np.array([r["p"] for r in rows])[order]
    holm, bh = np.maximum.accumulate(np.minimum(1, ps * (m - np.arange(m)))), np.minimum(1, np.minimum.accumulate((ps * m / np.arange(1, m + 1))[::-1])[::-1])
    for i, j in enumerate(order):
        high = max(high, float((1 + (left[:, i] >= t[j]).sum()) / 5000))
        rows[j] |= {"rw": high, "holm": float(holm[i]), "bh": float(bh[i])}
    rows.sort(key=lambda r: r["p"])
    # All results as one score: each in its own spread, turned to point the way of the reader's column
    Z = (Y - Y.mean()) / Y.std()
    idx = Z.mean(axis=1).where(Y.notna().sum(axis=1) >= len(ys) / 2)
    use = (ok & idx.notna()).to_numpy()
    import statsmodels.api as sm

    whole = sm.OLS(idx[use], X[use]).fit(**({"cov_type": "cluster", "cov_kwds": {"groups": codes[use]}, "use_t": True} if o["unit"] else {"cov_type": "HC1", "use_t": True}))
    lone, held = [r for r in rows if r["p"] < 0.05], [r for r in rows if r["rw"] < 0.05]
    name = f.label(x)
    best = rows[0]
    a.said = (f"{len(held)} of {m} results hold once all {m} are allowed for: {', '.join(r['what'] for r in held[:5])}{' and more' if len(held) > 5 else ''}." if held else f"None of the {m} results holds once all {m} are allowed for.") + (f" Alone, {len(lone)} would look clear, and luck gives about {0.05 * m:.1f}." if len(lone) != len(held) or not held else "")
    a.write = f"The effect of {name} on {m} outcomes was tested with Romano-Wolf step-down p-values (4,999 multiplier draws). {len(held)} of {m} remained significant at 5%. The strongest was {best['what']} (b = {num(best['b'], digits(best['b']))}, {p_text(best['p'])} alone, {p_text(best['rw'])} adjusted). An index of all outcomes gave {num(whole.params[x], digits(whole.params[x]))} standard deviations, {p_text(whole.pvalues[x])}."
    a.table("results", f"Effect of {name} on each result", [("what", "Result", "text"), ("b", "Effect", "g"), ("se", "SE", "g"), ("d", "In standard deviations", "d2"), ("p", "p alone", "p"), ("rw", "p, all allowed for", "p"), ("holm", "Holm", "p"), ("bh", "False discovery rate", "p"), ("n", "Rows", "n")], rows, "The middle column of p is Romano-Wolf: how often luck gives a result this strong anywhere among those not yet judged. Holm guards the same thing and is stricter. The false discovery rate is the share of a list like this that would be luck.")
    a.chart("forest", "In standard deviations", "forest", rows=[{"label": r["what"], "estimate": r["d"], "lo": r["d"] * (1 - 1.96 / abs(r["t"])) if r["t"] > 0 else r["d"] * (1 + 1.96 / max(abs(r["t"]), 1e-9)), "hi": r["d"] * (1 + 1.96 / abs(r["t"])) if r["t"] > 0 else r["d"] * (1 - 1.96 / max(abs(r["t"]), 1e-9))} for r in rows], ref=0, xlabel=f"For one more {name}")
    a.table("index", "All results as one score", [("what", "", "text"), ("b", "Effect", "d3"), ("se", "SE", "d3"), ("p", "p", "p"), ("n", "Rows", "n")], [{"what": f"Average of {m} results, each in its own spread", "b": whole.params[x], "se": whole.bse[x], "p": whole.pvalues[x], "n": int(use.sum())}], "One test, so nothing needs to be allowed for. It only makes sense if more is better in all of them. Reverse the others on the Data page.")
    corr = Y.corr().abs().to_numpy()
    near = float(np.nanmean(corr[np.triu_indices(m, 1)]))
    a.check("All results are listed", None, f"There are {m} here.", "Name every result you measured, also those that found nothing.")
    a.check("They move together", None, f"On average they are linked by {near:.2f}, which makes this less strict than dividing by {m}.")
    a.fact("held", "Results that hold", len(held), "n")
    a.fact("p", "Smallest p, all allowed for", best["rw"], "p")
    a.fact("b", f"Effect on {best['what']}", best["b"], "g")
    a.limits = ["It allows for the results listed here, not for those tried and left out."]
    cols = [x, *cs]
    a.code = f"""import pandas as pd, statsmodels.api as sm
from statsmodels.stats.multitest import multipletests
d = pd.read_csv("data.csv")
p = []
for y in {ys}:
    q = d.dropna(subset=[y, *{cols}])
    p.append(sm.OLS(q[y], sm.add_constant(q[{cols}])).fit({f'cov_type="cluster", cov_kwds={{"groups": q["{o["unit"]}"].factorize()[0]}}, use_t=True' if o['unit'] else 'cov_type="HC1", use_t=True'}).pvalues["{x}"])
print(p, multipletests(p, method="holm")[1], multipletests(p, method="fdr_bh")[1])"""
    a.sources = ["Romano, J. P., & Wolf, M. (2005). Stepwise multiple testing as formalized data snooping. Econometrica, 73(4), 1237-1282.", "Clarke, D., Romano, J. P., & Wolf, M. (2020). The Romano-Wolf multiple-hypothesis correction in Stata. Stata Journal, 20(4), 812-843.", "Anderson, M. L. (2008). Multiple inference and gender differences in the effects of early intervention. Journal of the American Statistical Association, 103(484), 1481-1495."]
