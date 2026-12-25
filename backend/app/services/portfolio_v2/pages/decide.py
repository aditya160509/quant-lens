"""Construct, continued: why each weight is what it is, how far a trade is worth going, a mix that holds up across several views of the world, and a fund copied with a few names."""

from __future__ import annotations

import itertools
import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from ..core import compare, construction, evidence, orders, panel
from ..core.construction import Infeasible, Limits
from ..core.simulate import Rules
from .base import (
    COUNT,
    DATE,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    lines,
    out,
)
from .construct import now, refs_of, widened
from .track import open_lots


@card("construct", "why", {"why": out("Why each weight", "pfWhy", name=("Holding", TEXT, "group"), wanted=("The method alone", PCT, "was"), holding=("Limits on holdings", PCT, "value"), group=("Limits on groups", PCT, "value"), risk=("Limits on the risk", PCT, "value"), trading=("Limits on trading", PCT, "value"), few=("How many and how small", PCT, "value"), then=("Chosen", PCT, "value"))})
def why(c: Ctx, o: dict) -> Answer:
    """The method with no limit but the money there is, then each kind of limit added in turn. What a kind did is what changed when it came in."""
    a, n = Answer(), now(c)
    L, size = n.limits, len(n.mu)
    method = c.p["method"]
    short = (L.least < 0).any()
    bare = Limits(np.full(size, -max(L.net, 1.0) if short else 0.0), np.full(size, max(L.net, 1.0) if L.net > 0 else 1.0), L.net, L.gross if short else None)
    free = replace(n.extra, beta=None, side=n.extra.side[:, :1], risk_most=())
    stages = [("wanted", bare, free), ("holding", replace(bare, least=L.least, most=L.most), free)]
    if L.groups:
        stages.append(("group", replace(stages[-1][1], groups=L.groups), free))
    if n.extra.beta or n.extra.side.shape[1] > 1 or n.extra.risk_most:
        stages.append(("risk", stages[-1][1], n.extra))
    if L.turnover is not None:
        stages.append(("trading", replace(stages[-1][1], current=L.current, turnover=L.turnover), stages[-1][2]))
    if L.whole:
        stages.append(("few", L, stages[-1][2]))
    whole = SimpleNamespace(limits=n.limits, extra=n.extra)
    got: dict[str, np.ndarray] = {}
    try:
        for key, limits, extra in stages:
            n.limits, n.extra = limits, extra
            got[key] = n.weights(method)
    finally:
        n.limits, n.extra = whole.limits, whole.extra
    keys, last = list(got), got[list(got)[-1]]
    moved = {k: got[k] - got[p] for p, k in itertools.pairwise(keys)}
    a.tables["why"] = sorted(({"ref": r, "name": n.wide.names[j], "wanted": float(got["wanted"][j]), **{k: float(moved[k][j]) if k in moved else 0.0 for k in ("holding", "group", "risk", "trading", "few")}, "then": float(last[j])} for j, r in enumerate(n.wide.refs)), key=lambda q: -q["then"])
    a.detail = {"moved": {k: float(np.abs(v).sum() / 2) for k, v in moved.items()}, "stats": {k: n.stats(v) for k, v in got.items()}}
    return a


