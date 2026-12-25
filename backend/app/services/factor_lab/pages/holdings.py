"""Exposure, further: where the bets come from, which were not meant, and how to take one off. Everything here stands on the risk model's exposures."""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core import record
from ..core import risk_model as R
from ..core.market import label
from ..core.scores import Scores
from ..core.statements import Statements, ranks
from .base import (
    BOOL,
    DATE,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    library,
    market,
    out,
)
from .bets import scored, subject
from .model import by_returns, held, names_of, today

YEAR = 252


def usual(o: R.Model) -> tuple[np.ndarray, np.ndarray]:
    """The market's own exposures now, and each name's share of it."""
    w = o.size[-1] / o.size[-1].sum()
    return w @ o.exposures(len(o.at) - 1), w


@card("exposure", "fe_ledger", {"fe_ledger": out("Return by market, sectors and factors", "faLedger", name=("Part", TEXT, "group"), kind=("Kind", TEXT, "group"), made=("Added to the return", PCT, "value")), "fe_ledger_line": out("Through time", "faLedgerLine", date=("Date", DATE, "x"), total=("In all", PCT, "value"), market=("The market", PCT, "value"), sectors=("Sectors", PCT, "value"), styles=("Styles", PCT, "value"), own=("Names by themselves", PCT, "value"))},
      (Opt("span", "Over", "1", kind="choice", choices=(("q", "Three months"), ("1", "The last year"), ("3", "Three years"), ("5", "Five years"))),))
def ledger(c: Ctx, o_: dict) -> Answer:
    """Today's weights held all along, each day's return cut by what every holding was exposed to at the time: the market, its sector, each style, and what it did by itself. A day's part grows with the money made before it, so the parts add up to the return exactly."""
    a, h = Answer(), held(c)
    o = R.model(R.Spec())
    n = {"q": 63, "1": 252, "3": 756, "5": 1260}[o_["span"]]
    end = len(o.m.dates)
    begin = max(end - n, o.begin + 1)
    r = np.asarray(o.m.r)
    parts, total = np.zeros((end - begin, len(o.names))), np.zeros(end - begin)
    size = np.abs(h.w).sum() + np.abs(h.v).sum()
    for ch in range(o.change(begin - 1), len(o.at)):
        lo, hi = max(o.at[ch] + 1, begin), min(o.at[ch + 1] + 1 if ch + 1 < len(o.at) else end, end)
        if lo >= hi:
            continue
        x = o.exposures(ch, h.at)
        b, _, known = by_returns(o, h.r, int(lo) - 1)
        for d in range(lo, hi):
            y, z = r[d, h.at].astype(float), h.r[d]
            ok, there = np.isfinite(y), np.isfinite(z) & known
            grow = size / max(np.abs(h.w)[ok].sum() + np.abs(h.v)[there].sum(), 1e-12)
            w, v = np.where(ok, h.w, 0) * grow, np.where(there, h.v, 0) * grow
            total[d - begin] = np.nan_to_num(y) @ w + np.nan_to_num(z) @ v
            parts[d - begin] = (w @ x + v @ b) * o.f[d]
    own = total - parts.sum(1)
    before = np.r_[1.0, np.cumprod(1 + total)[:-1]]
    add = parts * before[:, None]
    rows = [{"name": n_, "kind": k, "made": float(v)} for n_, k, v in zip(o.names, o.kinds, add.sum(0), strict=True)]
    rows.sort(key=lambda x: -abs(x["made"]))
    whole = float(np.prod(1 + total) - 1)
    a.tables["fe_ledger"] = [*(x for x in rows if abs(x["made"]) >= 5e-5), {"name": "Names by themselves", "kind": "own", "made": float((own * before).sum())}, {"name": "In all", "kind": "all", "made": whole}]
    kind, dates = np.array(o.kinds), o.m.dates[begin:]
    lines = {"total": np.cumsum(total * before), **{k + "s" if k != "market" else k: np.cumsum(add[:, kind == k].sum(1)) for k in ("market", "sector", "style")}, "own": np.cumsum(own * before)}
    a.tables["fe_ledger_line"] = [{"date": str(dates[i].date()), **{k: float(v[i]) for k, v in lines.items()}} for i in dated(dates, 500)]
    a.detail = {"whole": whole, "own": float((own * before).sum()), "from": str(dates[0].date()), "to": str(dates[-1].date())}
    return a


@card("exposure", "fe_names", {"fe_names": out("Risk by holding", "faRiskNames", name=("Holding", TEXT, "group"), money=("Of the money", PCT, "was"), risk=("Of the risk", PCT, "value"), factors=("Through factors", PCT, "value"), own=("By itself", PCT, "value"), swing=("Volatility", PCT, "value")), "fe_from": out("Which holding gives each exposure", "faFrom", name=("Holding", TEXT, "x"), factor=("Factor", TEXT, "group"), adds=("Adds", RATIO, "value"))},
      (Opt("count", "Holdings shown", 15, 5, 100, 1),))
