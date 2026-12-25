"""Construct: what should I hold?"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable

import numpy as np

from ..core import (
    aims,
    compare,
    construction,
    evidence,
    figures,
    panel,
    plan,
    risk,
    store,
)
from ..core.construction import METHODS, Infeasible, Limits
from ..core.covariance import (
    BY_FACTORS,
    ESTIMATORS,
    MEANS,
    black_litterman,
    covariance,
    expected,
    implied,
)
from ..core.methods import SCORE_HOW, Extra, View, days_in_use, pooled
from ..core.simulate import EVERY, Rules, simulate
from .base import (
    COUNT,
    DATE,
    ESTIMATOR,
    HALF_LIFE,
    INPUTS,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    WINDOW,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    inp,
    out,
)
from .measures import fits, kept, named

OWN = """def weights(returns, held):
    # returns: a row for each past day, a column for each holding
    # held: the weights before
    calm = 1 / returns.std()
    return calm / calm.sum()
"""
METHOD = inp("Method", "method", "Method", "risk_parity", kind="choice", choices=(*METHODS.items(), ("score", "Your own score"), ("mix", "Several methods together"), ("aim", "Your own aim"), ("own", "Your own, in Python")))
CODE = inp("Method", "code", "Your method", OWN, kind="text", needs=("method", "own"))
BLEND = inp("Method", "blend", "Pull towards equal weight", 0.0, 0, 1, 0.05, kind="share")
AVERSION = inp("Method", "aversion", "Dislike of risk", 5.0, 0.5, 50, 0.5, needs=("method", "mean_variance"))
SHORTFALL = inp("Method", "confidence", "Worst days", 0.95, 0.8, 0.99, 0.01, kind="share", needs=("method", ("min_es", "aim")))
LINKAGE = inp("Method", "linkage", "Tree joined by", "ward", kind="choice", choices=(("ward", "Ward"), ("average", "Average"), ("single", "Nearest"), ("complete", "Furthest")), needs=("method", ("hrp", "nested", "herc", "schur")))
BUDGET = inp("Method", "budget", "Own risk shares", "", kind="text", needs=("method", "risk_parity"), help="For example: SPY 60, AGG 40. Holdings left out share the rest.")
GOAL = inp("Method", "goal", "Aim", "least", kind="choice", choices=tuple(aims.GOALS.items()), needs=("method", "aim"))
KIND = inp("Method", "measure", "Risk", "fall", kind="choice", choices=tuple(aims.RISKS.items()), needs=("method", "aim"))
OWN_GOAL = inp("Method", "own_goal", "Your measure", "", kind="text", needs=("goal", "own"))
SCORE = (
    inp("Method", "score", "Score", "yearly / volatility", kind="text", needs=("method", "score"), help="A formula over the figures of a holding, for example: yearly / fall"), inp("Method", "score_less", "Low scores are better", False, kind="switch", needs=("method", "score")),
    inp("Method", "score_keep", "Hold the best", 0.5, 0.02, 1, 0.01, kind="share", needs=("method", "score")), inp("Method", "score_how", "Weigh them", "equal", kind="choice", choices=tuple(SCORE_HOW.items()), needs=("method", "score")),
    inp("Method", "mix", "Methods and shares", "Equal risk 50, Minimum variance 50", kind="text", needs=("method", "mix")), inp("Method", "gamma", "Share of the other half told", 0.5, 0, 1, 0.05, kind="share", needs=("method", "schur")),
)
PARTS = (METHOD, GOAL, OWN_GOAL, KIND, *SCORE, CODE, BLEND, AVERSION, SHORTFALL, LINKAGE, BUDGET)
RESULT = (
    inp("Limits on the result", "vol_most", "Volatility at most", 0.0, 0, 1, 0.005, kind="share", needs=("method", "aim"), help="0 is off"), inp("Limits on the result", "fall_most", "Worst fall at most", 0.0, 0, 1, 0.01, kind="share", needs=("method", "aim")),
    inp("Limits on the result", "es_most", "Loss on the worst days at most", 0.0, 0, 0.5, 0.001, kind="share", needs=("method", "aim")), inp("Limits on the result", "tracking_most", "Distance from the benchmark at most", 0.0, 0, 1, 0.005, kind="share", needs=("method", "aim")),
    inp("Limits on the result", "earn", "Expected return at least", 0.0, 0, 0.5, 0.005, kind="share", needs=("method", "aim")),
    inp("Limits on the result", "bend", "When limits clash", "", kind="choice", choices=(("", "Stop and say which"), ("all", "Bend all as little as possible"), ("results", "Bend limits on the result first"), ("holdings", "Bend limits on holdings first")), needs=("method", "aim")),
)
CAPS = (
    inp("Limits", "most", "Most in one holding", 1.0, 0.01, 2, 0.01, kind="share"), inp("Limits", "least", "Least in one holding", 0.0, 0, 0.5, 0.005, kind="share"),
    inp("Limits", "caps", "Own limits by holding", "", kind="text", help="For example: SPY 10-40, GLD 0-10"), inp("Limits", "group_caps", "Own limits by group", "", kind="text", help="For example: Bonds 20-50, Real assets 0-15"),
    inp("Limits", "cash", "Kept in cash", 0.0, 0, 0.95, 0.01, kind="share"), inp("Limits", "short", "Most sold short in one holding", 0.0, 0, 1, 0.01, kind="share"),
    inp("Limits", "gross", "Longs plus shorts, at most", 1.6, 1, 5, 0.05, kind="share"), inp("Limits", "turnover", "Most traded from today's weights", 0.0, 0, 1, 0.01, kind="share", help="0 is no limit"),
    inp("Limits", "leave_out", "Leave out", "", kind="text", help="Tickers, separated by commas"),
    inp("Limits", "names_most", "Holdings at most", 0, 0, 200, 1, help="0 is no limit"), inp("Limits", "floor", "Smallest holding", 0.0, 0, 0.5, 0.005, kind="share"), inp("Limits", "trade_least", "Smallest trade", 0.0, 0, 0.2, 0.0025, kind="share"),
    inp("Limits", "apart", "One of these, not both", "", kind="text", help="For example: SPY or VTI, GLD or SLV"),
    inp("Limits on the risk", "beta", "Market beta between", "", kind="text", help="For example: 0.8-1, or 0 for none"), inp("Limits on the risk", "risk_caps", "Share of the risk by group, at most", "", kind="text", help="For example: Shares 60, Bonds 20"),
    inp("Limits on the risk", "flat", "No exposure to", "", kind="text", help="Tickers whose moves the mix should not follow, for example: TLT, USO"), inp("Limits on the risk", "flat_band", "Within a beta of", 0.05, 0.005, 0.5, 0.005),
    inp("Limits on the risk", "near_most", "Away from the benchmark portfolio, at most", 0.0, 0, 1, 0.005, kind="share", help="For each holding. Works when the benchmark is one of your portfolios; 0 is off"),
)
TRADING = (inp("Unseen years", "every", "Chosen again", "quarter", kind="choice", choices=tuple((k, v) for k, v in EVERY.items() if k not in ("never", "day", "week"))), inp("Unseen years", "cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), inp("Unseen years", "pace", "Of the way traded each time", 1.0, 0.05, 1, 0.05, kind="share"))
INPUTS["construct"] = (
    inp("Portfolio", "portfolio_id", "Portfolio", ""), inp("Portfolio", "add", "Also consider", "", kind="text", help="Tickers to choose from beside what is held"),
    *PARTS, *RESULT, *CAPS, WINDOW, ESTIMATOR, HALF_LIFE,
    inp("Estimates", "mean", "Expected returns", "shrunk", kind="choice", choices=(*MEANS.items(), ("pooled", "Your views of any kind"))), inp("Estimates", "views_any", "Your views, a year", "", kind="text", needs=("mean", "pooled"), help="For example: GLD 6, SPY over AGG 3, NVDA > KO, NVDA swings 50, SPY with AGG 0.3. Add @70 for how sure you are."), inp("Estimates", "views", "Your views, a year", "", kind="text", needs=("mean", "views"), help="For example: GLD 6, SPY over AGG 3. Add @70 for how sure you are."),
    inp("Estimates", "own", "Your returns, a year", "", kind="text", needs=("mean", "own"), help="For example: SPY 7, AGG 4"), inp("Estimates", "aim", "Aim at volatility", 0.0, 0, 1, 0.005, kind="share", help="The rest is kept in cash; 0 is off"), *TRADING,
)


OTHERS = {"score": "Your score", "mix": "Your methods together"}


def methods_of(c: Ctx) -> dict[str, str]:
    """The built-in methods, and the reader's own when it is chosen."""
    return METHODS | ({"own": "Your method"} if c.p["method"] == "own" else {c.p["method"]: aim_name(c) if c.p["method"] == "aim" else OTHERS[c.p["method"]]} if c.p["method"] in ("aim", *OTHERS) else {})


