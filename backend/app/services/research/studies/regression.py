"""Is X related to Y: regressions, with the error bars that suit the data and the reason said."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import GROUPS, NUMERIC, Answer, Cannot, Frame, In, hand, num, p_text, study

STARS = "* p < .05, ** p < .01, *** p < .001."
ERRORS = {"auto": "Chosen from the data", "plain": "Plain (as SPSS prints them)", "robust": "Allow unequal spread (robust)", "cluster": "Allow rows of one unit to be alike (clustered)", "two": "Clustered by unit and by date", "hac": "Allow memory over time (Newey-West)", "dk": "Allow memory and links between units (Driscoll-Kraay)"}
WHAT = In("y", "What to explain", takes=NUMERIC)
WHY = In("x", "What may explain it", "columns", takes=(*NUMERIC, "group"))
HOLD = In("controls", "Holding constant", "columns", takes=(*NUMERIC, "group"), optional=True)
UNIT = In("unit", "Unit, if rows repeat it", optional=True, help="Firm, person, state")
TIME = In("time", "Date or year", takes=("date", "number", "scale", "group"), optional=True)


def design(f: Frame, cols: list[str]) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    """Numbers as they are and groups as yes or no columns against the first group. Names of the terms, and the group each is measured from."""
    out, names, base = {}, {}, {}
    for c in cols:
        if f.kind(c) == "group" or (f.kind(c) == "yesno" and not pd.api.types.is_numeric_dtype(f.df[c])):
            g, order = f.groups(c), list(dict.fromkeys(f.words(c).get(k, k) for k in f.levels(c)))
            if len(order) > 60:
                raise Cannot(f"{f.label(c)} has {len(order)} groups. Use it as a fixed effect instead")
            base[c] = order[0]
            for i, k in enumerate(order[1:]):
                key = f"{c}__{i}"
                out[key], names[key] = (g == k).astype(float).where(g.notna()), f"{f.label(c)}: {k}"
        else:
            out[c], names[c] = f.number(c), f.label(c)
    return pd.DataFrame(out, index=f.df.index), names, base


def choose(f: Frame, d: pd.DataFrame, asked: str, unit: str | None, time: str | None) -> tuple[str, str]:
    """The error bars for this data and the reason. What the data cannot support is refused."""
    units, dates = d["_u"].nunique() if unit else 0, d["_t"].nunique() if time else 0
    if asked in ("cluster", "two") and not unit:
        raise Cannot("Clustered errors need the column that names the unit")
    if asked in ("two", "hac", "dk") and not time:
        raise Cannot("These errors need the column with the date")
    if asked == "hac" and unit and units > 1:
        raise Cannot("Newey-West is for one series. With several units use Driscoll-Kraay, or clustered errors")
    if asked != "auto":
        return asked, ERRORS[asked].split(" (")[0].lower() + ", as you chose"
    if unit and units < len(d):
        if units >= 20:
            return "cluster", f"clustered by {f.label(unit)}, because its {units} units appear more than once and their rows are alike"
        return ("dk", f"Driscoll-Kraay, because there are only {units} units but {dates} dates") if dates >= 30 else ("cluster", f"clustered by {f.label(unit)}, but {units} units are too few to trust them")
    if time and dates == len(d):
        return "hac", "Newey-West, because this is one series and errors have memory"
    return "robust", "robust to unequal spread, the safe choice when rows are separate"


def fit(d: pd.DataFrame, y: str, x: list[str], how: str, fe: list[str], weight: str | None = None) -> Any:
    """One regression. Plain and fixed effects by pyfixest."""
    import pyfixest as pf

    kinds: dict[str, Any] = {"plain": "iid", "robust": "HC1" if fe or len(d) > 250 else "HC3", "cluster": {"CRV1": "_u"}, "two": {"CRV1": "_u + _t"}, "hac": "NW", "dk": "DK"}
    more: dict[str, Any] = {}
    if how in ("hac", "dk"):
        d = d.assign(_step=d["_t"].rank(method="dense").astype(int), _one=pd.factorize(d["_u"])[0] if "_u" in d else 1)
        more["vcov_kwargs"] = {"time_id": "_step", "lag": int(np.floor(4 * (d["_step"].max() / 100) ** (2 / 9))) or 1, **({"panel_id": "_one"} if how == "dk" else {})}
    if weight:
        more["weights"] = weight
    return pf.feols(f"{y} ~ {' + '.join(x)}{' | ' + ' + '.join(fe) if fe else ''}", d, vcov=kinds[how], **more)


@study("regression", "regression", "Explain a number", "Is X related to Y?", "Linear regression", (
    WHAT, WHY, HOLD,
    In("fe", "Compare only within the same", "columns", optional=True, help="Fixed effects, such as firm and year"),
    UNIT, TIME,
    In("errors", "Error bars", "choice", "auto", tuple(ERRORS.items()), more=True),
    In("steps", "Show how it changes column by column", "flag", True, more=True),
    In("log", "Explain the logarithm", "flag", False, more=True),
    In("weight", "Weight rows by", takes=("number",), optional=True, more=True),
), words="ols multiple linear regression fixed effects panel reghdfe areg reg beta coefficient", mistakes=("Do not hold constant something that is itself a result of X", "A small p-value is not a large effect. Read the size"))
def regression(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """How much Y goes up with X when other things are held the same. Fixed effects compare each unit only with itself. The error bars are chosen from the data."""
    y, xs, cs, fe = o["y"], o["x"], [c for c in o["controls"] if c not in o["x"]], o["fe"]
    if y in xs or y in cs:
        raise Cannot(f"{f.label(y)} cannot explain itself")
    X, names, base = design(f, [*xs, *cs])
    Y = f.number(y)
    if o["log"]:
        if (Y <= 0).any():
            raise Cannot(f"{f.label(y)} is zero or below in {int((Y <= 0).sum())} rows, which has no logarithm")
        Y = np.log(Y)
    d = X.assign(_y=Y)
    if o["unit"]:
        d["_u"] = f.df[o["unit"]].astype(str).where(f.df[o["unit"]].notna())
    if o["time"]:
        d["_t"] = f.df[o["time"]] if f.kind(o["time"]) != "group" else f.df[o["time"]].astype(str)
    for i, c in enumerate(fe):
        d[f"_f{i}"] = f.df[c].astype(str).where(f.df[c].notna())
    if o["weight"]:
        d["_w"] = f.number(o["weight"]).where(lambda s: s > 0)
    lost = len(d)
    d = d.dropna().reset_index(drop=True)
    lost -= len(d)
    main = [k for k in X if k.split("__")[0] in xs]
    hold = [k for k in X if k not in main]
    if len(d) < len(X.columns) + 3:
        raise Cannot(f"Only {len(d)} rows have every value, too few for {len(X.columns)} explanations")
    for k in X:
        if d[k].nunique() < 2:
            raise Cannot(f"{names[k]} has the same value in every row that can be used")
    how, why = choose(f, d, o["errors"], o["unit"], o["time"])
    fs = [f"_f{i}" for i in range(len(fe))]
    plans = [("", main, [])]
    if o["steps"]:
        plans += [("", [*main, *hold], [])] if hold else []
        plans += [("", [*main, *hold], fs[: i + 1]) for i in range(len(fs))]
    else:
        plans = [("", [*main, *hold], fs)]
    fits, still = [], []
    for _, x, e in plans:
        try:
            m = fit(d, "_y", x, how, e, "_w" if o["weight"] else None)
        except ValueError as err:
            if "collinear" not in str(err):
                raise
            m = None
        gone = [k for k in x if m is None or k not in m.coef().index]
        if gone and e:
            if stuck := [k for k in gone if k in main]:
                lab = [f.label(c) for c, q in zip(fe, fs, strict=True) if q in e]
                raise Cannot(f"{names[stuck[0]]} never changes within {' and '.join(lab)}, so comparing within {'it' if len(lab) == 1 else 'them'} leaves nothing. Take that comparison out, or use a column that changes")
            still, x = gone, [k for k in x if k not in gone]
        elif gone:
            raise Cannot(f"{names[gone[0]]} says the same as other columns, so its effect cannot be told apart. Leave one out")
        fits.append((m, x, e))
    m, x, e = fits[-1]
    hold = [k for k in hold if k not in still]
    co, se, pv, tv, ci = m.coef(), m.se(), m.pvalue(), m.tstat(), m.confint()
    cols = [(f"m{i}", f"({i + 1})", "coef") for i in range(len(fits))]
    got = [(q.coef(), q.se(), q.pvalue(), q.tstat()) for q, *_ in fits]
    rows = [{"name": names[k], **{f"m{i}": {"b": g[0][k], "se": g[1][k], "p": g[2][k], "t": g[3][k]} for i, g in enumerate(got) if k in g[0]}} for k in [*main, *hold, *still]]
    if not all(e for *_, e in fits):
        rows.append({"name": "Constant", **{f"m{i}": {"b": g[0]["Intercept"], "se": g[1]["Intercept"], "p": g[2]["Intercept"], "t": g[3]["Intercept"]} for i, g in enumerate(got) if "Intercept" in g[0]}})
    rows += [{"name": f"{f.label(c)} fixed effects", **{f"m{i}": "Yes" if f"_f{j}" in e else "No" for i, (*_, e) in enumerate(fits)}, "_foot": True} for j, c in enumerate(fe)]
    rows += [{"name": "Rows", **{f"m{i}": f"{q._N:,}" for i, (q, *_) in enumerate(fits)}, "_foot": True}, {"name": "R²", **{f"m{i}": num(q._r2, 3) for i, (q, *_) in enumerate(fits)}, "_foot": True}]
    if fe:
        rows.append({"name": "R² within", **{f"m{i}": num(q._r2_within, 3) if e else "" for i, (q, _, e) in enumerate(fits)}, "_foot": True})
    if still:
        a.check("Everything held constant can be", None, f"{', '.join(names[k] for k in still[:4])} never {'changes' if len(still) == 1 else 'change'} within the compared groups, so {'it is' if len(still) == 1 else 'they are'} already held constant and {'drops' if len(still) == 1 else 'drop'} out.")
    what = f"the logarithm of {f.label(y)}" if o["log"] else f.label(y)
    a.table("regression", f"Explaining {what}", [("name", "", "text"), *cols], rows, kind="coef", note=f"Standard errors in brackets, {why}. {STARS}" + (f" Groups are measured from {', '.join(f'{f.label(c)}: {b}' for c, b in base.items())}." if base else "") + (f" {lost} rows with something missing are left out." if lost else ""))
    sdy = d["_y"].std()
    a.table("size", "How large", [("name", "", "text"), ("b", "Effect", "g"), ("lo", "95% low", "g"), ("hi", "95% high", "g"), ("beta", "Standardised", "d3"), ("t", "t", "d2"), ("p", "Sig.", "p"), ("vif", "VIF", "d2")], [{"name": names[k], "b": co[k], "lo": ci.loc[k].iloc[0], "hi": ci.loc[k].iloc[1], "beta": co[k] * d[k].std() / sdy, "t": tv[k], "p": pv[k], "vif": v} for k, v in zip([*main, *hold], vifs(d[[*main, *hold]]), strict=True)], note="From the last column. Standardised: how many standard deviations Y moves for one of X.")
    a.chart("effects", "Each effect with its range", "forest", rows=[{"label": names[k], "estimate": co[k] * d[k].std() / sdy, "lo": ci.loc[k].iloc[0] * d[k].std() / sdy, "hi": ci.loc[k].iloc[1] * d[k].std() / sdy} for k in [*main, *hold][:16]], ref=0, xlabel="Standard deviations of Y for one of X")
    k = main[0]
    yes_no = set(d[k].unique()) <= {0.0, 1.0}
    step = 1.0 if yes_no else float(d[k].std())
    effect, low, high = co[k] * step, ci.loc[k].iloc[0] * step, ci.loc[k].iloc[1] * step
    unit = f"{num((np.exp(abs(effect)) - 1) * 100, 1)}%" if o["log"] else num(abs(effect), digits(effect))
    start = f"{names[k]} goes with" if yes_no else f"A normal difference in {names[k]} ({num(step, digits(step))}) goes with"
    held = ", all else held the same" if hold or fe else ""
    if pv[k] < 0.05:
        a.said = f"{start} {unit} {'more' if effect > 0 else 'less'} {f.label(y)}{held}. That is {abs(co[k] * d[k].std() / sdy):.2f} standard deviations. The range runs from {num(low, digits(effect))} to {num(high, digits(effect))}{' in logarithms' if o['log'] else ''}."
    else:
        a.said = f"No clear link between {names[k]} and {f.label(y)}{held}. {'It' if yes_no else 'A normal difference'} could go with anything from {num(low, digits(low))} to {num(high, digits(high))}, so larger effects than that are ruled out."
        a.more["nothing"] = f"The estimate was not statistically distinguishable from zero (b = {num(co[k], digits(co[k]))}, 95% CI [{num(ci.loc[k].iloc[0], digits(co[k]))}, {num(ci.loc[k].iloc[1], digits(co[k]))}]). The data rule out effects larger than the ends of this range. This is not evidence that the effect is zero."
    a.write = f"{names[k]} was {'' if pv[k] < 0.05 else 'not '}significantly related to {what}, b = {num(co[k], digits(co[k]))}, SE = {num(se[k], digits(co[k]))}, t = {tv[k]:.2f}, {p_text(pv[k])}, 95% CI [{num(ci.loc[k].iloc[0], digits(co[k]))}, {num(ci.loc[k].iloc[1], digits(co[k]))}], N = {m._N:,}, R² = {m._r2:.3f}."
    a.limits = ["A link is not a cause. Something left out may move both.", *([f"Comparing within {' and '.join(f.label(c) for c in fe)} takes out what never changes there, not what changes over time."] if fe else [])]
    conditions(f, a, d, m, x, how, names, bool(e))
    if len(fits) > 1 and k in got[0][0]:
        first, last = got[0][0][k], co[k]
        if np.sign(first) != np.sign(last) or abs(last) < 0.5 * abs(first):
            a.check("It holds up", False, f"The effect of {names[k]} went from {num(first, digits(first))} alone to {num(last, digits(first))} with the rest held the same.", "Much of the first number belongs to the things now held the same. Report the last column")
    for key, name, v, form in (("b", f"Effect of {names[k]}", co[k], "g"), ("se", "Its standard error", se[k], "g"), ("t", "Its t", tv[k], "d2"), ("p", "Its p-value", pv[k], "p"), ("r2", "R²", m._r2, "d3"), ("n", "Rows", m._N, "n")):
        a.fact(key, name, v, form)
    code_y = f"np.log({y})" if o["log"] else y
    terms = " + ".join(f"C({c})" if c in base else c for c in [*xs, *cs])
    vc = {"plain": "'iid'", "robust": "'HC1'" if e or len(d) > 250 else "'HC3'", "cluster": f"{{'CRV1': '{o['unit']}'}}", "two": f"{{'CRV1': '{o['unit']} + {o['time']}'}}", "hac": "'NW', vcov_kwargs={'time_id': '" + str(o["time"]) + "'}", "dk": "'DK', vcov_kwargs={'time_id': '" + str(o["time"]) + "', 'panel_id': '" + str(o["unit"]) + "'}"}[how]
    a.code = f"import pyfixest as pf\npf.feols('{code_y} ~ {terms}{' | ' + ' + '.join(fe) if fe else ''}', df, vcov={vc}).summary()"
    a.more["stata"] = f"{'reghdfe' if fe else 'reg'} {'ln_' if o['log'] else ''}{y} {' '.join(('i.' + c) if c in base else c for c in [*xs, *cs])}{', absorb(' + ' '.join(fe) + ')' if fe else ','} " + {"plain": "", "robust": "vce(robust)", "cluster": f"vce(cluster {o['unit']})", "two": f"vce(cluster {o['unit']} {o['time']})"}.get(how, "")
    a.more["r"] = f"feols({'log(' + y + ')' if o['log'] else y} ~ {' + '.join([*xs, *cs])}{' | ' + ' + '.join(fe) if fe else ''}, data = df)"


def digits(v: float) -> int:
    """Decimals that show three figures of a number."""
    v = abs(float(v))
    return 3 if v == 0 or not np.isfinite(v) else int(np.clip(2 - np.floor(np.log10(v)), 0, 7))


def vifs(x: pd.DataFrame) -> list[float | None]:
    if x.shape[1] < 2:
        return [1.0] * x.shape[1]
    try:
        return np.diag(np.linalg.inv(np.corrcoef(x.to_numpy(), rowvar=False))).tolist()
    except np.linalg.LinAlgError:
        return [None] * x.shape[1]


def conditions(f: Frame, a: Answer, d: pd.DataFrame, m: Any, x: list[str], how: str, names: dict[str, str], within: bool) -> None:
    """The checks a supervisor asks for, each with what it changes."""
    import statsmodels.api as sm
    from statsmodels.stats.diagnostic import het_breuschpagan

    res, hat = np.asarray(m._u_hat).ravel(), np.asarray(m.predict()).ravel()
    n, X = len(res), sm.add_constant(d[x].to_numpy()) if len(d) == len(res) else None
    if X is None:
        return
    v = [q for q in vifs(d[x]) if q is not None]
    if len(x) > 1:
        worst = int(np.argmax(v)) if v else 0
        a.check("Explanations are not copies", not v or max(v) < 10, f"The largest VIF is {max(v):.1f}, for {names[x[worst]]}." if v else "Could not be worked out.", "" if not v or max(v) < 10 else "Two columns say nearly the same. Their separate effects cannot be trusted, their joint one can")
    bp = het_breuschpagan(res, X)
    if bp[1] < 0.05:
        a.check("Equal spread of what is left", how != "plain", f"The spread is not equal (Breusch-Pagan, {p_text(bp[1])}).", "Choose robust error bars" if how == "plain" else "The error bars already allow for it")
    else:
        a.check("Equal spread of what is left", True, f"No sign of unequal spread (Breusch-Pagan, {p_text(bp[1])}).")
    if not within:
        z = np.column_stack([X, hat**2, hat**3])
        r1, r0 = ((d["_y"] - z @ np.linalg.lstsq(z, d["_y"], rcond=None)[0]) ** 2).sum(), (res**2).sum()
        F = ((r0 - r1) / 2) / (r1 / (n - z.shape[1]))
        p = stats.f.sf(F, 2, n - z.shape[1])
        a.check("A straight line is right", p >= 0.05, f"Ramsey's RESET: F = {F:.2f}, {p_text(p)}.", "" if p >= 0.05 else "Something bends. Try logarithms, or add the square of the main column")
    if "_t" in d and "_u" not in d:
        o = np.argsort(d["_t"].to_numpy())
        dw = (np.diff(res[o]) ** 2).sum() / (res**2).sum()
        a.check("No memory in what is left", 1.5 < dw < 2.5 or how == "hac", f"Durbin-Watson is {dw:.2f}, where 2 is none.", "" if 1.5 < dw < 2.5 else "Use Newey-West error bars, or explain changes instead of levels")
    lev = np.einsum("ij,jk,ik->i", X, np.linalg.pinv(X.T @ X), X)
    cook = res**2 / (X.shape[1] * max((res**2).sum() / (n - X.shape[1]), 1e-300)) * lev / np.clip(1 - lev, 1e-9, None) ** 2
    if (cook > 1).any() or cook.max() > 0.5:
        i = int(cook.argmax())
        a.check("No single row decides", False, f"Row {i + 1} pulls the line strongly (Cook's distance {cook[i]:.2f}).", "Look at that row. Run it again without it and report both")
    a.chart("left", "What is left over", "xy", points=[{"x": u, "y": w} for u, w in list(zip(hat, res, strict=True))[:: max(1, n // 1500)]], xlabel="Expected by the line", ylabel="Left over", lines=[{"label": "Zero", "points": [{"x": float(hat.min()), "y": 0.0}, {"x": float(hat.max()), "y": 0.0}], "dash": True}])


OUTCOMES = {"logit": "Yes or no (logit)", "probit": "Yes or no (probit)", "poisson": "A count, or an amount with many zeros (Poisson)", "negbin": "A count that varies widely (negative binomial)", "ordered": "An ordered answer (ordered logit)"}


@study("yes_no", "regression", "Explain other things", "What makes a yes, a count or a higher answer more likely?", "Logit, probit, Poisson, negative binomial, ordered logit", (In("y", "What to explain", takes=(*NUMERIC, "yesno")), WHY, HOLD, In("kind", "Kind of result", "choice", "auto", (("auto", "Chosen from the data"), *OUTCOMES.items())), In("unit", "Rows of the same unit", optional=True, more=True)), words="logistic regression odds ratio binary probit count poisson negative binomial nagelkerke hosmer", mistakes=("An odds ratio of 2 does not mean twice as likely. Read the change in chance instead",))
def yes_no(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """For results that are not plain numbers: yes or no, how many, or an ordered answer. The size is given as the change in chance, which a person can read."""
    import statsmodels.api as sm
    from statsmodels.miscmodels.ordinal_model import OrderedModel

    y, xs, cs = o["y"], o["x"], [c for c in o["controls"] if c not in o["x"]]
    if y in [*xs, *cs]:
        raise Cannot(f"{f.label(y)} cannot explain itself")
    X, names, base = design(f, [*xs, *cs])
    d = X.assign(_y=f.number(y))
    if o["unit"]:
        d["_u"] = f.df[o["unit"]].astype(str)
    d = d.dropna()
    Y, vals = d["_y"], np.sort(d["_y"].unique())
    kind = o["kind"]
    if kind == "auto":
        kind = "logit" if len(vals) == 2 else "ordered" if f.kind(y) == "scale" else "poisson" if (Y >= 0).all() else ""
        if not kind:
            raise Cannot(f"{f.label(y)} is a plain number. Use linear regression")
    if kind in ("logit", "probit"):
        if len(vals) != 2:
            raise Cannot(f"{f.label(y)} has {len(vals)} different values. Yes or no needs exactly two")
        Y = (Y == vals[1]).astype(float)
    elif kind in ("poisson", "negbin") and (Y < 0).any():
        raise Cannot(f"{f.label(y)} is below zero in some rows. A count cannot be")
    x = list(X)
    for k in x:
        if d[k].nunique() < 2:
            raise Cannot(f"{names[k]} has the same value in every row that can be used")
        if kind in ("logit", "probit") and d[k].nunique() == 2 and pd.crosstab(d[k], Y).min().min() == 0:
            raise Cannot(f"{names[k]} splits the yes and no answers perfectly in one group, so its effect has no size. Leave it out or join groups")
    cov = {"cov_type": "cluster", "cov_kwds": {"groups": pd.factorize(d["_u"])[0]}} if o["unit"] else {} if kind in ("logit", "probit", "ordered") else {"cov_type": "HC1"}
    Z = sm.add_constant(d[x])
    try:
        if kind == "ordered":
            m = OrderedModel(Y, d[x], distr="logit").fit(method="bfgs", disp=0)
        else:
            m = {"logit": sm.Logit, "probit": sm.Probit, "poisson": sm.Poisson, "negbin": sm.NegativeBinomial}[kind](Y, Z).fit(disp=0, maxiter=200, **cov)
    except Exception as e:
        raise Cannot("The model could not settle on an answer. An explanation that predicts the result perfectly is the usual cause") from e
    n, ci, ratio = len(d), m.conf_int(), {"logit": "Odds ratio", "ordered": "Odds ratio", "poisson": "Times as many", "negbin": "Times as many"}.get(kind)
    if kind == "ordered":
        chance = {}
        top = len(vals) - 1
        for k in x:
            up = d[x].copy()
            up[k] = 1.0 if d[k].nunique() == 2 else up[k] + d[k].std()
            down = d[x].copy()
            down[k] = 0.0 if d[k].nunique() == 2 else down[k]
            chance[k] = (np.asarray(m.predict(up))[:, top] - np.asarray(m.predict(down))[:, top]).mean()
        margins = {k: (chance[k], None) for k in x}
    else:
        mg = m.get_margeff(dummy=True)
        margins = {k: (mg.margeff[i], mg.pvalues[i]) for i, k in enumerate(x)}
    rows = [{"name": names[k], "b": m.params[k], "se": m.bse[k], "z": m.tvalues[k], "p": m.pvalues[k], "ratio": np.exp(m.params[k]), "lo": np.exp(ci.loc[k, 0]), "hi": np.exp(ci.loc[k, 1]), "margin": margins[k][0]} for k in x]
    if kind != "ordered":
        rows.append({"name": "Constant", "b": m.params["const"], "se": m.bse["const"], "z": m.tvalues["const"], "p": m.pvalues["const"], "ratio": np.exp(m.params["const"])})
    ll0, ll = m.llnull if kind != "ordered" else null_ordered(Y), m.llf
    cox = 1 - np.exp(2 / n * (ll0 - ll))
    nag = cox / (1 - np.exp(2 / n * ll0)) if kind in ("logit", "probit", "ordered") else None
    head = "Change in chance" if kind in ("logit", "probit") else "Chance of the top answer, for one SD" if kind == "ordered" else "Change in number"
    a.table("model", f"Explaining {f.label(y)}", [("name", "", "text"), ("b", "B", "d3"), ("se", "SE", "d3"), ("z", "z", "d2"), ("p", "Sig.", "p"), *([("ratio", ratio, "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3")] if ratio else []), ("margin", head, "d3")], rows, note=f"{OUTCOMES[kind]}. N = {n:,}. Chi-square = {2 * (ll - ll0):.2f}, df = {len(x)}, {p_text(stats.chi2.sf(2 * (ll - ll0), len(x)))}. McFadden R² = {1 - ll / ll0:.3f}" + (f", Cox and Snell {cox:.3f}, Nagelkerke {nag:.3f}" if nag is not None else "") + "." + (f" Groups are measured from {', '.join(f'{f.label(c)}: {b}' for c, b in base.items())}." if base else ""))
    if kind in ("logit", "probit"):
        prob = m.predict(Z)
        hit = pd.crosstab(Y, (prob >= 0.5).astype(float)).reindex(index=[0.0, 1.0], columns=[0.0, 1.0]).fillna(0)
        words = f.words(y)
        nm = [words.get(f"{v:g}", f"{v:g}") for v in vals] if pd.api.types.is_numeric_dtype(f.df[y]) else [words.get(k, k) for k in f.levels(y)]
        r = stats.rankdata(prob)
        auc = (r[(Y == 1).to_numpy()].sum() - Y.sum() * (Y.sum() + 1) / 2) / (Y.sum() * (n - Y.sum()))
        a.table("hits", "How often it is right", [("name", "Truly", "text"), ("no", f"Expected {nm[0]}", "n"), ("yes", f"Expected {nm[1]}", "n"), ("share", "Right", "pct")], [{"name": nm[i], "no": int(hit.loc[i, 0]), "yes": int(hit.loc[i, 1]), "share": hit.loc[i, i] / hit.loc[i].sum()} for i in (0.0, 1.0) for i in (int(i),)] + [{"name": "All", "no": int(hit[0].sum()), "yes": int(hit[1].sum()), "share": (hit.loc[0, 0] + hit.loc[1, 1]) / n, "_total": True}], note=f"Area under the ROC curve = {auc:.3f}, where 0.5 is guessing. Always saying {nm[int(Y.mean() >= 0.5)]} would be right {max(Y.mean(), 1 - Y.mean()):.1%} of the time.")
        q = pd.qcut(prob.rank(method="first"), 10, labels=False)
        g = pd.DataFrame({"q": q, "y": Y, "p": prob}).groupby("q").agg(n=("y", "size"), o=("y", "sum"), e=("p", "sum"))
        hl = (((g["o"] - g["e"]) ** 2) / (g["e"] * (1 - g["e"] / g["n"]))).sum()
        a.check("Chances are about right", stats.chi2.sf(hl, 8) >= 0.05, f"Hosmer and Lemeshow: chi-square(8) = {hl:.2f}, {p_text(stats.chi2.sf(hl, 8))}.", "" if stats.chi2.sf(hl, 8) >= 0.05 else "Try the square or the logarithm of the main column")
        few = min(Y.sum(), n - Y.sum()) / len(x)
        a.check("Enough of the rarer answer", few >= 10, f"{few:.0f} for each explanation.", "" if few >= 10 else "Use fewer explanations")
    if kind == "poisson":
        disp = float((m.resid**2 / m.predict(Z)).sum() / (n - len(x) - 1))
        a.check("Spread like a count", None, f"The spread is {disp:.1f} times the average. The error bars allow for it.")
    if kind == "ordered":
        a.check("Same effect at every step", None, "The model takes the effect to be the same between each pair of neighbouring answers.")
    if ratio:
        a.chart("effects", ratio, "forest", rows=[{"label": r["name"], "estimate": r["ratio"], "lo": r["lo"], "hi": r["hi"]} for r in rows if r["name"] != "Constant" and r["hi"] < 1e6][:16], ref=1, xlabel=ratio)
    r, k = rows[0], x[0]
    what = "points of chance" if kind != "poisson" and kind != "negbin" else ""
    size = f"{abs(r['margin']) * 100:.1f} {what}" if what else f"{num(abs(r['margin']), digits(r['margin']))} {f.label(y)}"
    a.said = (f"{'One more' if kind != 'ordered' and d[k].nunique() > 2 else 'A normal difference in' if d[k].nunique() > 2 else ''} {r['name']} goes with {size} {'more' if r['margin'] > 0 else 'less'}{' for ' + (nm[1] if kind in ('logit', 'probit') else 'the top answer') if what else ''}.".strip() if r["p"] < 0.05 else f"No clear link between {r['name']} and {f.label(y)}.")
    a.said = a.said[0].upper() + a.said[1:]
    a.write = f"{r['name']} was {'' if r['p'] < 0.05 else 'not '}a significant predictor of {f.label(y)}, b = {r['b']:.3f}, SE = {r['se']:.3f}, {p_text(r['p'])}" + (f", {'OR' if ratio == 'Odds ratio' else 'IRR'} = {r['ratio']:.2f}, 95% CI [{r['lo']:.2f}, {r['hi']:.2f}]" if ratio else "") + "."
    a.fact("b", "Effect", r["b"], "d3")
    a.fact("p", "Its p-value", r["p"], "p")
    if ratio:
        a.fact("ratio", ratio, r["ratio"], "d2")
    a.limits = ["A link is not a cause. Something left out may move both."]
    fn = {"logit": "logit", "probit": "probit", "poisson": "poisson", "negbin": "negativebinomial"}.get(kind)
    a.code = f"import statsmodels.formula.api as smf\nsmf.{fn}('{y} ~ {' + '.join([*xs, *cs])}', df).fit().summary()" if fn else f"from statsmodels.miscmodels.ordinal_model import OrderedModel\nOrderedModel(df['{y}'], df[{[*xs, *cs]}], distr='logit').fit(method='bfgs').summary()"


def null_ordered(y: pd.Series) -> float:
    c = y.value_counts()
    return float((c * np.log(c / c.sum())).sum())


@study("panel", "regression", "Units over time", "Compare units with each other, or each with itself?", "Pooled, fixed and random effects", (WHAT, In("x", "What may explain it", "columns", takes=NUMERIC), In("unit", "Unit", help="Firm, state, person"), In("time", "Date or year", takes=("date", "number", "scale", "group"))), words="panel data fixed random effects hausman mundlak breusch pagan lm pooled", mistakes=("The old Hausman test can give a negative number and assumes equal spread. Mundlak's version does not",))
def panel(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Three ways to use units seen many times, and the test that says which may be used. When units with more X also differ in ways not measured, only comparing each with itself is safe."""
    from linearmodels.panel import PanelOLS, PooledOLS, RandomEffects

    y, xs = o["y"], o["x"]
    d = pd.DataFrame({c: f.number(c) for c in [y, *xs]}).assign(_u=f.df[o["unit"]].astype(str).where(f.df[o["unit"]].notna()), _t=pd.factorize(f.df[o["time"]], sort=True)[0]).dropna()
    if d.duplicated(["_u", "_t"]).any():
        raise Cannot(f"Some {f.label(o['unit'])} appears twice on the same {f.label(o['time'])}. Leave out doubles on the Data page")
    if d["_u"].nunique() < 3 or d.groupby("_u").size().max() < 2:
        raise Cannot("Units must be seen at least twice, and there must be three or more")
    still = [c for c in xs if d.groupby("_u")[c].nunique().max() < 2]
    if still:
        raise Cannot(f"{f.label(still[0])} never changes within a {f.label(o['unit'])}, so each cannot be compared with itself. Use linear regression with errors clustered by {f.label(o['unit'])}")
    d = d.set_index(["_u", "_t"])
    one = d.assign(const=1.0)
    c = {"cov_type": "clustered", "cluster_entity": True, "group_debias": True}
    few = stats.t(d.index.get_level_values(0).nunique() - 1)  # what clustered errors can be trusted for depends on the number of units
    fits = [PooledOLS(d[y], one[["const", *xs]]).fit(**c), RandomEffects(d[y], one[["const", *xs]]).fit(**c), PanelOLS(d[y], d[xs], entity_effects=True).fit(**c), PanelOLS(d[y], d[xs], entity_effects=True, time_effects=True).fit(**c)]
    cols = [(f"m{i}", q, "coef") for i, q in enumerate(("Pooled", "Random effects", "Fixed effects", "Fixed, and dates"))]
    a.table("panel", f"Explaining {f.label(y)}", [("name", "", "text"), *cols], [{"name": f.label(k), **{f"m{i}": {"b": q.params[k], "se": q.std_errors[k], "p": 2 * few.sf(abs(q.tstats[k])), "t": q.tstats[k]} for i, q in enumerate(fits)}} for k in xs] + [{"name": "R² within", **{f"m{i}": num(q.rsquared_within, 3) for i, q in enumerate(fits)}, "_foot": True}, {"name": "Rows", **{f"m{i}": f"{q.nobs:,}" for i, q in enumerate(fits)}, "_foot": True}, {"name": "Units", **{f"m{i}": f"{d.index.get_level_values(0).nunique():,}" for i in range(4)}, "_foot": True}], kind="coef", note=f"Standard errors in brackets, clustered by {f.label(o['unit'])}. {STARS}")
    mean = d.groupby(level=0)[xs].transform("mean").add_suffix("__m")
    keep = [k for k in mean if mean[k].std() > 1e-9 * max(1, abs(mean[k].mean()))]
    mu = RandomEffects(d[y], pd.concat([one[["const", *xs]], mean[keep]], axis=1)).fit(**c)
    b, V = mu.params[keep].to_numpy(), mu.cov.loc[keep, keep].to_numpy()
    w = float(b @ np.linalg.solve(V, b))
    p = stats.chi2.sf(w, len(keep))
    e = fits[0].resids
    size = e.groupby(level=0).size()
    T, n = float(size.mean()), len(size)
    lm = n * T / (2 * (T - 1)) * ((e.groupby(level=0).sum() ** 2).sum() / (e**2).sum() - 1) ** 2
    F = fits[2].f_pooled
    a.table("which", "Which may be used", [("name", "Question", "text"), ("v", "Value", "d2"), ("p", "Sig.", "p"), ("said", "Answer", "text")], [{"name": "Do units differ at all? (F for fixed effects)", "v": F.stat, "p": F.pval, "said": "Yes, not pooled" if F.pval < 0.05 else "No, pooled will do"}, {"name": "Do units differ at all? (Breusch and Pagan)", "v": lm, "p": stats.chi2.sf(lm, 1), "said": "Yes, not pooled" if stats.chi2.sf(lm, 1) < 0.05 else "No, pooled will do"}, {"name": "Are those differences tied to X? (Mundlak, clustered)", "v": w, "p": p, "said": "Yes, use fixed effects" if p < 0.05 else "No sign, random effects may be used"}])
    best = 2 if p < 0.05 else 1 if F.pval < 0.05 else 0
    q, k = fits[best], xs[0]
    pk = float(2 * few.sf(abs(q.tstats[k])))
    a.said = f"{('Pooled', 'Random effects', 'Fixed effects')[best]} may be used here. " + (f"Then {num(d[k].std(), digits(d[k].std()))} more {f.label(k)}, a normal difference, goes with {num(abs(q.params[k] * d[k].std()), digits(q.params[k] * d[k].std()))} {'more' if q.params[k] > 0 else 'less'} {f.label(y)}." if pk < 0.05 else f"Then no clear link is seen between {f.label(k)} and {f.label(y)}.")
    a.write = f"A cluster-robust Mundlak test {'rejected' if p < 0.05 else 'did not reject'} the random-effects assumption, χ²({len(keep)}) = {w:.2f}, {p_text(p)}, so {('pooled', 'random-effects', 'fixed-effects')[best]} estimates are reported: b = {num(q.params[k], digits(q.params[k]))}, SE = {num(q.std_errors[k], digits(q.params[k]))}, {p_text(pk)}."
    units = d.index.get_level_values(0).nunique()
    a.check("Enough units", units >= 30, f"{units} units.", "" if units >= 30 else "Clustered error bars need about 30 or more. With fewer they are too small")
    a.fact("b", f"Effect of {f.label(k)}", q.params[k], "g")
    a.fact("p", "Its p-value", pk, "p")
    a.fact("mundlak", "Mundlak chi-square", w)
    a.limits = ["Fixed effects take out what never changes in a unit. What changes over time can still mislead."]
    a.code = f"from linearmodels.panel import PanelOLS\nd = df.dropna(subset={[y, *xs]})\nd = d.assign(when=d['{o['time']}'].factorize(sort=True)[0]).set_index(['{o['unit']}', 'when'])\nPanelOLS(d['{y}'], d[{xs}], entity_effects=True).fit(cov_type='clustered', cluster_entity=True, group_debias=True)"
    a.sources = ["Mundlak (1978)", "Wooldridge (2010), chapter 10"]