def by_name(c: Ctx, o_: dict) -> Answer:
    """What each holding adds to the risk of the whole, through the factors it shares with the others and by itself. The grid is what it adds to each exposure above the market's, or takes away: its weight times how far it stands from the market."""
    a, h = Answer(), held(c)
    o, fc, s = today(c)
    var = R.variance(s.b, fc.cov[0], np.ones(len(s.own)), s.own)
    through = s.each @ (fc.cov[0] @ s.b) / var
    own, w, names = s.own / var, np.r_[h.w, h.v], names_of(c)
    each = np.where(w[:, None] != 0, s.each / np.where(w == 0, 1, w)[:, None], 0)
    swing = np.sqrt(np.maximum(((each @ fc.cov[0]) * each).sum(1) + s.own / np.where(w == 0, 1, w) ** 2, 0) * YEAR)
    rows = [{"name": n, "money": float(q), "risk": float(t + e), "factors": float(t), "own": float(e), "swing": float(z)} for n, q, t, e, z in zip(names, w, through, own, swing, strict=True)]
    rows.sort(key=lambda x: -x["risk"])
    a.tables["fe_names"] = rows[: o_["count"]]
    base, _ = usual(o)
    style = [i for i, k in enumerate(o.kinds) if k == "style"]
    far = s.each - w[:, None] * base
    top = np.argsort(-np.abs(far[:, style]).max(1))[: o_["count"]]  # those that matter most to some exposure
    a.tables["fe_from"] = [{"name": names[j], "factor": o.names[i], "adds": float(far[j, i])} for i in sorted(style, key=lambda i: -abs(far[:, i].sum())) for j in top]
    bets = 1 / float(np.square(np.array([x["risk"] for x in rows])).sum())
    a.detail = {"most": rows[0]["name"], "most_risk": rows[0]["risk"], "most_money": rows[0]["money"], "own": float(own.sum()), "bets": bets, "of": len(rows)}
    return a


@card("exposure", "fe_sector", {"fe_sector": out("Exposure within each sector", "faWithin", sector=("Sector", TEXT, "group"), factor=("Factor", TEXT, "x"), adds=("Adds to the lean", RATIO, "value"))})
def within(c: Ctx, o_: dict) -> Answer:
    """Each style's lean against the market, cut by the sector it comes from: what your names of a sector add, less what the market's names of that sector add. The rows of a style add up to its lean."""
    a, h = Answer(), held(c)
    o, _, s = today(c)
    _, bench = usual(o)
    x, sectors = o.exposures(len(o.at) - 1), o.m.sectors
    style = [i for i, k in enumerate(o.kinds) if k == "style"]
    labels = [*o.m.sector_names, "Others"]
    mine, theirs = np.zeros((len(labels), len(o.names))), np.zeros((len(labels), len(o.names)))
    for j, e in zip(h.at, s.each[: len(h.at)], strict=True):
        mine[sectors[j]] += e
    mine[-1] += s.each[len(h.at) :].sum(0)
    whole = np.abs(np.r_[h.w, h.v]).sum()
    for g in range(-1, len(o.m.sector_names)):
        its = sectors == g
        theirs[g] += (bench[its] @ x[its]) * whole
    gap = mine - theirs
    order = sorted(style, key=lambda i: -abs(gap[:, i].sum()))
    for g, name in enumerate(labels):
        if np.abs(gap[g][style]).max() > 1e-6:
            a.tables.setdefault("fe_sector", []).extend({"sector": name, "factor": o.names[i], "adds": float(gap[g, i])} for i in order)
    top = order[0]
    g = int(np.argmax(np.sign(gap[:, top].sum()) * gap[:, top]))
    a.detail = {"factor": o.names[top], "lean": float(gap[:, top].sum()), "sector": labels[g], "adds": float(gap[g, top])}
    return a


@card("exposure", "fe_bets", {"fe_bets": out("Bets meant and not meant", "faBets", name=("Bet", TEXT, "group"), exposure=("Against the market", RATIO, "value"), risk=("Of the risk against the market", PCT, "value"), meant=("Meant", BOOL, "group"))}, (Opt("meant", "Meant", "", kind="text"),))
def bets(c: Ctx, o_: dict) -> Answer:
    """Every way it differs from the market, by how much of the difference in returns it is likely to cause. Mark the ones you want; what is left is what you carry without having asked for it."""
    a, h = Answer(), held(c)
    o, fc, s = today(c)
    base, bench = usual(o)
    whole = np.r_[h.w, h.v].sum()
    b = s.b - base * whole
    alone = -bench * whole
    alone[h.at] += h.w
    own = float((alone**2 * np.nan_to_num(fc.own[0])).sum() + s.own[len(h.at) :].sum())
    var = float(b @ fc.cov[0] @ b) + own
    if var < 1e-14:
        raise ValueError("It holds the market itself, so it carries no bets against it")
    part = b * (fc.cov[0] @ b) / var
    meant = {x.strip().lower() for x in o_["meant"].split(",") if x.strip()}
    rows = [{"name": n, "exposure": float(e), "risk": float(p), "meant": n.lower() in meant} for n, e, p in zip(o.names, b, part, strict=True)]
    rows.append({"name": "Picking names", "exposure": None, "risk": own / var, "meant": "picking names" in meant})
    rows.sort(key=lambda x: -abs(x["risk"]))
    a.tables["fe_bets"] = [x for x in rows if abs(x["risk"]) >= 0.005 or x["meant"]]
    rest = [x for x in a.tables["fe_bets"] if not x["meant"]]
    a.detail = {"far": float(np.sqrt(var * YEAR)), "meant": sum(x["risk"] for x in rows if x["meant"]), "largest": rest[0]["name"] if rest else None, "largest_risk": rest[0]["risk"] if rest else None}
    return a


