"""How many answers are enough, asked before collecting them."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import optimize, stats

from .base import Answer, Cannot, Frame, In, study

SIZES = {"t": (0.2, 0.5, 0.8), "anova": (0.1, 0.25, 0.4), "chi": (0.1, 0.3, 0.5), "r": (0.1, 0.3, 0.5), "reg": (0.02, 0.15, 0.35)}


def power(kind: str, n: float, es: float, k: int, level: float) -> float:
    """The chance to find an effect of this size with n people in all."""
    if kind == "t":
        df, nc = n - 2, es * np.sqrt(n) / 2
        c = stats.t.ppf(1 - level / 2, df)
        return float(stats.nct.sf(c, df, nc) + stats.nct.cdf(-c, df, nc))
    if kind == "paired":
        c = stats.t.ppf(1 - level / 2, n - 1)
        return float(stats.nct.sf(c, n - 1, es * np.sqrt(n)) + stats.nct.cdf(-c, n - 1, es * np.sqrt(n)))
    if kind == "anova":
        return float(stats.ncf.sf(stats.f.ppf(1 - level, k - 1, n - k), k - 1, n - k, es**2 * n))
    if kind == "chi":
        return float(stats.ncx2.sf(stats.chi2.ppf(1 - level, k), k, es**2 * n))
    if kind == "r":
        z, c = np.arctanh(es) * np.sqrt(n - 3), stats.norm.ppf(1 - level / 2)
        return float(stats.norm.sf(c - z) + stats.norm.cdf(-c - z))
    return float(stats.ncf.sf(stats.f.ppf(1 - level, k, n - k - 1), k, n - k - 1, es * n))


@study("how_many", "survey", "Before you ask", "How many answers do I need?", "Sample size from power", (
    In("kind", "What will you do?", "choice", "t", (("t", "Compare two groups"), ("paired", "Compare before and after"), ("anova", "Compare three or more groups"), ("chi", "Link two questions with groups"), ("r", "Link two numbers"), ("reg", "Explain a number by several others"), ("path", "Test paths in a structural model"), ("share", "Report a share, such as 60% agree"))),
    In("size", "The smallest effect that would matter", "choice", "medium", (("small", "Small"), ("medium", "Medium"), ("large", "Large"), ("own", "My own number")), when=("kind", ("t", "paired", "anova", "chi", "r", "reg", "path"))),
    In("own", "Its size", "number", 0.3, lo=0.001, hi=3, when=("size", ("own",))),
    In("k", "Groups, or explanations", "number", 3, lo=1, hi=50, step=1, when=("kind", ("anova", "chi", "reg")), help="For linked questions: (rows less 1) times (columns less 1)"),
    In("margin", "Within how many points", "number", 5, lo=0.5, hi=25, step=0.5, when=("kind", ("share",))),
    In("people", "How many people are there in all", "number", optional=True, when=("kind", ("share",))),
    In("power", "Chance to find it", "number", 80, lo=50, hi=99, step=5, more=True),
    In("level", "Chance of a false alarm, %", "number", 5, lo=0.1, hi=20, more=True),
    In("reply", "Share who will answer, %", "number", 100, lo=1, hi=100, more=True),
), needs_data=False, words="sample size power g*power cochran slovin yamane", mistakes=("Ten answers for each question, or ten times the arrows, are habits without a reason behind them",))
def how_many(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """How many people you need so that an effect worth talking about would be found. Asked before collecting, not after."""
    level, want, kind = o["level"] / 100, o["power"] / 100, o["kind"]
    if kind == "share":
        z = stats.norm.ppf(1 - level / 2)
        n = z**2 * 0.25 / (o["margin"] / 100) ** 2
        if o["people"]:
            n = n / (1 + (n - 1) / o["people"])
        n = int(np.ceil(n))
        a.said = f"{n} answers give a share within {o['margin']:g} points of the truth, {100 - o['level']:g} times in 100, if people are chosen at random."
        a.write = f"A sample of {n} gives a margin of error of ±{o['margin']:g} percentage points at {100 - o['level']:g}% confidence (Cochran's formula{' with the correction for a small population' if o['people'] else ''})."
        a.table("n", "Answers needed", [("m", "Within points", "d1"), ("n", "Answers", "n")], [{"m": m, "n": int(np.ceil((v := z**2 * 0.25 / (m / 100) ** 2) / (1 + (v - 1) / o["people"]) if o["people"] else v))} for m in (2, 3, 4, 5, 7.5, 10)])
        a.check("Chosen at random", None, "This only holds when everyone had the same chance to be asked. Friends and followers are not that.", "If you ask who you can reach, say so, and do not give a margin of error")
    elif kind == "path":
        # Kock and Hadaya (2018), the inverse square root method.
        es = {"small": 0.1, "medium": 0.2, "large": 0.3}.get(o["size"], o["own"])
        c = stats.norm.ppf(1 - level) + stats.norm.ppf(want)
        n = int(np.ceil((c / es) ** 2))
        a.said = f"{n} people, to find a path as weak as {es:g} with a chance of {want:.0%}."
        a.write = f"The inverse square root method gave a minimum sample of {n} for a path coefficient of {es:g} at {o['level']:g}% significance (one-sided) and {want:.0%} power (Kock and Hadaya, 2018)."
        a.table("n", "People needed", [("es", "Weakest path", "d2"), ("n", "People", "n")], [{"es": e, "n": int(np.ceil((c / e) ** 2))} for e in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4)])
    else:
        sizes = SIZES["t" if kind == "paired" else kind]
        es, k = dict(zip(("small", "medium", "large"), sizes, strict=True)).get(o["size"], o["own"]), int(o["k"] or 1)
        if kind == "r" and es >= 1:
            raise Cannot("A link between two numbers is below 1")
        if kind == "anova" and k < 2:
            raise Cannot("There must be at least two groups")

        def need(e: float) -> int:
            low = {"t": 4, "paired": 3, "anova": k + 2, "chi": 5, "r": 5, "reg": k + 3}[kind]
            if power(kind, low, e, k, level) >= want:
                return low
            high = low * 2
            while power(kind, high, e, k, level) < want:  # the exact curves cannot be read far past the answer
                low, high = high, high * 2
            return int(np.ceil(optimize.brentq(lambda x: power(kind, x, e, k, level) - want, low, high)))

        n = need(es)
        each = {"t": 2, "anova": k}.get(kind)
        if each:
            n = int(np.ceil(n / each) * each)
        name = {"t": "Cohen's d", "paired": "Cohen's d", "anova": "Cohen's f", "chi": "Cohen's w", "r": "r", "reg": "f²"}[kind]
        a.said = f"{n} people" + (f", {n // each} in each group," if each else "") + f" to find a {o['size'] if o['size'] != 'own' else 'chosen'} effect ({name} = {es:g}) with a chance of {want:.0%}."
        a.write = f"An a priori power analysis gave a required sample of {n} for {name} = {es:g}, α = {level:g} and power = {want:g}."
        a.table("n", "People needed", [("size", "", "text"), ("es", name, "d2"), ("n", "People", "n")], [{"size": s, "es": e, "n": need(e)} for s, e in zip(("Small effect", "Medium effect", "Large effect"), sizes, strict=True)])
        grid = np.unique(np.geomspace(max(k + 3, 8), max(n * 2.5, 60), 40).astype(int))
        a.chart("power", "Chance to find it", "xy", points=[], lines=[{"label": f"{name} = {es:g}", "points": [{"x": int(g), "y": power(kind, g, es, k, level)} for g in grid]}], xlabel="People", ylabel="Chance to find it", refx=[{"x": n, "label": str(n)}])
        a.check("Which effect?", None, "Small, medium and large are only words. Take the size from earlier papers on your question, or from what would change a decision.")
    if o["reply"] < 100:
        a.said += f" If {o['reply']:g}% answer, ask {int(np.ceil(n / (o['reply'] / 100)))}."
    a.fact("n", "People needed", n, "n")
    a.limits = ["More people do not mend a sample that was chosen badly."]