def aim_name(c: Ctx) -> str:
    if c.p["goal"] == "own":
        return c.p["own_goal"] or aims.GOALS["own"]
    return aims.GOALS[c.p["goal"]] if c.p["goal"] == "most" else f"{aims.GOALS[c.p['goal']]}, {aims.RISKS[c.p['measure']].lower()}"


def aim_of(c: Ctx) -> aims.Aim | None:
    p = c.p
    if p["method"] != "aim":
        return None
    caps = {k: p[key] for k, key in (("volatility", "vol_most"), ("fall", "fall_most"), ("es", "es_most"), ("tracking", "tracking_most")) if p[key]}
    if p["goal"] == "most" and not caps and p["most"] >= 1 and not p["caps"].strip():
        raise ValueError("The most return with no limit puts everything in one holding. Set a limit on the result or on each holding.")
    if p["goal"] == "own":
        if not p["own_goal"]:
            raise ValueError("Pick the measure of yours to aim at")
        m = named(p["own_goal"])
        if "aim" in (why := fits(m)):
            raise ValueError(f"{m.name} cannot be aimed at, because an aim is made of returns alone. {why['aim']}")
        return aims.Aim("own", caps=caps, earn=p["earn"] / 252 if p["earn"] else None, own=(m.text, m.better == "more"))
    return aims.Aim(p["goal"], p["measure"], p["confidence"], caps, p["earn"] / 252 if p["earn"] else None, p["bend"])


def own_of(c: Ctx) -> Callable[[np.ndarray, np.ndarray, int, np.ndarray], np.ndarray]:
    """Asks the reader's own method for weights, in Studio's sandbox: the returns up to a day in, one number for each holding out."""
    if "_own" not in c.__dict__:
        from app.services.studio_v3.core.objective import Weigher

        ask, wide = Weigher(c.p["code"]), widened(c)
        c.__dict__["_own"] = lambda x, which, day, held: np.array(ask(x.tolist(), [wide.names[j] for j in which], [str(d.date()) for d in wide.dates[day - len(x) + 1 : day + 1]], held.tolist()) or [], float)
    return c.__dict__["_own"]


def pairs(text: str) -> list[tuple[str, str]]:
    """`SPY 10-40, GLD 5` as names and what follows them."""
    out = []
    for part in re.split(r"[,;\n]", text or ""):
        if m := re.match(r"\s*(.+?)[\s:=]+(-?[\d.]+(?:\s*(?:-|to)\s*[\d.]+)?)\s*%?\s*$", part):
            out.append((m[1].strip(), m[2]))
        elif part.strip():
            raise ValueError(f"Could not read “{part.strip()}”")
    return out


def refs_of(text: str) -> list[str]:
    known = panel.known()
    out = []
    for word in re.split(r"[,;\s]+", text or ""):
        if not word:
            continue
        ref = word if word[:2] in ("s:", "p:", "x:") else word.upper() if word[:2].upper() == "F:" else panel.data_loader.normalize_symbol(word)
        if ref[:2] not in ("s:", "p:", "x:", "F:") and ref not in known:
            raise ValueError(f"No prices for {word}")
        out.append(ref)
    return list(dict.fromkeys(out))


def widened(c: Ctx) -> panel.Book:
    """What there is to choose from: the holdings and what the reader adds, less what is left out."""
    if "_wide" not in c.__dict__:
        b = c.book
        extra = [r for r in refs_of(c.p.get("add") or "") if r not in b.refs]
        out = set(refs_of(c.p.get("leave_out") or ""))
        keep = [j for j, r in enumerate(b.refs) if r not in out]
        refs = [*(b.refs[j] for j in keep), *(r for r in extra if r not in out)]
        if not refs:
            raise ValueError("Nothing is left to choose from")
        r = b.returns[:, keep]
        names = [b.names[j] for j in keep]
        if extra := refs[len(keep) :]:
            more = panel.prices([*b.refs, *extra])[extra].pct_change(fill_method=None).reindex(b.dates).to_numpy()
            r, names = np.column_stack([r, more]), [*names, *(panel.label(x) for x in extra)]
        c.__dict__["_wide"] = panel.Book(b.id, b.doc, refs, names, [*(b.groups[j] for j in keep), *(panel.data_loader.sectors().get(x, "") for x in extra)], np.r_[b.weights[keep], np.zeros(len(extra))], b.value, b.prices, r, b.dates, b.benchmark, b.cash)
    return c.__dict__["_wide"]


def span(text: str) -> tuple[float, float]:
    lo, _, hi = re.sub(r"\s*(-|to)\s*", "|", text.lstrip("-")).partition("|")
    return (float(lo) / 100, float(hi) / 100) if hi else (0.0, float(lo) / 100)


def limits_of(c: Ctx, wide: panel.Book, net: float | None = None) -> Limits:
    p, n = c.p, len(wide.refs)
    least, most = np.full(n, p["least"] if not p["short"] else -p["short"]), np.full(n, max(p["most"], (net or 1 - p["cash"]) / n if p["most"] * n < (net or 1 - p["cash"]) else 0))
    at = {x.upper(): i for i, x in enumerate(wide.names)}
    for name, text in pairs(p["caps"]):
        if name.upper() not in at:
            raise ValueError(f"{name} is not one of the holdings")
        least[at[name.upper()]], most[at[name.upper()]] = span(text)
    if p.get("near_most"):
        whose = wide.doc.benchmark
        if whose[:2] != "p:":
            raise ValueError("To stay near the benchmark holding by holding, compare with one of your own portfolios")
        theirs = panel.book(whose[2:])
        want = np.array([dict(zip(theirs.refs, theirs.weights, strict=True)).get(r, 0.0) for r in wide.refs])
        least, most = np.maximum(least, want - p["near_most"]), np.minimum(most, want + p["near_most"])
    groups = {}
    for name, text in pairs(p["group_caps"]):
        m = np.array([g.lower() == name.lower() for g in wide.groups])
        if not m.any():
            raise ValueError(f"No holding is in the group {name}. Groups: {', '.join(sorted({g for g in wide.groups if g}))}." if any(wide.groups) else "The holdings have no groups yet. Set them under Edit.")
        groups[name] = (m, *span(text))
    turn, apart = p["turnover"] or None, []
    for part in re.split(r"[,;\n]", p["apart"]):
        if part.strip():
            who = [x.strip().upper() for x in re.split(r"\s+or\s+|/", part.strip(), flags=re.IGNORECASE)]
            if len(who) < 2 or any(x not in at for x in who):
                raise ValueError(f"Could not read “{part.strip()}”. Write it as SPY or VTI, with names that are held or considered.")
            apart.append(np.isin(np.arange(n), [at[x] for x in who]))
    if (p["names_most"] or p["floor"] or apart) and p["method"] == "equal":
        raise ValueError("Equal weight cannot choose which holdings to keep. Pick another method for these limits.")
    return Limits(least, most, 1 - p["cash"] if net is None else net, p["gross"] if p["short"] else None, groups, wide.weights if turn or p["trade_least"] else None, turn, int(p["names_most"]) or None, p["floor"], p["trade_least"], apart)