@study("each_date", "regression", "Units over time", "Is X paid for, date after date?", "Fama-MacBeth regression", (WHAT, In("x", "What may explain it", "columns", takes=NUMERIC), In("time", "Date", takes=("date", "number", "scale", "group")), In("lags", "Memory allowed, in periods", "number", 6, lo=0, hi=60, step=1, more=True)), words="fama macbeth cross-sectional two pass newey west slopes", mistakes=("Clustered error bars do not belong here. Memory between dates is what matters",))
def each_date(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """One regression across all units on each date, then the average of the slopes. The standard way to ask whether a trait of firms goes with higher returns."""
    import statsmodels.api as sm

    y, xs = o["y"], o["x"]
    d = pd.DataFrame({c: f.number(c) for c in [y, *xs]}).assign(_t=f.df[o["time"]]).dropna()
    out, r2, sizes = [], [], []
    for t, g in d.groupby("_t", sort=True):
        if len(g) <= len(xs) + 5 or (g[xs].nunique() < 2).any():
            continue
        X = np.column_stack([np.ones(len(g)), g[xs]])
        b, *_ = np.linalg.lstsq(X, g[y].to_numpy(), rcond=None)
        out.append((t, *b))
        r2.append(1 - ((g[y] - X @ b) ** 2).sum() / max(((g[y] - g[y].mean()) ** 2).sum(), 1e-300))
        sizes.append(len(g))
    if len(out) < 10:
        raise Cannot(f"Only {len(out)} dates have enough units (more than {len(xs) + 5}). At least 10 are needed, better 60")
    s = pd.DataFrame(out, columns=["t", "const", *xs])
    rows = []
    for k in ["const", *xs]:
        m = sm.OLS(s[k], np.ones(len(s))).fit(cov_type="HAC", cov_kwds={"maxlags": int(o["lags"]), "use_correction": True}, use_t=True)
        rows.append({"name": "Constant" if k == "const" else f.label(k), "b": m.params.iloc[0], "se": m.bse.iloc[0], "t": m.tvalues.iloc[0], "p": m.pvalues.iloc[0], "up": (s[k] > 0).mean()})
    a.table("slopes", f"Average slopes, explaining {f.label(y)}", [("name", "", "text"), ("b", "Average slope", "g"), ("se", "SE", "g"), ("t", "t", "d2"), ("p", "Sig.", "p"), ("up", "Dates above zero", "pct")], [*rows[1:], rows[0]], note=f"{len(s)} dates, {np.mean(sizes):.0f} units on each on average, average R² {np.mean(r2):.3f}. Newey-West with {int(o['lags'])} periods.")
    dates = pd.api.types.is_datetime64_any_dtype(s["t"])
    if dates:
        a.chart("slopes", f"Slope on {f.label(xs[0])}, added up", "line", rows=[{"date": t.strftime("%Y-%m-%d"), "v": v} for t, v in zip(s["t"], s[xs[0]].cumsum(), strict=True)], series=[{"key": "v", "label": "Added up"}], ylabel="Sum of slopes")
    else:
        a.chart("slopes", f"Slope on {f.label(xs[0])}, by date", "hist", values=s[xs[0]].tolist(), xlabel="Slope", mark=0)
    r = rows[1]
    a.said = f"Units with more {r['name']} have {'higher' if r['b'] > 0 else 'lower'} {f.label(y)}, on {max(r['up'], 1 - r['up']):.0%} of the dates (t = {r['t']:.2f})." if r["p"] < 0.05 else f"No steady link between {r['name']} and {f.label(y)} across dates (t = {r['t']:.2f})."
    a.write = f"In Fama-MacBeth regressions over {len(s)} periods, the average slope on {r['name']} was {num(r['b'], digits(r['b']))} (Newey-West t = {r['t']:.2f}, {p_text(r['p'])})."
    a.check("The bar for a new finding", abs(r["t"]) >= 3, f"t is {abs(r['t']):.2f}. So many traits have been tried on returns that 3 is asked, not 2.", "" if abs(r["t"]) >= 3 else "Call it weak evidence")
    a.fact("b", "Average slope", r["b"], "g")
    a.fact("t", "t", r["t"])
    a.sources = ["Fama and MacBeth (1973)", "Harvey, Liu and Zhu (2016)"]
    a.code = f"from linearmodels.panel import FamaMacBeth\nd = df.dropna(subset={[y, *xs, o['time']]})\nd = d.assign(unit=d.groupby('{o['time']}').cumcount(), when=d['{o['time']}'].factorize(sort=True)[0]).set_index(['unit', 'when'])\nFamaMacBeth(d['{y}'], d[{xs}].assign(const=1)).fit(cov_type='kernel', bandwidth={int(o['lags'])})"


@study("quantiles", "regression", "Explain a number", "Is the link the same for low and high values?", "Quantile regression", (WHAT, In("x", "What may explain it", takes=NUMERIC), In("controls", "Holding constant", "columns", takes=NUMERIC, optional=True)), words="quantile regression median")
def quantiles(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """The average can hide that X matters only at the bottom or the top of Y. This shows the link at each level of Y."""
    import statsmodels.api as sm

    d = pd.DataFrame({c: f.number(c) for c in [o["y"], o["x"], *o["controls"]]}).dropna()
    if len(d) < 50:
        raise Cannot(f"Only {len(d)} rows. At least 50 are needed")
    if d[o["x"]].nunique() < 2 or d[o["y"]].nunique() < 5:
        raise Cannot("One of the columns hardly changes")
    X = sm.add_constant(d.drop(columns=o["y"]))
    at = (0.1, 0.25, 0.5, 0.75, 0.9)
    fits = [sm.QuantReg(d[o["y"]], X).fit(q=q, max_iter=3000) for q in at]
    ols = sm.OLS(d[o["y"]], X).fit(cov_type="HC1")
    k, lx, ly = o["x"], f.label(o["x"]), f.label(o["y"])
    rows = [{"name": f"{q:.0%} point", "b": m.params[k], "se": m.bse[k], "lo": m.conf_int().loc[k, 0], "hi": m.conf_int().loc[k, 1], "p": m.pvalues[k]} for q, m in zip(at, fits, strict=True)] + [{"name": "Average (OLS)", "b": ols.params[k], "se": ols.bse[k], "lo": ols.conf_int().loc[k, 0], "hi": ols.conf_int().loc[k, 1], "p": ols.pvalues[k], "_total": True}]
    a.table("levels", f"Effect of {lx} at each level of {ly}", [("name", ly, "text"), ("b", "Effect", "g"), ("se", "SE", "g"), ("lo", "95% low", "g"), ("hi", "95% high", "g"), ("p", "Sig.", "p")], rows, note=f"N = {len(d):,}.")
    a.chart("levels", f"Effect of {lx} at each level of {ly}", "path", series=[{"label": lx, "points": [{"x": q * 100, "y": r["b"], "lo": r["lo"], "hi": r["hi"]} for q, r in zip(at, rows, strict=False)]}], xlabel=f"Level of {ly}, %", ylabel="Effect", ribbon=False)
    lo, hi = rows[0], rows[4]
    z = (hi["b"] - lo["b"]) / np.hypot(hi["se"], lo["se"])
    differ = abs(z) > 1.96
    a.said = f"The link with {lx} is {'stronger at the top than at the bottom' if abs(hi['b']) > abs(lo['b']) else 'stronger at the bottom than at the top'} of {ly} ({num(lo['b'], digits(lo['b']))} at the 10% point, {num(hi['b'], digits(hi['b']))} at the 90% point)." if differ else f"The link with {lx} is about the same at every level of {ly}, near {num(rows[2]['b'], digits(rows[2]['b']))}."
    a.write = "Quantile regression gave " + ", ".join(f"b = {num(r['b'], digits(r['b']))} ({p_text(r['p'])}) at the {r['name']}" for r in rows[:5]) + "."
    a.fact("median", "Effect at the middle", rows[2]["b"], "g")
    a.code = f"import statsmodels.formula.api as smf\nsmf.quantreg('{o['y']} ~ {' + '.join([k, *o['controls']])}', df).fit(q=0.5).summary()"


@study("until", "regression", "Explain other things", "How long until it happens, and what speeds it up?", "Cox regression and survival curves", (In("time", "Time until it happened, or was last seen", takes=("number",)), In("event", "Did it happen", takes=("yesno",)), In("x", "What may explain it", "columns", takes=(*NUMERIC, "group")), In("by", "Draw a curve for each", takes=GROUPS, optional=True)), words="survival cox hazard kaplan meier duration default churn", mistakes=("Do not leave out those for whom it has not happened yet. They carry information",))
def until(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Time until default, closing, leaving or buying, with those for whom it has not happened yet counted properly."""
    import statsmodels.api as sm

    X, names, _ = design(f, o["x"])
    d = X.assign(_t=f.number(o["time"]), _e=f.number(o["event"]), _g=f.groups(o["by"]) if o["by"] else "All").dropna()
    if (d["_t"] < 0).any():
        raise Cannot("Time cannot be below zero")
    if d["_e"].sum() < 10:
        raise Cannot(f"It happened only {int(d['_e'].sum())} times. At least 10 are needed, and 10 for each explanation")
    m = sm.PHReg(d["_t"], d[list(X)], status=d["_e"], ties="efron").fit()
    ci = np.exp(m.conf_int())
    rows = [{"name": names[k], "b": m.params[i], "se": m.bse[i], "z": m.tvalues[i], "p": m.pvalues[i], "hr": np.exp(m.params[i]), "lo": ci[i][0], "hi": ci[i][1]} for i, k in enumerate(X)]
    a.table("cox", "What speeds it up", [("name", "", "text"), ("b", "B", "d3"), ("se", "SE", "d3"), ("z", "z", "d2"), ("p", "Sig.", "p"), ("hr", "Hazard ratio", "d3"), ("lo", "95% low", "d3"), ("hi", "95% high", "d3")], rows, note=f"N = {len(d):,}, it happened to {int(d['_e'].sum()):,}. Above 1 is sooner, below 1 is later.")
    lines, middle = [], []
    for g, q in d.groupby("_g"):
        s = sm.SurvfuncRight(q["_t"], q["_e"])
        lines.append({"label": str(g), "points": [{"x": 0.0, "y": 1.0}, *({"x": float(t), "y": float(p)} for t, p in zip(np.repeat(s.surv_times, 2)[:], np.concatenate([[1.0], np.repeat(s.surv_prob, 2)[:-1]]), strict=True))]})
        middle.append(f"{g}: half by {num(s.quantile(0.5), 1)}" if np.isfinite(s.quantile(0.5)) else f"{g}: fewer than half")
    a.chart("curves", "Share for whom it has not happened yet", "xy", points=[], lines=lines[:6], xlabel=f.label(o["time"]), ylabel="Share")
    if o["by"] and d["_g"].nunique() > 1:
        chi, p = sm.duration.survdiff(d["_t"], d["_e"], d["_g"])
        a.check("Do the curves differ?", None, f"Log-rank test: chi-square = {chi:.2f}, {p_text(p)}.")
    bad = []
    for i, k in enumerate(X):
        sch = np.asarray(m.schoenfeld_residuals)[:, i]
        ok = np.isfinite(sch)
        if ok.sum() > 5 and stats.spearmanr(sch[ok], d["_t"].to_numpy()[ok]).pvalue < 0.05:
            bad.append(names[k])
    a.check("Same effect early and late", not bad, f"The effect of {', '.join(bad[:3])} changes with time." if bad else "No sign that effects change with time (Schoenfeld residuals).", "Report it for early and late separately" if bad else "")
    r = rows[0]
    a.said = f"More {r['name']} makes it happen {'sooner' if r['hr'] > 1 else 'later'}: {abs(r['hr'] - 1):.0%} {'more' if r['hr'] > 1 else 'less'} likely at any moment. {'; '.join(middle[:4])}." if r["p"] < 0.05 else f"No clear link between {r['name']} and how long it takes. {'; '.join(middle[:4])}."
    a.write = f"{r['name']}: HR = {r['hr']:.2f}, 95% CI [{r['lo']:.2f}, {r['hi']:.2f}], {p_text(r['p'])}."
    a.fact("hr", "Hazard ratio", r["hr"])
    a.fact("p", "Its p-value", r["p"], "p")
    a.code = f"import statsmodels.api as sm\nsm.PHReg(df['{o['time']}'], df[{o['x']}], status=df['{o['event']}'], ties='efron').fit().summary()"


@study("selected", "regression", "Explain a number", "Y is only seen for some. Does that mislead?", "Heckman selection model", (In("y", "What to explain, empty where not seen", takes=NUMERIC), In("x", "What may explain it", "columns", takes=NUMERIC), In("z", "What decides if it is seen, but not Y itself", "columns", takes=NUMERIC)), words="heckman selection bias inverse mills ratio", mistakes=("Without a column that decides only who is seen, the answer rests on the shape of a curve",))
def selected(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Wages are seen only for people who work. This asks first who is seen, then corrects the regression for it."""
    import statsmodels.api as sm

    xs, zs = o["x"], [z for z in o["z"] if z not in o["x"]]
    if not zs:
        raise Cannot("Choose at least one column that decides who is seen and is not among the explanations")
    d = pd.DataFrame({c: f.number(c) for c in [*xs, *zs]}).assign(_y=f.number(o["y"]))
    d = d.dropna(subset=[*xs, *zs])
    seen = d["_y"].notna()
    if seen.all() or seen.sum() < 20 or (~seen).sum() < 10:
        raise Cannot(f"{f.label(o['y'])} is seen in {int(seen.sum())} of {len(d)} rows. Some must be empty and at least 20 filled")
    W = sm.add_constant(d[[*xs, *zs]])
    pr = sm.Probit(seen.astype(float), W).fit(disp=0)
    idx = W @ pr.params
    mills = stats.norm.pdf(idx) / stats.norm.cdf(idx)
    X = sm.add_constant(d.loc[seen, xs]).assign(mills=mills[seen])
    b = np.linalg.lstsq(X.to_numpy(), d.loc[seen, "_y"].to_numpy(), rcond=None)[0]
    e = d.loc[seen, "_y"].to_numpy() - X.to_numpy() @ b
    delta = mills[seen] * (mills[seen] + idx[seen])
    s2 = (e**2).mean() + b[-1] ** 2 * delta.mean()
    rho2 = b[-1] ** 2 / s2
    Xi, D = np.linalg.inv(X.T.to_numpy() @ X.to_numpy()), delta.to_numpy()
    Fm = X.to_numpy().T @ (D[:, None] * W[seen].to_numpy())
    V = s2 * Xi @ (X.to_numpy().T @ ((1 - rho2 * D)[:, None] * X.to_numpy()) + rho2 * Fm @ pr.cov_params().to_numpy() @ Fm.T) @ Xi
    se, plain = np.sqrt(np.diag(V)), sm.OLS(d.loc[seen, "_y"], sm.add_constant(d.loc[seen, xs])).fit()
    p = 2 * stats.norm.sf(np.abs(b / se))
    a.table("two", f"Explaining {f.label(o['y'])}", [("name", "", "text"), ("m0", "Only those seen", "coef"), ("m1", "Corrected", "coef"), ("m2", "Who is seen", "coef")], [{"name": f.label(k), "m0": {"b": plain.params[k], "se": plain.bse[k], "p": plain.pvalues[k]}, "m1": {"b": b[i + 1], "se": se[i + 1], "p": p[i + 1]}, "m2": {"b": pr.params[k], "se": pr.bse[k], "p": pr.pvalues[k]}} for i, k in enumerate(xs)] + [{"name": f.label(k), "m2": {"b": pr.params[k], "se": pr.bse[k], "p": pr.pvalues[k]}} for k in zs] + [{"name": "Correction (inverse Mills ratio)", "m1": {"b": b[-1], "se": se[-1], "p": p[-1]}}, {"name": "Rows", "m0": f"{int(seen.sum()):,}", "m1": f"{int(seen.sum()):,}", "m2": f"{len(d):,}", "_foot": True}], kind="coef", note=f"Standard errors in brackets, corrected for the first step. {STARS}")
    a.said = (f"Who is seen does mislead: the effect of {f.label(xs[0])} goes from {num(plain.params[xs[0]], digits(plain.params[xs[0]]))} to {num(b[1], digits(b[1]))} once it is corrected." if p[-1] < 0.05 else f"No clear sign that who is seen misleads. The effect of {f.label(xs[0])} is {num(b[1], digits(b[1]))} corrected and {num(plain.params[xs[0]], digits(plain.params[xs[0]]))} plain.")
    a.write = f"A two-step Heckman model gave an inverse Mills ratio of {num(b[-1], 3)} ({p_text(p[-1])}). Corrected for selection, {f.label(xs[0])} had b = {num(b[1], digits(b[1]))}, {p_text(p[1])}."
    strong = max(abs(pr.tvalues[z]) for z in zs)
    a.check("Something decides only who is seen", strong > 1.96, f"The strongest of {', '.join(f.label(z) for z in zs)} has z = {strong:.2f}.", "" if strong > 1.96 else "It does not decide who is seen, so the correction means little")
    a.limits = [f"It rests on {', '.join(f.label(z) for z in zs)} having no effect on {f.label(o['y'])} itself. No test can show that. Argue it."]
    a.fact("b", "Corrected effect", b[1], "g")
    a.code = f"""import statsmodels.api as sm
from scipy.stats import norm
d = df.dropna(subset={[*xs, *zs]})
seen, W = d['{o['y']}'].notna(), sm.add_constant(d[{[*xs, *zs]}])
at = W @ sm.Probit(seen.astype(float), W).fit(disp=0).params
X = sm.add_constant(d[{xs}]).assign(mills=norm.pdf(at) / norm.cdf(at))
print(sm.OLS(d.loc[seen, '{o['y']}'], X[seen]).fit().params)  # its plain errors are too small; the page corrects them"""


@study("many_controls", "regression", "Explain a number", "Many possible controls. Which belong?", "Double selection with lasso", (WHAT, In("x", "The one that matters", takes=NUMERIC), In("controls", "All possible controls", "columns", takes=(*NUMERIC, "group"))), words="lasso double selection belloni chernozhukov hansen machine learning controls", mistakes=("Picking controls by their p-value makes the last p-value false",))
def many_controls(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Lets the data pick the controls without cheating: everything that helps explain Y or X is kept, and the error bar stays honest."""
    import statsmodels.api as sm
    from sklearn.linear_model import LassoCV

    X, names, _ = design(f, [c for c in o["controls"] if c not in (o["x"], o["y"])])
    d = X.assign(_y=f.number(o["y"]), _x=f.number(o["x"])).dropna()
    keep = [k for k in X if d[k].nunique() > 1]
    if len(keep) < 5 or len(d) < 50:
        raise Cannot("This is for five or more possible controls and at least 50 rows. With fewer, put them all in a regression")
    Z = ((d[keep] - d[keep].mean()) / d[keep].std()).to_numpy()

    def pick(v: pd.Series) -> set[str]:
        # The penalty of Belloni, Chernozhukov and Hansen, which allows for unequal spread; two rounds for the spread of what is left.
        from sklearn.linear_model import Lasso

        n, p, y = len(v), Z.shape[1], (v - v.mean()).to_numpy()
        e, lam = y, 1.1 * stats.norm.ppf(1 - 0.05 / (2 * p)) / np.sqrt(len(v))
        got = np.zeros(p)
        for _ in range(4):
            load = np.sqrt((Z**2 * e[:, None] ** 2).mean(0))
            load = np.where(load > 0, load, 1)
            got = Lasso(alpha=lam, fit_intercept=False, max_iter=20000).fit(Z / load, y).coef_
            on = np.flatnonzero(got)
            e = y - Z[:, on] @ np.linalg.lstsq(Z[:, on], y, rcond=None)[0] if len(on) and len(on) < n else y
        return {keep[i] for i in np.flatnonzero(got)}

    sy, sx = pick(d["_y"]), pick(d["_x"])
    chosen = sorted(sy | sx, key=keep.index)
    fits = [sm.OLS(d["_y"], sm.add_constant(d[["_x", *c]])).fit(cov_type="HC1", use_t=True) for c in ([], chosen, keep if len(keep) < len(d) / 3 else chosen)]
    cv = LassoCV(cv=5, random_state=0, alphas=30).fit(Z, d["_y"]) if len(d) < 20000 else None
    heads = ("Alone", "Chosen controls", "All controls" if len(keep) < len(d) / 3 else "Chosen again")
    a.table("two", f"Effect of {f.label(o['x'])} on {f.label(o['y'])}", [("name", "", "text"), *((f"m{i}", h, "coef") for i, h in enumerate(heads))], [{"name": f.label(o["x"]), **{f"m{i}": {"b": m.params["_x"], "se": m.bse["_x"], "p": m.pvalues["_x"]} for i, m in enumerate(fits)}}, {"name": "Controls", "m0": "0", "m1": str(len(chosen)), "m2": str(len(fits[2].params) - 2), "_foot": True}, {"name": "Rows", **{f"m{i}": f"{len(d):,}" for i in range(3)}, "_foot": True}], kind="coef", note=f"Robust standard errors in brackets. {STARS}")
    a.table("kept", "Controls kept", [("name", "", "text"), ("y", f"Helps explain {f.label(o['y'])}", "tick"), ("x", f"Helps explain {f.label(o['x'])}", "tick")], [{"name": names[k], "y": k in sy, "x": k in sx} for k in chosen])
    m = fits[1]
    b, p = m.params["_x"], m.pvalues["_x"]
    a.said = f"{len(chosen)} of {len(keep)} controls belong. With them, one more {f.label(o['x'])} goes with {num(abs(b), digits(b))} {'more' if b > 0 else 'less'} {f.label(o['y'])}{'' if p < 0.05 else ', which could be chance'} ({p_text(p)})."
    a.write = f"Controls were chosen by post-double-selection lasso ({len(chosen)} of {len(keep)}). The effect of {f.label(o['x'])} was b = {num(b, digits(b))}, SE = {num(m.bse['_x'], digits(b))}, {p_text(p)}."
    if cv is not None:
        a.check("Does the usual lasso agree?", None, f"Chosen for prediction alone, lasso would keep {int((cv.coef_ != 0).sum())}. That choice does not protect the effect of {f.label(o['x'])}.")
    a.limits = ["It can only pick from the columns you have. Something not measured can still mislead.", "Do not offer it columns that are themselves results of X."]
    a.fact("b", "Effect", b, "g")
    a.fact("p", "Its p-value", p, "p")
    a.sources = ["Belloni, Chernozhukov and Hansen (2014)"]
    hand("chosen", lambda: d[["_y", "_x", *chosen]].set_axis([o["y"], o["x"], *chosen], axis=1))
    a.code = f"""import pandas as pd, statsmodels.api as sm
d = pd.read_csv("chosen.csv")  # with the controls that a lasso of y or a lasso of x kept
print(sm.OLS(d['{o['y']}'], sm.add_constant(d[{[o['x'], *chosen]}])).fit(cov_type='HC1', use_t=True).summary())"""


@study("past_matters", "regression", "Units over time", "Y depends on its own past. What else moves it?", "Dynamic panel, Arellano-Bond and Blundell-Bond", (WHAT, In("x", "What may explain it", "columns", takes=NUMERIC), In("unit", "Unit"), In("time", "Date or year", takes=("date", "number", "scale", "group")), In("how", "Method", "choice", "system", (("system", "System GMM (Blundell-Bond)"), ("difference", "Difference GMM (Arellano-Bond)"))), In("lags", "Oldest past value used", "number", 4, lo=2, hi=10, step=1, more=True)), words="arellano bond blundell bond gmm dynamic panel xtabond2 lagged dependent", mistakes=("It is for many units and few dates. With 30 dates or more plain fixed effects do", "Too many past values as instruments make every test pass"))
def past_matters(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """When this year's debt depends on last year's, plain fixed effects are wrong in short panels. This uses older values as instruments, collapsed so that there are few of them."""
    y, xs = o["y"], o["x"]
    d = pd.DataFrame({c: f.number(c) for c in [y, *xs]}).assign(_u=pd.factorize(f.df[o["unit"]])[0], _t=pd.factorize(f.df[o["time"]], sort=True)[0])
    if d.duplicated(["_u", "_t"]).any():
        raise Cannot("A unit appears twice on the same date. Leave out doubles on the Data page")
    N, T, k, L = d["_u"].max() + 1, d["_t"].max() + 1, len(xs) + 1, int(o["lags"])
    if T < 4:
        raise Cannot(f"There are {T} dates. At least 4 are needed")
    if N < 20:
        raise Cannot(f"There are {N} units. This method needs many, at least 20 and better 100")
    cube = np.full((N, T, len(xs) + 1), np.nan)
    cube[d["_u"], d["_t"]] = d[[y, *xs]].to_numpy()
    Yv, Xv = cube[:, :, 0], cube[:, :, 1:]
    lag = np.concatenate([np.full((N, 1), np.nan), Yv[:, :-1]], axis=1)
    R = np.concatenate([lag[:, :, None], Xv], axis=2)
    dates = np.arange(2, T)
    dum = np.eye(T)[:, 2:]
    system = o["how"] == "system"
    ys, rs, zs, us, eq = [], [], [], [], []
    for t in dates:  # differences, with older levels of y and the changes of x as instruments
        inst = np.zeros((N, L - 1))
        for j in range(2, L + 1):
            if t - j >= 0:
                inst[:, j - 2] = np.nan_to_num(Yv[:, t - j])
        ok = ~np.isnan(np.column_stack([Yv[:, t] - Yv[:, t - 1], R[:, t] - R[:, t - 1]])).any(1)
        dd = np.tile(dum[t] - dum[t - 1], (N, 1))
        z = np.column_stack([inst, Xv[:, t] - Xv[:, t - 1], dd, *([np.zeros((N, 1 + len(xs) + 1))] if system else [])])
        r = np.column_stack([R[:, t] - R[:, t - 1], dd, *([np.zeros((N, 1))] if system else [])])
        ys.append((Yv[:, t] - Yv[:, t - 1])[ok]), rs.append(r[ok]), zs.append(z[ok]), us.append(np.flatnonzero(ok)), eq.append(np.full(ok.sum(), t))
    if system:
        for t in dates:  # levels, with the last change of y as instrument
            ok = ~np.isnan(np.column_stack([Yv[:, t], R[:, t], Yv[:, t - 1] - Yv[:, t - 2], Xv[:, t - 1]])).any(1)
            dd = np.tile(dum[t], (N, 1))
            z = np.column_stack([np.zeros((N, L - 1 + len(xs))), dd, (Yv[:, t - 1] - Yv[:, t - 2]), Xv[:, t] - Xv[:, t - 1], np.ones(N)])
            ys.append(Yv[ok, t]), rs.append(np.column_stack([R[:, t], dd, np.ones(N)])[ok]), zs.append(z[ok]), us.append(np.flatnonzero(ok)), eq.append(np.full(ok.sum(), t + T))
    Yy, Rr, Zz, Uu, Eq = np.concatenate(ys), np.vstack(rs), np.vstack(zs), np.concatenate(us), np.concatenate(eq)
    if len(Yy) < 3 * Rr.shape[1]:
        raise Cannot("Too few units are seen on three dates in a row")
    use = np.abs(Zz).sum(0) > 0
    Zz = Zz[:, use]
    order = np.argsort(Uu, kind="stable")
    Yy, Rr, Zz, Uu, Eq = Yy[order], Rr[order], Zz[order], Uu[order], Eq[order]
    cuts = np.flatnonzero(np.diff(Uu)) + 1
    # First step: what is left in differences moves against its neighbour.
    A1 = np.zeros((Zz.shape[1],) * 2)
    for z, q in zip(np.split(Zz, cuts), np.split(Eq, cuts), strict=True):
        h = np.where(q[:, None] == q[None], np.where(q[:, None] < T, 2.0, 1.0), np.where((np.abs(q[:, None] - q[None]) == 1) & (q[:, None] < T) & (q[None] < T), -1.0, 0.0))
        A1 += z.T @ h @ z
    ZR, ZY = Zz.T @ Rr, Zz.T @ Yy

    def moments(e: np.ndarray) -> np.ndarray:
        s = np.add.reduceat(Zz * e[:, None], np.r_[0, cuts])
        return s.T @ s

    W1 = np.linalg.pinv(A1)
    M1 = np.linalg.pinv(ZR.T @ W1 @ ZR)
    b1 = M1 @ ZR.T @ W1 @ ZY
    e1 = Yy - Rr @ b1
    S = moments(e1)
    W2 = np.linalg.pinv(S)
    M2 = np.linalg.pinv(ZR.T @ W2 @ ZR)
    b2 = M2 @ ZR.T @ W2 @ ZY
    e2 = Yy - Rr @ b2
    V1 = M1 @ ZR.T @ W1 @ S @ W1 @ ZR @ M1
    # Windmeijer's correction of the second step's errors.
    g2 = Zz.T @ e2
    Dm = np.zeros_like(M2)
    Se, Rs = np.add.reduceat(Zz * e1[:, None], np.r_[0, cuts]), np.r_[0, cuts]
    for j in range(Rr.shape[1]):
        sj = np.add.reduceat(Zz * Rr[:, [j]], Rs)
        dS = -(sj.T @ Se + Se.T @ sj)
        Dm[:, j] = -M2 @ ZR.T @ W2 @ dS @ W2 @ g2
    V = M2 + Dm @ M2 + M2 @ Dm.T + Dm @ V1 @ Dm.T
    se = np.sqrt(np.clip(np.diag(V), 0, None))[:k]
    b = b2[:k]
    units = len(cuts) + 1
    p = 2 * stats.norm.sf(np.abs(b / se))
    over = Zz.shape[1] - np.linalg.matrix_rank(Rr)
    J = float(g2 @ W2 @ g2)
    pj = stats.chi2.sf(J, over) if over > 0 else np.nan
    # Memory in what is left of the differences: expected at one step, not at two.
    left = np.full((N, T), np.nan)
    sel = Eq < T
    left[Uu[sel], Eq[sel]] = e2[sel]
    ar = {}
    full = np.zeros((N, T, Rr.shape[1]))
    full[Uu[sel], Eq[sel]] = Rr[sel]
    for m in (1, 2):
        w = np.concatenate([np.full((N, m), np.nan), left[:, :-m]], axis=1)
        good = ~np.isnan(w) & ~np.isnan(left)
        w0, l0 = np.where(good, w, 0), np.where(good, left, 0)
        top, per = (w0 * l0).sum(), (w0 * l0).sum(1)
        wx = np.einsum("nt,ntk->k", w0, full)
        cross = ZR.T @ W2 @ (np.add.reduceat(Zz * e2[:, None], Rs).T @ per[Uu[Rs]])
        var = (per**2).sum() - 2 * wx @ M2 @ cross + wx @ V @ wx
        z = top / np.sqrt(var) if var > 0 else np.nan
        ar[m] = (z, 2 * stats.norm.sf(abs(z)))
    names = [f"{f.label(y)}, one before", *map(f.label, xs)]
    # The two known-wrong answers that should lie on either side.
    q = d.assign(_l=lag[d["_u"], d["_t"]]).dropna()
    Q = np.column_stack([np.ones(len(q)), q[["_l", *xs]], pd.get_dummies(q["_t"]).iloc[:, 1:].astype(float)])
    ols = np.linalg.lstsq(Q, q[y].to_numpy(), rcond=None)[0][1]
    dm = pd.DataFrame(Q[:, 1:]).groupby(q["_u"].to_numpy()).transform(lambda s: s - s.mean()).to_numpy()
    fe = np.linalg.lstsq(dm, (q[y] - q.groupby("_u")[y].transform("mean")).to_numpy(), rcond=None)[0][0]
    a.table("gmm", f"Explaining {f.label(y)}", [("name", "", "text"), ("m0", "System GMM" if system else "Difference GMM", "coef")], [{"name": n, "m0": {"b": b[i], "se": se[i], "p": p[i]}} for i, n in enumerate(names)] + [{"name": "Date effects", "m0": "Yes", "_foot": True}, {"name": "Units", "m0": f"{units:,}", "_foot": True}, {"name": "Instruments", "m0": str(Zz.shape[1]), "_foot": True}, {"name": "Hansen J, p", "m0": num(pj, 3), "_foot": True}, {"name": "AR(1), p", "m0": num(ar[1][1], 3), "_foot": True}, {"name": "AR(2), p", "m0": num(ar[2][1], 3), "_foot": True}], kind="coef", note=f"Two-step, standard errors in brackets with Windmeijer's correction. Instruments collapsed, past values 2 to {L}. {STARS}")
    a.said = f"{f.label(y)} keeps {b[0]:.0%} of its level from one date to the next. " + (f"One more {f.label(xs[0])} goes with {num(abs(b[1]), digits(b[1]))} {'more' if b[1] > 0 else 'less'} at once{f', and {num(abs(b[1] / (1 - b[0])), digits(b[1]))} in the long run' if b[0] < 0.98 else ''}." if p[1] < 0.05 else f"No clear link with {f.label(xs[0])}.")
    a.write = f"Two-step {'system' if system else 'difference'} GMM gave a coefficient of {b[0]:.3f} (SE = {se[0]:.3f}) on the lagged dependent variable and {num(b[1], digits(b[1]))} (SE = {num(se[1], digits(b[1]))}, {p_text(p[1])}) on {f.label(xs[0])}. Hansen's J test: {p_text(pj)}; AR(2): {p_text(ar[2][1])}; {Zz.shape[1]} instruments, {units} units."
    a.check("Between the two wrong answers", min(fe, ols) - 0.05 <= b[0] <= max(fe, ols) + 0.05, f"Fixed effects give {fe:.2f}, which is too low, and plain regression {ols:.2f}, too high. The right answer lies between. This one is {b[0]:.2f}.", "" if min(fe, ols) - 0.05 <= b[0] <= max(fe, ols) + 0.05 else "Do not trust it. Try the other method or fewer past values")
    a.check("No memory at two steps", not ar[2][1] < 0.05, f"AR(2): {p_text(ar[2][1])}. At one step memory is expected.", "" if not ar[2][1] < 0.05 else "The instruments are not valid. Add another past value of Y as an explanation")
    a.check("Instruments agree", bool(0.05 <= pj), f"Hansen's J: {p_text(pj)}. Close to 1 would mean too many instruments.", "" if pj >= 0.05 else "They contradict each other. Change the method or the past values used")
    a.check("Few instruments", Zz.shape[1] < units, f"{Zz.shape[1]} instruments for {units} units.")
    a.fact("lag", "Share kept from the date before", b[0], "d3")
    a.fact("b", f"Effect of {f.label(xs[0])}", b[1], "g")
    a.limits = [f"{', '.join(f.label(x) for x in xs)} {'is' if len(xs) == 1 else 'are'} taken not to react to surprises in {f.label(y)}. If {'it does' if len(xs) == 1 else 'they do'}, the answer is wrong."]
    a.sources = ["Arellano and Bond (1991)", "Blundell and Bond (1998)", "Windmeijer (2005)", "Roodman (2009)"]
    a.more["stata"] = f"xtset {o['unit']} {o['time']}\nxtabond2 {y} L.{y} {' '.join(xs)} i.{o['time']}, gmm(L.{y}, lag(1 {L - 1}) collapse) iv({' '.join(xs)} i.{o['time']}) twostep robust{'' if system else ' noleveleq'}"


@study("known_models", "regression", "Units over time", "How much of a stock's return do the known factors explain?", "CAPM, three, four, five and six factors side by side", (In("name", "Stock or fund", "names"), In("from_", "From", "date", optional=True), In("to", "To", "date", optional=True)), needs_data=False, words="capm fama french three factor five factor carhart alpha beta asset pricing")
def known_models(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """The same returns explained by the market alone, then by three, four, five and six factors, in one table. The common finance thesis question: which model fits, and is there return left over?"""
    import statsmodels.api as sm

    from app.services.shared.market import by_quotes, matrix
    from app.services.shared.prices import normalize_symbol

    from ..data_loader import load_factor_returns

    sym = normalize_symbol(o["name"][0])
    if sym not in by_quotes()[0]:
        raise Cannot(f"There are no prices for {sym}")
    px = matrix([sym], "Close")[sym].dropna()
    px.index = pd.to_datetime(px.index)
    fac = load_factor_returns().set_index("date")
    m = px.resample("ME").last().pct_change().dropna().rename("r")
    fm = (1 + fac).resample("ME").prod(min_count=15) - 1
    col = {k.lower().replace("-", "_"): k for k in fm}
    want = [col.get(k) for k in ("mkt_rf", "smb", "hml", "umd", "rmw", "cma")]
    if None in want or "rf" not in col:
        raise Cannot("The factor file is not on this machine. It loads on the Factors page")
    d = pd.concat([m, fm[[*want, col["rf"]]]], axis=1).dropna().loc[o["from_"] or None : o["to"] or None]
    if len(d) < 36:
        raise Cannot(f"Only {len(d)} months. At least 36 are needed")
    y = d["r"] - d[col["rf"]]
    mk, smb, hml, mom, rmw, cma = want
    sets = {"CAPM": [mk], "3 factors": [mk, smb, hml], "4 factors": [mk, smb, hml, mom], "5 factors": [mk, smb, hml, rmw, cma], "6 factors": [mk, smb, hml, rmw, cma, mom]}
    lag = int(np.floor(4 * (len(d) / 100) ** (2 / 9)))
    fits = [sm.OLS(y, sm.add_constant(d[c])).fit(cov_type="HAC", cov_kwds={"maxlags": lag, "use_correction": True}, use_t=True) for c in sets.values()]
    lab = {"const": "Left over a month, % (alpha)", mk: "Market", smb: "Small less big (SMB)", hml: "Cheap less dear (HML)", rmw: "Profitable less weak (RMW)", cma: "Careful less eager to invest (CMA)", mom: "Winners less losers (MOM)"}
    cell = lambda q, k: {"b": q.params[k] * (100 if k == "const" else 1), "se": q.bse[k] * (100 if k == "const" else 1), "p": q.pvalues[k], "t": q.tvalues[k]}  # noqa: E731
    a.table("models", f"{sym}, monthly return above cash", [("name", "", "text"), *((f"m{i}", k, "coef") for i, k in enumerate(sets))], [{"name": v, **{f"m{i}": cell(q, k) for i, q in enumerate(fits) if k in q.params}} for k, v in lab.items()] + [{"name": "Adjusted R²", **{f"m{i}": num(q.rsquared_adj, 3) for i, q in enumerate(fits)}, "_foot": True}, {"name": "BIC (lower is better)", **{f"m{i}": num(q.bic, 1) for i, q in enumerate(fits)}, "_foot": True}, {"name": "Months", **{f"m{i}": str(len(d)) for i in range(len(fits))}, "_foot": True}], kind="coef", note=f"Newey-West standard errors in brackets, {lag} months. {STARS} Factors from Kenneth French's library, {d.index[0]:%b %Y} to {d.index[-1]:%b %Y}.")
    a.chart("fit", "Share of its moves explained", "bars", items=[{"label": k, "value": q.rsquared_adj} for k, q in zip(sets, fits, strict=True)], **{"as": "pct"}, ylabel="Adjusted R²")
    a.chart("left", "Return left over a year", "forest", rows=[{"label": k, "estimate": q.params["const"] * 1200, "lo": q.conf_int().loc["const", 0] * 1200, "hi": q.conf_int().loc["const", 1] * 1200} for k, q in zip(sets, fits, strict=True)], ref=0, xlabel="% a year")
    best = list(sets)[int(np.argmin([q.bic for q in fits]))]
    q = fits[list(sets).index(best)]
    an = q.params["const"] * 12
    a.said = f"{best} explains {sym} best for its size ({q.rsquared_adj:.0%} of its moves). A return of {an:+.1%} a year is left over, " + ("more than chance would usually give." if q.pvalues["const"] < 0.05 else "which could be chance.")
    a.write = f"The {best} model had the lowest BIC (adjusted R² = {q.rsquared_adj:.3f}). Its alpha was {q.params['const'] * 100:.2f}% a month (t = {q.tvalues['const']:.2f}), and the market beta {q.params[mk]:.2f}."
    a.check("The same factor story in every column", max(abs(x.params[mk] - fits[0].params[mk]) for x in fits) < 0.3, f"The market beta runs from {min(x.params[mk] for x in fits):.2f} to {max(x.params[mk] for x in fits):.2f}.")
    a.fact("alpha", "Alpha a month, %", q.params["const"] * 100)
    a.fact("beta", "Market beta", q.params[mk])
    a.fact("r2", "Adjusted R²", q.rsquared_adj, "pct")
    a.limits = ["A stock chosen because it did well will show a return left over. That is the choice, not skill.", "Prices here hold names that still trade, so failures are missing."]
    a.sources = ["Fama and French (1993, 2015)", "Carhart (1997)"]
    hand("months", lambda: d[[*want]].assign(excess=y).rename_axis("month").reset_index())
    a.code = f"""import pandas as pd, statsmodels.api as sm
m = pd.read_csv("months.csv")
print(sm.OLS(m['excess'], sm.add_constant(m[{sets[best]}])).fit(cov_type='HAC', cov_kwds={{'maxlags': {lag}, 'use_correction': True}}, use_t=True).summary())  # {best}"""


@study("one_line", "regression", "Explain a number", "I know the command", "One line, as in Stata", (In("line", "Command", "text", help="reg wage educ exper, fe(industry) cluster(firm)"),), words="stata command reg xtreg reghdfe logit probit ttest tab summarize")
def one_line(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Type it. reg, areg, reghdfe, xtreg, logit, probit, poisson, ttest, tabulate, summarize, pwcorr, oneway, ranksum and alpha are understood."""
    id, given = read_line(o["line"], f)
    from . import run

    got = run(id, f, given)
    for k, v in got.items():
        setattr(a, k, v)
    a.more["as"] = {"study": id, "options": given}


def read_line(line: str, f: Frame) -> tuple[str, dict[str, Any]]:
    """A Stata command as a study and its settings."""
    head, _, tail = " ".join(line.split()).partition(",")
    head = re.sub(r"\s(if|in)\s.*$", lambda m: (_ for _ in ()).throw(Cannot("Leave rows out on the Data page, not with if or in")), head)
    words = head.split()
    if not words:
        raise Cannot("Type a command, such as reg wage educ")
    cmd, rest = words[0].lower(), [w for w in words[1:]]
    opts = {k.lower(): v for k, v in re.findall(r"(\w+)(?:\(([^)]*)\))?", tail)}
    lower = {c.lower(): c for c in f.df}

    def col(w: str) -> str:
        w = re.sub(r"^(i|c|b\d+)\.", "", w)
        if w.lower() not in lower:
            raise Cannot(f"There is no column {w}. Did you mean {closest(w, list(f.df))}?")
        return lower[w.lower()]

    if "if" in words:
        raise Cannot("Leave rows out on the Data page, not with if")
    vce = opts.get("vce", "") or ""
    unit = opts.get("cluster") or (vce.split(None, 1)[1] if vce.startswith("cluster") else "")
    names = [col(w) for w in rest]
    clust = [col(w) for w in unit.split()] if unit else []
    errors = "two" if len(clust) > 1 else "cluster" if clust else "robust" if "robust" in opts or "r" in opts or vce == "robust" else "plain"
    if cmd in ("reg", "regress", "areg", "reghdfe", "xtreg", "feols"):
        fe = [col(w) for w in (opts.get("absorb") or opts.get("fe") or opts.get("a") or "").split()]
        if len(names) < 2:
            raise Cannot("Name what to explain, then what explains it")
        return "regression", {"y": names[0], "x": names[1:2], "controls": names[2:], "fe": fe, "unit": clust[0] if clust else None, "time": clust[1] if len(clust) > 1 else None, "errors": errors, "steps": False}
    if cmd in ("logit", "logistic", "probit", "poisson", "nbreg", "ologit"):
        return "yes_no", {"y": names[0], "x": names[1:], "kind": {"logistic": "logit", "nbreg": "negbin", "ologit": "ordered"}.get(cmd, cmd), "unit": clust[0] if clust else None}
    if cmd == "qreg":
        return "quantiles", {"y": names[0], "x": names[1], "controls": names[2:]}
    if cmd in ("ttest", "ranksum"):
        by = opts.get("by")
        if not by:
            raise Cannot(f"{cmd} needs by(), such as {cmd} score, by(gender)")
        return ("two_groups" if cmd == "ttest" else "two_groups_ranks"), {"y": names[0], "by": col(by)}
    if cmd in ("oneway", "kwallis"):
        by = names[1] if len(names) > 1 else col(opts.get("by") or "")
        return ("more_groups" if cmd == "oneway" else "more_groups_ranks"), {"y": names[0], "by": by}
    if cmd in ("tab", "tabulate"):
        return ("two_answers", {"row": names[0], "col": names[1]}) if len(names) > 1 else ("answers", {"col": names[0]})
    if cmd in ("sum", "summarize", "su"):
        return "first_table", {"cols": names or [c for c in f.df if f.kind(c) in NUMERIC]}
    if cmd in ("pwcorr", "corr", "correlate", "spearman"):
        return "together", {"cols": names, "how": "spearman" if cmd == "spearman" else "pearson"}
    if cmd == "alpha":
        return "reliability", {"cols": names}
    if cmd == "stcox":
        raise Cannot("Use the study \"How long until it happens\", which asks for the time and the event")
    raise Cannot(f"{cmd} is not known here. reg, areg, reghdfe, xtreg, logit, probit, poisson, nbreg, ologit, qreg, ttest, ranksum, oneway, kwallis, tab, sum, corr, spearman and alpha are")


def closest(w: str, names: list[str]) -> str:
    from difflib import get_close_matches

    return (get_close_matches(w, names, 1, 0.3) or names)[0]