@dataclass(frozen=True)
class Tools:
    names: list[str]
    r: np.ndarray


def tools(o: R.Model) -> Tools:
    """Funds that can be bought or sold short to take a bet off."""
    m = market.market("fund")
    r = np.full((len(o.m.dates), len(m.names)), np.nan)
    at = o.m.dates.get_indexer(m.dates)
    r[at[at >= 0]] = np.asarray(m.r)[at >= 0]
    keep = np.isfinite(r[-504:]).mean(0) > 0.98
    return Tools([n for n, k in zip(m.names, keep, strict=True) if k], r[:, keep])


def hedge(size: float, cov: np.ndarray, t: np.ndarray, alone: np.ndarray, which: int, most: int) -> tuple[list[int], np.ndarray]:
    """The fewest of the tools that bring one exposure from `size` to nothing and change as little else as they can: one at a time, the one with which the trades swing least beyond the bet they take off."""
    b = np.zeros(len(cov))
    b[which] = size
    picked: list[int] = []
    w = np.zeros(0)
    best = np.inf
    for _ in range(most):
        found = None
        for j in range(len(t)):
            if j in picked:
                continue
            its = [*picked, j]
            x = t[its]
            q = x @ cov @ x.T + np.diag(alone[its])
            line = x[:, which]
            if np.abs(line).max() < 0.1:
                continue
            # least risk with the exposure at nothing
            k = np.zeros((len(its) + 1, len(its) + 1))
            k[:-1, :-1], k[:-1, -1], k[-1, :-1] = q, line, line
            try:
                got = np.linalg.solve(k, np.r_[-(x @ cov @ b), -b[which]])[:-1]
            except np.linalg.LinAlgError:
                continue
            e = b + got @ x
            left = float(e @ cov @ e + (got**2 * alone[its]).sum())
            if found is None or left < found[0]:
                found = (left, j, got)
        if found is None or (picked and found[0] > best * 0.75):  # another one must take off a quarter of what is left
            break
        best, picked, w = found[0], [*picked, found[1]], found[2]
    return picked, w


@card("exposure", "fe_off", {"fe_off": out("Take a bet off", "faOff", name=("Trade", TEXT, "group"), side=("Side", TEXT, "group"), weight=("Of the money", PCT, "value"), exposure=("Its exposure", RATIO, "value")), "fe_off_left": out("What is left", "faOffLeft", name=("Factor", TEXT, "group"), before=("Before", RATIO, "was"), after=("After", RATIO, "value")), "fe_off_line": out("On days not seen", "faOffLine", date=("Date", DATE, "x"), before=("Exposure before", RATIO, "was"), after=("Exposure after", RATIO, "value"))},
      (Opt("factor", "Bet", "", kind="text"), Opt("most", "Trades at most", 2, 1, 4, 1), Opt("cost", "Cost of a trade", 5.0, 0, 200, 1, unit="bps"), Opt("borrow", "Borrowing a year", 0.005, 0, 0.2, 0.0025, kind="share")))
