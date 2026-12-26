"""Do several questions measure one idea: reliability, factors found, factors confirmed, and what can fake a result."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import optimize, stats

from ..desk.cleaning import longest_run
from .base import GROUPS, NUMERIC, Answer, Cannot, Frame, In, num, p_text, study


def ideas(text: str, f: Frame) -> dict[str, list[str]]:
    """`Trust = q1, q2, q3` on each line."""
    out: dict[str, list[str]] = {}
    for line in filter(str.strip, str(text or "").replace(";", "\n").splitlines()):
        name, eq, rest = line.replace("=~", "=").partition("=")
        cols = [c.strip() for c in rest.replace("+", ",").split(",") if c.strip()]
        if not eq or not cols or not name.strip():
            raise Cannot(f"\"{line.strip()}\" is not complete. Write it as Trust = q1, q2, q3")
        if missing := [c for c in cols if c not in f.df]:
            raise Cannot(f"The data has no column {missing[0]}")
        out[name.strip()] = cols
    if not out:
        raise Cannot("Say which questions belong to which idea")
    if doubled := [c for c, k in pd.Series(sum(out.values(), [])).value_counts().items() if k > 1]:
        raise Cannot(f"{f.label(doubled[0])} belongs to two ideas. Give it to one")
    return out


def alpha(x: np.ndarray) -> float:
    k = x.shape[1]
    return k / (k - 1) * (1 - x.var(axis=0, ddof=1).sum() / x.sum(axis=1).var(ddof=1))


def omega(x: np.ndarray) -> float:
    """McDonald's omega from one factor fitted by least residuals."""
    r = np.cov(x, rowvar=False)
    load = one_factor(r)
    return float(load.sum() ** 2 / (load.sum() ** 2 + np.clip(np.diag(r) - load**2, 0, None).sum()))


def one_factor(s: np.ndarray) -> np.ndarray:
    psi = 0.5 * np.diag(s)
    for _ in range(500):
        w, v = np.linalg.eigh(s - np.diag(psi))
        load = v[:, -1] * np.sqrt(max(w[-1], 1e-9))
        new = np.clip(np.diag(s) - load**2, 1e-6, None)
        if np.abs(new - psi).max() < 1e-8:
            break
        psi = new
    return load * np.sign(load.sum() or 1)


