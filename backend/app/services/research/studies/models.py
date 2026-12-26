"""Ideas joined by arrows: through what, for whom, and whole models."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import NUMERIC, Answer, Cannot, Frame, In, num, p_text, study, sure
from .scales import alpha, fit_table, fit_words, ideas

DRAWS = 5000


def table_of(f: Frame, *cols: str) -> pd.DataFrame:
    d = pd.DataFrame({c: f.number(c) for c in dict.fromkeys(cols)}).dropna()
    if still := [f.label(c) for c in d if d[c].nunique() < 2]:
        raise Cannot(f"{still[0]} has the same value in every row that can be used")
    return d


def boot_solve(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Least squares for every resample at once. `w` has how many times each row was drawn, one resample a row."""
    k = x.shape[1]
    xx = (w @ (x[:, :, None] * x[:, None, :]).reshape(len(x), -1)).reshape(-1, k, k)
    return np.linalg.solve(xx, (w @ (x * y[:, None]))[:, :, None])[:, :, 0]


def draws(n: int, times: int = DRAWS) -> np.ndarray:
    return np.random.default_rng(1).multinomial(n, np.full(n, 1 / n), size=times).astype(float)


def two_sided(b: np.ndarray) -> float:
    return float(min(1.0, 2 * min((b <= 0).mean(), (b >= 0).mean()) + 1 / len(b)))


