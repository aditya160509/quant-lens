"""What was answered: one question, several, tick boxes, ranks, and the first table of a paper."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from .base import GROUPS, NUMERIC, Answer, Cannot, Frame, In, num, p_text, study


def shares(f: Frame, col: str) -> pd.DataFrame:
    """Count and share of each answer, an ordered scale in its order with unused answers kept."""
    s = f.groups(col).dropna()
    counts = s.value_counts()
    if f.kind(col) == "scale" or f.words(col):
        order = [f.words(col).get(k, k) for k in sorted(set(f.words(col)) | set(f.levels(col)), key=lambda v: float(v) if v.replace(".", "", 1).replace("-", "", 1).isdigit() else 0)]
        counts = counts.reindex(list(dict.fromkeys(order))).fillna(0).astype(int)
    return pd.DataFrame({"answer": counts.index.astype(str), "count": counts.to_numpy(), "share": counts.to_numpy() / max(1, len(s))})


def reading(f: Frame, col: str, t: pd.DataFrame, n: int) -> str:
    """The two lines under a table that a project report asks for."""
    top = t.sort_values("count", ascending=False, kind="stable").reset_index(drop=True)
    said = f"{top['share'][0]:.1%} of the {n} respondents chose {top['answer'][0]}"
    if len(top) > 1:
        said += f", followed by {top['answer'][1]} ({top['share'][1]:.1%})"
    if len(top) > 2 and top["count"].iloc[-1] < top["count"][0]:
        said += f". The least chosen was {top['answer'].iloc[-1]} ({top['share'].iloc[-1]:.1%})"
    if f.kind(col) == "scale" and pd.api.types.is_numeric_dtype(f.df[col]):
        x = f.df[col].dropna()
        words = f.words(col)
        near = words.get(str(round(x.mean())), "")
        said += f". The average answer is {x.mean():.2f}" + (f", closest to {near}" if near else "")
    return said + "."


@study("answers", "survey", "Describe", "What did people answer?", "Frequency table", (In("col", "Question", takes=(*GROUPS, "number", "text")), In("missing", "Show missing answers", "flag", False, more=True)), words="percentage analysis frequency demographic profile count")
def answers(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """How many gave each answer, with the share, a chart and a reading. The usual table for each question of a project report."""
    c = o["col"]
    if f.kind(c) == "number" and f.df[c].nunique() > 15:
        return numbers(f, c, a)
    t = shares(f, c)
    n = int(t["count"].sum())
    if len(t) > 40:
        raise Cannot(f"{f.label(c)} has {len(t)} different answers. Put them in groups first, on the Data page")
    rows = [{**r, "sum": s} for r, s in zip(t.to_dict("records"), t["share"].cumsum(), strict=True)] + [{"answer": "Total", "count": n, "share": 1.0, "sum": None, "_total": True}]
    lost = int(f.df[c].isna().sum())
    if o["missing"] and lost:
        rows.append({"answer": "Not answered", "count": lost, "share": None, "sum": None})
    ordered = f.kind(c) == "scale"
    a.table("answers", f.label(c), [("answer", "Answer", "text"), ("count", "Respondents", "n"), ("share", "Share", "pct"), *([("sum", "Running total", "pct")] if ordered else [])], rows, note=f"{lost} did not answer." if lost else "")
    a.chart("answers", f.label(c), "bars", items=[{"label": r["answer"], "value": r["share"]} for r in t.to_dict("records")], **{"as": "pct"}, ylabel="Share of respondents")
    a.said = a.write = reading(f, c, t, n)
    top = t.loc[t["count"].idxmax()]
    a.fact("top", "Most common answer", top["answer"], "text")
    a.fact("top_share", "Its share", top["share"], "pct")
    a.fact("n", "Respondents", n, "n")
    a.limits = ["It describes the people who answered. Whether others would answer the same depends on how they were chosen."]
    a.code = f"df['{c}'].value_counts(normalize=True)"


def numbers(f: Frame, c: str, a: Answer) -> None:
    x = f.number(c).dropna()
    a.table("answers", f.label(c), [("what", "", "text"), ("value", "Value", "d2")], [{"what": k, "value": v} for k, v in (("Respondents", len(x)), ("Mean", x.mean()), ("Standard deviation", x.std()), ("Lowest", x.min()), ("Middle", x.median()), ("Highest", x.max()))])
    a.chart("spread", f.label(c), "hist", values=x.tolist(), xlabel=f.label(c))
    a.said = a.write = f"The average {f.label(c)} is {num(x.mean())} (standard deviation {num(x.std())}). Half of the {len(x)} respondents are below {num(x.median())}, and answers run from {num(x.min())} to {num(x.max())}."
    a.fact("mean", "Mean", x.mean())
    a.fact("n", "Respondents", len(x), "n")
    a.code = f"df['{c}'].describe()"


@study("agreement", "survey", "Describe", "How much do they agree, question by question?", "Mean, standard deviation and rank of scale questions", (In("cols", "Questions on the same scale", "columns", takes=("scale", "number")),), words="likert mean score rank weighted average")
def agreement(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Several questions on one scale beside each other: the share of each answer, the average, and the order from most to least agreed."""
    cols = o["cols"]
    if len(cols) < 2:
        raise Cannot("Choose at least two questions")
    d = {c: f.number(c).dropna() for c in cols}
    codes = sorted({float(v) for x in d.values() for v in x.unique()} | {float(k) for c in cols for k in f.words(c)})
    if len(codes) > 11:
        raise Cannot("These are not on one scale. They have more than 11 different answers")
    words = next((f.words(c) for c in cols if f.words(c)), {})
    names = [words.get(f"{v:g}", f"{v:g}") for v in codes]
    rows = [{"question": f.label(c), "n": len(x), "mean": x.mean(), "sd": x.std(), **{f"a{i}": float((x == v).mean()) for i, v in enumerate(codes)}} for c, x in d.items()]
    rank = pd.Series([r["mean"] for r in rows]).rank(ascending=False, method="min")
    for r, k in zip(rows, rank, strict=True):
        r["rank"] = int(k)
    a.table("agreement", "Answers by question", [("question", "Question", "text"), *((f"a{i}", n, "pct0") for i, n in enumerate(names)), ("mean", "Mean", "d2"), ("sd", "SD", "d2"), ("rank", "Rank", "n")], rows, note=f"N = {min(r['n'] for r in rows)}" + (f" to {max(r['n'] for r in rows)}" if len({r['n'] for r in rows}) > 1 else "") + ". SD is the standard deviation.")
    a.chart("agreement", "Answers by question", "stacked", rows=[{"label": r["question"], "parts": {n: r[f"a{i}"] for i, n in enumerate(names)}} for r in sorted(rows, key=lambda r: r["rank"])], order=names)
    hi, lo = max(rows, key=lambda r: r["mean"]), min(rows, key=lambda r: r["mean"])
    a.said = a.write = f"Respondents scored \"{hi['question']}\" highest (M = {hi['mean']:.2f}, SD = {hi['sd']:.2f}) and \"{lo['question']}\" lowest (M = {lo['mean']:.2f}, SD = {lo['sd']:.2f}), on a scale from {codes[0]:g} to {codes[-1]:g}."
    a.fact("highest", "Highest mean", hi["mean"])
    a.fact("lowest", "Lowest mean", lo["mean"])
    a.limits = ["Two questions with close averages may not really differ. Compare them with the paired test before writing that one matters more."]
    a.check("Same direction", None if len({np.sign(np.corrcoef(*pd.concat([d[cols[0]], d[c]], axis=1).dropna().T.to_numpy())[0, 1]) for c in cols[1:]}) == 1 else False, "All questions should run the same way, from low to high agreement.", "Turn the questions asked the other way round on the Data page")
    a.code = f"df[{cols}].agg(['mean', 'std']).T"