def off(c: Ctx, o_: dict) -> Answer:
    """The fewest funds that bring the exposure to nothing, chosen so that they change as little else as they can. Each fund's exposures come from its returns over two years. The record sets the trades anew every quarter from days before only, and shows the exposure over the year after, the names' from their own scores and the funds' from their returns then: a bet that is really off stays near zero."""
    a, h = Answer(), held(c)
    o, fc, s = today(c)
    named = {n.lower(): i for i, n in enumerate(o.names)}
    base, _ = usual(o)
    lean = s.b - base * np.r_[h.w, h.v].sum()
    if o_["factor"]:
        if o_["factor"].lower() not in named:
            raise ValueError(f"No factor called “{o_['factor']}”")
        k = named[o_["factor"].lower()]
    else:
        risk = np.abs(lean * (fc.cov[0] @ lean)) * (np.array(o.kinds) != "market")
        k = int(np.argmax(risk))
    t = tools(o)
    b, alone, known = by_returns(o, t.r, len(o.m.dates) - 1)
    alone = np.where(known, alone, np.inf)
    ok = np.flatnonzero(known)
    aim = s.b.copy()
    if o.kinds[k] != "market":
        aim[k] = lean[k]  # the market's own share of a style is nobody's bet
    picked, w = hedge(float(aim[k]), fc.cov[0], b[ok], alone[ok], k, o_["most"])
    if not picked:
        raise ValueError(f"None of the funds here moves enough with {o.names[k]}")
    its = ok[picked]
    after = aim + w @ b[its]
    risk_of = lambda e, more: float(np.sqrt(max(e @ fc.cov[0] @ e + s.own.sum() + more, 0) * YEAR))
    swings = risk_of(s.b, 0.0), risk_of(s.b + w @ b[its], float((w**2 * alone[its]).sum()))
    a.tables["fe_off"] = [{"name": t.names[j], "side": "Buy" if v > 0 else "Sell short", "weight": float(v), "exposure": float(b[j, k])} for j, v in zip(its, w, strict=True)]
    order = np.argsort(-np.abs(np.r_[aim]) - 10 * (np.arange(len(aim)) == k))
    a.tables["fe_off_left"] = [{"name": o.names[i], "before": float(aim[i]), "after": float(after[i])} for i in order[:10]]
    # the record: trades from what was known, and the exposure half way through the year after

    def stood(day: int) -> tuple[np.ndarray, float]:
        """The mix's exposures at a close, with today's weights, and its lean on the bet."""
        ch = o.change(day)
        have = o.ok[ch][h.at]
        w_ = np.where(have, h.w, 0)
        be_, _, kn_ = by_returns(o, h.r, day)
        v_ = np.where(kn_, h.v, 0)
        grow = (np.abs(h.w).sum() + np.abs(h.v).sum()) / max(np.abs(w_).sum() + np.abs(v_).sum(), 1e-12)
        e = (w_ @ o.exposures(ch, h.at) + v_ @ be_) * grow
        if o.kinds[k] != "market":
            e[k] -= (o.size[ch] @ o.exposures(ch))[k] / o.size[ch].sum() * (h.w.sum() + h.v.sum())
        return e, float(np.abs(w_).sum() + np.abs(v_).sum())

    sums = []
    days = np.arange(max(o.begin + 504, len(o.m.dates) - 2520), len(o.m.dates) - 252, 63)
    f0 = o.forecasts(days, regime=False, mixes=False) if len(days) else None
    for q, d in enumerate(days):
        there = np.isfinite(t.r[d - 503 : d + 253]).mean(0) > 0.98
        now, known_ = stood(int(d))
        if there.sum() < 3 or known_ < 0.5 * np.abs(np.r_[h.w, h.v]).sum():
            continue
        cols = np.flatnonzero(there)
        be, al, kn = by_returns(o, t.r[:, cols], int(d))
        p, v = hedge(float(now[k]), f0.cov[q], be, np.where(kn, al, np.inf), k, o_["most"])
        if p:
            later, _, _ = by_returns(o, t.r[:, cols[p]], int(d) + 252, 252)
            then = stood(int(d) + 126)[0][k]
            sums.append((o.m.dates[d], then, then + v @ later[:, k]))
    a.tables["fe_off_line"] = [{"date": str(q[0].date()), "before": float(q[1]), "after": float(q[2])} for q in sums]
    size = np.abs(w).sum()
    a.detail = {"factor": o.names[k], "choices": [n for n, kind in zip(o.names, o.kinds, strict=True)], "before": float(aim[k]), "after": float(after[k]), "swing": swings[0], "swing_after": swings[1], "cost": float(size * o_["cost"] / 1e4), "yearly": float(-w[w < 0].sum() * o_["borrow"]), "size": float(size), "was": float(np.mean([abs(q[1]) for q in sums])) if sums else None, "held": float(np.mean([abs(q[2]) for q in sums])) if sums else None}
    return a


@card("exposure", "fe_moved", {"fe_moved": out("Why exposure moved", "faMoved", name=("Factor", TEXT, "group"), was=("Then", RATIO, "was"), now=("Now", RATIO, "value"), prices=("Prices", RATIO, "value"), trades=("Trades", RATIO, "value"), scores=("The names' own scores", RATIO, "value"))}, (Opt("days", "Over the last", 252, 21, 1260, 21, unit="days"),))
def moved(c: Ctx, o_: dict) -> Answer:
    """Each style exposure then and now, and what took it from one to the other: weights that drifted with prices, trades, and names whose own scores changed. The three add up. Trades are known where the portfolio keeps them or an older version; tickers typed with weights are taken to have been left alone."""
    from app.services.portfolio_v2.core import panel

    a, h = Answer(), held(c)
    o = R.model(R.Spec())
    d = max(len(o.m.dates) - 1 - int(o_["days"]), o.begin)
    ch, last = o.change(d), len(o.at) - 1
    level = np.asarray(o.m.level)
    now = {int(j): float(w) for j, w in zip(h.at, h.w, strict=True)}
    pid, traded = c.p["portfolio_id"].strip(), False
    then = None
    if pid and not c.p["list"].strip():
        try:
            b = panel.as_of(pid, str(o.m.dates[d].date()))
            then = {o.m.at[k]: float(v) for k, v in zip(b.refs, b.weights, strict=True) if k in o.m.at and v}
            traded = True
        except (ValueError, KeyError):
            then = None
    names = sorted(set(now) | set(then or {}))
    grown = np.nan_to_num(level[-1][names] / level[d][names], nan=1.0)
    w1 = np.array([now.get(j, 0.0) for j in names])
    if then is None:  # left alone: the weights then are those that prices turned into today's
        w0 = w1 / grown
        w0 = w0 / np.abs(w0).sum() * np.abs(w1).sum()
    else:
        w0 = np.array([then.get(j, 0.0) for j in names])
    drift = w0 * grown
    drift = drift / max(np.abs(drift).sum(), 1e-12) * np.abs(w0).sum()
    x0, x1 = o.exposures(ch, np.array(names)), o.exposures(last, np.array(names))
    for i, k in enumerate(o.kinds):
        if k == "style":
            row = {"name": o.names[i], "was": float(w0 @ x0[:, i]), "now": float(w1 @ x1[:, i]), "prices": float((drift - w0) @ x0[:, i]), "trades": float((w1 - drift) @ x0[:, i]), "scores": float(w1 @ (x1[:, i] - x0[:, i]))}
            a.tables.setdefault("fe_moved", []).append(row)
    a.tables["fe_moved"].sort(key=lambda x: -abs(x["now"] - x["was"]))
    top = a.tables["fe_moved"][0]
    why = max(("prices", "trades", "scores"), key=lambda k: abs(top[k]))
    a.detail = {"top": top["name"], "by": top["now"] - top["was"], "why": why, "traded": traded, "from": str(o.m.dates[d].date()), "to": str(o.m.dates[-1].date())}
    return a