@study("through", "survey", "Model", "Does it work through something else?", "Mediation with bootstrap", (In("x", "Cause", takes=NUMERIC), In("m", "Goes through", "columns", takes=NUMERIC), In("y", "Result", takes=NUMERIC), In("controls", "Holding constant", "columns", takes=NUMERIC, optional=True)), words="mediation indirect effect process macro model 4 hayes", mistakes=("Asked at the same moment, answers cannot show which came first. Say so", "The steps of Baron and Kenny are out of date. The range of the indirect effect decides"))
def through(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Splits the link between a cause and a result into the part that passes through something in the middle and the part that does not. The same sums as model 4 of the PROCESS macro."""
    import statsmodels.api as sm

    x, y, ms, cs = o["x"], o["y"], o["m"], o["controls"]
    if len({x, y, *ms, *cs}) < 2 + len(ms) + len(cs):
        raise Cannot("Each column can have only one part to play")
    d = table_of(f, x, y, *ms, *cs)
    n = len(d)
    if n < 20 + 5 * len(ms):
        raise Cannot(f"Only {n} rows have every value. At least {20 + 5 * len(ms)} are needed")
    one = np.ones(n)
    xa, xb = np.column_stack([one, d[[x, *cs]]]), np.column_stack([one, d[[x, *ms, *cs]]])
    fa = [sm.OLS(d[m].to_numpy(), xa).fit() for m in ms]
    fb, fc = sm.OLS(d[y].to_numpy(), xb).fit(), sm.OLS(d[y].to_numpy(), xa).fit()
    w = draws(n)
    ba = np.column_stack([boot_solve(xa, d[m].to_numpy(), w)[:, 1] for m in ms])
    bb = boot_solve(xb, d[y].to_numpy(), w)[:, 2 : 2 + len(ms)]
    ind = np.array([fa[i].params[1] * fb.params[2 + i] for i in range(len(ms))])
    both, scale = np.column_stack([ba * bb, (ba * bb).sum(1)]), d[x].std() / d[y].std()
    lx, ly = f.label(x), f.label(y)
    rows = [{"name": f"Through {f.label(m)}", "b": ind[i], "std": ind[i] * scale, "se": both[:, i].std(), "lo": np.quantile(both[:, i], 0.025), "hi": np.quantile(both[:, i], 0.975)} for i, m in enumerate(ms)]
    if len(ms) > 1:
        rows.append({"name": "Through all of them", "b": ind.sum(), "std": ind.sum() * scale, "se": both[:, -1].std(), "lo": np.quantile(both[:, -1], 0.025), "hi": np.quantile(both[:, -1], 0.975)})
    ci, cc = fb.conf_int(), fc.conf_int()
    rows += [{"name": "Not through it (direct)", "b": fb.params[1], "std": fb.params[1] * scale, "se": fb.bse[1], "lo": ci[1][0], "hi": ci[1][1]}, {"name": "All together (total)", "b": fc.params[1], "std": fc.params[1] * scale, "se": fc.bse[1], "lo": cc[1][0], "hi": cc[1][1], "_total": True}]
    a.table("effects", f"From {lx} to {ly}", [("name", "Path", "text"), ("b", "Effect", "d3"), ("std", "Standardised", "d3"), ("se", "SE", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3")], rows, note=f"N = {n}. Ranges of the paths through come from {DRAWS:,} resamples. A range without zero counts as an effect.")
    cols = [*(f"m{i}" for i in range(len(ms))), "y"]
    fits = [*fa, fb]
    terms = [("Constant", lambda q: 0), (lx, lambda q: 1), *((f.label(m), lambda q, i=i: 2 + i if q == len(ms) else None) for i, m in enumerate(ms)), *((f.label(c), lambda q, i=i: (2 if q < len(ms) else 2 + len(ms)) + i) for i, c in enumerate(cs))]
    cell = lambda q, j: None if j is None else {"b": fits[q].params[j], "se": fits[q].bse[j], "p": fits[q].pvalues[j]}  # noqa: E731
    a.table("steps", "The regressions behind it", [("name", "", "text"), *((c, f.label(ms[i]) if i < len(ms) else ly, "coef") for i, c in enumerate(cols))], [{"name": t, **{c: cell(q, at(q)) for q, c in enumerate(cols)}} for t, at in terms] + [{"name": "R²", **{c: {"b": fits[q].rsquared} for q, c in enumerate(cols)}, "_foot": True}], note="Standard errors in brackets. * p < .05, ** p < .01, *** p < .001.", kind="coef")
    a.chart("model", "The model", "model", nodes=[{"id": "x", "label": lx}, *({"id": f"m{i}", "label": f.label(m), "r2": fa[i].rsquared} for i, m in enumerate(ms)), {"id": "y", "label": ly, "r2": fb.rsquared}], edges=[*({"from": "x", "to": f"m{i}", "value": fa[i].params[1], "p": fa[i].pvalues[1]} for i in range(len(ms))), *({"from": f"m{i}", "to": "y", "value": fb.params[2 + i], "p": fb.pvalues[2 + i]} for i in range(len(ms))), {"from": "x", "to": "y", "value": fb.params[1], "p": fb.pvalues[1]}])
    r = rows[len(ms) if len(ms) > 1 else 0]
    real, direct = r["lo"] > 0 or r["hi"] < 0, fb.pvalues[1] < 0.05
    mid = " and ".join(f.label(m) for m in ms)
    a.said = (f"Part of the link from {lx} to {ly} passes through {mid} ({num(r['b'], 3)}, range {num(r['lo'], 3)} to {num(r['hi'], 3)}). " + ("A direct link is left as well." if direct else "No clear direct link is left.")) if real else f"No clear sign that {lx} works through {mid}. The range, {num(r['lo'], 3)} to {num(r['hi'], 3)}, holds zero."
    a.write = f"The indirect effect of {lx} on {ly} through {mid} was {'significant' if real else 'not significant'}, b = {r['b']:.3f}, 95% bootstrap CI [{r['lo']:.3f}, {r['hi']:.3f}] ({DRAWS:,} samples). The direct effect was {'significant' if direct else 'not significant'}, b = {fb.params[1]:.3f}, {p_text(fb.pvalues[1])}."
    a.check("Order in time", None, "This data was collected at one moment, or the tool cannot tell. The sums would look the same with the arrows turned round.", "Explain from theory or from the timing of the questions why the cause comes first")
    a.fact("indirect", "Indirect effect", r["b"], "d3")
    a.fact("direct", "Direct effect", fb.params[1], "d3")
    a.fact("total", "Total effect", fc.params[1], "d3")
    a.limits = ["Something left out that moves both the middle and the result would look like mediation."]
    a.code = f"import statsmodels.formula.api as smf\nto = {{m: smf.ols(m + ' ~ {' + '.join([x, *cs])}', df).fit().params['{x}'] for m in {ms}}}\nfrom_ = smf.ols('{y} ~ {' + '.join([x, *ms, *cs])}', df).fit().params\nprint({{m: to[m] * from_[m] for m in to}}, sum(to[m] * from_[m] for m in to))  # resample the rows for the ranges"
    a.sources = ["Hayes (2022), Introduction to Mediation, Moderation, and Conditional Process Analysis", "Preacher and Hayes (2008)"]


@study("depends", "survey", "Model", "Does the effect depend on something?", "Moderation (interaction)", (In("x", "Cause", takes=NUMERIC), In("w", "It may depend on", takes=NUMERIC), In("y", "Result", takes=NUMERIC), In("controls", "Holding constant", "columns", takes=NUMERIC, optional=True)), words="moderation interaction simple slopes johnson neyman process model 1", mistakes=("Two groups, one significant and one not, do not show that they differ. The interaction does",))
def depends(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Whether the link between a cause and a result is stronger for some people than others, and for whom it is there at all."""
    import statsmodels.api as sm

    x, w, y, cs = o["x"], o["w"], o["y"], o["controls"]
    if len({x, w, y, *cs}) < 3 + len(cs):
        raise Cannot("Each column can have only one part to play")
    d = table_of(f, x, w, y, *cs)
    yes = f.kind(w) == "yesno"
    xc, wc = d[x] - d[x].mean(), d[w] if yes else d[w] - d[w].mean()
    X = np.column_stack([np.ones(len(d)), xc, wc, xc * wc, *(d[c] - d[c].mean() for c in cs)])
    fit, flat = sm.OLS(d[y].to_numpy(), X).fit(cov_type="HC3", use_t=True), sm.OLS(d[y].to_numpy(), np.delete(X, 3, 1)).fit()
    lx, lw, ly = f.label(x), f.label(w), f.label(y)
    names = ["Constant", lx, lw, f"{lx} × {lw}", *map(f.label, cs)]
    a.table("model", f"Explaining {ly}", [("name", "", "text"), ("b", "B", "d3"), ("se", "SE", "d3"), ("t", "t", "d2"), ("p", "Sig.", "p")], [{"name": q, "b": fit.params[i], "se": fit.bse[i], "t": fit.tvalues[i], "p": fit.pvalues[i]} for i, q in enumerate(names)], note=f"{lx}{'' if yes else f' and {lw}'} measured from the average. Errors allow for unequal spread (HC3). N = {len(d)}, R² = {fit.rsquared:.3f}, of which the interaction adds {fit.rsquared - flat.rsquared:.3f}.")
    V, at = np.asarray(fit.cov_params()), [(f.words(w).get("0", "0"), 0.0), (f.words(w).get("1", "1"), 1.0)] if yes else [("Low (1 SD below)", -d[w].std()), ("Average", 0.0), ("High (1 SD above)", d[w].std())]
    crit = stats.t.ppf(0.975, fit.df_resid)
    slope = lambda v: (fit.params[1] + fit.params[3] * v, np.sqrt(V[1, 1] + 2 * v * V[1, 3] + v * v * V[3, 3]))  # noqa: E731
    rows = []
    for name, v in at:
        b, se = slope(v)
        rows.append({"name": name, "b": b, "se": se, "lo": b - crit * se, "hi": b + crit * se, "p": 2 * stats.t.sf(abs(b / se), fit.df_resid)})
    a.table("slopes", f"Effect of {lx} at each level of {lw}", [("name", lw, "text"), ("b", "Effect", "d3"), ("se", "SE", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3"), ("p", "Sig.", "p")], rows)
    ends = np.quantile(xc, [0.05, 0.95])
    a.chart("lines", f"{ly} by {lx}", "xy", points=[], lines=[{"label": f"{lw}: {name}", "points": [{"x": float(e + d[x].mean()), "y": float(fit.params[0] + fit.params[1] * e + fit.params[2] * v + fit.params[3] * e * v)} for e in ends]} for name, v in at], xlabel=lx, ylabel=ly)
    if not yes:
        qa, qb, qc = fit.params[3] ** 2 - crit**2 * V[3, 3], 2 * (fit.params[1] * fit.params[3] - crit**2 * V[1, 3]), fit.params[1] ** 2 - crit**2 * V[1, 1]
        roots = sorted(r.real + d[w].mean() for r in np.roots([qa, qb, qc]) if abs(r.imag) < 1e-9)
        roots = [r for r in roots if d[w].min() < r < d[w].max()]
        if roots:
            a.check("Where it holds", None, f"The effect of {lx} changes between clear and not clear at {lw} = {' and '.join(num(r) for r in roots)} ({' and '.join(f'{(d[w] < r).mean():.0%}' for r in roots)} of people are below).")
    p = fit.pvalues[3]
    a.said = (f"The effect of {lx} on {ly} gets {'stronger' if fit.params[3] * fit.params[1] > 0 else 'weaker, or turns round,'} as {lw} goes up." if p < 0.05 else f"No clear sign that the effect of {lx} depends on {lw}.") + f" {sure(p)}"
    a.write = f"The interaction of {lx} and {lw} was {'significant' if p < 0.05 else 'not significant'}, b = {fit.params[3]:.3f}, t({fit.df_resid:.0f}) = {fit.tvalues[3]:.2f}, {p_text(p)}, ΔR² = {fit.rsquared - flat.rsquared:.3f}. By level of {lw}: " + "; ".join(f"{r['name']}, b = {r['b']:.3f}, {p_text(r['p'])}" for r in rows) + "."
    a.check("Could it be seen?", len(d) >= 400, f"Interactions are small and need many people. There are {len(d)}.", "" if len(d) >= 400 else "If nothing was found, it is not proof that there is none")
    a.fact("interaction", "Interaction", fit.params[3], "d3")
    a.fact("p", "Its p-value", p, "p")
    a.code = f"import statsmodels.formula.api as smf\nsmf.ols('{y} ~ {x} * {w}{''.join(' + ' + c for c in cs)}', df).fit(cov_type='HC3').summary()"


# --- whole models ---------------------------------------------------------------


def arrows(text: str, names: list[str]) -> list[tuple[str, str]]:
    """`Loyalty <- Trust, Price` and `Trust -> Loyalty`, one line each."""
    out = []
    for line in filter(str.strip, str(text or "").replace(";", "\n").splitlines()):
        if "->" in line:
            left, right = line.split("->", 1)
        elif "<-" in line or "~" in line:
            right, left = re.split(r"<-|~", line, maxsplit=1)
        else:
            raise Cannot(f"\"{line.strip()}\" has no arrow. Write it as Loyalty <- Trust, Price")
        for x in left.replace("+", ",").split(","):
            for y in right.split(","):
                out.append((x.strip(), y.strip()))
    if not out:
        raise Cannot("Draw at least one arrow")
    if unknown := [q for e in out for q in e if q not in names]:
        raise Cannot(f"{unknown[0]} is not one of the ideas: {', '.join(names)}")
    done, left = [], list(names)
    while left:
        ready = [q for q in left if all(x in done for x, y in out if y == q)]
        if not ready:
            raise Cannot("The arrows go round in a circle")
        done += ready
        left = [q for q in left if q not in ready]
    return list(dict.fromkeys(out))


def chains(paths: list[tuple[str, str]]) -> list[list[str]]:
    """Every way of two arrows or more, up to four."""
    out, now = [], [list(p) for p in paths]
    for _ in range(3):
        now = [[*c, y] for c in now for x, y in paths if x == c[-1]]
        out += now
    return out


MODEL = (In("model", "Ideas and their questions", "text", help="One idea on each line: Trust = q1, q2, q3"), In("paths", "Arrows", "text", help="One result on each line: Loyalty <- Trust, Price"))


@study("whole_model", "survey", "Model", "Does my whole model hold?", "Structural equation model, covariance based", MODEL, words="sem cb-sem amos lavaan path analysis structural latent", mistakes=("Look at the measurement model first. Arrows between ideas that are badly measured mean nothing",))
def whole_model(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Ideas measured by questions, with arrows between them, tested all at once against the answers. The kind AMOS does. Right when a theory is being tested and the ideas are shown by their questions."""
    import semopy

    m = ideas(o["model"], f)
    names = list(m)
    paths = arrows(o["paths"], names)
    cols = sum(m.values(), [])
    d = table_of(f, *cols)
    n = len(d)
    if n < max(100, 5 * len(cols)):
        raise Cannot(f"Only {n} people answered everything. This kind of model needs at least {max(100, 5 * len(cols))}. The PLS model below needs fewer")
    safe = {q: f"L{i}" for i, q in enumerate(names)}
    back = {v: k for k, v in safe.items()}
    lines = [f"{safe[q]} =~ {' + '.join(c)}" for q, c in m.items()] + [f"{safe[y]} ~ {' + '.join(safe[x] for x, z in paths if z == y)}" for y in dict.fromkeys(y for _, y in paths)]
    sem = semopy.Model("\n".join(lines))
    try:
        sem.fit(d)
        got = sem.inspect(std_est=True)
    except Exception as e:
        raise Cannot("The model could not be fitted. Look at the measurement model first, and leave out weak questions") from e
    reg = got[(got["op"] == "~") & got["lval"].isin(back) & got["rval"].isin(back)]
    load = got[(got["op"] == "~") & ~got["lval"].isin(back)]
    est = {(back[r["rval"]], back[r["lval"]]): r for _, r in reg.iterrows()}
    fl = lambda v: float(v) if v not in ("-", None) else np.nan  # noqa: E731
    r2 = {}
    for y in dict.fromkeys(y for _, y in paths):
        v = got[(got["op"] == "~~") & (got["lval"] == safe[y]) & (got["rval"] == safe[y])]["Est. Std"]
        r2[y] = 1 - float(v.iloc[0]) if len(v) else np.nan
    a.table("paths", "Arrows", [("name", "", "text"), ("std", "Standardised", "d3"), ("b", "Estimate", "d3"), ("se", "SE", "d3"), ("z", "z", "d2"), ("p", "Sig.", "p"), ("ok", "Supported", "tick")], [{"name": f"{x} → {y}", "std": fl(e["Est. Std"]), "b": fl(e["Estimate"]), "se": fl(e["Std. Err"]), "z": fl(e["z-value"]), "p": fl(e["p-value"]), "ok": fl(e["p-value"]) < 0.05} for (x, y) in paths for e in (est[x, y],)], note="Share explained: " + ", ".join(f"{q} {v:.1%}" for q, v in r2.items()) + f". Maximum likelihood, N = {n}.")
    st = semopy.calc_stats(sem).iloc[0]
    s = d.corr().to_numpy()
    sig = sem.calc_sigma()[0]
    order = sem.vars["observed"]
    sg = pd.DataFrame(sig / np.sqrt(np.outer(np.diag(sig), np.diag(sig))), order, order).loc[cols, cols].to_numpy()
    srmr = float(np.sqrt(((s - sg)[np.tril_indices(len(cols))] ** 2).mean()))
    w = fit_words(float(st["chi2"]), int(st["DoF"]), -n * np.linalg.slogdet(s)[1], len(cols) * (len(cols) - 1) // 2, n, srmr)
    good = fit_table(a, w)
    rng = np.random.default_rng(1)
    via = []
    for c in chains(paths):
        e = [est[p] for p in zip(c, c[1:], strict=False)]
        b, sd = np.prod([rng.normal(fl(q["Estimate"]), fl(q["Std. Err"]), 20000) for q in e], axis=0), np.prod([fl(q["Est. Std"]) for q in e])
        via.append({"name": " → ".join(c), "std": sd, "b": np.prod([fl(q["Estimate"]) for q in e]), "lo": np.quantile(b, 0.025), "hi": np.quantile(b, 0.975), "ok": bool(np.quantile(b, 0.025) > 0 or np.quantile(b, 0.975) < 0)})
    if via:
        a.table("indirect", "Ways through", [("name", "", "text"), ("std", "Standardised", "d3"), ("b", "Estimate", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3"), ("ok", "Supported", "tick")], via, note="Ranges by simulation from the estimates and their errors (Monte Carlo).")
    a.table("loadings", "Questions and their ideas", [("idea", "Idea", "text"), ("name", "Question", "text"), ("std", "Loading", "d2")], [{"idea": back[r["rval"]], "name": f.label(r["lval"]), "std": fl(r["Est. Std"])} for _, r in load.iterrows() if r["rval"] in back])
    a.chart("model", "The model", "model", nodes=[{"id": q, "label": q, **({"r2": r2[q]} if q in r2 else {})} for q in names], edges=[{"from": x, "to": y, "value": fl(est[x, y]["Est. Std"]), "p": fl(est[x, y]["p-value"])} for x, y in paths])
    yes = [p for p in paths if fl(est[p]["p-value"]) < 0.05]
    a.said = f"{len(yes)} of {len(paths)} arrows hold" + (f". The strongest is from {(s1 := max(yes, key=lambda p: abs(fl(est[p]['Est. Std']))))[0]} to {s1[1]} ({fl(est[s1]['Est. Std']):.2f})." if yes else ".") + (" The model fits the answers." if good else " The model does not fit the answers well, so read the arrows with care.")
    a.write = f"The structural model showed {'an acceptable' if good else 'a poor'} fit, χ²({w['df']}) = {w['chi']:.2f}, CFI = {w['cfi']:.3f}, TLI = {w['tli']:.3f}, RMSEA = {w['rmsea']:.3f}, SRMR = {srmr:.3f}. " + "; ".join(f"{x} on {y}: β = {fl(est[x, y]['Est. Std']):.2f}, {p_text(fl(est[x, y]['p-value']))}" for x, y in paths) + "."
    a.limits = ["Arrows come from you, not from the data. The same answers would fit other arrows as well.", "Use the PLS version to predict or when an idea is made up of its parts. The two can give different numbers, so choose before you look."]
    a.code = "import semopy\nm = semopy.Model('''\n" + "\n".join(lines) + "\n''')\nm.fit(df)\nm.inspect(std_est=True)\n# " + ", ".join(f"{v} is {k}" for k, v in safe.items())


def pls(r: np.ndarray, which: np.ndarray, into: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """PLS path model from a correlation matrix, reflective ideas, path weighting. `into[i, j]` is 1 for an arrow from i to j. Gives weights, links between ideas, loadings and paths."""
    p, k = len(r), len(into)
    W = np.zeros((p, k))
    W[np.arange(p), which] = 1
    W /= np.sqrt(np.einsum("ij,ik,kj->j", W, r, W))
    link = into + into.T > 0
    for _ in range(300):
        c = W.T @ r @ W
        inner = np.where(link, c, 0.0)
        for j in range(k):
            pre = np.flatnonzero(into[:, j])
            if len(pre):
                inner[pre, j] = np.linalg.solve(c[np.ix_(pre, pre)], c[pre, j])
        new = np.zeros_like(W)
        cov = r @ W @ inner
        new[np.arange(p), which] = cov[np.arange(p), which]
        new /= np.sqrt(np.maximum(np.einsum("ij,ik,kj->j", new, r, new), 1e-12))
        if np.abs(np.abs(new) - np.abs(W)).max() < 1e-7:
            W = new
            break
        W = new
    load = (r @ W)[np.arange(p), which]
    turn = np.array([np.sign(load[which == j].sum()) or 1 for j in range(k)])
    W, load = W * turn, load * turn[which]
    c = W.T @ r @ W
    path = np.zeros((k, k))
    for j in range(k):
        pre = np.flatnonzero(into[:, j])
        if len(pre):
            path[pre, j] = np.linalg.solve(c[np.ix_(pre, pre)], c[pre, j])
    return W, c, load, path


@study("predictive_model", "survey", "Model", "Does my model hold, with fewer people or to predict?", "PLS structural model", (*MODEL, In("times", "Resamples", "number", 2000, lo=200, hi=10000, step=100, more=True)), words="pls-sem smartpls partial least squares path model", mistakes=("PLS is not a cure for a small or badly chosen sample", "The first question of an idea is not special here, unlike in AMOS"))
def predictive_model(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """The kind SmartPLS does. It builds a score for each idea so that the results are explained as well as can be. Right for prediction and for ideas made up of their parts."""
    m = ideas(o["model"], f)
    names = list(m)
    paths = arrows(o["paths"], names)
    if alone := [q for q in names if not any(q in p for p in paths)]:
        raise Cannot(f"{alone[0]} has no arrow. Draw one or leave it out")
    cols = sum(m.values(), [])
    d = table_of(f, *cols)
    n, k = len(d), len(names)
    if n < 30:
        raise Cannot(f"Only {n} people answered everything. At least 30 are needed, and usually over 100")
    which, into = np.repeat(np.arange(k), [len(v) for v in m.values()]), np.zeros((k, k))
    for x, y in paths:
        into[names.index(x), names.index(y)] = 1
    z = ((d - d.mean()) / d.std(ddof=0)).to_numpy()
    W, c, load, path = pls(z.T @ z / n, which, into)
    times = int(o["times"])
    rng, bp, bl, bv = np.random.default_rng(1), np.zeros((times, len(paths))), np.zeros((times, len(cols))), []
    at = [(names.index(x), names.index(y)) for x, y in paths]
    ways = chains(paths)
    for b in range(times):
        s = z[rng.integers(0, n, n)]
        sd = s.std(0)
        if (sd == 0).any():
            bp[b], bl[b] = np.nan, np.nan
            bv.append([np.nan] * len(ways))
            continue
        _, _, lb, pb = pls(np.corrcoef(s, rowvar=False), which, into)
        bp[b], bl[b] = [pb[i, j] for i, j in at], lb
        bv.append([np.prod([pb[names.index(u), names.index(v)] for u, v in zip(w, w[1:], strict=False)]) for w in ways])
    ends = [j for j in range(k) if into[:, j].any()]
    r2 = {j: float(path[:, j] @ c[:, j]) for j in ends}
    f2 = {}
    for i, j in at:
        pre = [q for q in np.flatnonzero(into[:, j]) if q != i]
        less = float(np.linalg.solve(c[np.ix_(pre, pre)], c[pre, j]) @ c[pre, j]) if pre else 0.0
        f2[i, j] = (r2[j] - less) / (1 - r2[j])
    rows = [{"name": f"{x} → {y}", "b": path[i, j], "se": np.nanstd(bp[:, q], ddof=1), "t": abs(path[i, j]) / np.nanstd(bp[:, q], ddof=1), "p": 2 * stats.t.sf(abs(path[i, j]) / np.nanstd(bp[:, q], ddof=1), times - 1), "lo": np.nanquantile(bp[:, q], 0.025), "hi": np.nanquantile(bp[:, q], 0.975), "f2": f2[i, j]} for q, ((x, y), (i, j)) in enumerate(zip(paths, at, strict=True))]
    for r in rows:
        r["ok"] = r["p"] < 0.05
    a.table("paths", "Arrows", [("name", "", "text"), ("b", "Path", "d3"), ("t", "t", "d2"), ("p", "Sig.", "p"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3"), ("f2", "f²", "d3"), ("ok", "Supported", "tick")], rows, note=f"{times:,} resamples, N = {n}. f² of 0.02 is small, 0.15 medium, 0.35 large.")
    cr = [load[which == j].sum() ** 2 / (load[which == j].sum() ** 2 + (1 - load[which == j] ** 2).sum()) for j in range(k)]
    ave, vif = [float((load[which == j] ** 2).mean()) for j in range(k)], {}
    for j in ends:
        pre = np.flatnonzero(into[:, j])
        vif[j] = float(np.diag(np.linalg.inv(c[np.ix_(pre, pre)])).max()) if len(pre) > 1 else 1.0
    q2 = unseen(z, which, into, ends)
    a.table("results", "How much is explained", [("name", "", "text"), ("r2", "R²", "d3"), ("adj", "Adjusted", "d3"), ("q2", "On unseen people", "d3"), ("vif", "Largest VIF", "d2")], [{"name": names[j], "r2": r2[j], "adj": 1 - (1 - r2[j]) * (n - 1) / (n - into[:, j].sum() - 1), "q2": q2[j], "vif": vif[j]} for j in ends], note="On unseen people: share explained for tenths of the sample left out of the fit. Above 0 it predicts better than the average.")
    if ways:
        v = np.array(bv)
        a.table("indirect", "Ways through", [("name", "", "text"), ("b", "Effect", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3"), ("ok", "Supported", "tick")], [{"name": " → ".join(w), "b": np.prod([path[names.index(u), names.index(q)] for u, q in zip(w, w[1:], strict=False)]), "lo": (lo := np.nanquantile(v[:, i], 0.025)), "hi": (hi := np.nanquantile(v[:, i], 0.975)), "ok": bool(lo > 0 or hi < 0)} for i, w in enumerate(ways)])
    a.table("measures", "Questions and their ideas", [("idea", "Idea", "text"), ("name", "Question", "text"), ("load", "Loading", "d2"), ("t", "t", "d1"), ("alpha", "Alpha", "d2"), ("cr", "Composite reliability", "d2"), ("ave", "AVE", "d2")], [{"idea": names[j] if i == 0 or which[i - 1] != j else "", "name": f.label(cols[i]), "load": load[i], "t": abs(load[i]) / s if (s := np.nanstd(bl[:, i], ddof=1)) > 1e-9 else None, **({"alpha": alpha(z[:, which == j]) if (which == j).sum() > 1 else None, "cr": cr[j], "ave": ave[j]} if i == 0 or which[i - 1] != j else {})} for i, j in enumerate(which)])
    a.chart("model", "The model", "model", nodes=[{"id": q, "label": q, **({"r2": r2[j]} if j in r2 else {})} for j, q in enumerate(names)], edges=[{"from": x, "to": y, "value": r["b"], "p": r["p"]} for (x, y), r in zip(paths, rows, strict=True)])
    yes = [r for r in rows if r["ok"]]
    a.said = f"{len(yes)} of {len(paths)} arrows hold" + (f", the strongest is {max(yes, key=lambda r: abs(r['b']))['name']} ({max(yes, key=lambda r: abs(r['b']))['b']:.2f})" if yes else "") + ". " + " ".join(f"The model explains {r2[j]:.0%} of {names[j]}{'' if q2[j] > 0 else ', but does not predict people it has not seen'}." for j in ends[:3])
    a.write = "; ".join(f"{r['name']}: β = {r['b']:.3f}, t = {r['t']:.2f}, {p_text(r['p'])}" for r in rows) + ". " + ", ".join(f"R² for {names[j]} was {r2[j]:.3f}" for j in ends) + f". Significance was assessed with {times:,} bootstrap samples."
    weak = [f.label(cols[i]) for i in range(len(cols)) if load[i] < 0.6 and (which == which[i]).sum() > 1]
    a.check("Questions carry their ideas", not weak, f"Loading below 0.60: {', '.join(weak[:4])}." if weak else "Every loading is 0.60 or more.", "Leave the weakest out if the idea keeps its meaning" if weak else "")
    bad = [names[j] for j in range(k) if ave[j] < 0.5]
    a.check("Questions agree inside each idea", not bad, f"AVE is below 0.50 for {', '.join(bad)}." if bad else "AVE is 0.50 or more for every idea.")
    a.check("Causes are not copies of each other", max(vif.values()) < 5, f"Largest VIF is {max(vif.values()):.2f}.", "" if max(vif.values()) < 5 else "Two causes say the same. Join them")
    a.limits = ["The scores hold measurement error, so arrows come out a little too weak and loadings a little too strong.", "There is no agreed test of fit for PLS. Do not report one as if there were."]
    a.sources = ["Hair, Risher, Sarstedt and Ringle (2019)", "Wold (1982)"]
    a.code = "# R: library(seminr); estimate_pls(data, measurement_model, structural_model)"


def unseen(z: np.ndarray, which: np.ndarray, into: np.ndarray, ends: list[int]) -> dict[int, float]:
    """The share of each result explained for people left out, a tenth at a time."""
    fold = np.random.default_rng(2).permutation(len(z)) % 10
    err, base = dict.fromkeys(ends, 0.0), dict.fromkeys(ends, 0.0)
    for h in range(10):
        tr, te = z[fold != h], z[fold == h]
        mu, sd = tr.mean(0), tr.std(0)
        if (sd == 0).any():
            continue
        s = (tr - mu) / sd
        W, _, _, path = pls(s.T @ s / len(s), which, into)
        t = (te - mu) / sd @ W
        for j in ends:
            err[j] += ((t[:, j] - t @ path[:, j]) ** 2).sum()
            base[j] += (t[:, j] ** 2).sum()
    return {j: 1 - err[j] / base[j] if base[j] else 0.0 for j in ends}


@study("kinds", "survey", "Model", "Are there different kinds of people here?", "Cluster analysis (k-means)", (In("cols", "What to group them by", "columns", takes=NUMERIC), In("k", "How many kinds", "number", 0, lo=0, hi=10, step=1, help="0 lets the data decide")), words="cluster segmentation k-means segments", mistakes=("It always finds groups, even in noise. Look at how clear they are",))
def kinds(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Puts people who answered alike into groups, for market segments and the like."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    d = table_of(f, *o["cols"])
    if len(d) < 20 or d.shape[1] < 2:
        raise Cannot("Choose at least two columns with 20 people who answered all of them")
    z = ((d - d.mean()) / d.std()).to_numpy()
    fits = {k: KMeans(k, n_init=10, random_state=0).fit(z) for k in ([int(o["k"])] if o["k"] >= 2 else range(2, min(8, len(d) // 5) + 1))}
    clear = {k: silhouette_score(z, m.labels_, sample_size=min(len(z), 3000), random_state=0) for k, m in fits.items()}
    k = max(clear, key=clear.get)
    lab = pd.Series(fits[k].labels_)
    order = lab.value_counts().index
    lab = lab.map({v: i for i, v in enumerate(order)}).to_numpy()
    means = pd.DataFrame(z, columns=list(d)).groupby(lab).mean()
    a.table("kinds", "The groups", [("name", "", "text"), *((f"k{i}", f"Kind {i + 1}", "d2") for i in range(k))], [{"name": f.label(c), **{f"k{i}": d[c].to_numpy()[lab == i].mean() for i in range(k)}} for c in d] + [{"name": "People", **{f"k{i}": int((lab == i).sum()) for i in range(k)}, "_total": True, "_as": "n"}])
    a.chart("kinds", "How each kind differs from the average", "heat", rows=[f.label(c) for c in d], cols=[f"Kind {i + 1}" for i in range(k)], values=means.T.to_numpy().tolist(), centered=True, **{"as": "d2"})
    s = clear[k]
    word = "clear" if s > 0.5 else "loose" if s > 0.25 else "hardly there"
    top = [means.columns[int(means.loc[i].abs().argmax())] for i in range(k)]
    a.said = f"{k} kinds of people, and the split is {word} (silhouette {s:.2f}). " + " ".join(f"Kind {i + 1} ({(lab == i).mean():.0%}) is {'high' if means.loc[i, top[i]] > 0 else 'low'} on {f.label(top[i])}." for i in range(min(k, 4)))
    a.write = f"K-means clustering on standardised scores gave {k} clusters (average silhouette = {s:.2f}) of " + ", ".join(str(int((lab == i).sum())) for i in range(k)) + " respondents."
    a.check("Are the groups real?", s > 0.25, f"Silhouette is {s:.2f}. Above 0.50 is clear, below 0.25 may be nothing.", "" if s > 0.25 else "Do not name these groups. The people differ by degree, not by kind")
    a.fact("k", "Kinds", k, "n")
    a.limits = ["Differences between the groups on the columns used to make them prove nothing. Compare them on something else."]
    a.code = f"from sklearn.cluster import KMeans\nz = df[{o['cols']}].dropna().apply(lambda s: (s - s.mean()) / s.std())\nKMeans({k}, n_init=10, random_state=0).fit(z).labels_"