def recipe_of(c: Ctx) -> compare.Recipe:
    p = c.p
    return compare.Recipe(p["window"], p["estimator"], p["half_life"], p.get("mean") if p.get("mean") in ("shrunk", "sample") else "shrunk", p["aversion"], p["confidence"], p["linkage"], p["blend"], aim_of(c), extra_of(c), p.get("pace", 1.0))


def between(text: str, scale: float = 1.0) -> tuple[float, float]:
    m = re.fullmatch(r"\s*(-?[\d.]+)(?:\s*(?:-|to)\s*(-?[\d.]+))?\s*%?\s*", text)
    if not m:
        raise ValueError(f"Could not read “{text.strip()}”. Write it as 0.8-1.")
    lo, hi = float(m[1]) / scale, float(m[2] if m[2] else m[1]) / scale
    return min(lo, hi), max(lo, hi)


def extra_of(c: Ctx) -> Extra:
    """What the reader's own score, blend and limits on risk need, for every day there is."""
    if "_extra" in c.__dict__:
        return c.__dict__["_extra"]
    p, wide = c.p, widened(c)
    flat = refs_of(p.get("flat") or "")
    side = panel.market_returns(wide.dates)[:, None]
    if flat:
        side = np.column_stack([side, panel.prices(flat).pct_change(fill_method=None).reindex(wide.dates).to_numpy()])
    caps = []
    for name, text in pairs(p.get("risk_caps") or ""):
        m = np.array([g.lower() == name.lower() for g in wide.groups])
        if not m.any():
            raise ValueError(f"No holding is in the group {name}")
        caps.append((m, float(text) / 100))
    parts = []
    if p["method"] == "mix":
        by = {v.lower(): k for k, v in METHODS.items()}
        for name, text in pairs(p["mix"]):
            if name.lower() not in by:
                raise ValueError(f"There is no method called {name}. There are: {', '.join(METHODS.values())}.")
            parts.append((by[name.lower()], float(text)))
        total = sum(v for _, v in parts)
        if not total > 0:
            raise ValueError("Give the methods to put together, for example: Equal risk 50, Minimum variance 50")
        parts = [(k, v / total) for k, v in parts]
    if p["method"] == "score":
        figures.read(p["score"])
    c.__dict__["_extra"] = Extra(p.get("score", ""), not p.get("score_less"), p.get("score_keep", 0.5), p.get("score_how", "equal"), tuple(parts), p.get("gamma", 0.5), between(p["beta"]) if (p.get("beta") or "").strip() else None, p.get("flat_band", 0.05), side, tuple(caps))
    return c.__dict__["_extra"]


def budget_of(c: Ctx, names: list[str]) -> np.ndarray | None:
    given = pairs(c.p["budget"])
    if not given:
        return None
    at = {x.upper(): i for i, x in enumerate(names)}
    out = np.full(len(names), np.nan)
    for name, text in given:
        if name.upper() not in at:
            raise ValueError(f"{name} is not one of the holdings")
        out[at[name.upper()]] = float(text) / 100
    left = max(1 - np.nansum(out), 0)
    free = np.isnan(out)
    out[free] = left / max(free.sum(), 1)
    return out


