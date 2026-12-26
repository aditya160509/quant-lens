"""Before and after the questionnaire: how the questions are put, and what the missing answers do to a result."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import NUMERIC, Answer, Cannot, Frame, In, hand, num, p_text, study
from .regression import digits

# idea, what it measures, questions, where it was published
KNOWN = (
    ("Ease of use and usefulness of a technology", "technology app software adoption ease useful acceptance tam", 12, "Davis, F. D. (1989). MIS Quarterly, 13(3), 319-340."),
    ("Use of a technology by consumers (UTAUT2)", "technology app adoption habit price hedonic social influence intention utaut mobile", 28, "Venkatesh, V., Thong, J. Y. L., & Xu, X. (2012). MIS Quarterly, 36(1), 157-178."),
    ("How usable a system is (SUS)", "usability website app system software design", 10, "Brooke, J. (1996). SUS: A quick and dirty usability scale. In Usability Evaluation in Industry, 189-194."),
    ("Quality of a service (SERVQUAL)", "service quality bank hospital hotel retail customer satisfaction reliability empathy", 22, "Parasuraman, A., Zeithaml, V. A., & Berry, L. L. (1988). Journal of Retailing, 64(1), 12-40."),
    ("What customers mean to do next, loyalty", "loyalty recommend word of mouth intention customer switching price", 13, "Zeithaml, V. A., Berry, L. L., & Parasuraman, A. (1996). Journal of Marketing, 60(2), 31-46."),
    ("Trust in a brand and attachment to it", "brand trust loyalty affect commitment", 14, "Chaudhuri, A., & Holbrook, M. B. (2001). Journal of Marketing, 65(2), 81-93."),
    ("Value a buyer sees (PERVAL)", "perceived value price quality emotional social buyer consumer purchase", 19, "Sweeney, J. C., & Soutar, G. N. (2001). Journal of Retailing, 77(2), 203-220."),
    ("Attitude, pressure and control behind an intention", "planned behaviour attitude norm control intention green purchase invest", 0, "Ajzen, I. (1991). Organizational Behavior and Human Decision Processes, 50(2), 179-211."),
    ("Satisfaction with a job (JSS)", "job satisfaction employee pay promotion supervision work", 36, "Spector, P. E. (1985). American Journal of Community Psychology, 13(6), 693-713."),
    ("Commitment to an employer", "organisational organizational commitment employee turnover loyalty affective continuance normative", 24, "Allen, N. J., & Meyer, J. P. (1990). Journal of Occupational Psychology, 63(1), 1-18."),
    ("Engagement at work (UWES-9)", "work engagement employee vigor dedication absorption burnout", 9, "Schaufeli, W. B., Bakker, A. B., & Salanova, M. (2006). Educational and Psychological Measurement, 66(4), 701-716."),
    ("Stress as people feel it (PSS)", "stress anxiety work student perceived", 14, "Cohen, S., Kamarck, T., & Mermelstein, R. (1983). Journal of Health and Social Behavior, 24(4), 385-396."),
    ("Willingness to take money risks", "risk tolerance investor investment behaviour finance portfolio mutual fund", 13, "Grable, J., & Lytton, R. H. (1999). Financial Services Review, 8(3), 163-181."),
    ("What people know about money (three questions)", "financial literacy interest inflation risk investor saving", 3, "Lusardi, A., & Mitchell, O. S. (2011). Journal of Pension Economics & Finance, 10(4), 497-508."),
    ("Five traits of personality in ten questions (BFI-10)", "personality big five traits extraversion openness neuroticism", 10, "Rammstedt, B., & John, O. P. (2007). Journal of Research in Personality, 41(1), 203-212."),
)

LEAD = re.compile(r"\b(don'?t you|do you not|wouldn'?t you|isn'?t it|aren'?t|surely|obviously|clearly|of course|as (we|you|everyone) knows?|do you agree that|how (good|great|bad|poor|excellent|useful) (is|was|are|were)|should not we|would you not)\b", re.I)
LOADED = re.compile(r"\b(terrible|awful|amazing|excellent|fantastic|horrible|unfair|greedy|cheating|wasteful|outdated|world[- ]class|best|worst)\b", re.I)
ALWAYS = re.compile(r"\b(always|never|all|none|every(one|body|thing)?|nobody|only|just)\b", re.I)
VAGUE = re.compile(r"\b(often|regularly|sometimes|frequently|recently|usually|normally|many|few|a lot|good amount|sufficient|adequate|etc)\b", re.I)
NOT = re.compile(r"\b(not|no|never|without|un(able|fair|happy|satisf\w*|likely|safe|clear)|dis(satisf\w*|agree\w*|like\w*)|hardly|cannot|can't|don't|doesn't|isn't|won't)\b", re.I)
SUPPOSE = re.compile(r"\b(if you were|would you (buy|use|pay|switch)|imagine|suppose|in the future)\b", re.I)
TWICE = re.compile(r"\b(and|or|as well as|along with)\b|/", re.I)
FIXED = re.compile(r"\b(yes or no|and/or|agree or disagree|more or less|terms and conditions|research and development|profit and loss|pros and cons|one or more|and so on)\b", re.I)
LONG = re.compile(r"\b[a-z]{14,}\b", re.I)


def faults(q: str) -> list[tuple[str, str]]:
    """What a careful reader would mark in one question, and what to write in its place."""
    out, plain = [], FIXED.sub(" ", q)
    m = TWICE.search(plain)
    if m and len(plain.split()) > 4:
        out.append(("Asks two things", f"Split it at \"{m.group(0).strip()}\". Someone may agree with one half only"))
    if m := LEAD.search(q):
        out.append(("Leads to an answer", f"Take out \"{m.group(0)}\" and ask it the open way"))
    if m := LOADED.search(q):
        out.append(("Uses a loaded word", f"Find a neutral word for \"{m.group(0)}\""))
    if len(NOT.findall(q)) >= 2:
        out.append(("Says no twice", "Turn it into one plain statement"))
    elif m := NOT.search(q):
        out.append(("Is put as a no", "Fine now and then, but mark it to be turned round before you add up a score"))
    if m := ALWAYS.search(q):
        out.append(("Leaves no room", f"\"{m.group(0)}\" makes most people disagree. Say how often or how much"))
    if m := VAGUE.search(q):
        out.append(("Means something else to each", f"Put a number or a time in place of \"{m.group(0)}\", such as \"in the last four weeks\""))
    if m := SUPPOSE.search(q):
        out.append(("Asks about what might be", "People guess badly at what they would do. Ask what they did last time"))
    n = len(q.split())
    if n > 20:
        out.append(("Is long", f"It has {n} words. Aim for under 20"))
    if len(q) > 12 and len(LONG.findall(q)) >= 2:
        out.append(("Uses hard words", f"Say {', '.join(LONG.findall(q)[:2])} in simpler words"))
    return out


@study("wording", "survey", "Before you ask", "Are my questions well put?", "Wording check and known question sets", (
    In("questions", "Your questions", "text", optional=True, help="One on each line. Left empty, the questions in your data are read"), In("about", "What the study is about", "text", optional=True, help="customer loyalty, mobile payment")), needs_data=False,
    words="questionnaire design wording double barreled leading question bias known scales instrument validated items construct", mistakes=("Writing new questions when a tested set exists.", "Changing the words of a tested set and still calling it tested.", "Skipping the trial with five people."))
def wording(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Reads each question the way a strict examiner would: two questions in one, words that push, no said twice, words that mean something else to each person. Then names tested question sets on the same subject, so that you need not write your own."""
    own = [re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", q).strip() for q in (o["questions"] or "").splitlines()]
    asked = [q for q in own if len(q) > 3] or [f.label(c) for c in f.df if f.kind(c) in ("scale", "yesno", "group", "text") and len(f.label(c).split()) >= 4 and not f.info[c].get("from")]
    about = (o["about"] or "") + " " + " ".join(asked)
    if not asked and not o["about"]:
        raise Cannot("Write your questions, one on each line, or say what the study is about")
    rows, clean = [], 0
    for q in asked[:200]:
        got = faults(q)
        hard = [g for g in got if g[0] != "Is put as a no"]
        clean += not hard
        rows += [{"q": q, "what": w, "do": d} for w, d in got]
    words = set(re.findall(r"[a-z]{4,}", about.lower()))
    near = sorted(((sum(w in words or any(x.startswith(w[:6]) for x in words if len(w) > 5) for w in k.split()), i) for i, (_, k, _, _) in enumerate(KNOWN)), reverse=True)
    sets = [KNOWN[i] for s, i in near if s > 0][:6] or list(KNOWN[:6])
    if asked:
        worst = pd.Series([r["what"] for r in rows if r["what"] != "Is put as a no"]).value_counts()
        a.said = f"{clean} of {len(asked)} questions are well put." + (f" The most common fault: {worst.index[0][0].lower()}{worst.index[0][1:]} ({worst.iloc[0]})." if len(worst) else " Try them on five people before you send them out.")
        a.table("faults", "What to change", [("q", "Question", "text"), ("what", "It", "text"), ("do", "Do this", "text")], rows or [{"q": "Nothing to change", "what": "", "do": ""}], "Rules cannot know what you mean. Leave one as it is when you have a reason.")
    else:
        a.said = f"{len(sets)} tested question sets come close to this."
    a.write = "Question wording was checked for double-barrelled, leading, loaded, negative and vague items before the survey was fielded."
    a.table("sets", "Tested sets on this subject", [("name", "What it measures", "text"), ("n", "Questions", "text"), ("from", "Where it was published", "text")], [{"name": n, "n": str(k) if k else "You write them by its rules", "from": s} for n, _, k, s in sets], "Take the questions from the paper itself and cite it. Some sets need the owner's leave. If you change words, check the scale again.")
    if asked:
        a.check("One thing at a time", "Asks two things" not in {r["what"] for r in rows}, "No question asks two things." if "Asks two things" not in {r["what"] for r in rows} else f"{sum(r['what'] == 'Asks two things' for r in rows)} may ask two things.", "" if "Asks two things" not in {r["what"] for r in rows} else "Split them. An answer to both says nothing about either.")
        a.check("Five people have tried it", None, "Nobody but them can tell you which question is not understood.", "Ask each to think aloud while answering.")
        a.fact("clean", "Questions well put", clean, "n")
        a.fact("asked", "Questions read", len(asked), "n")
    a.limits = ["It reads words, not sense. A question can pass and still be a bad one."]
    a.sources = ["Podsakoff, P. M., MacKenzie, S. B., Lee, J. Y., & Podsakoff, N. P. (2003). Common method biases in behavioral research. Journal of Applied Psychology, 88(5), 879-903.", "Krosnick, J. A., & Presser, S. (2010). Question and questionnaire design. In Handbook of Survey Research (2nd ed.), 263-313."]


def _drawn(d: np.ndarray, rng: np.random.Generator, rounds: int = 8) -> np.ndarray:
    """One filled copy: each column with gaps is drawn from rows that look alike, again and again until it settles. Chained equations with predictive mean matching."""
    gap, x = np.isnan(d), d.copy()
    n = len(d)
    for j in np.flatnonzero(gap.any(0)):
        x[gap[:, j], j] = rng.choice(d[~gap[:, j], j], gap[:, j].sum())
    order = sorted(np.flatnonzero(gap.any(0)), key=lambda j: gap[:, j].sum())
    for _ in range(rounds):
        for j in order:
            M = np.column_stack([np.ones(n), np.delete(x, j, 1)])
            have = ~gap[:, j]
            A = M[have].T @ M[have] + 1e-8 * n * np.eye(M.shape[1])
            b = np.linalg.solve(A, M[have].T @ d[have, j])
            e = d[have, j] - M[have] @ b
            s = np.sqrt((e**2).sum() / rng.chisquare(max(have.sum() - M.shape[1], 1)))
            star = b + s * np.linalg.cholesky(np.linalg.inv(A)) @ rng.normal(size=len(b))
            at, want = M[have] @ b, M[~have] @ star
            seq = np.argsort(at)
            near = np.clip(np.searchsorted(at[seq], want) + rng.integers(-3, 3, len(want)), 0, len(seq) - 1)
            x[~have, j] = d[have, j][seq[near]]
    return x


@study("gaps", "regression", "Explain a number", "Answers are missing. Does it change the result?", "Multiple imputation beside the complete rows", (
    In("y", "What to explain", takes=NUMERIC), In("x", "What may explain it", "columns", takes=NUMERIC), In("controls", "Holding constant", "columns", takes=NUMERIC, optional=True), In("also", "Others that help to guess what is missing", "columns", takes=NUMERIC, optional=True, more=True)),
    words="missing data imputation mice listwise deletion mcar mar non response bias", mistakes=("Filling every gap with the average and forgetting it was done.", "Leaving out rows without saying how many."))
def gaps(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Shows how much is missing and whose answers they are, then gives the result three ways: only full rows, gaps filled with the middle value and marked, and gaps drawn twenty times from people who look alike."""
    import statsmodels.api as sm

    use = list(dict.fromkeys([o["y"], *o["x"], *o["controls"]]))
    if o["y"] in o["x"] or o["y"] in o["controls"]:
        raise Cannot(f"{f.label(o['y'])} cannot explain itself")
    more = [c for c in o["also"] or [] if c not in use]
    d = pd.DataFrame({c: f.number(c) for c in [*use, *more]})
    d = d[d[use].notna().any(axis=1)].reset_index(drop=True)
    lost, whole = d[use].isna(), d[use].notna().all(axis=1)
    if not lost.any().any():
        raise Cannot("Nothing is missing in these columns, so there is nothing to compare")
    if whole.sum() < len(use) + 10:
        raise Cannot(f"Only {int(whole.sum())} rows are full, too few to compare with")
    ex = [c for c in use if c != o["y"]]
    k = o["x"][0]
    fit = lambda q: sm.OLS(q[o["y"]], sm.add_constant(q[ex])).fit(cov_type="HC3", use_t=True)  # noqa: E731
    full = fit(d[whole])
    # middle value, with a mark for each column that had gaps; rows without Y stay out
    seen = d[d[o["y"]].notna()]
    marks = pd.DataFrame({f"{c}__gone": seen[c].isna().astype(float) for c in ex if seen[c].isna().any()})
    mid = sm.OLS(seen[o["y"]], sm.add_constant(pd.concat([seen[ex].fillna(seen[ex].median()), marks], axis=1))).fit(cov_type="HC3", use_t=True)
    rng, draws = np.random.default_rng(1), []
    raw = d.to_numpy(float)
    for _ in range(20):
        draws.append(fit(pd.DataFrame(_drawn(raw, rng), columns=d.columns)))
    B, V = np.array([m.params[ex] for m in draws]), np.array([m.bse[ex] ** 2 for m in draws])
    b, within, between = B.mean(0), V.mean(0), B.var(0, ddof=1)
    total = within + 1.05 * between
    grow = 1.05 * between / np.maximum(total, 1e-300)
    n, p_ = len(d), len(ex) + 1
    old = 19 / np.maximum(grow, 1e-9) ** 2
    obs = (n - p_ + 1) / (n - p_ + 3) * (n - p_) * (1 - grow)
    df = 1 / (1 / old + 1 / np.maximum(obs, 1))
    se = np.sqrt(total)
    pv = 2 * stats.t.sf(np.abs(b / se), df)
    rows = [{"name": f.label(c), "m0": {"b": full.params[c], "se": full.bse[c], "p": full.pvalues[c], "t": full.tvalues[c]}, "m1": {"b": mid.params[c], "se": mid.bse[c], "p": mid.pvalues[c], "t": mid.tvalues[c]}, "m2": {"b": b[i], "se": se[i], "p": pv[i], "t": b[i] / se[i]}} for i, c in enumerate(ex)]
    rows.append({"name": "Rows", "m0": int(whole.sum()), "m1": len(seen), "m2": n, "_foot": True, "_as": "n"})
    a.table("three", f"Explaining {f.label(o['y'])}, three ways", [("name", "", "text"), ("m0", "Full rows only", "coef"), ("m1", "Middle value, marked", "coef"), ("m2", "Drawn 20 times", "coef")], rows, "Standard errors in brackets, robust to unequal spread. * p < .05, ** p < .01, *** p < .001.", kind="coef")
    share = lost.mean().sort_values(ascending=False)
    who = []
    for c in use:
        if not lost[c].any():
            continue
        best = (1.0, "")
        for q in [v for v in d if v != c]:
            u, v = d.loc[lost[c], q].dropna(), d.loc[~lost[c], q].dropna()
            if len(u) >= 8 and len(v) >= 8 and np.ptp(np.r_[u, v]) > 0:
                t = stats.ttest_ind(u, v, equal_var=False)
                if np.isfinite(t.pvalue) and t.pvalue < best[0]:
                    best = float(t.pvalue), f"{'More' if t.statistic > 0 else 'Less'} {f.label(q)}"
        who.append({"what": f.label(c), "n": int(lost[c].sum()), "share": float(lost[c].mean()), "who": best[1] if best[0] < 0.05 / max(len(d.columns) - 1, 1) else "No one group stands out", "p": min(1.0, best[0] * max(len(d.columns) - 1, 1)) if best[1] else None})
    a.table("who", "What is missing, and whose", [("what", "", "text"), ("n", "Missing", "n"), ("share", "Share", "pct"), ("who", "Those who left it out have", "text"), ("p", "p, all looked at allowed for", "p")], who)
    a.chart("ways", f"Effect of {f.label(k)}, three ways", "forest", rows=[{"label": w, "estimate": e, "lo": e - q * s, "hi": e + q * s} for w, e, s, q in (("Full rows only", full.params[k], full.bse[k], stats.t.ppf(0.975, full.df_resid)), ("Middle value, marked", mid.params[k], mid.bse[k], 1.97), ("Drawn 20 times", b[0], se[0], stats.t.ppf(0.975, df[0])))], ref=0, xlabel=f"For one more {f.label(k)}")
    apart = abs(b[0] - full.params[k]) / full.bse[k]
    same = np.sign(b[0]) == np.sign(full.params[k]) and (pv[0] < 0.05) == (full.pvalues[k] < 0.05)
    e = digits(b[0])
    a.said = f"{len(d) - int(whole.sum())} of {len(d)} rows have a gap, mostly in {f.label(share.index[0])}. " + (f"The result does not hang on them: {num(full.params[k], e)} with full rows, {num(b[0], e)} with the gaps drawn." if same and apart < 1 else f"Its size hardly moves ({num(full.params[k], e)} with full rows, {num(b[0], e)} with the gaps drawn), but it is clear only {'with full rows' if full.pvalues[k] < 0.05 else 'with the gaps drawn'}." if apart < 1 else f"They matter: the effect of {f.label(k)} is {num(full.params[k], e)} with full rows and {num(b[0], e)} with the gaps drawn.")
    a.write = f"{(~whole).mean():.0%} of cases had missing values. Multiple imputation by chained equations with predictive mean matching (20 imputations, Rubin's rules) gave b = {num(b[0], e)}, SE = {num(se[0], e)}, {p_text(pv[0])} for {f.label(k)}, against b = {num(full.params[k], e)}, {p_text(full.pvalues[k])} for complete cases (n = {int(whole.sum())})."
    a.check("The result does not hang on the gaps", bool(same and apart < 1), f"The two differ by {num(apart, 1)} standard errors.", "" if same and apart < 1 else "Show both, and say who is missing.")
    a.check("Gaps can be guessed from the other columns", None, "Drawing assumes that people who look alike would have answered alike.", "If they left it out because of the answer itself, such as a high income, no method here repairs it.")
    a.fact("b", "Effect, gaps drawn", b[0], "g")
    a.fact("p", "p", pv[0], "p")
    a.fact("lost", "Rows with a gap", (~whole).mean(), "pct")
    a.limits = ["No method knows the missing answers. These show how much they could matter."]
    hand("data", lambda: d)
    a.code = f"""import pandas as pd, statsmodels.api as sm
from statsmodels.imputation.mice import MICE, MICEData
d = pd.read_csv("data.csv")
print(sm.OLS(d["{o['y']}"], sm.add_constant(d[{ex}]), missing="drop").fit(cov_type="HC3").summary())
names = {{c: f"v{{i}}" for i, c in enumerate(d)}}
print(MICE("{'v0'} ~ {' + '.join(f'v{i}' for i in range(1, len(ex) + 1))}", sm.OLS, MICEData(d.rename(columns=names))).fit(10, 20).summary())  # {', '.join(f'v{i} is {c}' for i, c in enumerate(use))}"""
    a.sources = ["Rubin, D. B. (1987). Multiple Imputation for Nonresponse in Surveys. Wiley.", "van Buuren, S., & Groothuis-Oudshoorn, K. (2011). mice: Multivariate imputation by chained equations in R. Journal of Statistical Software, 45(3), 1-67."]