@card("exposure", "fe_funds", {"fe_funds": out("Funds like this one", "faFunds", name=("Fund", TEXT, "group"), apart=("Likely gap in a year", PCT, "value"), together=("Move together", RATIO, "value"), made=("Return a year", PCT, "value"), mine=("Yours", PCT, "was"), cost=("Costs a year", PCT, "value"))}, (Opt("days", "Days", 504, 252, 2520, 21, unit="days"), Opt("count", "Shown", 10, 3, 40, 1), Opt("cheap", "Only cheaper than my fund", False, kind="switch")))
def funds(c: Ctx, o_: dict) -> Answer:
    """Every fund with prices here by how far its return is likely to end from this one's in a year, from the difference in exposures alone. What each costs a year is what it says today."""
    a = Answer()
    o, fc, s = today(c)
    t = tools(o)
    b, _, known = by_returns(o, t.r, len(o.m.dates) - 1, int(o_["days"]))
    q = subject(c)
    mine = pd.Series(q.r, q.dates).reindex(o.m.dates).to_numpy()[-int(o_["days"]) :]
    said = market.about()
    price = lambda k: (said.get(k) or {}).get("cost")
    held = {k: v for k, v in q.holds.items() if price(k) is not None}
    share = sum(abs(v) for v in held.values())
    pays = sum(abs(v) * price(k) for k, v in held.items()) / share if share else None
    if o_["cheap"] and pays is None:
        raise ValueError("What you hold has no yearly cost here, so no fund can be cheaper" if said else f"What a fund costs {market.ABOUT}")
    rows = []
    for j in np.flatnonzero(known):
        if o_["cheap"] and not (price(t.names[j]) is not None and price(t.names[j]) < pays):
            continue
        if len(q.holds) == 1 and t.names[j] in q.holds:
            continue
        d, y = s.b - b[j], t.r[-int(o_["days"]) :, j]
        ok = np.isfinite(y) & np.isfinite(mine)
        if ok.sum() > 120:
            rows.append({"name": t.names[j], "apart": float(np.sqrt(max(d @ fc.cov[0] @ d, 0) * YEAR)), "together": float(np.corrcoef(y[ok], mine[ok])[0, 1]), "made": float(y[ok].mean() * YEAR), "mine": float(mine[ok].mean() * YEAR), "cost": price(t.names[j])})
    if not rows:
        raise ValueError("No fund here is cheaper" if o_["cheap"] else "No funds have prices here for as many days")
    a.tables["fe_funds"] = sorted(rows, key=lambda x: x["apart"])[: o_["count"]]
    a.detail = {"nearest": a.tables["fe_funds"][0]["name"], "apart": a.tables["fe_funds"][0]["apart"], "of": len(rows), "pays": pays, "cost": a.tables["fe_funds"][0]["cost"]}
    return a


@card("exposure", "fe_share", {"fe_share": out("One share on every factor", "faShare", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), figure=("The figure", TEXT, "value"), all=("Among all", RATIO, "value"), sector=("In its sector", RATIO, "value")), "fe_share_line": out("Its place through time", "faShareLine", date=("Date", DATE, "x"))}, (Opt("name", "Share", "", kind="text"), Opt("years", "Years", 5, 1, 20, 1)))
def one_share(c: Ctx, o_: dict) -> Answer:
    """The share's place on each factor among all names and among those of its sector, 1 for the lowest and 100 for the highest, with the figure behind it. The highest is what the factor buys. Themes through time are the average of their factors at each month's end."""
    a, m, h = Answer(), market.market(), held(c)
    held_ = [m.names[j] for j in h.at[np.argsort(-np.abs(h.w))]]
    name = o_["name"].strip().upper().replace("-", "_").replace(".", "_") or (held_[0] if held_ else "")
    if name not in m.at:
        raise ValueError(f"No figures for {o_['name'] or 'any of its holdings'}. Type the ticker of a share")
    j = m.at[name]
    keys, place = scored(c)
    at = np.array([len(m.dates) - 1])
    s, f = Scores(m, at), Statements(m, at)
    alike = m.sectors == m.sectors[j]
    for i, k in enumerate(keys):
        if not np.isfinite(place[i, j]):
            continue
        with np.errstate(all="ignore"):
            v = float(np.asarray(library.ALL[k].make(s, f))[0, j])
        inside = place[i][alike & np.isfinite(place[i])]
        a.tables.setdefault("fe_share", []).append({"key": k, "name": library.ALL[k].name, "theme": library.ALL[k].theme, "figure": f"{v:.3g}", "all": float(1 + 99 * place[i, j]), "sector": float(1 + 99 * ((inside < place[i, j]).sum() + 0.5) / len(inside)) if len(inside) >= 5 else None})
    if "fe_share" not in a.tables:
        raise ValueError(f"{name} trades too little to have a place among the others")
    from ..core import build as B

    back = B.changes(m.dates, "month")
    back = back[back >= max(len(m.dates) - 1 - 252 * o_["years"], 252)][:: 1 if o_["years"] <= 5 else 3]
    s2, f2, ok = Scores(m, back), Statements(m, back), B.counted(m, back, B.Recipe())
    by: dict[str, list] = {}
    with np.errstate(all="ignore"):
        for k in keys:
            by.setdefault(library.ALL[k].theme, []).append(ranks(np.where(ok, np.asarray(library.ALL[k].make(s2, f2), float), np.nan))[:, j])
        lines = {t: 1 + 99 * np.nanmean(v, axis=0) for t, v in by.items()}
    a.tables["fe_share_line"] = [{"date": str(m.dates[d].date()), **{f"t{q}": float(v[i]) if np.isfinite(v[i]) else None for q, v in enumerate(lines.values())}} for i, d in enumerate(back)]
    rows = sorted(a.tables["fe_share"], key=lambda x: -x["all"])
    a.tables["fe_share"] = rows
    a.detail = {"name": label(name), "company": market.known_names().get(name, ("",))[0], "sector": [*m.sector_names, ""][m.sectors[j]], "themes": list(lines), "best": rows[0]["name"], "worst": rows[-1]["name"], "choices": [label(x) for x in held_[:40]]}
    return a


