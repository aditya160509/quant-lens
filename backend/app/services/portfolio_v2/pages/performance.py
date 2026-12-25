"""Performance: what did I earn, and what made it?"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from app.services.shared import metrics as M

from ..core import evidence, ledger, panel, risk, store
from ..core.compare import summary
from .base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    INPUTS,
    MONEY,
    PCT,
    PRICE,
    RATIO,
    TEXT,
    YEAR_,
    Answer,
    Ctx,
    Opt,
    card,
    inp,
    lines,
    out,
)
from .risk import by_factors, known_factors
from .track import (
    LESS,
    PERIODS,
    Track,
    added,
    first_day,
    own_rate,
    track,
    unrecorded,
    yearly,
)

INPUTS["performance"] = (inp("Portfolio", "portfolio_id", "Portfolio", ""), inp("Period", "period", "Period", "all", kind="choice", choices=PERIODS), inp("Returns", "less", "Take off every return", "", kind="choice", choices=LESS), inp("Returns", "less_rate", "That rate, a year", 0.025, -0.2, 0.5, 0.001, kind="share", needs=("less", "rate")))


def _t(c: Ctx) -> Track:
    if "_part" not in c.__dict__:
        whole = track(c)
        c.__dict__["_part"] = whole.since(first_day(whole.dates, c.p["period"]))
    return c.__dict__["_part"]


@card("performance", "earned", {"earned": out("Value", "pfEarned", date=("Date", DATE, "x"), value=("Portfolio", MONEY, "value"), benchmark=("Same money in the benchmark", MONEY, "was"), paid=("Money put in", MONEY, "was")),
                                "growth": out("Return of the holdings", "pfGrowth", date=("Date", DATE, "x"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"))})
def earned(c: Ctx, o: dict) -> Answer:
    t = _t(c)
    same = ledger.same_flows(t.flows, t.against)
    a = Answer()
    a.tables["growth"] = lines(t.dates, portfolio=np.cumprod(1 + t.returns) - 1, benchmark=np.cumprod(1 + t.against) - 1)
    first = int(np.argmax(t.flows != 0)) if t.flows.any() else 0
    a.tables["earned"] = lines(t.dates[first:], value=t.value[first:], benchmark=same[first:], paid=np.cumsum(t.flows)[first:])
    days = (t.dates[first:] - t.dates[first]).days.to_numpy().astype(float)
    a.detail = {"own": t.own, "gain": float(t.value[-1] - t.flows.sum()), "paid": float(t.flows.sum()), "same_gain": float(same[-1] - t.flows.sum()), "own_rate": own_rate(t) if t.own else None, "same_rate": ledger.money_weighted(t.flows[first:], float(same[-1]), days) if t.own and len(days) > 30 else None,
                "total": float(np.prod(1 + t.returns) - 1), "yearly": yearly(t.returns, t.dates), "benchmark_total": float(np.prod(1 + t.against) - 1), "benchmark_yearly": yearly(t.against, t.dates), "benchmark": c.benchmark_name,
                "from": str(t.dates[0].date()), "to": str(t.dates[-1].date()), "guessed": bool(t.replay and not t.replay.own_dividends), "unrecorded": unrecorded(c, t), "short_sold": [panel.label(r) for r in t.replay.short_sold] if t.replay else []}
    return a


@card("performance", "periods", {"periods": out("By period", "pfPeriods", period=("Period", TEXT, "group"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"), apart=("Apart", PCT, "value"), yearly=("A year", PCT, "value")),
                                 "years": out("By year", "pfYears", year=("Year", YEAR_, "x"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"), apart=("Apart", PCT, "value"), whole=("Whole year", BOOL, "group"))})
def periods(c: Ctx, o: dict) -> Answer:
    t, a = track(c), Answer()
    rows = []
    for key, name in PERIODS:
        k = first_day(t.dates, key)
        if key not in ("all", "ytd") and k <= 1:
            continue
        r, b = t.returns[k:], t.against[k:]
        x, y = float(np.prod(1 + r) - 1), float(np.prod(1 + b) - 1)
        rows.append({"period": name, "portfolio": x, "benchmark": y, "apart": x - y, "yearly": yearly(np.r_[0.0, r], t.dates[max(k - 1, 0) :]) if key in ("3y", "5y", "10y", "all") else None})
    a.tables["periods"] = rows
    year = np.asarray(t.dates.year)
    first, last = t.dates[0], t.dates[-1]
    a.tables["years"] = [{"year": int(y), "portfolio": (x := float(np.prod(1 + t.returns[year == y]) - 1)), "benchmark": (z := float(np.prod(1 + t.against[year == y]) - 1)), "apart": x - z,
                          "whole": bool((y > first.year or first.month == 1 and first.day < 8) and (y < last.year or last.month == 12 and last.day > 23))} for y in np.unique(year)]
    a.detail = {"benchmark": c.benchmark_name}
    return a


@card("performance", "months", {"months": out("Months", "pfMonths", year=("Year", YEAR_, "group"), month=("Month", COUNT, "x"), value=("Return", PCT, "value"), benchmark=("Benchmark", PCT, "was"))})
def months(c: Ctx, o: dict) -> Answer:
    t, a = track(c), Answer()
    key = pd.Index(t.dates.year * 100 + t.dates.month)
    frame = pd.DataFrame({"value": np.log1p(np.maximum(t.returns, -0.9999)), "benchmark": np.log1p(t.against)}, index=key).groupby(level=0).sum()
    a.tables["months"] = [{"year": int(k // 100), "month": int(k % 100), "value": math.expm1(v), "benchmark": math.expm1(b)} for k, v, b in frame.itertuples()]
    x = np.expm1(frame["value"].to_numpy())
    a.detail = {"up": float((x > 0).mean()), "best": float(x.max()), "worst": float(x.min()), "beat": float((frame["value"] > frame["benchmark"]).mean())}
    return a


@card("performance", "added", {"added": out("What each holding added", "pfAdded", name=("Holding", TEXT, "group"), group=("Group", TEXT, "group"), added=("Added", PCT, "value"), money=("Money", MONEY, "value"), weight=("Average weight", PCT, "value"), own=("Its own return", PCT, "value"))},
      (Opt("by", "By", "name", kind="choice", choices=(("name", "Holding"), ("group", "Group"))),))
def added_(c: Ctx, o: dict) -> Answer:
    t, a = _t(c), Answer()
    part = added(t)
    total = float(np.prod(1 + t.returns) - 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        weight = np.where(t.value[:, None] > 0, t.held / t.value[:, None], 0).mean(axis=0)
        before = np.vstack([t.held[:1], t.held[:-1]])
        own = np.prod(1 + np.where(np.abs(before) > 1e-9, t.profit / before, 0.0).clip(-1, 10), axis=0) - 1
    label = t.names if o["by"] == "name" else [g or n for g, n in zip(t.groups, t.names)]
    rows: dict[str, dict] = {}
    for j, n in enumerate(label):
        r = rows.setdefault(n, {"name": n, "group": t.groups[j], "added": 0.0, "money": 0.0, "weight": 0.0, "own": None, "_n": 0})
        r["added"] += float(part[:, j].sum())
        r["money"] += float(t.profit[:, j].sum())
        r["weight"] += float(weight[j])
        r["_n"] += 1
        r["own"] = float(own[j]) if r["_n"] == 1 else None
    listed = [{k: v for k, v in r.items() if k != "_n"} for r in rows.values() if abs(r["added"]) > 1e-9 or r["weight"] > 1e-6]
    rest = total - sum(r["added"] for r in listed)
    made = float((t.returns * t.base).sum())
    if abs(rest) > 1e-5:
        fees = bool(t.replay and (t.replay.fees.any() or t.replay.taxes.any()))
        listed.append({"name": "Cash, fees and tax" if fees else "Cash", "group": "Cash", "added": rest, "money": made - sum(r["money"] for r in listed), "weight": float(1 - weight.sum()), "own": None})
    a.tables["added"] = sorted(listed, key=lambda r: -r["added"])
    a.detail = {"total": total, "money": made}
    return a


@card("performance", "sources", {"sources": out("Where the gain came from", "pfSources", name=("From", TEXT, "group"), money=("Money", MONEY, "value"))})
def sources(c: Ctx, o: dict) -> Answer:
    t, a = _t(c), Answer()
    if not t.replay:
        raise ValueError("Add your trades to split the gain into price, dividends, fees and tax")
    cut = slice(len(t.replay.dates) - len(t.dates), None)
    paid = float(t.replay.dividends[cut].sum())
    fees, taxes = float(t.replay.fees[cut].sum()), float(t.replay.taxes[cut].sum())
    price = float(t.profit.sum()) - paid
    total = float(t.value[-1] - t.flows.sum())
    rest = total - price - paid + fees + taxes
    rows = [("Price", price), ("Dividends", paid), ("Interest", rest), ("Fees", -fees), ("Tax", -taxes)]
    a.tables["sources"] = [{"name": n, "money": v} for n, v in rows if abs(v) > 0.005 or n in ("Price", "Dividends")]
    a.detail = {"total": total, "guessed": not t.replay.own_dividends}
    return a


def _others(c: Ctx) -> tuple[tuple[str, str], ...]:
    return tuple((p["id"], p["name"]) for p in store.listing() if p["id"] != c.book.id and p["holdings"])


@card("performance", "by_group", {"by_group": out("Against a plan, by group", "pfByGroup", group=("Group", TEXT, "group"), weight=("Weight", PCT, "value"), plan_weight=("In the plan", PCT, "was"), own=("Return", PCT, "value"), plan=("Plan's return", PCT, "was"), allocation=("Weights", PCT, "value"), selection=("Picks", PCT, "value"), interaction=("Both", PCT, "value"), total=("Total", PCT, "value"))},
      (Opt("against", "Against", "targets", kind="text"), Opt("level", "By", "group", kind="choice", choices=(("group", "Group"), ("name", "Holding"), ("both", "Group, then holding"))), Opt("formula", "Formula", "fachler", kind="choice", choices=(("fachler", "Brinson and Fachler"), ("beebower", "Brinson, Hood and Beebower"))), Opt("join", "Months joined", "carino", kind="choice", choices=(("carino", "Carino"), ("menchero", "Menchero"), ("simple", "Added up as they are")))))
def by_group(c: Ctx, o: dict) -> Answer:
    """Month by month, the lead over the plan is split into weights that differed, picks inside each group, and both at once. The months are joined so that the parts add up to the whole lead, unless they are added up as they are. A group held on one side only has no pick to judge, so all of its effect is its weight."""
    t, a = _t(c), Answer()
    a.detail["others"] = _others(c)
    if o["against"] in ("", "targets"):
        plan_w = c.book.targets
        if plan_w is None:
            raise ValueError("Set targets, or choose a saved portfolio to compare with")
        refs, groups, name = c.book.refs, c.book.groups, "Your targets"
        prices = c.book.prices
    else:
        other = panel.book(o["against"])
        plan_w, refs, groups, name, prices = other.weights, other.refs, other.groups, other.doc.name, other.prices
    r = prices[refs].reindex(t.dates).pct_change(fill_method=None).to_numpy().copy()
    r[0] = 0
    if np.isnan(r).any():
        r = np.where(np.isnan(r), t.against[:, None], r)
    name_of = {"group": lambda g, n: g or n, "name": lambda g, n: n, "both": lambda g, n: f"{g or 'No group'}, {n}"}[o["level"]]
    by = [name_of(g, n) for g, n in zip(t.groups, t.names)]
    plan_by = [name_of(g, panel.label(x)) for g, x in zip(groups, refs)]
    keys = list(dict.fromkeys([*by, *plan_by, "Cash"]))
    month = np.asarray(t.dates.year * 12 + t.dates.month)
    parts, totals = [], []
    grown, plan_grown = np.ones(len(keys)), np.ones(len(keys))
    seen_w, seen_plan = [], []
    for m in np.unique(month):
        rows = np.flatnonzero(month == m)
        if rows[0] == 0:
            rows = rows[1:]
        if not len(rows) or t.value[rows[0] - 1] <= 0:
            continue
        start = rows[0] - 1
        base = t.value[start]
        path = np.prod(1 + t.returns[rows]) - 1
        with np.errstate(divide="ignore", invalid="ignore"):
            share = t.profit[rows].sum(axis=0) / base
        w, got, pw, pr = (np.zeros(len(keys)) for _ in range(4))
        plan_r = np.prod(1 + r[rows], axis=0) - 1
        for j, k in enumerate(by):
            i = keys.index(k)
            w[i] += t.held[start, j] / base
            got[i] += share[j]
        for j, k in enumerate(plan_by):
            i = keys.index(k)
            pw[i] += plan_w[j]
            pr[i] += plan_w[j] * plan_r[j]
        idle = np.prod(1 + t.cash[rows]) - 1
        i = keys.index("Cash")
        w[i] += 1 - w.sum()
        pw[i] += 1 - pw.sum()
        pr[i] += idle * (pw[i] if "Cash" not in plan_by else 0)
        got[i] += path - got.sum()  # what trades within the month and fees did
        plan_total = pr.sum()
        with np.errstate(divide="ignore", invalid="ignore"):
            rp = np.where(np.abs(w) > 1e-9, got / w, np.nan)
            rb = np.where(np.abs(pw) > 1e-9, pr / pw, np.nan)
        rp, rb = np.where(np.isnan(rp), rb, rp), np.where(np.isnan(rb), np.where(np.isnan(rp), 0, rp), rb)
        rp = np.nan_to_num(rp)
        effect = np.column_stack([(w - pw) * (rb - (plan_total if o["formula"] == "fachler" else 0.0)), pw * (rp - rb), (w - pw) * (rp - rb)])
        effect[:, 0] += got - w * rp  # a group bought within the month
        parts.append(effect)
        totals.append((path, plan_total))
        grown *= 1 + rp
        plan_grown *= 1 + rb
        seen_w.append(w)
        seen_plan.append(pw)
    if not parts:
        raise ValueError("The period is shorter than a month")
    p, b = np.array(totals).T
    whole_p, whole_b = np.prod(1 + p) - 1, np.prod(1 + b) - 1

    def carino(x, y):
        return np.where(np.abs(x - y) > 1e-12, (np.log1p(x) - np.log1p(y)) / np.where(np.abs(x - y) > 1e-12, x - y, 1), 1 / (1 + x))

    if o["join"] == "carino":
        link = carino(p, b) / carino(np.array([whole_p]), np.array([whole_b]))
    elif o["join"] == "menchero":  # one factor for all months, and the least change to each month that makes up the rest
        n, apart_ = len(p), p - b
        scale = (whole_p - whole_b) / n / ((1 + whole_p) ** (1 / n) - (1 + whole_b) ** (1 / n)) if abs(whole_p - whole_b) > 1e-12 else (1 + whole_b) ** ((n - 1) / n)
        link = scale + (whole_p - whole_b - scale * apart_.sum()) * apart_ / max(float((apart_**2).sum()), 1e-300)
    else:
        link = np.ones(len(p))
    total = np.einsum("t,tij->ij", link, np.array(parts))
    w, pw = np.mean(seen_w, axis=0), np.mean(seen_plan, axis=0)
    years = (t.dates[-1] - t.dates[0]).days / 365.25
    if years > 1.5:  # over many years the sums run into hundreds of points, so everything is given a year

        def rate(x):
            return np.sign(1 + x) * np.abs(1 + x) ** (1 / years) - 1

        apart = whole_p - whole_b
        total *= (rate(whole_p) - rate(whole_b)) / apart if abs(apart) > 1e-12 else 1 / years
        whole_p, whole_b, grown, plan_grown = rate(whole_p), rate(whole_b), 1 + rate(grown - 1), 1 + rate(plan_grown - 1)
    a.tables["by_group"] = [{"group": k, "weight": w[i], "plan_weight": pw[i], "own": grown[i] - 1 if abs(w[i]) > 1e-6 else None, "plan": plan_grown[i] - 1 if abs(pw[i]) > 1e-6 else None, "allocation": total[i, 0], "selection": total[i, 1], "interaction": total[i, 2], "total": total[i].sum()}
                            for i, k in enumerate(keys) if abs(w[i]) + abs(pw[i]) > 1e-6]
    a.detail |= {"name": name, "portfolio": float(whole_p), "plan": float(whole_b), "a_year": years > 1.5, "allocation": float(total[:, 0].sum()), "selection": float(total[:, 1].sum()), "interaction": float(total[:, 2].sum())}
    return a


@card("performance", "skill", {"skill": out("Skill or market", "pfSkill", year=("Year", YEAR_, "x"), market=("From the market", PCT, "value"), rest=("The rest", PCT, "value"), cash=("Cash rate", PCT, "value"))})
def skill(c: Ctx, o: dict) -> Answer:
    t, a = _t(c), Answer()
    live = t.base > 1e-9
    r, b, f = t.returns[live], t.against[live], t.cash[live]
    if len(r) < 120:
        raise ValueError("Needs half a year of days")
    y, m = r - f, b - f
    beta = float(np.cov(y, m)[0, 1] / m.var(ddof=1)) if m.std() > 0 else 0.0
    rest = y - beta * m
    alpha = float(rest.mean() * 252)
    error = float(rest.std(ddof=2) / math.sqrt(len(rest)) * 252)
    same_risk = f + m * (y.std() / m.std() if m.std() > 0 else 0)
    s, z, k = summary(r, f), summary(b, f), summary(same_risk, f)
    year = np.asarray(t.dates.year)[live]
    log = pd.DataFrame({"market": beta * m, "rest": rest, "cash": f}).groupby(year).sum()
    a.tables["skill"] = [{"year": int(n), "market": x, "rest": v, "cash": w} for n, x, v, w in log.itertuples()]
    apart = r - b
    te = float(apart.std(ddof=1) * math.sqrt(252))
    a.detail = {"alpha": alpha, "low": alpha - 1.645 * error, "high": alpha + 1.645 * error, "beta": beta, "sharpe": s["sharpe"], "benchmark_sharpe": z["sharpe"], "yearly": s["yearly"], "same_risk": k["yearly"], "te": te, "ir": float(apart.mean() * 252 / te) if te > 1e-9 else None,
                "years_needed": evidence.years_needed(rest) if alpha > 0 else None, "years": len(r) / 252, "benchmark": c.benchmark_name, "explained": float(np.corrcoef(y, m)[0, 1] ** 2) if m.std() > 0 else None}
    return a


@card("performance", "factors", {"factors": out("Return explained by factors", "pfFactors", driver=("Factor", TEXT, "group"), beta=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), made=("Return a year", PCT, "value"), share=("Of the risk", PCT, "value"))})
def factors(c: Ctx, o: dict) -> Answer:
    t, a = _t(c), Answer()
    live = t.base > 1e-9
    rows, explained, to, n, rest = by_factors((t.returns - t.cash)[live], t.dates[live], known_factors())
    a.tables["factors"] = [{**x, "made": x["made"] * 252} for x in rows]
    left, error = rest["left"] * 252, rest["error"] * 252
    a.detail = {"explained": explained, "left": left, "low": left - 1.645 * error, "high": left + 1.645 * error, "total": left + sum(x["made"] for x in a.tables["factors"]), "to": str(to.date()), "years": n / 252, "behind": int((t.dates[-1] - to).days)}
    return a


@card("performance", "untouched", {"untouched": out("If you had not traded", "pfUntouched", date=("Date", DATE, "x"), value=("As you traded", MONEY, "value"), untouched=("Left alone", MONEY, "was"), today=("Today's mix all along", MONEY, "was"))},
      (Opt("start", "Left alone from", "", kind="text"),))
def untouched(c: Ctx, o: dict) -> Answer:
    whole, a = track(c), Answer()
    if not whole.replay:
        raise ValueError("Add your trades to see what they were worth")
    live = int(np.flatnonzero(whole.held.sum(axis=1) > 0)[0])
    traded = whole.dates.searchsorted(sorted(pd.Timestamp(x.date) for x in c.book.doc.trades if x.kind in ("buy", "sell")))
    year = first_day(whole.dates, "1y") - 1
    first = int(whole.dates.searchsorted(pd.Timestamp(o["start"]))) if o["start"] else year if (traded > year).any() else int(traded.max(initial=1)) - 1
    first = int(np.clip(first, live, len(whole.dates) - 2))
    t, went = whole.since(first + 1), whole.replay
    move, idle = went.moves[first:], went.interest[first:]
    start = t.held[0] / t.value[0]
    held, cash = t.held[0].copy(), t.value[0] - t.held[0].sum()
    path = np.empty(len(t.dates))
    for i in range(len(t.dates)):
        if i:  # new money goes into the same mix
            held = held * (1 + move[i]) + start * t.flows[i]
            cash = cash * (1 + idle[i]) + (1 - start.sum()) * t.flows[i]
        path[i] = held.sum() + cash
    past = pd.DataFrame(np.nan_to_num(c.book.returns) @ c.w + c.book.cash * c.book.cash_weight, index=c.book.dates).reindex(t.dates).fillna(0.0)[0].to_numpy()
    mix = np.empty(len(t.dates))
    for i in range(len(t.dates)):
        mix[i] = t.value[0] if i == 0 else mix[i - 1] * (1 + past[i]) + t.flows[i]
    a.tables["untouched"] = lines(t.dates, 800, value=t.value, untouched=path, today=mix)
    a.detail = {"apart_today": float(t.value[-1] - mix[-1]), "apart": float(t.value[-1] - path[-1]), "from": str(t.dates[0].date()), "trades": int((traded > first).sum())}
    return a


@card("performance", "falls", {"falls": out("Worst falls", "pfFalls", depth=("Fall", PCT, "value"), peak=("From", DATE, "x"), trough=("Low", DATE, "x"), recovered=("Back", DATE, "x"), days=("Days down", DAYS, "value"), benchmark=("Benchmark", PCT, "was"), caused=("Most of it", TEXT, "group")),
                               "under": out("Below the highest value", "pfUnder", date=("Date", DATE, "x"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"))},
      (Opt("count", "Falls shown", 5, 3, 15, 1),))
def falls(c: Ctx, o: dict) -> Answer:
    t, a = _t(c), Answer()
    v = np.cumprod(1 + t.returns)
    part = added(t)
    rows = []
    for e in sorted(M.drawdowns(np.r_[1.0, v]), key=lambda e: e["depth"])[: int(o["count"])]:
        i, j, k = int(e["peak"]), int(e["trough"]), e["recovery"]
        at = v[i - 1] if i else 1.0
        cause = part[i:j].sum(axis=0) / at
        order = np.argsort(cause)[:3]
        rows.append({"depth": e["depth"], "peak": str(t.dates[max(i - 1, 0)].date()), "trough": str(t.dates[j - 1].date()), "recovered": str(t.dates[int(k) - 1].date()) if k is not None else None, "days": int((t.dates[(int(k) if k is not None else len(v)) - 1] - t.dates[max(i - 1, 0)]).days),
                     "benchmark": float(np.prod(1 + t.against[i:j]) - 1), "caused": ", ".join(f"{t.names[q]} {cause[q] * 100:.1f}" for q in order if cause[q] < -0.001)})
    a.tables["falls"] = rows
    b = np.cumprod(1 + t.against)
    a.tables["under"] = lines(t.dates, 900, portfolio=v / np.maximum.accumulate(np.maximum(v, 1)) - 1, benchmark=b / np.maximum.accumulate(np.maximum(b, 1)) - 1)
    a.detail = {"now": float(v[-1] / max(v.max(), 1) - 1), "benchmark": c.benchmark_name}
    return a


@card("performance", "rolling", {"rolling": out("Rolling", "pfRolling", date=("Date", DATE, "x"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"))},
      (Opt("what", "Show", "return", kind="choice", choices=(("return", "Return a year"), ("volatility", "Volatility"), ("sharpe", "Sharpe"), ("beta", "Beta"))), Opt("months", "Over", 12, 3, 60, 1, unit="months")))
def rolling(c: Ctx, o: dict) -> Answer:
    t, a = track(c), Answer()
    n = int(o["months"]) * 21
    if len(t.returns) < n + 20:
        raise ValueError("The record is shorter than that")
    r, b = pd.Series(t.returns), pd.Series(t.against)
    idle = pd.Series(t.cash)

    def look(x):
        if o["what"] == "return":
            return np.expm1(np.log1p(x).rolling(n).sum() * 252 / n)
        if o["what"] == "volatility":
            return x.rolling(n).std() * math.sqrt(252)
        if o["what"] == "sharpe":
            return (x - idle).rolling(n).mean() / x.rolling(n).std() * math.sqrt(252)
        return x.rolling(n).cov(b) / b.rolling(n).var()

    a.tables["rolling"] = lines(t.dates[n - 1 :], 900, portfolio=look(r).to_numpy()[n - 1 :], benchmark=look(b).to_numpy()[n - 1 :])
    a.detail = {"what": o["what"], "benchmark": c.benchmark_name, "now": float(look(r).iloc[-1])}
    return a


@card("performance", "lots", {"lots": out("Lots", "pfLots", name=("Holding", TEXT, "group"), bought=("Bought", DATE, "x"), shares=("Shares", COUNT, "value"), cost=("Paid", PRICE, "was"), price=("Price", PRICE, "value"), gain=("Gain", MONEY, "value"), gain_share=("Gain on cost", PCT, "value"), days=("Days held", DAYS, "value"), sold=("Sold", DATE, "x"), account=("Account", TEXT, "group"))},
      (Opt("show", "Show", "held", kind="choice", choices=(("held", "Still held"), ("sold", "Sold"))),))
def lots(c: Ctx, o: dict) -> Answer:
    t, a = track(c), Answer()
    if not t.replay:
        raise ValueError("Add your trades to see each lot")
    today = t.dates[-1]
    rows = [{"name": panel.label(x.ref), "bought": str(x.bought.date()), "shares": x.shares, "cost": x.cost, "price": x.price, "gain": x.shares * (x.price - x.cost), "gain_share": x.price / x.cost - 1 if x.cost > 0 else None, "days": int(((x.sold or today) - x.bought).days), "sold": str(x.sold.date()) if x.sold is not None else None, "account": x.account}
            for x in (t.replay.open_lots if o["show"] == "held" else t.replay.closed_lots)]
    a.tables["lots"] = sorted(rows, key=lambda r: -abs(r["gain"]))
    a.detail = {"held": sum(x.shares * (x.price - x.cost) for x in t.replay.open_lots), "sold": sum(x.shares * (x.price - x.cost) for x in t.replay.closed_lots), "show": o["show"]}
    return a


def headline(c: Ctx, detail: dict) -> str:
    d = detail.get("earned") or {}
    if not d.get("own"):
        c.notes.insert(0, "No trades are recorded, so these are today's shares as if always held. You chose them knowing how they did, which makes the past look better than it was.")
    if d.get("own"):
        ahead = d["gain"] - d["same_gain"]
        return f"{'Gained' if d['gain'] >= 0 else 'Lost'} ${abs(d['gain']):,.0f}; the same money in {d['benchmark']} would have made ${abs(ahead):,.0f} {'less' if ahead > 0 else 'more'}"
    s = detail.get("skill") or {}
    return f"Today's holdings returned {risk_text(d.get('yearly'))} a year, {d.get('benchmark')} {risk_text(d.get('benchmark_yearly'))}" + (f", with a beta of {s['beta']:.2f}" if s.get("beta") is not None else "")


def risk_text(v: float | None) -> str:
    return "–" if v is None else f"{v:.1%}"


__all__ = ["RATIO", "headline", "risk"]