@card("construct", "how_far", {"how_far": out("How far to go", "pfHowFar", part=("Of the way", PCT, "x"), better=("Worth a year", MONEY, "value"), cost=("Costs once", MONEY, "was"), net=("Left over the years", MONEY, "value"))},
      (Opt("years", "Held for", 3, 0.25, 20, 0.25, unit="years"), Opt("aversion", "Dislike of risk", 4.0, 0.5, 30, 0.5), Opt("cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), Opt("rate_short", "Your tax on gains within a year", 0.3, 0, 0.7, 0.01, kind="share"), Opt("rate_long", "Your tax on later gains", 0.15, 0, 0.7, 0.01, kind="share")))
def how_far(c: Ctx, o: dict) -> Answer:
    """Moving part of the way takes most of what a better mix is worth and only part of its cost and tax. Worth is expected return less half the dislike of risk times variance."""
    a, n, b = Answer(), now(c), c.book
    held, want = np.array(n.wide.weights, float), n.weights(c.p["method"])
    if np.abs(want - held).sum() < 1e-6:
        raise ValueError("The chosen weights are the ones held")
    worth = lambda w: float((w @ n.mu - o["aversion"] / 2 * w @ n.cov @ w) * 252)
    lots = [] if b.doc.by_weight else open_lots(c)
    price = dict(zip(b.refs, b.prices.ffill().iloc[-1].to_numpy(float), strict=True))
    base, rows = worth(held), []
    for part in np.linspace(0, 1, 21):
        w = held + part * (want - held)
        move = (w - held) * b.value
        tax = orders.sell_lots(lots, {r: float(-m / price[r]) for r, m in zip(n.wide.refs, move, strict=True) if m < -0.005 and r in price}, b.dates[-1].date(), "least_tax", o["rate_short"], o["rate_long"]).due if lots else 0.0
        cost = float(np.abs(move).sum() * o["cost"] / 1e4) + tax
        better = (worth(w) - base) * b.value
        rows.append({"part": float(part), "better": better, "cost": cost, "tax": tax, "net": better * o["years"] - cost})
    best = max(rows, key=lambda r: r["net"])
    a.tables["how_far"] = rows
    w = held + best["part"] * (want - held)
    a.detail = {"best": best["part"], "net": best["net"], "all": rows[-1]["net"], "better": best["better"], "cost": best["cost"], "taxed": bool(lots), "years": o["years"], "weights": {r: round(float(v), 6) for r, v in zip(n.wide.refs, w, strict=True)}, "cash": float(1 - w.sum())}
    return a


WORLDS = [{"name": "As estimated", "returns": {}, "swings": 1.0, "together": 0.0}, {"name": "Shares do badly", "market": -0.05, "returns": {}, "swings": 1.4, "together": 0.3}, {"name": "Everything moves together", "returns": {}, "swings": 1.2, "together": 0.6}]


def worlds(c: Ctx, text: str) -> list[dict]:
    """The reader's sets of assumptions: what the market makes a year, from which each holding follows by its beta, returns a year for some holdings, all swings times a number, and correlations moved towards 1."""
    try:
        got = json.loads(text) if text.strip() else WORLDS
        got = [{"name": str(w["name"])[:40], "returns": {str(k).upper(): float(v) for k, v in (w.get("returns") or {}).items()}, "market": None if w.get("market") is None else float(w["market"]), "swings": float(w.get("swings", 1.0)), "together": float(w.get("together", 0.0))} for w in got]
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError("Could not read the sets of assumptions") from None
    if not 1 <= len(got) <= 8:
        raise ValueError("Give one to eight sets")
    if any(not 0.1 <= w["swings"] <= 5 or not -0.9 <= w["together"] <= 0.95 for w in got):
        raise ValueError("Swings go from 0.1 to 5 times and correlations from -0.9 to 0.95")
    return got


@card("construct", "worlds", {"worlds": out("One mix for several futures", "pfWorlds", mix=("Mix", TEXT, "group"), world=("If", TEXT, "x"), worth=("Worth, a year", PCT, "value")), "world_weights": out("Their weights", "pfWorldWeights", mix=("Mix", TEXT, "group"), name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value"))},
      (Opt("sets", "Your sets", "", kind="text"), Opt("aversion", "Dislike of risk", 4.0, 0.5, 30, 0.5)))
def worlds_(c: Ctx, o: dict) -> Answer:
    """The best mix for each set, the one that is best in its worst set, and the one held, each judged in every set. Worth is expected return less half the dislike of risk times variance."""
    a, n, sets = Answer(), now(c), worlds(c, o["sets"])
    names = {x.upper(): i for i, x in enumerate(n.wide.names)}
    if strange := [k for w in sets for k in w["returns"] if k not in names]:
        raise ValueError(f"{strange[0]} is not one of the holdings")
    sd = np.sqrt(np.diag(n.cov))
    corr = n.cov / np.outer(sd, sd)
    market = np.nan_to_num(n.extra.side[:, 0])
    beta = (market - market.mean()) @ (n.x - n.x.mean(axis=0)) / max(float(((market - market.mean()) ** 2).sum()), 1e-300)
    mus, covs = [], []
    for w in sets:
        mu = n.mu.copy() if w["market"] is None else beta * (w["market"] / 252 - n.idle)
        for k, v in w["returns"].items():
            mu[names[k]] = v / 252 - n.idle
        t = w["together"]
        one = corr + t * (1 - corr) if t >= 0 else corr * (1 + t) + np.eye(len(sd)) * -t
        mus.append(mu)
        covs.append(one * np.outer(sd, sd) * w["swings"] ** 2)
    worth = lambda w: np.array([(w @ m - o["aversion"] / 2 * np.einsum("...i,ij,...j->...", w, s, w)) * 252 for m, s in zip(mus, covs, strict=True)])
    L = Limits(n.limits.least, n.limits.most, n.limits.net, n.limits.gross, n.limits.groups, lines=n.limits.lines)
    best = [construction.quad(s * o["aversion"], m, L) for m, s in zip(mus, covs, strict=True)]
    robust = _steady(worth, [*best, np.mean(best, axis=0)], L)
    mixes = [("Holds up in all", robust), *((f"Best if: {w['name'].lower()}", v) for w, v in zip(sets, best, strict=True)), ("Held now", np.array(n.wide.weights, float))]
    for name, v in mixes:
        got = worth(v)
        a.tables.setdefault("worlds", []).extend({"mix": name, "world": w["name"], "worth": float(x), "worst": bool(x == got.min())} for w, x in zip(sets, got, strict=True))
        a.tables.setdefault("world_weights", []).extend({"mix": name, "ref": r, "name": q, "weight": float(z)} for r, q, z in zip(n.wide.refs, n.wide.names, v, strict=True))
    a.detail = {"sets": sets, "names": n.wide.names, "robust": {r: round(float(z), 6) for r, z in zip(n.wide.refs, robust, strict=True)}, "cash": float(1 - robust.sum()), "worst": float(worth(robust).min()), "held": float(worth(np.array(n.wide.weights, float)).min())}
    return a


def _steady(worth, starts: list[np.ndarray], limits: Limits) -> np.ndarray:
    """The mix whose worst case is best. The worst of several concave worths is concave, so moving slices between holdings until none helps ends at the best mix, up to the smallest slice."""
    from ..core.figures import _within

    n = len(limits.least)
    pairs = np.array([(i, j) for i in range(n) for j in range(n) if i != j])
    fits = [s for s in starts if _within(s[None], limits)[0]]
    if not fits:
        raise Infeasible("No mix keeps these limits")
    best = max(fits, key=lambda w: worth(w).min()).copy()
    top = float(worth(best).min())
    for step in (0.1, 0.03, 0.01, 0.003, 0.001):
        for _ in range(80):
            room = np.minimum(step, np.minimum(best[pairs[:, 0]] - limits.least[pairs[:, 0]], limits.most[pairs[:, 1]] - best[pairs[:, 1]]))
            use = room > 1e-7
            w = np.repeat(best[None], int(use.sum()), axis=0)
            at = np.arange(len(w))
            w[at, pairs[use, 0]] -= room[use]
            w[at, pairs[use, 1]] += room[use]
            w = w[_within(w, limits)]
            if not len(w):
                break
            got = worth(w).min(axis=0)
            k = int(np.argmax(got))
            if got[k] <= top + 1e-9:
                break
            best, top = w[k], float(got[k])
    return best


@card("construct", "copy", {"copy": out("A fund copied with a few names", "pfCopy", name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value")), "copy_count": out("How many names it takes", "pfCopyCount", count=("Names", COUNT, "x"), learned=("Distance while learning", PCT, "was"), unseen=("Distance on unseen days", PCT, "value")), "copy_line": out("On unseen days", "pfCopyLine", date=("Date", DATE, "x"), fund=("Fund", RATIO, "was"), copy=("Copy", RATIO, "value"))},
      (Opt("fund", "Fund to copy", "", kind="text"), Opt("count", "Names", 5, 1, 40, 1), Opt("unseen", "Days held back", 0.3, 0.1, 0.6, 0.05, kind="share"), Opt("cap", "Most in one", 1.0, 0.05, 1, 0.01, kind="share")))
def copy(c: Ctx, o: dict) -> Answer:
    """Names are added one at a time, each time the one that brings the copy closest. Weights are set on the first part of the days and judged on the last."""
    a, wide = Answer(), widened(c)
    target = refs_of(o["fund"])[0] if o["fund"].strip() else (c.book.doc.benchmark)
    pool = [j for j, r in enumerate(wide.refs) if r != target]
    if len(pool) < 2:
        raise ValueError("Add names to choose from under Also consider")
    y = panel.prices([target]).pct_change(fill_method=None)[target].reindex(wide.dates).to_numpy()
    x = wide.returns[:, pool]
    ok = np.isfinite(x).all(axis=1) & np.isfinite(y)
    x, y, days = x[ok], y[ok], wide.dates[ok]
    cut = int(len(y) * (1 - o["unseen"]))
    if cut < 120 or len(y) - cut < 60:
        raise ValueError("The names and the fund share too few days")
    q, z = x[:cut].T @ x[:cut] / cut, x[:cut].T @ y[:cut] / cut
    apart = lambda r, s: float((r - s).std(ddof=1) * np.sqrt(252))

    def fit(on: list[int]) -> np.ndarray:
        w = np.zeros(len(pool))
        w[on] = construction.quad(q[np.ix_(on, on)], z[on], Limits(np.zeros(len(on)), np.full(len(on), max(o["cap"], 1 / len(on)))))
        return w

    on: list[int] = []
    chosen = None
    for k in range(1, min(len(pool), max(int(o["count"]), 12)) + 1):
        left = [j for j in range(len(pool)) if j not in on]
        tried = [(float(((x[:cut] @ (w := fit([*on, j])) - y[:cut]) ** 2).mean()), j, w) for j in left]
        _, j, w = min(tried, key=lambda t: t[0])
        on.append(j)
        a.tables.setdefault("copy_count", []).append({"count": k, "added": wide.names[pool[j]], "learned": apart(x[:cut] @ w, y[:cut]), "unseen": apart(x[cut:] @ w, y[cut:])})
        if k <= int(o["count"]):
            chosen = w
    a.tables["copy"] = sorted(({"ref": wide.refs[pool[j]], "name": wide.names[pool[j]], "weight": float(v)} for j, v in enumerate(chosen) if v > 1e-5), key=lambda r: -r["weight"])
    got = x[cut:] @ chosen
    a.tables["copy_line"] = lines(days[cut:], 500, fund=np.cumprod(1 + y[cut:]), copy=np.cumprod(1 + got))
    s = compare.summaries(np.column_stack([y[cut:], got]), np.zeros(len(got)))
    a.detail = {"fund": panel.label(target), "ref": target, "unseen": apart(got, y[cut:]), "learned": apart(x[:cut] @ chosen, y[:cut]), "correlation": float(np.corrcoef(got, y[cut:])[0, 1]), "yearly": float(s["yearly"][1]), "fund_yearly": float(s["yearly"][0]), "from": str(days[cut].date()), "pool": len(pool), "weights": {r["ref"]: round(r["weight"], 6) for r in a.tables["copy"]}}
    return a



PACES = (1.0, 0.75, 0.5, 0.25, 0.1)


@card("construct", "pace", {"pace": out("How fast to follow the method", "pfPace", part=("Of the way each time", PCT, "x"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), turnover=("Traded a year", PCT, "value"), cost=("Cost a year", PCT, "value"), apart=("Against all the way, at the same risk", PCT, "value"), luck=("Chance it is luck", PCT, "value"))},
      (Opt("cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"),))
def pace(c: Ctx, o: dict) -> Answer:
    """The method's own choices on unseen years, traded all the way or only part of it each time. Luck counts all the paces tried."""
    from .construct import limits_of, methods_of, own_of, recipe_of

    a, wide, recipe, m = Answer(), widened(c), replace(recipe_of(c), pace=1.0), c.p["method"]
    if m == "equal":
        raise ValueError("Equal weight has nowhere new to go. Pick another method.")
    r, dates = wide.returns, wide.dates
    ready = (np.isfinite(r).cumsum(axis=0) >= recipe.window).sum(axis=1) >= max(2, min(len(wide.refs), int(np.ceil(len(wide.refs) * 0.5))))
    if not ready.any() or len(r) - int(np.argmax(ready)) < 250:
        raise ValueError(f"Needs {recipe.window} days to learn from and a year to be judged on")
    first, L = int(np.argmax(ready)), limits_of(c, wide)
    L.current, L.turnover = None, None
    whole = compare.walk(r, dates, [m], L, recipe, c.p["every"], wide.cash, first, own=own_of(c) if m == "own" else None, bench=wide.benchmark, refs=wide.refs)[m]
    cash, rules, got = wide.cash[first:], Rules(every=c.p["every"], cost=o["cost"] / 1e4), []
    for part in PACES:
        w = compare.paced(whole, part)
        got.append(compare.run(r[first:], dates[first:], compare.Walk(w.targets, w.which[first:]), rules, cash))
    gaps = np.column_stack([evidence.at_same_risk(q.returns, got[0].returns, cash) for q in got[1:]])
    alone = evidence.best_by_luck(gaps, 1000)[1]
    years = len(cash) / 252
    for i, (part, q) in enumerate(zip(PACES, got, strict=True)):
        s = compare.summary(q.returns, cash)
        a.tables.setdefault("pace", []).append({"part": part, **{k: s[k] for k in ("yearly", "volatility", "sharpe", "fall")}, "turnover": float((q.traded / q.value[:-1]).sum() / 2 / years), "cost": float((q.cost / q.value[:-1]).sum() / years), "apart": float(gaps[:, i - 1].mean() * 252) if i else None, "luck": float(alone[i - 1]) if i and gaps[:, i - 1].mean() > 0 else None})
    best = max(a.tables["pace"], key=lambda q: q["sharpe"] or -9)
    held, want = np.array(wide.weights, float), now(c).weights(m)
    move = held + best["part"] * (want - held)
    a.detail = {"best": best["part"], "used": c.p["pace"], "method": methods_of(c)[m], "every": c.p["every"], "from": str(dates[first].date()), "sharpe": best["sharpe"], "whole": a.tables["pace"][0]["sharpe"], "luck": best["luck"], "weights": {x: round(float(v), 6) for x, v in zip(wide.refs, move, strict=True)}, "cash": float(1 - move.sum())}
    return a
