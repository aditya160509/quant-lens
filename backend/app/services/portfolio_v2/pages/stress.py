"""Stress: what happens in a crisis?"""

from __future__ import annotations

import json

import numpy as np

from ..core import panel, risk, store, stress
from ..core.covariance import covariance
from .base import (
    COUNT,
    CRISIS_NAMES,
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
    inp,
    out,
)

INPUTS["stress"] = (inp("Portfolio", "portfolio_id", "Portfolio", ""), WINDOW, ESTIMATOR, HALF_LIFE)


def _replays(c: Ctx) -> list[tuple[str, str, str, dict]]:
    if "_replays" not in c.__dict__:
        flat, gap = c.book.complete()
        c.__dict__["_replays"] = [(n, s, e, got) for n, s, e in stress.CRISES if (got := stress.crisis(flat, gap, c.book.dates, c.w, c.book.cash, s, e))]
    return c.__dict__["_replays"]


@card("stress", "crises", {"crises": out("Past crises on today's holdings", "pfCrises", crisis=("Crisis", TEXT, "group"), portfolio=("Portfolio", PCT, "value"), money=("Money", MONEY, "value"), benchmark=("Benchmark", PCT, "was"), worst=("Lowest point", PCT, "low"), start=("From", DATE, "x"), end=("To", DATE, "x"), estimated=("Estimated", PCT, "value"), by=("Most of it", TEXT, "group")),
                           "crisis_holdings": out("Which holding did it", "pfCrisisHoldings", crisis=("Crisis", TEXT, "x"), name=("Holding", TEXT, "group"), part=("Of the result", PCT, "value"), move=("Its move", PCT, "value"))})
def crises(c: Ctx, o: dict) -> Answer:
    a = Answer()
    for name, s, e, got in _replays(c):
        rows = got["rows"]
        order = np.argsort(got["each"])
        by = ", ".join(f"{c.names[j]} {got['each'][j] * 100:.1f}" for j in order[:2] if got["each"][j] < -0.0005)
        a.tables.setdefault("crises", []).append({"crisis": name, "portfolio": got["end"], "money": got["end"] * c.book.value, "benchmark": float(np.prod(1 + c.book.benchmark[rows]) - 1), "worst": got["worst"], "start": s, "end": e, "estimated": got["estimated"], "by": by})
        a.tables.setdefault("crisis_holdings", []).extend({"crisis": name, "name": c.names[j], "part": got["each"][j], "move": got["moves"][j]} for j in range(len(c.names)))
    if not a.tables:
        raise ValueError("The prices here cover no past crisis")
    worst = min(a.tables["crises"], key=lambda r: r["portfolio"])
    a.detail = {"worst": worst, "benchmark": c.benchmark_name, "missing": [n for n, _, _ in stress.CRISES if n not in {r["crisis"] for r in a.tables["crises"]}]}
    return a