@study("reliability", "survey", "Scales", "Do these questions measure one thing?", "Cronbach's alpha and McDonald's omega", (In("cols", "Questions of one idea", "columns", takes=NUMERIC),), words="cronbach alpha reliability internal consistency item total", mistakes=("Turn round the questions asked the other way first, or alpha falls or goes below zero", "Work it out for each idea by itself, not for the whole questionnaire"))
def reliability(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Whether people who agree with one of the questions also agree with the others, and which question weakens the set."""
    cols = o["cols"]
    if len(cols) < 2:
        raise Cannot("Choose at least two questions")
    d = pd.DataFrame({c: f.number(c) for c in cols}).dropna()
    x = d.to_numpy()
    if len(x) < 10:
        raise Cannot(f"Only {len(x)} people answered all of them. At least 10 are needed")
    if (still := x.var(axis=0) == 0).any():
        raise Cannot(f"Everyone gave the same answer to {f.label(cols[int(still.argmax())])}. Leave it out")
    k, al = len(cols), alpha(x)
    # Feldt's range for alpha.
    n = len(x)
    lo, hi = (1 - (1 - al) * stats.f.ppf(q, n - 1, (n - 1) * (k - 1)) for q in (0.975, 0.025))
    corr = np.corrcoef(x, rowvar=False)
    std = k * (r := corr[np.triu_indices(k, 1)].mean()) / (1 + (k - 1) * r)
    total = x.sum(axis=1)
    rows = [{"name": f.label(c), "mean": x[:, i].mean(), "sd": x[:, i].std(ddof=1), "total": np.corrcoef(x[:, i], total - x[:, i])[0, 1], "without": alpha(np.delete(x, i, 1)) if k > 2 else None} for i, c in enumerate(cols)]
    om = omega(x) if k > 2 else None
    a.table("reliability", "Reliability", [("a", "Cronbach's alpha", "d3"), ("std", "On standardised items", "d3"), ("omega", "McDonald's omega", "d3"), ("k", "Items", "n"), ("n", "N", "n")], [{"a": al, "std": std, "omega": om, "k": k, "n": n}], note=f"95% range of alpha {lo:.2f} to {hi:.2f}.")
    a.table("items", "Question by question", [("name", "", "text"), ("mean", "Mean", "d2"), ("sd", "SD", "d2"), ("total", "Corrected item-total correlation", "d3"), ("without", "Alpha if left out", "d3")], rows)
    a.chart("items", "Fit of each question with the rest", "bars", items=[{"label": r["name"], "value": r["total"]} for r in rows], **{"as": "d2"}, ylabel="Correlation with the rest")
    word = "too low to use" if al < 0.6 else "questionable" if al < 0.7 else "acceptable" if al < 0.8 else "good" if al < 0.9 else "very high"
    a.said = f"The {k} questions hang together: {word} (alpha = {al:.2f})." if al >= 0.6 else f"The {k} questions do not measure one thing well enough (alpha = {al:.2f}). Do not add them up."
    a.write = f"Internal consistency was {word}, Cronbach's α = {al:.2f} ({k} items, N = {n})" + (f", McDonald's ω = {om:.2f}." if om else ".")
    worst = min(rows, key=lambda q: q["total"])
    back = [q["name"] for q in rows if q["total"] < 0]
    a.check("All the same way round", not back, f"{', '.join(back[:3])} {'runs' if len(back) == 1 else 'run'} against the others." if back else "Every question runs the same way as the others.", "Turn it round on the Data page, then look again" if back else "")
    if k > 2 and not back:
        helps = worst["without"] is not None and worst["without"] > al + 0.01
        a.check("A weak question", worst["total"] >= 0.3, f"{worst['name']} fits least with the rest (r = {worst['total']:.2f}). Without it alpha is {worst['without']:.2f}.", "" if worst["total"] >= 0.3 else ("Leaving it out helps. Say in the text that you did, and why" if helps else "Leaving it out does not help. Keep it"))
    if al > 0.9:
        a.check("Too alike", None, "Above 0.90 the questions may be asking the same thing in other words.", "A shorter scale would do as well next time")
    a.fact("alpha", "Cronbach's alpha", al)
    if om:
        a.fact("omega", "McDonald's omega", om)
    a.limits = ["A high alpha does not prove that there is only one idea. Look for the factors too.", "It says that the questions agree, not that they measure what you named them."]
    a.code = f"x = df[{cols}].dropna()\nk = x.shape[1]\nk / (k - 1) * (1 - x.var().sum() / x.sum(axis=1).var())"


def varimax(load: np.ndarray, normalise: bool = True) -> np.ndarray:
    h = np.sqrt((load**2).sum(axis=1, keepdims=True)) if normalise else 1.0
    x, (p, k) = load / h, load.shape
    rot, last = np.eye(k), 0.0
    for _ in range(1000):
        y = x @ rot
        u, s, v = np.linalg.svd(x.T @ (y**3 - y * (y**2).sum(axis=0) / p))
        rot = u @ v
        if s.sum() < last * (1 + 1e-10):
            break
        last = s.sum()
    return x @ rot * h


def promax(load: np.ndarray, power: int = 4) -> tuple[np.ndarray, np.ndarray]:
    v = varimax(load)
    q = v * np.abs(v) ** (power - 1)
    u = np.linalg.lstsq(v, q, rcond=None)[0]
    u = u @ np.diag(np.sqrt(np.diag(np.linalg.inv(u.T @ u))))
    inv = np.linalg.inv(u)
    return v @ u, inv @ inv.T


def kmo(r: np.ndarray) -> tuple[float, np.ndarray]:
    inv = np.linalg.inv(r)
    part = -inv / np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    np.fill_diagonal(part, 0)
    off = r - np.eye(len(r))
    return (off**2).sum() / ((off**2).sum() + (part**2).sum()), (off**2).sum(0) / ((off**2).sum(0) + (part**2).sum(0))


@study("factors_found", "survey", "Scales", "Which questions belong together?", "Exploratory factor analysis", (In("cols", "Questions", "columns", takes=NUMERIC), In("n", "How many groups of questions", "number", 0, lo=0, hi=20, step=1, help="0 lets the data decide"), In("how", "Method", "choice", "pca", (("pca", "Principal components (SPSS's own default)"), ("paf", "Principal axis"))), In("turn", "Rotation", "choice", "varimax", (("varimax", "Varimax, groups kept unrelated"), ("promax", "Promax, groups may be related"), ("none", "None"))), In("hide", "Hide loadings below", "number", 0.4, lo=0, hi=0.9, step=0.05, more=True)), words="efa factor analysis kmo bartlett rotated component matrix pca", mistakes=("It needs at least five people for each question, and better ten",))
def factors_found(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Finds which questions are answered alike, so that they can be joined into one score. Used when the groups are not known beforehand."""
    cols = o["cols"]
    d = pd.DataFrame({c: f.number(c) for c in cols}).dropna()
    n, p = d.shape
    if p < 3:
        raise Cannot("Choose at least three questions")
    if n <= p:
        raise Cannot(f"There are {n} people for {p} questions. There must be more people than questions, and better ten times as many")
    if (d.nunique() < 2).any():
        raise Cannot(f"Everyone gave the same answer to {f.label(d.columns[int((d.nunique() < 2).argmax())])}. Leave it out")
    r = np.corrcoef(d.to_numpy(), rowvar=False)
    if np.linalg.det(r) < 1e-14:
        raise Cannot("Two of the questions are copies of each other, or one is the sum of others. Leave one out")
    fit, each = kmo(r)
    chi = -(n - 1 - (2 * p + 5) / 6) * np.linalg.slogdet(r)[1]
    df = p * (p - 1) // 2
    pv = stats.chi2.sf(chi, df)
    val, vec = np.linalg.eigh(r)
    val, vec = val[::-1], vec[:, ::-1]
    rng = np.random.default_rng(0)
    luck = np.quantile([np.linalg.eigvalsh(np.corrcoef(rng.standard_normal((n, p)), rowvar=False))[::-1] for _ in range(200)], 0.95, axis=0)
    by_luck = int(np.argmax(val < luck)) if (val < luck).any() else p
    by_one = int((val > 1).sum())
    k = int(o["n"]) or max(1, by_luck)
    if k >= p:
        raise Cannot("There must be fewer groups than questions")
    if o["how"] == "pca":
        load = vec[:, :k] * np.sqrt(val[:k])
    else:
        comm = 1 - 1 / np.diag(np.linalg.inv(r))
        for _ in range(500):
            w, v = np.linalg.eigh(r - np.diag(1 - comm))
            load = v[:, ::-1][:, :k] * np.sqrt(np.clip(w[::-1][:k], 0, None))
            new = np.clip((load**2).sum(1), 0, 0.999)
            if np.abs(new - comm).max() < 1e-6:
                break
            comm = new
    phi, common = None, (load**2).sum(axis=1)
    if k > 1 and o["turn"] == "varimax":
        load = varimax(load)
    elif k > 1 and o["turn"] == "promax":
        load, phi = promax(load)
    load = load * np.where(load.sum(axis=0) < 0, -1, 1)
    size = (load**2).sum(axis=0)
    turn = np.argsort(-size)
    load, size = load[:, turn], size[turn]
    at = np.abs(load).argmax(axis=1)
    order = sorted(range(p), key=lambda i: (at[i], -abs(load[i, at[i]])))
    names = [f"F{j + 1}" for j in range(k)]
    a.table("loadings", "Which question goes with which group", [("name", "", "text"), *((q, q, "d2") for q in names), ("common", "Communality", "d2")], [{"name": f.label(cols[i]), **{q: load[i, j] if abs(load[i, j]) >= o["hide"] else None for j, q in enumerate(names)}, "common": common[i]} for i in order] + [{"name": "Share of variance", **{q: size[j] / p for j, q in enumerate(names)}, "_total": True}], note=f"{'Principal components' if o['how'] == 'pca' else 'Principal axis'}, {dict(varimax='varimax with Kaiser normalisation', promax='promax', none='not rotated')[o['turn']]}. Loadings below {o['hide']:g} are hidden. N = {n}.")
    a.table("suit", "Is the data fit for it?", [("kmo", "KMO", "d3"), ("chi", "Bartlett's chi-square", "d2"), ("df", "df", "n"), ("p", "Sig.", "p")], [{"kmo": fit, "chi": chi, "df": df, "p": pv}])
    a.table("eigen", "Size of each group", [("i", "", "n"), ("v", "Eigenvalue", "d3"), ("share", "Share of variance", "pct"), ("sum", "Running total", "pct"), ("luck", "From random answers", "d3")], [{"i": i + 1, "v": v, "share": v / p, "sum": val[: i + 1].sum() / p, "luck": luck[i]} for i, v in enumerate(val)])
    a.chart("scree", "How many groups?", "path", series=[{"label": "These answers", "points": [{"x": i + 1, "y": v, "lo": None, "hi": None} for i, v in enumerate(val)]}, {"label": "Random answers", "points": [{"x": i + 1, "y": v, "lo": None, "hi": None} for i, v in enumerate(luck)]}], xlabel="Group", ylabel="Eigenvalue", ribbon=False)
    groups = {q: [f.label(cols[i]) for i in order if at[i] == j and abs(load[i, j]) >= 0.4] for j, q in enumerate(names)}
    a.said = f"The {p} questions fall into {k} group{'s' if k > 1 else ''}, which hold {size.sum() / p if phi is None else common.sum() / p:.0%} of the differences between people. " + " ".join(f"{q}: {', '.join(v[:3])}{' and others' if len(v) > 3 else ''}." for q, v in list(groups.items())[:4] if v)
    a.write = f"The data were suited to factor analysis (KMO = {fit:.2f}; Bartlett's χ²({df}) = {chi:.1f}, {p_text(pv)}). {k} factor{'s' if k > 1 else ''} explained {common.sum() / p:.1%} of the variance."
    if k > 1 and phi is not None:
        a.table("related", "How the groups relate", [("n", "", "text"), *((q, q, "d2") for q in names)], [{"n": names[i], **{names[j]: phi[turn][:, turn][i, j] for j in range(k)}} for i in range(k)])
    a.check("Fit for factor analysis", fit >= 0.6 and pv < 0.05, f"KMO is {fit:.2f}. Above 0.6 is accepted, above 0.8 is good. Bartlett: {p_text(pv)}.", "" if fit >= 0.6 else f"Leave out {f.label(cols[int(each.argmin())])}, which fits worst ({each.min():.2f}), and look again")
    a.check("Enough people", n / p >= 5, f"{n / p:.1f} people for each question.", "" if n / p >= 5 else "With fewer than five the groups may be different in another sample")
    if not o["n"]:
        a.check("How many groups", by_luck == by_one, f"Compared with random answers there are {by_luck}. The old rule (eigenvalue above 1) says {by_one}.", "" if by_luck == by_one else "The first is more reliable. Set the number yourself if your theory says another")
    cross = [f.label(cols[i]) for i in range(p) if (np.abs(load[i]) >= 0.4).sum() > 1]
    weak = [f.label(cols[i]) for i in range(p) if np.abs(load[i]).max() < 0.4]
    if cross or weak:
        a.check("Questions that do not fit", False, "; ".join(x for x in (f"{', '.join(cross[:3])} belong to two groups" if cross else "", f"{', '.join(weak[:3])} to none" if weak else "") if x) + ".", "Leave them out one at a time, and look again after each")
    a.fact("kmo", "KMO", fit)
    a.fact("factors", "Number of factors", k, "n")
    a.fact("variance", "Variance explained", common.sum() / p, "pct")
    a.limits = ["The groups have no names. Naming them is your judgement.", "Confirm the groups on other people, or on the half of them you kept aside."]
    a.code = f"import numpy as np\nr = df[{cols}].corr()\nvalues, vectors = np.linalg.eigh(r)\nprint(values[::-1])  # above 1 each stands for a group of questions"
    a.sources = ["Kaiser (1974)", "Horn (1965), parallel analysis"]


# --- a model of ideas and questions, fitted by maximum likelihood ---------------


def cfa(blocks: list[tuple[np.ndarray, np.ndarray, int]], which: np.ndarray, same_load: bool = False, same_mean: bool = False) -> dict[str, Any]:
    """Confirmatory factor analysis for one or several groups. `blocks` has (covariance, mean, N) of each, `which[i]` the idea of question i. The first question of each idea sets its unit."""
    p, k, G = len(which), int(which.max()) + 1, len(blocks)
    first = np.array([np.flatnonzero(which == j)[0] for j in range(k)])
    free = np.setdiff1d(np.arange(p), first)
    tri = np.tril_indices(k)
    nl, ne, nt, nm = len(free), p, len(tri[0]), p
    L0 = np.zeros((p, k))

    def unpack(t: np.ndarray, g: int) -> tuple[np.ndarray, ...]:
        i = 0 if same_load or g == 0 else nl * g
        lam = L0.copy()
        lam[first, which[first]] = 1
        lam[free, which[free]] = t[i : i + nl]
        i = (nl if same_load else nl * G) + g * (ne + nt)
        e, c = np.exp(t[i : i + ne]), np.zeros((k, k))
        c[tri] = t[i + ne : i + ne + nt]
        return lam, e, c @ c.T, c

    head = (nl if same_load else nl * G) + G * (ne + nt)

    def means(t: np.ndarray, g: int, lam: np.ndarray) -> np.ndarray:
        nu = t[head : head + nm]
        return nu + (lam @ t[head + nm + (g - 1) * k : head + nm + g * k] if g else 0)

    N = sum(b[2] for b in blocks)

    def loss(t: np.ndarray) -> tuple[float, np.ndarray]:
        f, grad = 0.0, np.zeros_like(t)
        for g, (s, m, n) in enumerate(blocks):
            lam, e, phi, c = unpack(t, g)
            sig = lam @ phi @ lam.T + np.diag(e)
            try:
                inv = np.linalg.inv(sig)
            except np.linalg.LinAlgError:
                return 1e10, grad
            sign, ld = np.linalg.slogdet(sig)
            if sign <= 0:
                return 1e10, grad
            diff = m - means(t, g, lam) if same_mean else np.zeros(p)
            total = s + np.outer(diff, diff)
            w = n / N
            f += w * (ld + np.sum(inv * total))
            q = w * (inv - inv @ total @ inv)
            i = 0 if same_load or g == 0 else nl * g
            gl = 2 * q @ lam @ phi
            if same_mean:
                back = -2 * w * inv @ diff
                grad[head : head + nm] += back
                if g:
                    kap = slice(head + nm + (g - 1) * k, head + nm + g * k)
                    grad[kap] += lam.T @ back
                    gl = gl + np.outer(back, t[kap])
            grad[i : i + nl] += gl[free, which[free]]
            i = (nl if same_load else nl * G) + g * (ne + nt)
            grad[i : i + ne] += np.diag(q) * e
            grad[i + ne : i + ne + nt] += (2 * lam.T @ q @ lam @ c)[tri]
        return f, grad

    start = []
    for g in range(1 if same_load else G):
        s = blocks[g][0]
        ld = np.ones(p)
        for j in range(k):
            at = np.flatnonzero(which == j)
            if len(at) > 2:
                one = one_factor(s[np.ix_(at, at)])
                ld[at] = one / (one[0] if abs(one[0]) > 0.05 else 1)
        start.append(np.clip(ld[free], -5, 5))
    for s, _, _ in blocks:
        c = np.linalg.cholesky(np.diag(np.diag(s)[first] * 0.5) + 1e-6 * np.eye(k))
        start += [np.log(np.diag(s) * 0.5), c[tri]]
    if same_mean:
        start += [blocks[0][1], np.zeros(k * (G - 1))]
    t0 = np.concatenate(start)
    got = optimize.minimize(loss, t0, jac=True, method="BFGS", options={"maxiter": 2000, "gtol": 1e-6})
    if got.fun > 1e9 or (not got.success and np.abs(got.jac).max() > 1e-2):
        raise Cannot("The model could not be fitted. An idea with weak or too few questions is the usual cause. Look at the reliability of each idea first")
    sat = sum(n / N * (np.linalg.slogdet(s)[1] + p) for s, _, n in blocks)
    chi = max(0.0, (got.fun - sat) * N)
    df = G * p * (p + 1) // 2 + (G * p if same_mean else 0) - len(t0)
    parts = [unpack(got.x, g) for g in range(G)]
    return {"chi": chi, "df": df, "fun": got.fun, "parts": parts, "x": got.x, "loss": loss, "N": N, "free": free, "first": first, "nl": nl, "head": head}


def fit_words(chi: float, df: int, base_chi: float, base_df: int, n: int, srmr: float) -> dict[str, float]:
    cfi = 1 - max(chi - df, 0) / max(base_chi - base_df, chi - df, 1e-9)
    tli = 1 - ((chi / df - 1) / (base_chi / base_df - 1)) if df else 1.0
    rm = np.sqrt(max(chi - df, 0) / (df * (n - 1))) if df else 0.0

    def edge(q: float) -> float:
        if not df or stats.chi2.cdf(chi, df) < q:
            return 0.0
        lam = optimize.brentq(lambda v: stats.ncx2.cdf(chi, df, v) - q, 1e-9, max(chi * 4, 100))
        return float(np.sqrt(lam / (df * (n - 1))))

    return {"chi": chi, "df": df, "p": stats.chi2.sf(chi, df) if df else 1.0, "ratio": chi / df if df else 0, "cfi": cfi, "tli": tli, "rmsea": rm, "lo": edge(0.95), "hi": edge(0.05), "srmr": srmr}


def fit_table(a: Answer, w: dict[str, float]) -> bool:
    rows = [("Chi-square", w["chi"], "d2", f"df = {w['df']}, {p_text(w['p'])}", None), ("Chi-square / df", w["ratio"], "d2", "below 3", w["ratio"] < 3), ("CFI", w["cfi"], "d3", "above 0.90, better 0.95", w["cfi"] >= 0.9), ("TLI", w["tli"], "d3", "above 0.90, better 0.95", w["tli"] >= 0.9), ("RMSEA", w["rmsea"], "d3", f"below 0.08 (90% range {w['lo']:.3f} to {w['hi']:.3f})", w["rmsea"] <= 0.08), ("SRMR", w["srmr"], "d3", "below 0.08", w["srmr"] <= 0.08)]
    a.table("fit", "How well the model fits", [("name", "", "text"), ("v", "Value", "d3"), ("want", "Usual line", "text"), ("ok", "", "tick")], [{"name": n, "v": v, "want": s, "ok": k} for n, v, _, s, k in rows])
    good = sum(bool(r[4]) for r in rows[2:]) >= 3
    a.check("The model fits", good, f"CFI {w['cfi']:.2f}, TLI {w['tli']:.2f}, RMSEA {w['rmsea']:.3f}, SRMR {w['srmr']:.3f}. These lines are habits, not laws.", "" if good else "Look for a question that belongs to another idea, or to none. Change the model only for a reason you can defend")
    for k, name in (("cfi", "CFI"), ("tli", "TLI"), ("rmsea", "RMSEA"), ("srmr", "SRMR")):
        a.fact(k, name, w[k], "d3")
    return good


@study("factors_confirmed", "survey", "Scales", "Do the questions measure the ideas I meant?", "Confirmatory factor analysis", (In("model", "Ideas and their questions", "text", help="One idea on each line: Trust = q1, q2, q3"),), words="cfa ave composite reliability htmt fornell larcker convergent discriminant validity measurement model")
def factors_confirmed(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Tests the ideas you had before collecting answers. Gives the loadings, composite reliability, AVE, and whether each idea is separate from the others."""
    m = ideas(o["model"], f)
    if any(len(v) < 2 for v in m.values()):
        raise Cannot("Each idea needs at least two questions, better three")
    if len(m) == 1 and len(next(iter(m.values()))) < 4:
        raise Cannot("One idea alone needs at least four questions to be tested")
    cols, names = sum(m.values(), []), list(m)
    d = pd.DataFrame({c: f.number(c) for c in cols}).dropna()
    n, p = d.shape
    if n < max(50, p + 10):
        raise Cannot(f"Only {n} people answered all of the questions. This needs at least {max(50, p + 10)}, better 200")
    which = np.repeat(np.arange(len(m)), [len(v) for v in m.values()])
    s = np.cov(d.to_numpy(), rowvar=False, bias=True)
    got = cfa([(s, d.mean().to_numpy(), n)], which)
    lam, e, phi, _ = got["parts"][0]
    sig = lam @ phi @ lam.T + np.diag(e)
    sd, fs = np.sqrt(np.diag(sig)), np.sqrt(np.diag(phi))
    std = np.array([lam[i, j] * fs[j] / sd[i] for i, j in enumerate(which)])
    # Errors of the free loadings from the curvature of the fit.
    h, x, eps = np.zeros((len(got["x"]),) * 2), got["x"], 1e-5
    for i in range(len(x)):
        step = np.zeros_like(x)
        step[i] = eps
        h[i] = (got["loss"](x + step)[1] - got["loss"](x - step)[1]) / (2 * eps)
    se = np.sqrt(np.clip(np.diag(np.linalg.pinv((h + h.T) / 2 * n / 2)), 0, None))[: got["nl"]]
    z = dict(zip(got["free"], x[: got["nl"]] / np.where(se > 0, se, np.nan), strict=True))
    rs, rm = s / np.sqrt(np.outer(np.diag(s), np.diag(s))), sig / np.outer(sd, sd)
    srmr = float(np.sqrt(((rs - rm)[np.tril_indices(p)] ** 2).mean()))
    base = -(n) * np.linalg.slogdet(rs)[1]
    w = fit_words(got["chi"], got["df"], base, p * (p - 1) // 2, n, srmr)
    link = phi / np.outer(fs, fs)
    cr = [std[which == j].sum() ** 2 / (std[which == j].sum() ** 2 + (1 - std[which == j] ** 2).sum()) for j in range(len(m))]
    ave = [float((std[which == j] ** 2).mean()) for j in range(len(m))]
    a.table("loadings", "Questions and their ideas", [("idea", "Idea", "text"), ("name", "Question", "text"), ("load", "Loading", "d2"), ("z", "z", "d2"), ("p", "p", "p"), ("cr", "Composite reliability", "d2"), ("ave", "AVE", "d2"), ("alpha", "Alpha", "d2")], [{"idea": names[j] if i == 0 or which[i - 1] != j else "", "name": f.label(cols[i]), "load": std[i], "z": z.get(i), "p": 2 * stats.norm.sf(abs(z[i])) if i in z else None, **({"cr": cr[j], "ave": ave[j], "alpha": alpha(d[m[names[j]]].to_numpy())} if i == 0 or which[i - 1] != j else {})} for i, j in enumerate(which)], note=f"Loadings are standardised. The first question of each idea sets its unit, so it has no z. Maximum likelihood, N = {n}.")
    good = fit_table(a, w)
    if len(m) > 1:
        r = np.abs(np.corrcoef(d.to_numpy(), rowvar=False))
        ht = np.full((len(m),) * 2, np.nan)
        for i, j in combinations(range(len(m)), 2):
            wi, wj = r[np.ix_(which == i, which == i)], r[np.ix_(which == j, which == j)]
            ht[j, i] = r[np.ix_(which == i, which == j)].mean() / np.sqrt(wi[np.triu_indices(len(wi), 1)].mean() * wj[np.triu_indices(len(wj), 1)].mean())
        a.table("fornell", "Is each idea separate? Fornell and Larcker", [("n", "", "text"), *((f"c{j}", q, "d2") for j, q in enumerate(names))], [{"n": names[i], **{f"c{j}": np.sqrt(ave[i]) if i == j else link[i, j] for j in range(i + 1)}} for i in range(len(m))], note="The diagonal is the square root of AVE. It should be the largest number in its row and column.")
        a.table("htmt", "Is each idea separate? HTMT", [("n", "", "text"), *((f"c{j}", q, "d2") for j, q in enumerate(names))], [{"n": names[i], **{f"c{j}": ht[i, j] for j in range(i)}} for i in range(len(m))], note="Below 0.85 is clear, below 0.90 is accepted for ideas that are close.")
        worst = np.unravel_index(np.nanargmax(ht), ht.shape)
        a.check("Ideas are separate", ht[worst] < 0.9, f"The closest two are {names[worst[1]]} and {names[worst[0]]} (HTMT = {ht[worst]:.2f}).", "" if ht[worst] < 0.9 else "People do not tell these two apart. Join them, or drop the questions they share")
    low = [names[j] for j in range(len(m)) if ave[j] < 0.5]
    a.check("Questions agree inside each idea", not low, f"AVE is below 0.50 for {', '.join(low)}." if low else "AVE is 0.50 or more for every idea.", ("Accepted by many when composite reliability is above 0.60, as it is here. Say so" if all(cr[names.index(q)] >= 0.6 for q in low) else "Drop the question with the lowest loading and look again") if low else "")
    a.chart("model", "The model", "model", nodes=[{"id": q, "label": q} for q in names] + [{"id": c, "label": f.label(c), "item": True} for c in cols], edges=[{"from": names[j], "to": cols[i], "value": std[i], "p": 0 if i not in z else 2 * stats.norm.sf(abs(z[i]))} for i, j in enumerate(which)])
    a.said = f"The answers {'fit' if good else 'do not fit well'} the {len(m)} idea{'s' if len(m) > 1 else ''} you had in mind. The weakest question is {f.label(cols[int(np.abs(std).argmin())])} (loading {std[int(np.abs(std).argmin())]:.2f})."
    a.write = f"A confirmatory factor analysis showed {'an acceptable' if good else 'a poor'} fit, χ²({w['df']}) = {w['chi']:.2f}, {p_text(w['p'])}, CFI = {w['cfi']:.3f}, TLI = {w['tli']:.3f}, RMSEA = {w['rmsea']:.3f} [{w['lo']:.3f}, {w['hi']:.3f}], SRMR = {srmr:.3f}. Composite reliability ran from {min(cr):.2f} to {max(cr):.2f} and AVE from {min(ave):.2f} to {max(ave):.2f}."
    a.check("Enough people", n >= 200 or n / p >= 10, f"{n} people for {p} questions.", "" if n >= 200 or n / p >= 10 else "Fit numbers jump about in small samples")
    a.limits = ["A model that fits is not the only one that would.", "The method treats answers from 1 to 5 as numbers. With five or more steps that is usually harmless."]
    lines = "\n".join(f"{q} =~ {' + '.join(v)}" for q, v in m.items())
    a.code = f"import semopy\nm = semopy.Model('''\n{lines}\n''')\nm.fit(df)\nprint(m.inspect(std_est=True)); print(semopy.calc_stats(m).T)"
    a.sources = ["Fornell and Larcker (1981)", "Henseler, Ringle and Sarstedt (2015), HTMT", "Hu and Bentler (1999)"]


@study("same_meaning", "survey", "Scales", "Do two groups understand the questions the same way?", "Measurement invariance", (In("model", "Ideas and their questions", "text", help="One idea on each line: Trust = q1, q2, q3"), In("by", "Groups", takes=GROUPS)), words="invariance multigroup configural metric scalar")
def same_meaning(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Before comparing groups on a score, checks that the questions mean the same to both: same ideas, same weight of each question, same starting point."""
    m = ideas(o["model"], f)
    cols = sum(m.values(), [])
    d = pd.DataFrame({c: f.number(c) for c in cols})
    d["_g"] = f.groups(o["by"])
    d = d.dropna()
    parts = [(k, g[cols]) for k, g in d.groupby("_g")]
    if len(parts) < 2 or min(len(g) for _, g in parts) < max(50, len(cols) + 5):
        raise Cannot(f"Each group needs at least {max(50, len(cols) + 5)} people who answered everything. The smallest has {min((len(g) for _, g in parts), default=0)}")
    which = np.repeat(np.arange(len(m)), [len(v) for v in m.values()])
    blocks = [(np.cov(g.to_numpy(), rowvar=False, bias=True), g.mean().to_numpy(), len(g)) for _, g in parts]
    N, p, G = len(d), len(cols), len(parts)
    base = sum(-n * np.linalg.slogdet(s / np.sqrt(np.outer(np.diag(s), np.diag(s))))[1] for s, _, n in blocks)
    bdf, rows, last = G * p * (p - 1) // 2, [], None
    for name, said, kw in (("Same ideas", "configural", {}), ("Same weight of each question", "metric", {"same_load": True}), ("Same starting point", "scalar", {"same_load": True, "same_mean": True})):
        g = cfa(blocks, which, **kw)
        cfi = 1 - max(g["chi"] - g["df"], 0) / max(base - bdf, 1e-9)
        row = {"name": f"{name} ({said})", "chi": g["chi"], "df": g["df"], "cfi": cfi, "rmsea": np.sqrt(max(g["chi"] - g["df"], 0) / (g["df"] * N) * G)}
        if last:
            row |= {"dchi": g["chi"] - last["chi"], "p": stats.chi2.sf(max(g["chi"] - last["chi"], 0), g["df"] - last["df"]), "dcfi": cfi - last["cfi"], "ok": cfi - last["cfi"] >= -0.01}
        else:
            row["ok"] = cfi >= 0.9
        rows.append(row)
        last = row
    a.table("steps", "Step by step", [("name", "", "text"), ("chi", "Chi-square", "d2"), ("df", "df", "n"), ("cfi", "CFI", "d3"), ("rmsea", "RMSEA", "d3"), ("dchi", "Change", "d2"), ("p", "Sig. of change", "p"), ("dcfi", "Change in CFI", "d3"), ("ok", "", "tick")], rows, note="A step holds when CFI falls by no more than 0.01 (Cheung and Rensvold 2002). Groups: " + ", ".join(f"{k}, {len(g)}" for k, g in parts) + ".")
    held = next((i for i, r in enumerate(rows) if not r["ok"]), 3)
    a.said = ("The groups do not even share the same ideas, so their scores cannot be compared.", "The groups share the ideas, but some questions weigh differently. Compare neither links nor averages without care.", "Links between ideas can be compared across the groups. Averages cannot, because the groups start from different points.", "The questions mean the same to every group, so their averages can be compared.")[held]
    a.write = "Measurement invariance: " + "; ".join(f"{r['name'].split('(')[1][:-1]} χ²({r['df']}) = {r['chi']:.2f}, CFI = {r['cfi']:.3f}" + (f", ΔCFI = {num(r['dcfi'], 3)}" if "dcfi" in r else "") for r in rows) + "."
    a.fact("held", "Steps that hold", held, "n")
    a.sources = ["Cheung and Rensvold (2002)"]


@study("one_source", "survey", "Scales", "Could the links come from asking the same people everything at once?", "Harman's test, and better ones", (In("cols", "All questions of the study", "columns", takes=NUMERIC), In("marker", "A question that should not relate to the others", takes=NUMERIC, optional=True)), words="common method bias variance harman marker variable", mistakes=("Harman's test passes nearly every study, so passing it proves little",))
def one_source(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """When one person answers everything in one sitting, answers go together a little for that reason alone. Guides ask for Harman's test. It is given here with what it is worth, and a marker question beside it."""
    d = pd.DataFrame({c: f.number(c) for c in o["cols"]}).dropna()
    if d.shape[1] < 4:
        raise Cannot("Choose all the questions of the study, at least four")
    r = np.corrcoef(d.to_numpy(), rowvar=False)
    first = np.linalg.eigvalsh(r)[-1] / len(r)
    vif = np.diag(np.linalg.inv(r))
    rows = [{"name": "Harman: share of the first factor", "v": first, "want": "below 0.50", "ok": first < 0.5}, {"name": "Largest VIF among the questions", "v": vif.max(), "want": "below 3.3", "ok": vif.max() < 3.3}]
    a.said = f"One factor holds {first:.0%} of the differences, {'below' if first < 0.5 else 'above'} the usual line of 50%. That line catches almost nothing, so it is weak comfort."
    if o["marker"]:
        x = pd.DataFrame({"m": f.number(o["marker"])}).join(d, how="inner").dropna()
        rs = x.corr()["m"].drop("m").abs()
        rm = float(np.sort(rs)[1] if len(rs) > 1 else rs.iloc[0])
        cor = x[list(d)].corr()
        up = np.triu_indices(len(cor), 1)
        raw, adj = cor.to_numpy()[up], (cor.to_numpy()[up] - rm) / (1 - rm)
        t = lambda v: np.abs(v) * np.sqrt((len(x) - 3) / np.clip(1 - v**2, 1e-9, None))  # noqa: E731
        lost = int(((t(raw) > 1.96) & (t(adj) <= 1.96)).sum())
        rows.append({"name": "Marker: links no longer significant once it is taken out", "v": lost, "want": f"few of {len(raw)}", "ok": lost <= 0.1 * len(raw)})
        a.said += f" With the marker question taken out, {lost} of {len(raw)} links stop being significant."
    a.table("bias", "Shared source of the answers", [("name", "", "text"), ("v", "Value", "d2"), ("want", "Usual line", "text"), ("ok", "", "tick")], rows)
    a.write = f"Common method bias was examined with Harman's single-factor test, in which the first factor explained {first:.1%} of the variance" + (f", and with a marker variable, after which {lost} of {len(raw)} correlations lost significance" if o["marker"] else "") + ". Because Harman's test detects bias poorly, the design steps taken are reported too."
    a.check("Better than any test", None, "Name what you did when collecting: no names asked, ideas on separate pages, different answer formats, some facts from another source.", "Write these in the method chapter. They weigh more than a test afterwards")
    a.fact("harman", "Share of the first factor", first, "pct")
    a.sources = ["Podsakoff and others (2003)", "Lindell and Whitney (2001)"]


@study("careless", "survey", "Check", "Who did not answer seriously?", "Careless response checks", (In("cols", "Scale questions, in the order asked", "columns", takes=NUMERIC), In("seconds", "Time taken, in seconds", takes=("number",), optional=True)), words="straight lining speeding attention careless bots ai", mistakes=("Set the rules before you look at the results, and use the same rules for everyone",))
def careless(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Counts people who gave one answer all the way down, answered much faster than the rest, contradicted themselves, or sent the same answers as someone else."""
    cols = o["cols"]
    d = pd.DataFrame({c: f.number(c) for c in cols})
    if len(cols) < 5:
        raise Cannot("Choose at least five questions")
    x = d.to_numpy()
    full = ~np.isnan(x).any(axis=1)
    run = longest_run(x)
    line = max(5, int(np.ceil(0.6 * len(cols))))
    flags = {f"The same answer {line} or more times in a row": run >= line}
    if o["seconds"]:
        t = f.number(o["seconds"])
        flags[f"Faster than half the middle time ({t.median() / 2:.0f} seconds)"] = (t < t.median() / 2).to_numpy()
    z = (x[full] - x[full].mean(0)) / np.where(x[full].std(0) > 0, x[full].std(0), 1)
    far = np.zeros(len(x), bool)
    if full.sum() > 2 * len(cols):
        dist = np.einsum("ij,jk,ik->i", z, np.linalg.pinv(np.cov(z, rowvar=False)), z)
        far[full] = dist > stats.chi2.ppf(0.999, len(cols))
    flags["A pattern unlike anyone else's"] = far
    flags["Exactly the same answers as another person"] = (d.duplicated(keep=False) & full & (run < line)).to_numpy() if len(cols) >= 8 else np.zeros(len(x), bool)
    any2 = np.sum(list(flags.values()), axis=0)
    a.table("flags", "People flagged", [("rule", "Rule", "text"), ("n", "People", "n"), ("share", "Share", "pct")], [{"rule": k, "n": int(v.sum()), "share": v.mean()} for k, v in flags.items()] + [{"rule": "Two rules or more", "n": int((any2 >= 2).sum()), "share": (any2 >= 2).mean(), "_total": True}], note=f"{len(x)} people in all.")
    a.chart("run", "Longest run of one answer", "hist", values=run.tolist(), xlabel="Same answer in a row", mark=line)
    a.said = f"{int((any2 >= 1).sum())} of {len(x)} people break at least one rule and {int((any2 >= 2).sum())} break two. Leaving out those who break two is a careful choice."
    a.write = f"Responses were screened for long runs of one answer{', speed' if o['seconds'] else ''}, unusual patterns and copies. {int((any2 >= 2).sum())} of {len(x)} responses broke two or more rules."
    a.more["rows"] = np.flatnonzero(any2 >= 1).tolist()
    a.more["steps"] = [{"label": "Leave out the ones with a long run", "step": {"op": "careless", "cols": cols, "same": line, **({"seconds": o["seconds"], "fastest": float(f.number(o["seconds"]).median() / 2)} if o["seconds"] else {})}}]
    a.limits = ["Answers written by a machine can pass every one of these checks. Knowing where the people came from is the real protection.", "Someone may honestly give the same answer to every question."]
    a.fact("flagged", "Flagged by two rules", int((any2 >= 2).sum()), "n")