class Now:
    """Estimates today, and each method's weights from them."""

    def __init__(self, c: Ctx):
        self.c, self.wide = c, widened(c)
        x, gap = self.wide.complete(slice(-c.p["window"], None), noise=True)
        self.x, self.gap = x, gap
        self.cov = covariance(x, c.p["estimator"], c.p["half_life"], self.wide.refs, self.wide.dates[-len(x) :])
        self.idle = float(self.wide.cash[-len(x) :].mean())
        self.limits = limits_of(c, self.wide)
        self.extra = extra_of(c).at(slice(-len(x), None), np.ones(len(self.wide.refs), bool))
        self.mu = self._means()
        self.budget = budget_of(c, self.wide.names)
        self.aim, self.bench = aim_of(c), self.wide.benchmark[-len(x) :]
        self.own = own_of(c)(x, np.arange(len(self.wide.refs)), len(self.wide.dates) - 1, self.wide.weights) if c.p["method"] == "own" else None

    def _means(self) -> np.ndarray:
        c, w, how = self.c, self.wide, self.c.p["mean"]
        held = np.maximum(w.weights, 0)
        held = held / held.sum() if held.sum() > 0 else np.full(len(held), 1 / len(held))
        if how == "own":
            mu = expected(self.x, self.cov) - self.idle
            at = {n.upper(): i for i, n in enumerate(w.names)}
            for name, text in pairs(c.p["own"]):
                if name.upper() not in at:
                    raise ValueError(f"{name} is not one of the holdings")
                mu[at[name.upper()]] = float(text) / 100 / 252 - self.idle
            return mu
        if how == "pooled":
            return self._pooled()
        if how in ("implied", "views"):
            prior = implied(self.cov, held)
            return prior if how == "implied" or not c.p["views"].strip() else self._views(prior)
        return expected(self.x, self.cov, how) - self.idle

    def _views(self, prior: np.ndarray) -> np.ndarray:
        at = {n.upper(): i for i, n in enumerate(self.wide.names)}
        rows, values, sure = [], [], []
        for part in re.split(r"[,;\n]", self.c.p["views"]):
            if not part.strip():
                continue
            m = re.match(r"\s*(\S+)(?:\s+over\s+(\S+))?\s+(-?[\d.]+)\s*%?(?:\s*@\s*([\d.]+)\s*%?)?\s*$", part, re.IGNORECASE)
            if not m or m[1].upper() not in at or (m[2] and m[2].upper() not in at):
                raise ValueError(f"Could not read the view “{part.strip()}”")
            row = np.zeros(len(at))
            row[at[m[1].upper()]] = 1
            value = float(m[3]) / 100 / 252
            if m[2]:
                row[at[m[2].upper()]] = -1
            else:
                value -= self.idle
            rows.append(row)
            values.append(value)
            sure.append(float(m[4]) / 100 if m[4] else 0.5)
        return black_litterman(self.cov, prior, np.array(rows), np.array(values), np.array(sure))

    def _pooled(self) -> np.ndarray:
        """Views on return, order, swings and correlation. The past days are weighed anew, and every estimate comes from them."""
        at, x = {n.upper(): i for i, n in enumerate(self.wide.names)}, self.x
        mean, sd, corr, views = x.mean(axis=0), x.std(axis=0), np.corrcoef(x.T).reshape(x.shape[1], -1), []
        seen_mean, seen_sd = mean.copy(), sd.copy()

        def who(name: str) -> int:
            if name.upper() not in at:
                raise ValueError(f"{name} is not one of the holdings")
            return at[name.upper()]

        parts = []
        for text in re.split(r"[,;\n]", self.c.p["views_any"]):
            if not text.strip():
                continue
            m = re.fullmatch(r"\s*(\S+)\s*(?:(over|with|swings|>|<)\s*)?(\S+)?\s*(-?[\d.]+)?\s*%?(?:\s*@\s*([\d.]+)\s*%?)?\s*", text, re.IGNORECASE)
            if not m:
                raise ValueError(f"Could not read the view “{text.strip()}”")
            a, kind, b, value, sure = m[1], (m[2] or "").lower(), m[3], m[4], float(m[5]) / 100 if m[5] else 1.0
            if value is None and b is not None and kind in ("", "swings"):
                b, value = None, b.rstrip("%")
            try:
                value = None if value is None else float(value)
            except ValueError:
                raise ValueError(f"Could not read the view “{text.strip()}”") from None
            if (kind in ("", "swings", "over", "with") and value is None) or (kind in ("over", "with", ">", "<") and b is None):
                raise ValueError(f"Could not read the view “{text.strip()}”")
            parts.append((kind, who(a), None if b is None else who(b), value, min(max(sure, 0), 1)))
        for kind, i, _, value, sure in parts:  # returns and swings first, for the views on correlation to use
            if kind == "":
                seen_mean[i] = (1 - sure) * mean[i] + sure * value / 100 / 252
                views.append(View(x[:, i], float(seen_mean[i])))
            elif kind == "swings":
                seen_sd[i] = (1 - sure) * sd[i] + sure * value / 100 / np.sqrt(252)
        views += [View(x[:, i] ** 2, float(seen_sd[i] ** 2 + seen_mean[i] ** 2)) for kind, i, _, _, _ in parts if kind == "swings"]
        for kind, i, j, value, sure in parts:
            if kind == "over":
                views.append(View(x[:, i] - x[:, j], float((1 - sure) * (mean[i] - mean[j]) + sure * value / 100 / 252)))
            elif kind in (">", "<"):
                views.append(View(x[:, i] - x[:, j] if kind == ">" else x[:, j] - x[:, i], float(min((1 - sure) * (mean[i] - mean[j]) * (1 if kind == ">" else -1), 0)), least=True))
            elif kind == "with":
                aim = (1 - sure) * corr[i, j] + sure * value
                views.append(View(x[:, i] * x[:, j], float(aim * seen_sd[i] * seen_sd[j] + seen_mean[i] * seen_mean[j])))
        if not views:
            return expected(x, self.cov) - self.idle
        p = pooled(views, len(x))
        self.kept = days_in_use(p)
        mu = p @ x
        self.cov = (x - mu).T @ ((x - mu) * p[:, None]) + np.eye(len(mu)) * 1e-12
        return mu - self.idle

    def weights(self, method: str) -> np.ndarray:
        p = self.c.p
        w = construction.weights(method, self.x, self.cov, self.mu, self.limits, aversion=p["aversion"], confidence=p["confidence"], linkage=p["linkage"], budget=self.budget, blend=p["blend"], own=self.own, aim=self.aim, bench=self.bench, idle=self.idle, extra=self.extra)
        if p["aim"]:
            most = p["gross"] if p["short"] else 1.0
            w = w * min(p["aim"] / max(risk.volatility(self.cov, w), 1e-9), most / max(np.abs(w).sum(), 1e-9))
        return w

    def stats(self, w: np.ndarray) -> dict[str, float]:
        vol = risk.volatility(self.cov, w)
        over = float(w @ self.mu) * 252
        return {"volatility": vol, "return": over + self.idle * 252, "sharpe": over / vol if vol > 0 else None}


def now(c: Ctx) -> Now:
    if "_now" not in c.__dict__:
        c.__dict__["_now"] = Now(c)
    return c.__dict__["_now"]