def _dry(o: R.Model) -> pd.Series:
    """Surprises in how hard it was to trade: the middle name's price move for each dollar traded, month by month, less what the months before led one to expect."""
    with np.errstate(all="ignore"):
        x = np.where(o.m.dollars > 0, np.abs(o.m.r) / o.m.dollars, np.nan)
        big = np.isfinite(o.m.traded) & (o.m.traded > 1e7)
        day = pd.Series(np.nanmedian(np.where(big, x, np.nan), axis=1), o.m.dates)
    v = np.log(day.replace(0, np.nan)).resample("ME").mean().dropna()
    t = pd.concat({"y": v, "a": v.shift(1), "b": v.shift(2)}, axis=1).dropna()
    z = np.column_stack([np.ones(len(t)), t[["a", "b"]]])
    e = t["y"] - z @ np.linalg.lstsq(z, t["y"].to_numpy(), rcond=None)[0]
    return e / e.std()


@card("exposure", "fe_dry", {"fe_dry": out("When trading dries up", "faDry", name=("Holding", TEXT, "group"), effect=("In such a month", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"))}, (Opt("months", "Months", 120, 36, 300, 12, unit="months"), Opt("market", "With the market taken out", True, kind="switch"), Opt("count", "Holdings shown", 12, 3, 60, 1)))
def dry(c: Ctx, o_: dict) -> Answer:
    """What it, and its largest holdings, did in a month when prices moved one usual step further for each dollar traded than the months before led one to expect (after Amihud 2002 and Acharya and Pedersen 2005). Falls make trading harder too, so the market is taken out unless you leave it in."""
    a, h = Answer(), held(c)
    o = R.model(R.Spec())
    e, s = _dry(o), subject(c)
    r = np.asarray(o.m.r)
    cols = {"All of it": pd.Series(s.r, s.dates)}
    top = np.argsort(-np.abs(np.r_[h.w, h.v]))[: o_["count"]]
    names = names_of(c)
    if len(names) > 1:
        for j in top:
            cols[names[j]] = pd.Series(r[:, h.at[j]].astype(float) if j < len(h.at) else h.r[:, j - len(h.at)], o.m.dates)
    mk = record.monthly(np.nan_to_num(o.f[:, 0]), o.m.dates)
    for name, y in cols.items():
        y = y.dropna()
        t = pd.concat({"y": record.monthly(y.to_numpy(), y.index), "e": e, "m": mk}, axis=1, sort=True).dropna().iloc[-o_["months"] :]
        if len(t) < 36:
            continue
        x = np.column_stack([np.ones(len(t)), t["e"], *([t["m"]] if o_["market"] else [])])
        inv = np.linalg.inv(x.T @ x)
        b = inv @ x.T @ t["y"]
        u = x * (t["y"].to_numpy() - x @ b)[:, None]
        se = float(np.sqrt((inv @ (u.T @ u) @ inv)[1, 1]) * np.sqrt(len(t) / (len(t) - x.shape[1])))
        a.tables.setdefault("fe_dry", []).append({"name": name, "effect": float(b[1]), "low": float(b[1] - 1.645 * se), "high": float(b[1] + 1.645 * se)})
    if "fe_dry" not in a.tables:
        raise ValueError("Needs three years of months")
    first = a.tables["fe_dry"][0]
    a.detail = {"effect": first["effect"], "clear": first["low"] * first["high"] > 0, "last": float(e.iloc[-1]), "month": str(e.index[-1].date()), "worst": [str(d.date()) for d in e.nlargest(3).index]}
    return a


@card("exposure", "fe_baskets", {"fe_baskets": out("To your own themes", "faBaskets", name=("Theme", TEXT, "group"), beta=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), made=("The theme, against the market", PCT, "value"), held=("Of the money in it", PCT, "value"), since=("Since", TEXT, "group"), why=("Reason", TEXT, "group"))}, (Opt("baskets", "Themes", "", kind="text"), Opt("days", "Days", 504, 126, 2520, 21, unit="days")))
def baskets(c: Ctx, o_: dict) -> Answer:
    """How it moves with baskets of your own, each in equal parts and with the market taken out, all of them together. A line is a name, its tickers, and if you like the date it began and the reason, with bars between: Weight loss | LLY, NVO | 2023-06-01 | New drugs."""
    a = Answer()
    lines = [x.strip() for x in o_["baskets"].split("\n") if x.strip()]
    if not lines:
        raise ValueError("Write a theme on each line: a name, a bar and its tickers")
    if len(lines) > 12:
        raise ValueError("Give twelve themes at most")
    o, s, m = R.model(R.Spec()), subject(c), market.market()
    r = np.asarray(m.r)
    cols, about = {}, {}
    for line in lines:
        part = [x.strip() for x in line.split("|")]
        ticks = [t.upper().replace("-", "_").replace(".", "_") for t in re.split(r"[,\s]+", part[1])] if len(part) > 1 else []
        its = [m.at[t] for t in ticks if t in m.at]
        if not its:
            raise ValueError(f"None of the tickers of “{part[0]}” has prices here")
        try:
            since = pd.Timestamp(part[2]) if len(part) > 2 and part[2] else m.dates[0]
        except ValueError as e:
            raise ValueError(f"“{part[2]}” is not a date. Write it as 2023-06-01") from e
        y = pd.Series(np.nanmean(np.where(np.isfinite(r[:, its]).any(1, keepdims=True), r[:, its], 0), axis=1), m.dates) - pd.Series(o.f[:, 0], m.dates)
        cols[part[0]] = y[y.index >= max(since, o.m.dates[o.begin])]
        about[part[0]] = {"held": sum(v for k, v in s.holds.items() if k in {m.names[j] for j in its}), "since": str(since.date()) if since > m.dates[0] else "", "why": part[3] if len(part) > 3 else ""}
    t = pd.concat({"y": pd.Series(s.r, s.dates), "_m": pd.Series(o.f[:, 0], m.dates), **cols}, axis=1, sort=True).dropna().iloc[-int(o_["days"]) :]
    if len(t) < 60:
        raise ValueError("Fewer than three months since these themes began")
    import statsmodels.api as sm

    f = sm.OLS(t["y"], sm.add_constant(t.drop(columns="y"))).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    a.tables["fe_baskets"] = [{"name": k, "beta": float(f.params[k]), "low": float(f.params[k] - 1.645 * f.bse[k]), "high": float(f.params[k] + 1.645 * f.bse[k]), "made": float(np.prod(1 + t[k]) - 1), **about[k]} for k in cols]
    a.detail = {"days": len(t), "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


@card("exposure", "fe_several", {"fe_several": out("Several portfolios", "faSeveral", name=("Portfolio", TEXT, "group"), factor=("Factor", TEXT, "x"), lean=("Against the market", RATIO, "value")), "fe_several_risk": out("Their risk", "faSeveralRisk", name=("Portfolio", TEXT, "group"), value=("Money", RATIO, "value"), swing=("Volatility", PCT, "value"), beta=("Exposure to the market", RATIO, "value"), own=("From names by themselves", PCT, "value"))}, (Opt("ids", "Portfolios", "", kind="text"),))
def several(c: Ctx, o_: dict) -> Answer:
    """Every saved portfolio by its lean against the market, and all of them added up by money. Leave the list empty for all."""
    from app.services.portfolio_v2.core import panel, store

    a, o = Answer(), R.model(R.Spec())
    wanted = [x.strip() for x in o_["ids"].split(",") if x.strip()]
    found = [p for p in store.listing() if (not wanted or p["id"] in wanted)]
    fc = o.forecasts(np.array([len(o.m.dates) - 1]))
    base, _ = usual(o)
    x = o.exposures(len(o.at) - 1)
    style = [i for i, k in enumerate(o.kinds) if k == "style"]
    got, total, whole = [], np.zeros(len(o.m.names)), 0.0
    others, more = np.zeros(len(o.names)), 0.0
    for p in found[:20]:
        try:
            b = panel.book(p["id"])
        except (ValueError, KeyError):
            continue
        its = {k: float(w) for k, w in zip(b.refs, b.weights, strict=True) if w}
        w = np.zeros(len(o.m.names))
        for k, v in its.items():
            if k in o.m.at and o.ok[-1][o.m.at[k]]:
                w[o.m.at[k]] += v
        rest = [k for k in its if not (k in o.m.at and o.ok[-1][o.m.at[k]])]
        e, alone = np.zeros(len(o.names)), 0.0
        if rest:
            r = panel.prices(rest).pct_change(fill_method=None).reindex(o.m.dates).to_numpy(float)
            be, ow, _ = by_returns(o, r, len(o.m.dates) - 1)
            v = np.array([its[k] for k in rest])
            e, alone = v @ be, float((v**2 * ow).sum())
        value = float(b.value)
        got.append((p["name"], value, w, e, alone))
        total += w * value
        others += e * value
        more += alone * value**2
        whole += value
    if not got:
        raise ValueError("There is no saved portfolio to compare")
    if len(got) > 1:
        got.append(("All together", whole, total / whole, others / whole, more / whole**2))
    for name, value, w, e, alone in got:
        b, own = w @ x + e, float((w**2 * np.nan_to_num(fc.own[0])).sum()) + alone
        var = float(b @ fc.cov[0] @ b) + own
        gap = b - base * b[0]
        a.tables.setdefault("fe_several", []).extend({"name": name, "factor": o.names[i], "lean": float(gap[i])} for i in style)
        a.tables.setdefault("fe_several_risk", []).append({"name": name, "value": value, "swing": float(np.sqrt(var * YEAR)), "beta": float(b[0]), "own": own / var if var else None})
    a.detail = {"count": len(found)}
    return a


@card("exposure", "fe_goal", {"fe_goal": out("Reach a wanted exposure", "faGoal", name=("Name", TEXT, "group"), now=("Now", PCT, "was"), then=("Then", PCT, "value"), change=("Change", PCT, "value")), "fe_goal_left": out("Every exposure before and after", "faGoalLeft", name=("Factor", TEXT, "group"), before=("Before", RATIO, "was"), after=("After", RATIO, "value"), wanted=("Wanted", RATIO, "value"))},
      (Opt("want", "Wanted", "", kind="text"), Opt("most", "Most in one name", 0.2, 0.01, 1, 0.01, kind="share"), Opt("add", "New names looked at", 60, 0, 300, 10), Opt("hold", "Other styles may move", 0.15, 0, 2, 0.05)))
def goal(c: Ctx, o_: dict) -> Answer:
    """The least money moved that brings the styles you name to where you want them against the market, with the other styles held near where they are. New names are the largest ones, and none is sold short."""
    from scipy.optimize import linprog

    a, h = Answer(), held(c)
    o, fc, s = today(c)
    named, wanted = {n.lower(): i for i, n in enumerate(o.names)}, {}
    for part in filter(None, (p.strip() for p in re.split(r"[,;\n]+", o_["want"]))):
        g = re.fullmatch(r"(.+?)\s+([+-]?\d+(?:\.\d+)?)", part)
        if not g or g[1].lower() not in named:
            raise ValueError(f"Could not read “{part}”. Write a style and where it should be: Momentum 0.3")
        wanted[named[g[1].lower()]] = float(g[2])
    if not wanted:
        raise ValueError("Say which style, and where it should be: Momentum 0.3")
    if (np.r_[h.w, h.v] < 0).any():
        raise ValueError("This works on portfolios without short positions")
    base, bench = usual(o)
    new = [j for j in np.argsort(-bench) if j not in set(h.at)][: o_["add"]]
    its = np.r_[h.at, new].astype(int)
    x = np.vstack([o.exposures(len(o.at) - 1, its), np.divide(s.each[len(h.at) :], np.where(h.v == 0, 1, h.v)[:, None])]) if len(h.v) else o.exposures(len(o.at) - 1, its)
    w0 = np.r_[h.w, np.zeros(len(new)), h.v]
    whole = float(w0.sum())
    lines = {}
    for i, k in enumerate(o.kinds):
        at = base[i] * whole
        here = float(w0 @ x[:, i])
        if i in wanted:
            lines[o.names[i]] = (x[:, i], at + wanted[i] * whole - 0.005, at + wanted[i] * whole + 0.005)
        elif k == "style":
            lines[o.names[i]] = (x[:, i], here - o_["hold"], here + o_["hold"])
    most = np.maximum(np.full(len(w0), o_["most"] * whole), w0)
    # bought and sold are two sets of unknowns, so that the money moved is a plain sum and few names carry it
    n = len(w0)
    rows = np.vstack([v for q, lo, hi in lines.values() for v in (np.r_[q, -q], np.r_[-q, q])])
    ends = np.array([e for q, lo, hi in lines.values() for e in (hi - w0 @ q, w0 @ q - lo)])
    got = linprog(np.ones(2 * n), A_ub=rows, b_ub=ends, A_eq=np.r_[np.ones(n), -np.ones(n)][None], b_eq=[0.0], bounds=[*((0, v) for v in most - w0), *((0, v) for v in w0)], method="highs")
    if not got.success:
        raise ValueError("No mix of these names gets there within the limits. Allow more new names, or let the other styles move further")
    w = w0 + got.x[:n] - got.x[n:]
    names = [*(label(o.m.names[j]) for j in its), *names_of(c)[len(h.at) :]]
    d = np.where(np.abs(w - w0) < 5e-5, 0, w - w0)
    a.tables["fe_goal"] = [{"name": names[j], "now": float(w0[j]), "then": float(w[j]), "change": float(d[j])} for j in np.argsort(-np.abs(d)) if d[j]]
    if not a.tables["fe_goal"]:
        raise ValueError("It is there already")
    a.tables["fe_goal_left"] = [{"name": o.names[i], "before": float(w0 @ x[:, i] - base[i] * whole), "after": float(w @ x[:, i] - base[i] * whole), "wanted": wanted.get(i)} for i, k in enumerate(o.kinds) if k == "style"]
    own = np.r_[np.nan_to_num(fc.own[0][its]), np.divide(s.own[len(h.at) :], np.where(h.v == 0, 1, h.v) ** 2)] if len(h.v) else np.nan_to_num(fc.own[0][its])
    b = d @ x
    a.detail = {"traded": float(np.abs(d).sum() / 2), "names": len(a.tables["fe_goal"]), "added": int(((w0 == 0) & (w > 5e-5)).sum()), "far": float(np.sqrt((b @ fc.cov[0] @ b + (d**2 * own).sum()) * YEAR)), "styles": [n for n, k in zip(o.names, o.kinds, strict=True) if k == "style"]}
    return a