@card("stress", "crisis_path", {"crisis_path": out("Day by day", "pfCrisisPath", date=("Date", DATE, "x"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"))},
      (Opt("crisis", "Crisis", "Covid", kind="choice", choices=CRISIS_NAMES), Opt("after", "Days after", 126, 0, 756, 21, unit="days")))
def crisis_path(c: Ctx, o: dict) -> Answer:
    a = Answer()
    got = next((x for x in _replays(c) if x[0] == o["crisis"]), None)
    if got is None:
        raise ValueError(f"The prices here do not cover {o['crisis']}")
    name, s, e, r = got
    rows = r["rows"]
    span = np.arange(rows[0], min(rows[-1] + 1 + int(o["after"]), len(c.book.dates)))
    flat, _ = c.book.complete(slice(span[0], span[-1] + 1))
    path = (np.cumprod(1 + flat, axis=0) - 1) @ c.w + (np.cumprod(1 + c.book.cash[span]) - 1) * c.book.cash_weight
    bench = np.cumprod(1 + c.book.benchmark[span]) - 1
    before = c.book.dates[span[0] - 1] if span[0] else c.book.dates[span[0]]
    a.tables["crisis_path"] = [{"date": str(before.date()), "portfolio": 0.0, "benchmark": 0.0}, *({"date": str(c.book.dates[t].date()), "portfolio": float(path[i]), "benchmark": float(bench[i])} for i, t in enumerate(span))]
    back = np.flatnonzero(path[len(rows) :] >= 0)
    a.detail = {"crisis": name, "from": s, "to": e, "end": r["end"], "worst": float(path.min()), "back": int(back[0]) + 1 if len(back) else None, "after": int(o["after"]), "benchmark": c.benchmark_name}
    return a


READY = [("Shares fall 20%", {"market": -0.2}), ("Shares fall 40%", {"market": -0.4}), ("Shares rise 20%", {"market": 0.2}), ("Largest holding halves", {"largest": -0.5}),
         ("Technology shares fall 30%", {"QQQ": -0.3}), ("Long bonds fall 15%", {"TLT": -0.15}), ("Shares and long bonds fall 15%", {"market": -0.15, "TLT": -0.15}),
         ("High-yield bonds fall 15%", {"HYG": -0.15}), ("Gold falls 20%", {"GLD": -0.2}), ("Oil rises 50%", {"USO": 0.5})]
# What can be moved without being held; the holdings follow it.
OUTSIDE = (("QQQ", "Technology shares"), ("IWM", "Small companies"), ("EFA", "Shares outside the US"), ("TLT", "Long bonds"), ("HYG", "High-yield bonds"), ("GLD", "Gold"), ("USO", "Oil"))


def _moves(c: Ctx, shocks: dict[str, float], follow: bool, level: float | None) -> np.ndarray:
    """Holdings' moves in a scenario. A shock is on `market`, `largest`, `group:<name>`, a holding, or a fund of `OUTSIDE` that is not held."""
    n = len(c.w)
    apart = [k for k, _ in OUTSIDE if k in shocks and k not in c.book.refs and k in panel.known()]
    more = [panel.prices([k])[k].pct_change(fill_method=None).reindex(c.dates).fillna(0).to_numpy()[-len(c.x) :] for k in apart]
    x = np.column_stack([c.x, c.market[-len(c.x) :], *more])
    cov = covariance(x, c.p["estimator"], c.p["half_life"])
    if level is not None:
        cov = stress.jump(cov, level)
    known: dict[int, float] = {}
    for k, v in shocks.items():
        if not -1 <= v <= 5:
            raise ValueError("A move is between -100% and 500%")
        if k == "market":
            known[n] = v
        elif k == "largest":
            known[int(np.argmax(c.w))] = v
        elif k.startswith("group:"):
            for j, g in enumerate(c.book.groups):
                if g == k[6:]:
                    known[j] = v
        elif k in c.book.refs:
            known[c.book.refs.index(k)] = v
        elif k in apart:
            known[n + 1 + apart.index(k)] = v
    if not known:
        raise ValueError("Give the market, a holding or a group a move")
    return stress.shock(cov, known, follow)[:n]


@card("stress", "scenario", {"scenario": out("Your own scenario", "pfScenario", name=("Holding", TEXT, "group"), move=("Move", PCT, "value"), part=("Of the result", PCT, "value"), money=("Money", MONEY, "value"), given=("Set by you", TEXT, "group"))},
      (Opt("shocks", "Moves", '{"market": -0.2}', kind="text"), Opt("follow", "The rest follows", True, kind="switch"), Opt("level", "Correlations, 0 as usual", 0, 0, 0.99, 0.01)))
def scenario(c: Ctx, o: dict) -> Answer:
    a = Answer()
    shocks = {str(k): float(v) for k, v in json.loads(o["shocks"]).items()}
    move = _moves(c, shocks, o["follow"], o["level"] or None)
    given = set(shocks)
    a.tables["scenario"] = sorted(({"name": n, "move": move[j], "part": c.w[j] * move[j], "money": c.w[j] * move[j] * c.book.value, "given": "Yes" if c.book.refs[j] in given or f"group:{c.book.groups[j]}" in given else ""} for j, n in enumerate(c.names)), key=lambda r: r["part"])
    a.detail = {"result": float(move @ c.w), "money": float(move @ c.w * c.book.value), "shocks": shocks, "refs": [[r, n] for r, n in zip(c.book.refs, c.names)], "groups": sorted({g for g in c.book.groups if g}), "outside": [[k, n] for k, n in OUTSIDE if k not in c.book.refs and k in panel.known()]}
    return a


def kept() -> list[dict]:
    return store.kv("scenarios") or []


@card("stress", "scenarios", {"scenarios": out("All scenarios", "pfScenarios", name=("Scenario", TEXT, "group"), result=("Portfolio", PCT, "value"), money=("Money", MONEY, "value"), worst=("Hurt most", TEXT, "group"), mine=("Yours", TEXT, "group"))})
def scenarios(c: Ctx, o: dict) -> Answer:
    a, rows = Answer(), []
    for mine, name, shocks, follow, level in [*((False, n, s, True, None) for n, s in READY), *((True, k["name"], k["shocks"], k.get("follow", True), k.get("level") or None) for k in kept())]:
        try:
            m = _moves(c, shocks, follow, level)
        except ValueError:
            continue
        j = int(np.argmin(m * c.w))
        rows.append({"name": name, "result": float(m @ c.w), "money": float(m @ c.w * c.book.value), "worst": f"{c.names[j]} {m[j] * c.w[j] * 100:.1f}" if m[j] * c.w[j] < -0.0005 else "", "mine": "Yes" if mine else "", "shocks": json.dumps(shocks), "follow": follow, "level": level or 0})
    a.tables["scenarios"] = sorted(rows, key=lambda r: r["result"])
    return a


@card("stress", "reverse", {"reverse": out("What it takes to lose this", "pfReverse", name=("Holding", TEXT, "group"), move=("Move", PCT, "value"), part=("Of the loss", PCT, "value"), sigmas=("Its own standard deviations", RATIO, "value"))},
      (Opt("loss", "Lose", 0.2, 0.01, 0.9, 0.01, kind="share"), Opt("days", "Within", 21, 1, 252, 1, unit="days")))
def reverse(c: Ctx, o: dict) -> Answer:
    a, d = Answer(), int(o["days"])
    move, sigmas = stress.likeliest(c.cov, c.w, o["loss"], d)
    sd = np.sqrt(np.diag(c.cov) * d)
    a.tables["reverse"] = sorted(({"name": n, "move": max(move[j], -1.0), "part": float(c.w[j] * move[j] / -o["loss"]), "sigmas": move[j] / sd[j]} for j, n in enumerate(c.names)), key=lambda r: -r["part"])
    hits, spans = stress.how_often(c.mix, o["loss"], d)
    a.detail = {"loss": o["loss"], "money": o["loss"] * c.book.value, "days": d, "sigmas": sigmas, "hits": hits, "spans": spans, "years": round(len(c.mix) / 252, 1), "market": _market(c, -o["loss"])}
    return a


def _market(c: Ctx, result: float) -> float:
    """What the market usually does when the portfolio moves this much."""
    m, x = c.market[-len(c.x) :], c.mix[-len(c.x) :]
    return float(np.cov(m, x)[0, 1] / x.var(ddof=1) * result)


@card("stress", "jump", {"jump": out("If correlations jump", "pfJump", level=("Average correlation", RATIO, "x"), volatility=("Volatility", PCT, "value"), loss=("Daily loss, 1 day in 20", PCT, "value"))},
      (Opt("level", "Correlation", 0.8, 0.0, 0.99, 0.01),))
def jump(c: Ctx, o: dict) -> Answer:
    a = Answer()
    if len(c.w) < 2:
        raise ValueError("Needs two holdings")
    corr = risk.correlation(c.cov)
    n = len(corr)
    now = float((corr.sum() - n) / (n * (n - 1)))
    grid = np.unique(np.r_[np.linspace(0, 0.95, 20), now, o["level"]])
    vol = np.array([risk.volatility(stress.jump(c.cov, x), c.w) for x in grid])
    a.tables["jump"] = [{"level": float(g), "volatility": float(v), "loss": float(v / risk.YEAR * 1.6449)} for g, v in zip(grid, vol)]
    a.detail = {"now": now, "volatility": c.volatility, "level": o["level"], "then": risk.volatility(stress.jump(c.cov, o["level"]), c.w), "none": float(np.abs(c.w) @ np.sqrt(np.diag(c.cov)) * risk.YEAR)}
    return a


@card("stress", "worst", {"worst": out("Worst stretches", "pfWorst", span=("Stretch", TEXT, "group"), **{"return": ("Portfolio", PCT, "value")}, money=("Money", MONEY, "value"), benchmark=("Benchmark's worst", PCT, "was"), usual_bad=("One in twenty", PCT, "value"), **{"from": ("From", DATE, "x"), "to": ("To", DATE, "x")})})
def worst(c: Ctx, o: dict) -> Answer:
    a = Answer()
    bench = {x["span"]: x["return"] for x in stress.worst_spans(c.benchmark, c.dates)}
    a.tables["worst"] = [{**x, "money": x["return"] * c.book.value, "benchmark": bench.get(x["span"])} for x in stress.worst_spans(c.mix, c.dates)]
    a.detail = {"since": str(c.dates[0].date()), "benchmark": c.benchmark_name}
    return a


FUNDS = ("AGG", "IEF", "TLT", "GLD", "SLV", "USO", "HYG", "LQD", "SPY", "QQQ", "IWM", "EFA", "EEM", "XLU", "XLP", "XLV", "XLE")


@card("stress", "hedge", {"hedge": out("What would cut the loss", "pfHedge", fund=("Fund", TEXT, "group"), size=("Size", PCT, "value"), cut_after=("Loss cut, unseen years", PCT, "value"), cut_before=("Loss cut, years chosen on", PCT, "was"), return_change=("Return a year, change", PCT, "value"), fall_without=("Worst fall without", PCT, "was"), fall_with=("Worst fall with", PCT, "value"), vol_with=("Volatility with", PCT, "value"))},
      (Opt("most", "Largest size", 0.3, 0.05, 1, 0.05, kind="share"), Opt("confidence", "Worst days", 0.95, 0.9, 0.99, 0.01, kind="share"), Opt("short", "Allow selling short", False, kind="switch")))
def hedge(c: Ctx, o: dict) -> Answer:
    a = Answer()
    known = panel.known()
    refs = [r for r in FUNDS if r in known]
    if not refs:
        raise ValueError("No fund to hedge with has prices here")
    p = panel.prices(refs).pct_change(fill_method=None).reindex(c.dates)
    rows = stress.hedge(c.mix, {"": c.cash, **{r: p[r].to_numpy() for r in refs if r not in panel.CASH}}, c.cash, o["most"], o["confidence"])
    rows = [r for r in rows if r["size"] > 1e-9 or (o["short"] and r["size"] < -1e-9)]
    a.tables["hedge"] = [{**r, "ref": r["fund"], "fund": panel.label(r["fund"]) if r["fund"] else "Cash"} for r in rows if not r["fund"] or r["cut_before"] > 0.005][:14]
    half = len(c.dates) // 2
    a.detail = {"split": str(c.dates[half].date()), "from": str(c.dates[0].date()), "worked": sum(1 for r in rows if r["fund"] and r["cut_after"] > 0.02), "tried": len(rows), "fall": rows[0]["fall_without"] if rows else 0.0}
    return a


def headline(c: Ctx, detail: dict) -> str:
    w = (detail.get("crises") or {}).get("worst")
    return f"{w['crisis']} would have taken {-w['portfolio']:.0%}, or ${-w['money']:,.0f}, against {-w['benchmark']:.0%} for {detail['crises']['benchmark']}" if w else ""


__all__ = ["COUNT", "headline"]