@card("construct", "weights", {"weights": out("Weights", "pfWeights", name=("Holding", TEXT, "group"), group=("Group", TEXT, "group"), now=("Now", PCT, "was"), then=("Chosen", PCT, "value"), equal=("Equal weight", PCT, "was"), risk=("Of the risk", PCT, "value"), trade=("Trade", MONEY, "value")),
                               "method_weights": out("Weights of every method", "pfMethodWeights", method=("Method", TEXT, "x"), name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value"))})
def weights(c: Ctx, o: dict) -> Answer:
    a, n = Answer(), now(c)
    w, b = n.weights(c.p["method"]), n.wide
    share = risk.shares(n.cov, w)
    a.tables["weights"] = sorted(({"ref": r, "name": b.names[j], "group": b.groups[j], "now": b.weights[j], "then": w[j], "equal": 1 / len(w), "risk": share[j], "trade": (w[j] - b.weights[j]) * b.value} for j, r in enumerate(b.refs)), key=lambda r: -r["then"])
    for m, title in methods_of(c).items():
        try:
            v = n.weights(m) if m != c.p["method"] else w
        except ValueError:
            continue
        a.tables.setdefault("method_weights", []).extend({"key": m, "method": title, "name": b.names[j], "weight": v[j]} for j in range(len(v)))
    held = np.array(b.weights)
    gave = aims.solve(n.aim, n.x, n.cov, n.mu, n.limits, n.bench, n.idle)[1] if n.aim and n.aim.bend else []
    named = lambda text: re.sub(r"\{(\d+)\}", lambda m: b.names[int(m[1])], text)
    a.detail = {"gave": [{"limit": named(g.limit), "at": g.at, "needs": g.needs} for g in gave], "count": int((np.abs(w) > 1e-6).sum()), "method": methods_of(c)[c.p["method"]], "cash": float(1 - w.sum()), "was": n.stats(held), "then": n.stats(w), "turnover": float(np.abs(w - held).sum() / 2), "raised": bool(c.p["most"] * len(w) < 1 - c.p["cash"]), "estimated": [b.names[j] for j in np.flatnonzero(n.gap.any(axis=0))]}
    return a


@card("construct", "result_risks", {"result_risks": out("Every risk, before and after", "pfResultRisks", risk=("Risk", TEXT, "group"), now=("Now", PCT, "was"), then=("Chosen", PCT, "value"), equal=("Equal weight", PCT, "was"), limit=("Your limit", PCT, "value"))})
def result_risks(c: Ctx, o: dict) -> Answer:
    a, n = Answer(), now(c)
    w, held = n.weights(c.p["method"]), np.array(n.wide.weights)
    caps = n.aim.caps if n.aim else {}
    of = lambda k, v: aims.measure(k, n.x, v, n.cov, c.p["confidence"], n.bench)
    a.tables["result_risks"] = [{"key": k, "risk": f"{title}, a year" if k in aims.YEARLY else title, "now": of(k, held), "then": of(k, w), "equal": of(k, np.full(len(w), n.limits.net / len(w))), "limit": caps.get(k), "aimed": bool(n.aim and n.aim.goal != "most" and n.aim.risk == k)} for k, title in aims.RISKS.items()]
    a.detail = {"better": sum(r["then"] < r["now"] for r in a.tables["result_risks"]), "of": len(aims.RISKS), "days": len(n.x), "benchmark": c.benchmark_name}
    return a


@card("construct", "near", {"near": out("Nearly as good", "pfNear", name=("Holding", TEXT, "group"), low=("Least", PCT, "low"), then=("Chosen", PCT, "value"), high=("Most", PCT, "high")), "near_mixes": out("Mixes nearly as good", "pfNearMixes", mix=("Mix", TEXT, "group"), name=("Holding", TEXT, "x"), weight=("Weight", PCT, "value"))},
      (Opt("slack", "Worse by at most", 0.03, 0.002, 0.3, 0.002, kind="share"), Opt("earning", "Also in expected return", True, kind="switch"), Opt("keep", "Mixes shown", 6, 2, 12, 1)))
def near(c: Ctx, o: dict) -> Answer:
    """How freely the reader may choose: mixes the estimates cannot tell from the chosen one."""
    a, n = Answer(), now(c)
    w, b, L = n.weights(c.p["method"]), n.wide, n.limits
    if len(w) < 2:
        raise ValueError("Needs two holdings to choose between")
    free = Limits(L.least, L.most, float(w.sum()), L.gross, L.groups)
    low, high, mixes = aims.nearly(w, n.cov, free, o["slack"], n.mu if o["earning"] else None, keep=int(o["keep"]))
    a.tables["near"] = sorted(({"ref": r, "name": b.names[j], "low": low[j], "then": w[j], "high": high[j]} for j, r in enumerate(b.refs)), key=lambda r: -r["then"])
    fits = [v for v in mixes if not L.count or (np.abs(v) > 1e-4).sum() <= L.count]
    a.tables["near_mixes"] = [{"mix": "Chosen" if i == 0 else f"Mix {i}", "ref": r, "name": b.names[j], "weight": float(v[j])} for i, v in enumerate([w, *fits]) for j, r in enumerate(b.refs)]
    figures = [{"mix": "Chosen" if i == 0 else f"Mix {i}", **n.stats(v), "apart": float(np.abs(v - w).sum() / 2), "count": int((np.abs(v) > 1e-4).sum())} for i, v in enumerate([w, *fits])]
    widest = int(np.argmax(high - low))
    a.detail = {"slack": o["slack"], "mixes": figures, "widest": b.names[widest], "low": float(low[widest]), "high": float(high[widest]), "sure": sum(1 for j in range(len(w)) if low[j] > 0.005)}
    return a


@card("construct", "binding", {"binding": out("Limits that bind", "pfBinding", limit=("Limit", TEXT, "group"), at=("At", PCT, "value"), volatility=("Volatility without it", PCT, "value"), volatility_change=("Change", PCT, "value"), sharpe=("Sharpe without it", RATIO, "value"), sharpe_change=("Change", RATIO, "value"))})
def binding(c: Ctx, o: dict) -> Answer:
    a, n = Answer(), now(c)
    p, L = c.p, n.limits
    base_w = construction.weights(p["method"], n.x, n.cov, n.mu, L, aversion=p["aversion"], confidence=p["confidence"], linkage=p["linkage"], budget=n.budget, blend=p["blend"], own=n.own, aim=n.aim, bench=n.bench, idle=n.idle, extra=n.extra)
    base = n.stats(base_w)
    for kind, who in L.binding(base_w)[:20]:
        least, most, groups, gross, turnover = L.least.copy(), L.most.copy(), dict(L.groups), L.gross, L.turnover
        if kind == "least":
            least[who], name, at = min(0.0, least[who]), f"At least, {n.wide.names[who]}", L.least[who]
        elif kind == "most":
            most[who], name, at = max(1.0, L.net), f"At most, {n.wide.names[who]}", L.most[who]
        elif kind.startswith("group"):
            m, lo, hi = groups[who]
            groups[who], name, at = (m, -9.0, 9.0), f"{who}, {'at most' if kind.endswith('most') else 'at least'}", hi if kind.endswith("most") else lo
        elif kind == "line":
            continue
        elif kind == "gross":
            gross, name, at = 9.0, "Longs plus shorts", L.gross
        else:
            turnover, name, at = None, "Most traded", L.turnover
        try:
            w = construction.weights(p["method"], n.x, n.cov, n.mu, Limits(least, most, L.net, gross, groups, L.current, turnover, L.count, L.smallest, L.step, L.apart, L.lines), aversion=p["aversion"], confidence=p["confidence"], linkage=p["linkage"], budget=n.budget, blend=p["blend"], own=n.own, aim=n.aim, bench=n.bench, idle=n.idle, extra=n.extra)
        except (Infeasible, ValueError):
            continue
        s = n.stats(w)
        a.tables.setdefault("binding", []).append({"limit": name, "at": at, "volatility": s["volatility"], "volatility_change": s["volatility"] - base["volatility"], "sharpe": s["sharpe"], "sharpe_change": (s["sharpe"] or 0) - (base["sharpe"] or 0)})
    a.detail = {"count": len(a.tables.get("binding", [])), **base}
    return a


@card("construct", "frontier", {"frontier": out("Risk and return", "pfFrontier", volatility=("Volatility", PCT, "x"), **{"return": ("Expected return", PCT, "value")}, low=("Low", PCT, "low"), high=("High", PCT, "high")), "frontier_mixes": out("Along the line", "pfSlide", point=("Point", COUNT, "x"), volatility=("Volatility", PCT, "value"), past=("Past return a year", PCT, "value"), fall=("Past worst fall", PCT, "value")), "frontier_points": out("Points on it", "dataTable", name=("Name", TEXT, "group"), kind=("Kind", TEXT, "group"), volatility=("Volatility", PCT, "x"), **{"return": ("Expected return", PCT, "value")}, sharpe=("Sharpe", RATIO, "value"))},
      (Opt("points", "Points", 40, 10, 100, 5), Opt("redraws", "Redraws for the band", 60, 0, 300, 10)))
def frontier(c: Ctx, o: dict) -> Answer:
    a, n = Answer(), now(c)
    L = Limits(n.limits.least, n.limits.most, n.limits.net, n.limits.gross, n.limits.groups)
    path = construction.frontier(n.cov, n.mu, L, int(o["points"]))
    rows = [n.stats(w) for w in path]
    grid = np.array([r["volatility"] for r in rows])
    got = []
    if o["redraws"] and L.simple:  # what the same method makes of another sample of the same world, judged by the first
        rng = np.random.default_rng(7)
        root, t = np.linalg.cholesky(n.cov), len(n.x)
        for _ in range(int(o["redraws"])):
            x = rng.standard_normal((min(t, 2520), len(n.mu))) @ root.T + n.mu + n.idle
            cov = np.cov(x, rowvar=False) if x.shape[1] > 1 else n.cov
            tried = construction.frontier(cov + np.eye(len(cov)) * 1e-12, expected(x, cov) - n.idle, L, 15)
            real = [n.stats(w) for w in tried]
            v = np.array([r["volatility"] for r in real])
            order = np.argsort(v)
            got.append(np.interp(grid, v[order], np.array([r["return"] for r in real])[order], left=np.nan, right=np.nan))
    with np.errstate(all="ignore"):
        some = np.array(got) if got else np.full((1, len(grid)), np.nan)
        seen = np.isfinite(some).sum(axis=0) >= max(len(got) * 0.3, 1)
        low, high = (np.where(seen, np.nanquantile(np.where(seen, some, 0), q, axis=0), np.nan) for q in (0.1, 0.9))
    a.tables["frontier"] = [{**r, "low": low[i], "high": high[i]} for i, r in enumerate(rows)]
    points = [{"name": "Portfolio now", "kind": "now", **n.stats(n.wide.weights)}]
    for m, title in methods_of(c).items():
        try:
            points.append({"name": title, "kind": "method", "chosen": m == c.p["method"], **n.stats(n.weights(m))})
        except ValueError:
            continue
    points += [{"name": x, "kind": "holding", **n.stats(np.eye(len(n.mu))[j])} for j, x in enumerate(n.wide.names)]
    a.tables["frontier_points"] = points
    a.detail = {"means": MEANS[c.p["mean"]], "cash": n.idle * 252}
    held = np.vstack([path, n.wide.weights[None]])
    past = compare.summaries(np.column_stack([n.x @ w + n.idle * (1 - w.sum()) for w in held]), np.full(len(n.x), n.idle))
    a.tables["frontier_mixes"] = [{"point": i, **rows[i], "past": float(past["yearly"][i]), "fall": float(past["fall"][i]), "weights": {r: round(float(v), 5) for r, v in zip(n.wide.refs, w, strict=True) if abs(v) > 5e-6}} for i, w in enumerate(path)]
    return a


def walked(c: Ctx) -> dict:
    """Every method on unseen days, with equal weight, the weights held and the benchmark, all after costs from the same first day."""
    if "_walked" in c.__dict__:
        return c.__dict__["_walked"]
    wide, recipe = widened(c), recipe_of(c)
    r, dates = wide.returns, wide.dates
    whole = np.isfinite(r).cumsum(axis=0) >= recipe.window
    enough = whole.sum(axis=1) >= max(2, min(len(wide.refs), math.ceil(len(wide.refs) * 0.5)))
    if not enough.any() or len(r) - np.argmax(enough) < 250:
        raise ValueError(f"Needs {recipe.window} days to learn from and a year to be judged on")
    first = int(np.argmax(enough))
    L = limits_of(c, wide)
    L.current, L.turnover = None, None
    walks = compare.walk(r, dates, list(methods_of(c)), L, recipe, c.p["every"], wide.cash, first, own=own_of(c) if c.p["method"] == "own" else None, bench=wide.benchmark, refs=wide.refs)
    rules = Rules(every=c.p["every"], cost=c.p["cost"] / 1e4)
    runs = {m: compare.run(r[first:], dates[first:], compare.Walk(w.targets, w.which[first:]), rules, wide.cash[first:]) for m, w in walks.items()}
    held, _ = wide.complete(slice(first, None))
    runs["held"] = simulate(held, wide.weights, dates[first:], rules, cash=wide.cash[first:])
    c.__dict__["_walked"] = {"runs": runs, "walks": walks, "dates": dates[first:], "cash": wide.cash[first:], "bench": wide.benchmark[first:], "names": wide.names, "refs": wide.refs}
    return c.__dict__["_walked"]


def trial(c: Ctx, what: str, *more) -> str:
    keep = {k: v for k, v in c.p.items() if k not in ("portfolio_id", "method") and (k != "code" or what == "own")}
    return hashlib.sha256(json.dumps([what, keep, sorted(widened(c).refs), *more], sort_keys=True, default=str).encode()).hexdigest()[:20]


@card("construct", "methods", {"methods": out("Every method on unseen years", "pfMethods", method=("Method", TEXT, "group"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), apart=("Against equal weight", PCT, "value"), same_risk=("At the same risk", PCT, "value"), luck=("Chance it is luck", PCT, "value"), turnover=("Traded a year", PCT, "value"), cost=("Cost a year", PCT, "value")),
                               "method_lines": out("Growth on unseen years", "pfMethodLines", date=("Date", DATE, "x"), method=("Method", TEXT, "group"), value=("Growth", RATIO, "value"))},
      (Opt("draws", "Redraws", 1000, 200, 5000, 100), Opt("block", "Days kept together", 21, 1, 126, 1, unit="days")))
def methods(c: Ctx, o: dict) -> Answer:
    a, k = Answer(), walked(c)
    runs, cash = k["runs"], k["cash"]
    years = len(cash) / 252
    base = runs["equal"].returns
    names = methods_of(c)
    others = [m for m in names if m != "equal"]
    excess = np.column_stack([evidence.at_same_risk(runs[m].returns, base, cash) for m in others])
    luck, alone = evidence.best_by_luck(excess, int(o["draws"]), o["block"])
    by = {m: float(x) for m, x, gain in zip(others, alone, excess.mean(axis=0)) if gain > 0}
    beside = lambda r: float(evidence.at_same_risk(r, base, cash).mean() * 252)
    rows = []
    for m in [*names, "held"]:
        run = runs[m]
        s = compare.summary(run.returns, cash)
        rows.append({"key": m, "method": names.get(m, "As held now"), **{q: s[q] for q in ("yearly", "volatility", "sharpe", "fall")}, "apart": s["yearly"] - compare.summary(base)["yearly"] if m != "equal" else 0.0, "same_risk": None if m == "equal" else beside(run.returns), "luck": by.get(m), "turnover": float((run.traded / run.value[:-1]).sum() / 2 / years), "cost": float((run.cost / run.value[:-1]).sum() / years)})
    s = compare.summary(k["bench"], cash)
    rows.append({"key": "benchmark", "method": c.benchmark_name, **{q: s[q] for q in ("yearly", "volatility", "sharpe", "fall")}, "apart": s["yearly"] - rows[0]["yearly"], "same_risk": beside(k["bench"]), "luck": None, "turnover": None, "cost": None})
    mine = [m for m in kept() if "aim" not in fits(m)]
    lines = {m: run.returns for m, run in runs.items()} | {"benchmark": k["bench"]}
    if mine:
        table = figures.Lines(np.column_stack([lines[r["key"]] for r in rows]), cash, k["bench"], np.nan_to_num(panel.market_returns(k["dates"])))
        for i, m in enumerate(mine):
            for r, v in zip(rows, figures.evaluate(figures.read(m.text), table), strict=True):
                r[f"own_{i}"] = v
    a.tables["methods"] = rows
    at = dated(k["dates"], 260)
    a.tables["method_lines"] = [{"date": str(k["dates"][t].date()), "key": m, "method": names.get(m, "As held now"), "value": float(run.value[t + 1] / run.value[0])} for m, run in runs.items() for t in at] + [{"date": str(k["dates"][t].date()), "key": "benchmark", "method": c.benchmark_name, "value": float(v)} for t, v in zip(at, np.cumprod(1 + k["bench"])[at])]
    ranked = sorted((r for r in rows if r["key"] in names), key=lambda r: -(r["sharpe"] or -9))
    best = ranked[0]
    tried = store.count_tries(c.book.id, [(trial(c, m), (runs[m].returns - cash).mean() / runs[m].returns.std()) for m in names])
    chosen = runs[c.p["method"]].returns - cash
    gap = excess[:, others.index(best["key"])] if best["key"] != "equal" else None
    a.detail = {"own": [{"key": f"own_{i}", "label": m.name, "unit": m.unit} for i, m in enumerate(mine)], "best": best["key"], "best_name": best["method"], "luck": luck, "equal_wins": best["key"] == "equal", "equal_rank": next(i for i, r in enumerate(ranked) if r["key"] == "equal") + 1, "ranked": len(ranked), "from": str(k["dates"][0].date()), "to": str(k["dates"][-1].date()), "tries": len(tried),
                "sure": evidence.deflated(float(chosen.mean() / chosen.std()), chosen, tried), "years_needed": evidence.years_needed(gap) if gap is not None else None, "years": years, "chosen": c.p["method"], "failed": {names[m]: w.failed for m, w in k["walks"].items() if w.failed}, "benchmark": c.benchmark_name}
    return a


@card("construct", "over_time", {"weights_time": out("Weights over time", "pfWeightsTime", date=("Date", DATE, "x"), name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value")), "jumps": out("How much the weights jump", "pfJumps", method=("Method", TEXT, "group"), change=("Changed at each choice", PCT, "value"), largest=("Largest change", PCT, "value"), top=("Largest holding, on average", PCT, "value"))},
      (Opt("method", "Method", "", kind="text"),))
def over_time(c: Ctx, o: dict) -> Answer:
    a, k = Answer(), walked(c)
    names = methods_of(c)
    m = o["method"] if o["method"] in names else c.p["method"]
    w = k["walks"][m]
    all_dates = widened(c).dates
    a.tables["weights_time"] = [{"date": str(all_dates[t].date()), "name": n, "weight": float(w.targets[i, j])} for i, t in enumerate(w.days) for j, n in enumerate(k["names"])]
    for q, title in names.items():
        t = k["walks"][q].targets
        step = np.abs(np.diff(t, axis=0)).sum(axis=1) / 2
        a.tables.setdefault("jumps", []).append({"key": q, "method": title, "change": float(step.mean()) if len(step) else 0.0, "largest": float(step.max()) if len(step) else 0.0, "top": float(t.max(axis=1).mean())})
    a.tables["jumps"].sort(key=lambda r: r["change"])
    a.detail = {"method": m, "name": names[m]}
    return a


@card("construct", "estimates", {"estimates": out("Which covariance estimate was right", "pfEstimates", estimate=("Estimate", TEXT, "group"), volatility=("Volatility of its safest mix", PCT, "value"), bias=("Real over forecast", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), change=("Changed at each choice", PCT, "value"))})
def estimates(c: Ctx, o: dict) -> Answer:
    from dataclasses import replace

    from app.services.factor_lab.core.named import ready

    a, wide, recipe = Answer(), widened(c), recipe_of(c)
    r, dates = wide.returns, wide.dates
    L = limits_of(c, wide)
    L.current, L.turnover = None, None
    enough = (np.isfinite(r).cumsum(axis=0) >= recipe.window).sum(axis=1) >= max(2, math.ceil(len(wide.refs) * 0.5))
    if not enough.any() or len(r) - np.argmax(enough) < 250:
        raise ValueError(f"Needs {recipe.window} days to learn from and a year to be judged on")
    first = int(np.argmax(enough))
    for e, title in ESTIMATORS.items():
        said: list[float] = []

        def choose(m, x, use, e=e, said=said):
            cov = covariance(x, e, recipe.half_life)
            w = construction.weights("min_variance", x, cov, np.zeros(len(cov)), use)
            said.append(math.sqrt(w @ cov @ w))
            return w

        if e in BY_FACTORS:  # they know the names and the day, which `choose` is not told
            try:
                begins = int(dates.searchsorted(ready()))
            except ValueError:  # too few names have prices here to make the model: the others are still compared
                continue
            if begins > first and len(r) - begins < 250:
                continue
            w = compare.walk(r, dates, ["min_variance"], L, replace(recipe, estimator=e), c.p["every"], wide.cash, first, refs=wide.refs)["min_variance"]
            for i, t in enumerate(w.days):
                full = np.isfinite(r[t - recipe.window + 1 : t + 1]).all(axis=0)
                v = w.targets[i, full]
                cov = covariance(r[t - recipe.window + 1 : t + 1][:, full], e, recipe.half_life, [k for k, on in zip(wide.refs, full, strict=True) if on], dates[t - recipe.window + 1 : t + 1])
                said.append(math.sqrt(v @ cov @ v))
        else:
            w = compare.walk(r, dates, ["min_variance"], L, replace(recipe, estimator="sample"), c.p["every"], wide.cash, first, choose)["min_variance"]
        run = compare.run(r[first:], dates[first:], compare.Walk(w.targets, w.which[first:]), Rules(every=c.p["every"], cost=0), wide.cash[first:])
        cuts = [t - first for t in w.days] + [len(run.returns)]
        z = np.array([run.returns[a_ + 2 : b_ + 1].sum() / (s * math.sqrt(max(b_ - a_ - 1, 1))) for a_, b_, s in zip(cuts, cuts[1:], said) if b_ - a_ > 5])
        edge = math.sqrt(2 / max(len(z), 1))
        a.tables.setdefault("estimates", []).append({"key": e, "estimate": title, "volatility": float(run.returns.std() * math.sqrt(252)), "bias": float(z.std(ddof=1)) if len(z) > 5 else None, "low": 1 - edge, "high": 1 + edge, "change": float(np.abs(np.diff(w.targets, axis=0)).sum(axis=1).mean() / 2)})
    a.tables["estimates"].sort(key=lambda q: q["volatility"])
    a.detail = {"used": c.p["estimator"], "best": a.tables["estimates"][0]["key"], "periods": len(w.days)}
    return a


COMMON_FUNDS = ("SPY", "QQQ", "IWM", "EFA", "EEM", "VTI", "AGG", "IEF", "TLT", "HYG", "LQD", "GLD", "SLV", "USO", "VNQ", "BIL", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY", "SMH", "DIA")
FROM = Opt("pool", "Choose from", "funds", kind="choice", choices=(("held", "Holdings and also considered"), ("funds", "Common funds"), ("both", "Both"), ("list", "My list")))


def pool(c: Ctx, o: dict, most: int = 60) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Names to search, their shared days of returns, and which days those are."""
    known = panel.known()
    funds = [r for r in COMMON_FUNDS if r in known]
    refs = {"held": widened(c).refs, "funds": funds, "both": [*widened(c).refs, *funds], "list": refs_of(o["names"])}[o["pool"]]
    refs = list(dict.fromkeys(refs))[:most]
    if len(refs) < 2:
        raise ValueError("Name at least two to choose from")
    r = panel.prices(refs).pct_change(fill_method=None)
    start = max(r[x].first_valid_index() for x in refs)
    if (r.index > start).sum() < 750:  # one young name must not cut the record short
        keep = [x for x in refs if (r.index >= r[x].first_valid_index()).sum() >= 1250]
        refs = keep if len(keep) >= 2 else refs
        start = max(r[x].first_valid_index() for x in refs)
    r = r.loc[r.index >= start, refs]
    if len(r) < 500:
        raise ValueError("These names share less than two years of prices")
    return refs, r.to_numpy(), r.index


@card("construct", "best_mix", {"best_mix": out("Best mix from a list", "pfBestMix", mix=("Mix", TEXT, "group"), before=("Sharpe, years chosen on", RATIO, "was"), after=("Sharpe, unseen years", RATIO, "value"), fall_before=("Worst fall, years chosen on", PCT, "was"), fall_after=("Worst fall, unseen years", PCT, "value"), place=("Beat, unseen", PCT, "value")),
                                "mix_points": out("Every mix, before and after", "pfMixPoints", before=("Sharpe, years chosen on", RATIO, "x"), after=("Sharpe, unseen years", RATIO, "value"), picked=("Picked", TEXT, "group"))},
      (FROM, Opt("names", "My list", "", kind="text", needs=("pool", "list")), Opt("size", "Holdings in it", 4, 2, 10, 1), Opt("split", "Years chosen on", 0.6, 0.3, 0.85, 0.05, kind="share"), Opt("most_corr", "Highest correlation", 0.9, 0.1, 1, 0.05), Opt("most_fall", "Deepest fall", 1.0, 0.05, 1, 0.01, kind="share"), Opt("keep", "Mixes shown", 10, 3, 30, 1)))
def best_mix(c: Ctx, o: dict) -> Answer:
    a = Answer()
    refs, x, days = pool(c, o)
    got = compare.best_mix(x, int(o["size"]), o["split"], o["most_corr"], o["most_fall"], int(o["keep"]))
    names = [panel.label(r) for r in refs]
    place = [float((got.any_after < v).mean()) for v in got.after]
    a.tables["best_mix"] = [{"mix": ", ".join(names[j] for j in row), "refs": ",".join(refs[j] for j in row), "before": got.before[i], "after": got.after[i], "fall_before": got.fall_before[i], "fall_after": got.fall_after[i], "place": place[i]} for i, row in enumerate(got.picks)]
    some = np.random.default_rng(3).choice(len(got.any_before), min(len(got.any_before), 500), replace=False)
    a.tables["mix_points"] = [{"before": got.any_before[i], "after": got.any_after[i], "picked": ""} for i in some] + [{"before": b, "after": z, "picked": "Best"} for b, z in zip(got.before, got.after)]
    rank = lambda v: np.argsort(np.argsort(v))
    cut = int(len(x) * o["split"])
    a.detail = {"tried": got.tried, "complete": got.complete, "split": str(days[cut].date()), "from": str(days[0].date()), "to": str(days[-1].date()), "says": float(np.corrcoef(rank(got.any_before), rank(got.any_after))[0, 1]), "place": float(np.mean(place)), "pool": len(refs), "usual_after": float(np.median(got.any_after))}
    if c.book.id:
        a.detail["tries"] = len(store.count_tries(c.book.id, [(trial(c, "mix", o["size"], tuple(refs), o["split"], i), float(b) / math.sqrt(252)) for i, b in enumerate(got.any_before[:200])]))
    return a


@card("construct", "add", {"add": out("What to add", "pfAdd", name=("Name", TEXT, "group"), sharpe=("Sharpe, change", RATIO, "value"), first=("Earlier half", RATIO, "low"), second=("Later half", RATIO, "high"), volatility=("Volatility, change", PCT, "value"), fall=("Worst fall, change", PCT, "value"), correlation=("Correlation with it", RATIO, "value"), both=("Better in both halves", TEXT, "group"))},
      (FROM, Opt("names", "My list", "", kind="text", needs=("pool", "list")), Opt("size", "At a weight of", 0.1, 0.01, 0.5, 0.01, kind="share"), Opt("rank", "Best first by", "sharpe", kind="choice", choices=(("sharpe", "Sharpe"), ("volatility", "Volatility"), ("fall", "Worst fall")))))
def add(c: Ctx, o: dict) -> Answer:
    a = Answer()
    refs, x, days = pool(c, {**o, "pool": o["pool"] if o["pool"] != "held" else "both"}, 200)
    at = c.dates.get_indexer(days)
    ok = at >= 0
    mix, cash = c.mix[at[ok]], c.cash[at[ok]]
    half = len(mix) // 2
    s = o["size"]

    def look(r, idle):
        q = compare.summary(r, idle)
        return q["sharpe"] or 0.0, q["volatility"], q["fall"]

    was, early, late = look(mix, cash), look(mix[:half], cash[:half]), look(mix[half:], cash[half:])
    rows = []
    for j, ref in enumerate(refs):
        r = x[ok][:, j]
        new = (1 - s) * mix + s * r
        q, e, z = look(new, cash), look(new[:half], cash[:half]), look(new[half:], cash[half:])
        pick = {"sharpe": 0, "volatility": 1, "fall": 2}[o["rank"]]
        sign = 1 if pick != 1 else -1
        rows.append({"ref": ref, "name": panel.label(ref), "sharpe": q[0] - was[0], "first": e[0] - early[0], "second": z[0] - late[0], "volatility": q[1] - was[1], "fall": q[2] - was[2], "correlation": float(np.corrcoef(r, mix)[0, 1]), "both": "Yes" if sign * (e[pick] - early[pick]) > 0 and sign * (z[pick] - late[pick]) > 0 else "",
                     "held": ref in c.book.refs, "_k": sign * (q[pick] - was[pick])})
    rows.sort(key=lambda r: -r["_k"])
    a.tables["add"] = [{k: v for k, v in r.items() if k != "_k"} for r in rows[:15]]
    a.detail = {"size": s, "sharpe": was[0], "volatility": was[1], "fall": was[2], "tried": len(refs), "from": str(days[ok][0].date()), "both": sum(1 for r in rows if r["both"])}
    return a


@card("construct", "bet", {"bet": out("How much to invest", "pfBet", size=("Money in the mix", PCT, "x"), growth=("Growth a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"))},
      (Opt("part", "Share of the best size", 0.5, 0.05, 1, 0.05, kind="share"), Opt("returns", "Returns", "steady", kind="choice", choices=(("steady", "Paid for its risk"), ("past", "As in the past"))), Opt("sharpe", "Sharpe ratio", plan.SHARPE, 0, 2, 0.05, needs=("returns", "steady")), Opt("borrow", "Borrowing above cash", 0.015, 0, 0.1, 0.0025, kind="share")))
def bet(c: Ctx, o: dict) -> Answer:
    a = Answer()
    held = abs(1 - c.book.cash_weight)
    if held < 1e-6:
        raise ValueError("Nothing is invested")
    mix = c.full[0] @ (c.w / held)
    past = float(mix.mean() * 252)
    if o["returns"] == "steady":
        mix = plan.steady(mix, c.cash, o["sharpe"])
    got = compare.bet_size(mix, c.cash, o["borrow"])
    to = max(1.5, held * 1.2, got["best"] * 1.5)
    a.tables["bet"] = [{"size": s, "growth": g, "low": lo, "high": hi} for s, g, lo, hi in zip(got["size"], got["growth"], got["low"], got["high"]) if s <= to]
    at = lambda f: float(np.interp(f, got["size"], got["growth"]))
    vol = float(mix.std() * math.sqrt(252))
    a.detail = {"best": got["best"], "best_low": got["best_low"], "best_high": got["best_high"], "now": held, "growth_now": at(held), "growth_best": at(got["best"]), "part": o["part"], "size": got["best"] * o["part"], "growth": at(got["best"] * o["part"]), "volatility": vol * got["best"] * o["part"], "earns": float(mix.mean() * 252), "past": past, "edge": bool(got["best"] >= got["size"][-1])}
    return a


def headline(c: Ctx, detail: dict) -> str:
    d = detail.get("methods")
    if not d:
        return f"{methods_of(c)[c.p['method']]} on {len(widened(c).refs)} holdings"
    if d["equal_wins"]:
        return f"Equal weight did best of {d['ranked']} methods on {d['years']:.0f} unseen years, after costs"
    return f"{d['best_name']} did best on {d['years']:.0f} unseen years, " + ("by more than chance" if d["luck"] < 0.05 else "but not by more than chance")


__all__ = ["COUNT", "headline"]