@study("ticked", "survey", "Describe", "Which of several choices did they tick?", "Multiple response table", (In("cols", "Yes or no columns", "columns", takes=("yesno",)),), words="multiple response checkbox")
def ticked(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """For questions where people may tick more than one. The shares add to more than 100%, because each is out of all people."""
    d = pd.DataFrame({c: f.number(c) for c in o["cols"]}).dropna(how="all")
    lab = {c: f.label(c).split(": ")[-1] for c in d}
    rows = sorted(({"choice": lab[c], "count": int(d[c].sum()), "share": d[c].mean(), "of_ticks": d[c].sum() / d.sum().sum()} for c in d), key=lambda r: -r["count"])
    a.table("ticked", "Choices ticked", [("choice", "Choice", "text"), ("count", "Respondents", "n"), ("share", "Share of people", "pct"), ("of_ticks", "Share of ticks", "pct")], rows, note=f"{len(d)} people ticked {d.sum(axis=1).mean():.1f} choices on average.")
    a.chart("ticked", "Choices ticked", "bars", items=[{"label": r["choice"], "value": r["share"]} for r in rows], **{"as": "pct"}, ylabel="Share of people")
    a.said = a.write = f"{rows[0]['choice']} was ticked most, by {rows[0]['share']:.1%} of the {len(d)} respondents, and {rows[-1]['choice']} least ({rows[-1]['share']:.1%})."
    a.fact("top_share", "Share for the first", rows[0]["share"], "pct")
    a.code = f"df[{o['cols']}].mean().sort_values(ascending=False)"


@study("ranking", "survey", "Describe", "What matters most to them?", "Garrett ranking and weighted average rank", (In("cols", "One column for each thing ranked", "columns", takes=NUMERIC), In("how", "Method", "choice", "garrett", (("garrett", "Garrett's ranking"), ("weighted", "Weighted average rank")))), words="henry garrett ranking factors priority preference", mistakes=("1 must stand for the first choice in every column",))
def ranking(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """For questions that ask people to put things in order, 1 for the first. Garrett's method turns each rank into a score so that the first places count more."""
    d = pd.DataFrame({c: f.number(c) for c in o["cols"]}).dropna()
    k = len(d.columns)
    if k < 3:
        raise Cannot("Ranking needs at least three things")
    if d.empty or d.min().min() < 1 or d.max().max() > k:
        raise Cannot(f"Ranks must run from 1 to {k}, one for each thing")
    # Garrett's table is the normal curve with a spread of 20 around 50, cut at 0 and 100.
    score = {r: float(np.clip(round(50 + 20 * stats.norm.ppf(1 - (r - 0.5) / k)), 0, 100)) if o["how"] == "garrett" else float(k + 1 - r) for r in range(1, k + 1)}
    s = d.apply(lambda x: x.round().map(score))
    rows = sorted(({"thing": f.label(c), "mean": s[c].mean(), "average_rank": d[c].mean(), "first": (d[c] == 1).mean()} for c in d), key=lambda r: -r["mean"])
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    a.table("ranking", "Order of importance", [("rank", "Rank", "n"), ("thing", "", "text"), ("mean", "Garrett score" if o["how"] == "garrett" else "Weighted score", "d2"), ("average_rank", "Average rank", "d2"), ("first", "Put first by", "pct")], rows, note=f"N = {len(d)}." + (" Scores for ranks 1 to " + f"{k}: {', '.join(f'{v:g}' for v in score.values())}." if o["how"] == "garrett" else ""))
    a.chart("ranking", "Order of importance", "bars", items=[{"label": r["thing"], "value": r["mean"]} for r in rows], **{"as": "d1"}, ylabel="Score")
    w = stats.friedmanchisquare(*d.T.to_numpy())
    a.said = a.write = f"{rows[0]['thing']} matters most (score {rows[0]['mean']:.1f}), then {rows[1]['thing']} ({rows[1]['mean']:.1f}). {rows[-1]['thing']} matters least ({rows[-1]['mean']:.1f})."
    a.check("Do people agree on an order?", w.pvalue < 0.05, f"Friedman's test: chi-square({k - 1}) = {w.statistic:.2f}, {p_text(w.pvalue)}. Agreement between people (Kendall's W) is {w.statistic / (len(d) * (k - 1)):.2f}, from 0 to 1.", "People do not agree, so the order may be chance. Say so")
    a.fact("top", "First", rows[0]["thing"], "text")


@study("first_table", "regression", "Look first", "What do my numbers look like?", "Descriptive statistics and correlations", (In("cols", "Columns", "columns", takes=NUMERIC), In("by", "Split by", takes=GROUPS, optional=True), In("trim", "Trim the outer %", "number", 0, lo=0, hi=10, step=0.5, more=True), In("corr", "With correlations", "flag", True, more=True)), words="summary statistics table 1 mean sd quartile")
def first_table(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """The first table of nearly every paper: how many, average, spread and quartiles, then how the columns move together."""
    d = pd.DataFrame({c: f.number(c) for c in o["cols"]})
    raw = d
    if o["trim"]:
        d = d.apply(lambda s: s.clip(s.quantile(o["trim"] / 100), s.quantile(1 - o["trim"] / 100)))
    q = d.quantile([0.25, 0.5, 0.75])
    rows = [{"name": f.label(c), "n": int(d[c].notna().sum()), "mean": d[c].mean(), "sd": d[c].std(), "min": d[c].min(), "p25": q[c][0.25], "p50": q[c][0.5], "p75": q[c][0.75], "max": d[c].max(), "skew": d[c].skew(), "kurt": d[c].kurt()} for c in d]
    a.table("describe", "Summary statistics", [("name", "", "text"), ("n", "N", "n"), ("mean", "Mean", "g"), ("sd", "SD", "g"), ("min", "Min", "g"), ("p25", "25%", "g"), ("p50", "Median", "g"), ("p75", "75%", "g"), ("max", "Max", "g"), ("skew", "Skew", "d2"), ("kurt", "Kurtosis", "d2")], rows, note=(f"Values are pulled in to the {o['trim']:g}% and {100 - o['trim']:g}% points. " if o["trim"] else "") + "Kurtosis is measured from the normal curve, which has 0.")
    if o["by"]:
        g = f.groups(o["by"])
        a.table("by", f"By {f.label(o['by'])}", [("name", "", "text"), *((f"g{i}", k, "g") for i, k in enumerate(sorted(g.dropna().unique())))], [{"name": f.label(c), **{f"g{i}": d.loc[g == k, c].mean() for i, k in enumerate(sorted(g.dropna().unique()))}} for c in d], note="Averages.")
    if o["corr"] and len(d.columns) > 1:
        r = d.corr()
        a.chart("corr", "Correlations", "heat", rows=[f.label(c) for c in d], cols=[f.label(c) for c in d], values=r.to_numpy().tolist(), centered=True, **{"as": "d2"})
        high = [(r.iloc[i, j], i, j) for i in range(len(r)) for j in range(i) if abs(r.iloc[i, j]) > 0.8]
        for v, i, j in sorted(high, key=lambda x: -abs(x[0]))[:3]:
            a.check("Two columns say the same", False, f"{f.label(d.columns[i])} and {f.label(d.columns[j])} move together almost fully (r = {v:.2f}).", "Use one of them as an explanation, not both")
    wild = [c for c in raw if raw[c].nunique() > 10 and raw[c].kurt() > 20]
    a.check("Extreme values", not wild, f"{', '.join(f.label(c) for c in wild[:4])} {'has' if len(wild) == 1 else 'have'} a few very extreme values." if wild else "No column is ruled by a few extreme values.", "Trim 1% at each end and see whether the averages change" if wild else "")
    a.said = a.write = f"The sample has {len(d)} rows. " + " ".join(f"{r['name']} averages {num(r['mean'], 2)} (SD {num(r['sd'], 2)})." for r in rows[:3])
    for r, c in zip(rows, d, strict=True):
        a.fact(f"mean_{c}", f"Mean of {r['name']}", r["mean"], "g")
        a.fact(f"sd_{c}", f"SD of {r['name']}", r["sd"], "g")
    a.code = f"df[{o['cols']}].describe().T\ndf[{o['cols']}].corr()"
