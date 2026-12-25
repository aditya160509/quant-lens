"""Plan: will it last, and what does it take?"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from ..core import panel, plan
from .base import COUNT, INPUTS, MONEY, PCT, TEXT, Answer, Ctx, Opt, card, inp, out

RETURNS = (("steady", "Paid for its risk"), ("past", "As in the past"), ("own", "Your own"))
INPUTS["plan"] = (
    inp("Money", "portfolio_id", "Portfolio", ""), inp("Money", "worth", "Start with", 0.0, 0, 1e10, 1000, unit="$", help="0 uses what the portfolio is worth"), inp("Money", "years", "Years ahead", 30, 1, 60, 1, unit="years"),
    inp("Money", "pay_in", "Pay in each month", 0.0, 0, 1e7, 50, unit="$"), inp("Money", "pay_years", "For the first", 0, 0, 60, 1, unit="years"), inp("Money", "take_out", "Then take out each month", 0.0, 0, 1e7, 50, unit="$", help="0 takes 4% a year of what there is at the start"),
    inp("Future", "returns", "Returns", "steady", kind="choice", choices=RETURNS), inp("Future", "sharpe", "Sharpe ratio", plan.SHARPE, -1, 2, 0.05, needs=("returns", "steady")),
    inp("Future", "yearly", "Return a year", 0.06, -0.2, 0.4, 0.0025, kind="share", needs=("returns", "own")), inp("Future", "vol", "Volatility", 0.12, 0.01, 1, 0.005, kind="share", needs=("returns", "own")), inp("Future", "inflation", "Inflation", 0.025, 0, 0.15, 0.0025, kind="share"), inp("Future", "fee", "Fee a year", 0.0, 0, 0.05, 0.0005, kind="share"),
    inp("Rules", "guard", "Change what is taken out when its rate drifts by", 0.0, 0, 0.5, 0.05, kind="share", help="0 is off"), inp("Rules", "step", "By", 0.1, 0.01, 0.5, 0.01, kind="share"), inp("Rules", "safe_end", "Moved to bonds by the end", 0.0, 0, 1, 0.05, kind="share"),
)
SAFE = ("AGG", "BND", "IEF", "BIL")


def _yearly(months: np.ndarray) -> float:
    return float(np.expm1(np.log1p(months).mean() * 12))


class Future:
    def __init__(self, c: Ctx):
        p = c.p
        start = p["worth"] or c.book.value
        out_ = p["take_out"] or (0.0 if p["pay_in"] and p["pay_years"] in (0, p["years"]) else start * 0.04 / 12)
        self.plan = plan.Plan(start, int(p["years"]), p["pay_in"], int(p["pay_years"] or (p["years"] if p["pay_in"] and not p["take_out"] else 0)), out_, p["inflation"], p["fee"], p["safe_end"], p["guard"], p["step"])
        past = plan.months_of(c.mix)
        if len(past) < 60:
            raise ValueError("Needs two years of prices")
        own = p["returns"] == "own"
        self.mix = plan.adjust(past, p["yearly"], p["vol"]) if own else plan.months_of(plan.steady(c.mix, c.cash, p["sharpe"])) if p["returns"] == "steady" else past
        self.past = _yearly(past)
        ref = next((r for r in SAFE if r in panel.known()), None)
        self.safe = plan.months_of(np.nan_to_num(panel.prices([ref])[ref].pct_change(fill_method=None).reindex(c.dates).to_numpy())) if ref else np.zeros(len(past))
        self.safe = self.safe[: len(self.mix)]
        self.safe_name = panel.label(ref) if ref else "cash"
        self.years = len(c.mix) / 252
        self.yearly = _yearly(self.mix)
        self.vol = float(self.mix.std() * np.sqrt(12))


def future(c: Ctx) -> Future:
    if "_future" not in c.__dict__:
        c.__dict__["_future"] = Future(c)
    return c.__dict__["_future"]


@card("plan", "outlook", {"plan_paths": out("What it could be worth", "pfPlan", year=("Year", COUNT, "x"), low=("Low", MONEY, "low"), lower=("Lower quarter", MONEY, "low"), middle=("Middle", MONEY, "value"), upper=("Upper quarter", MONEY, "high"), high=("High", MONEY, "high")), "plan_out": out("Chance it has run out", "pfPlanOut", year=("Year", COUNT, "x"), chance=("Chance", PCT, "value"))},
      (Opt("paths", "Futures drawn", 4000, 500, 20000, 500), Opt("block", "Months kept together", 12, 1, 60, 1, unit="months"), Opt("goal", "Goal", 0, 0, 1e11, 1000, unit="$")))
def outlook(c: Ctx, o: dict) -> Answer:
    a, f = Answer(), future(c)
    got = plan.run(f.plan, f.mix, f.safe, int(o["paths"]), o["block"])
    at = np.arange(0, f.plan.years * 12 + 1, 12)
    q = np.quantile(got.value[:, at], [0.05, 0.25, 0.5, 0.75, 0.95], axis=0)
    a.tables["plan_paths"] = [{"year": i, **dict(zip(("low", "lower", "middle", "upper", "high"), map(float, q[:, i])))} for i in range(len(at))]
    a.tables["plan_out"] = [{"year": i, "chance": float(((got.out_at >= 0) & (got.out_at < i * 12)).mean())} for i in range(len(at))]
    bad = got.out_at >= 0
    paid = got.income[:, min(f.plan.pay_years, f.plan.years - 1) * 12 :]
    least = np.where(paid.shape[1] > 0, paid.min(axis=1), 0) if paid.size else np.zeros(1)
    a.detail = {"fails": got.fails, "gap": float(got.unmet[bad].mean()) if bad.any() else 0.0, "gap_years": float(got.unmet[bad].mean() / f.plan.take_out / 12) if bad.any() and f.plan.take_out else 0.0, "out_year": float(np.median(got.out_at[bad]) / 12) if bad.any() else None, "middle": float(q[2, -1]), "low": float(q[0, -1]), "start": f.plan.start, "take_out": f.plan.take_out, "pay_in": f.plan.pay_in, "pay_years": f.plan.pay_years, "years": f.plan.years,
                "yearly": f.yearly, "vol": f.vol, "past": f.past, "past_years": f.years, "returns": c.p["returns"], "sharpe": c.p["sharpe"], "goal": o["goal"], "goal_chance": float((got.value[:, -1] >= o["goal"]).mean()) if o["goal"] else None, "cut_low": float(np.quantile(least, 0.05)) if f.plan.guard and f.plan.take_out else None, "safe": f.safe_name}
    return a


@card("plan", "spending", {"plan_spending": out("How much you can take out", "pfSpending", risk=("Chance it runs out", PCT, "x"), monthly=("A month", MONEY, "value"), rate=("Of the start, a year", PCT, "value")), "plan_rates": out("Chance it runs out, by what is taken", "pfSpendRates", rate=("Of the start, a year", PCT, "x"), chance=("Chance it runs out", PCT, "value"), gap=("Years of spending missing", COUNT, "value"))},
      (Opt("risk", "Chance you accept", 0.05, 0.01, 0.5, 0.01, kind="share"),))
def spending(c: Ctx, o: dict) -> Answer:
    a, f = Answer(), future(c)
    if f.plan.pay_years >= f.plan.years:
        raise ValueError("Pay in for fewer years than the plan lasts, to leave years to spend in")
    risks = sorted({0.01, 0.05, 0.1, 0.2, 0.3, round(o["risk"], 4)})
    for r, most in zip(risks, plan.most_out(f.plan, f.mix, f.safe, risks)):
        a.tables.setdefault("plan_spending", []).append({"risk": r, "monthly": most, "rate": most * 12 / f.plan.start if f.plan.start else None, "asked": abs(r - o["risk"]) < 1e-9})
    for rate in np.arange(0.02, 0.0801, 0.005):
        take = f.plan.start * rate / 12
        if take <= 0:
            break
        got = plan.run(replace(f.plan, take_out=take), f.mix, f.safe, 2000)
        bad = got.out_at >= 0
        a.tables.setdefault("plan_rates", []).append({"rate": float(rate), "chance": got.fails, "gap": float(got.unmet[bad].mean() / take / 12) if bad.any() else 0.0})
    pick = next(r for r in a.tables["plan_spending"] if r["asked"])
    a.detail = {**pick, "years": f.plan.years, "now": f.plan.take_out}
    return a


@card("plan", "saving", {"plan_saving": out("What to pay in", "pfSaving", chance=("Chance to reach it", PCT, "x"), monthly=("A month", MONEY, "value"))},
      (Opt("goal", "Goal, in today's money", 1_000_000, 1000, 1e10, 1000, unit="$"), Opt("chance", "Chance you want", 0.8, 0.5, 0.99, 0.01, kind="share"), Opt("years", "Within", 20, 1, 60, 1, unit="years")))
def saving(c: Ctx, o: dict) -> Answer:
    a, f = Answer(), future(c)
    p = replace(f.plan, years=int(o["years"]), pay_years=int(o["years"]), take_out=0.0, guard=0.0)
    chances = sorted({0.5, 0.6, 0.7, 0.8, 0.9, 0.95, round(o["chance"], 4)})
    for q, need in zip(chances, plan.pay_for(p, f.mix, f.safe, o["goal"], chances)):
        a.tables.setdefault("plan_saving", []).append({"chance": q, "monthly": need, "asked": abs(q - o["chance"]) < 1e-9})
    pick = next(r for r in a.tables["plan_saving"] if r["asked"])
    a.detail = {**pick, "goal": o["goal"], "years": o["years"], "start": p.start}
    return a


@card("plan", "guards", {"plan_guards": out("Fixed, flexible or safer", "pfPlanGuards", plan=("Plan", TEXT, "group"), chance=("Chance it runs out", PCT, "value"), gap=("Years of spending missing", COUNT, "value"), lowest=("Lowest month, 1 in 20", MONEY, "low"), usual=("Usual month", MONEY, "value"), left=("Left at the end, middle", MONEY, "value"))},
      (Opt("guard", "Change when the rate drifts by", 0.2, 0.05, 0.5, 0.05, kind="share"), Opt("step", "By", 0.1, 0.02, 0.5, 0.01, kind="share"), Opt("safe", "Moved to bonds by the end", 0.5, 0.05, 1, 0.05, kind="share")))
def guards(c: Ctx, o: dict) -> Answer:
    a, f = Answer(), future(c)
    if not f.plan.take_out or f.plan.pay_years >= f.plan.years:
        raise ValueError("Take some money out to compare ways of doing it")
    base = replace(f.plan, guard=0.0, safe_end=0.0)
    for name, p in (("The same amount every month", base), (f"Changed by {o['step']:.0%} at {o['guard']:.0%} drift", replace(base, guard=o["guard"], step=o["step"])), (f"{o['safe']:.0%} in {f.safe_name} by the end", replace(base, safe_end=o["safe"])), ("Both", replace(base, guard=o["guard"], step=o["step"], safe_end=o["safe"]))):
        got = plan.run(p, f.mix, f.safe, 3000)
        bad = got.out_at >= 0
        paid = got.income[:, p.pay_years * 12 :]
        a.tables.setdefault("plan_guards", []).append({"plan": name, "chance": got.fails, "gap": float(got.unmet[bad].mean() / p.take_out / 12) if bad.any() else 0.0, "lowest": float(np.quantile(paid.min(axis=1), 0.05)), "usual": float(np.median(paid)), "left": float(np.median(got.value[:, -1]))})
    a.detail = {"take_out": f.plan.take_out}
    return a


@card("plan", "ways", {"spend_ways": out("Ways to spend", "pfSpendWays", rule=("Rule", TEXT, "group"), paid=("Of the wish paid", PCT, "value"), short=("Years below it", COUNT, "value"), out=("Runs out", PCT, "value"), lowest=("Lowest year, 1 in 20", MONEY, "low"), usual=("Usual month", MONEY, "value"), left=("Left at the end", MONEY, "value")),
                       "spend_lines": out("What a month pays", "pfSpendLines", year=("Year", COUNT, "x"), rule=("Rule", TEXT, "group"), middle=("Middle", MONEY, "value"), low=("1 in 20 worse", MONEY, "low"))},
      (Opt("futures", "Futures", "drawn", kind="choice", choices=(("drawn", "Drawn from the past"), ("real", "Every real start in the past"))), Opt("floor", "Floor, a year", 0.025, 0, 0.3, 0.005, kind="share"), Opt("ceiling", "Ceiling, a year", 0.05, 0, 0.3, 0.005, kind="share"), Opt("guard", "Rails at a drift of", 0.2, 0.05, 0.5, 0.05, kind="share"), Opt("step", "Rails change it by", 0.1, 0.02, 0.5, 0.01, kind="share")))
def ways(c: Ctx, o: dict) -> Answer:
    """Five ways to take money out, each over the same futures, so the rule is all that differs."""
    a, f = Answer(), future(c)
    if not f.plan.take_out or f.plan.pay_years >= f.plan.years:
        raise ValueError("Take some money out to compare ways of doing it")
    years, wish, real = f.plan.years - f.plan.pay_years, f.plan.take_out, o["futures"] == "real"
    start = f.plan.start
    if f.plan.pay_years:  # what is there in the middle future when the spending starts
        start = float(np.median(plan.run(f.plan, f.mix, f.safe, 2000).value[:, f.plan.pay_years * 12]))
    mix = f.mix
    if real:  # calendar months one after another, as they were: the ones futures are drawn from overlap
        month = pd.Series(np.log1p(c.mix), index=c.dates).groupby(c.dates.to_period("M")).sum()
        mix = np.expm1(month.to_numpy()[1:-1])
        years = min(years, max((len(mix) - 12) // 12, 1))
        first = month.index[1]
    for k, name in plan.SPEND.items():
        paid, end = plan.spend(k, mix, start, wish, years, f.plan.inflation, f.plan.fee, floor=o["floor"], ceiling=o["ceiling"], guard=o["guard"], step=o["step"], past=real)
        year = paid.reshape(len(paid), years, 12).sum(axis=2)
        a.tables.setdefault("spend_ways", []).append({
            "key": k, "rule": name, "paid": float(np.minimum(paid, wish).sum(axis=1).mean() / (wish * years * 12)), "short": float((year < wish * 12 * 0.99).sum(axis=1).mean()), "out": float((paid[:, -1] < 0.01 * wish).mean()),
            "lowest": float(np.quantile(year.min(axis=1), 0.05)), "usual": float(np.median(paid)), "left": float(np.median(end)),
        })
        a.tables.setdefault("spend_lines", []).extend({"year": y + 1, "rule": name, "middle": float(np.median(year[:, y]) / 12), "low": float(np.quantile(year[:, y], 0.05) / 12)} for y in range(years))
    best = max(a.tables["spend_ways"], key=lambda r: r["paid"])
    a.detail = {"wish": wish, "start": start, "years": years, "asked": f.plan.years - f.plan.pay_years, "real": real, "paths": len(paid), "best": best["rule"], "from": str(c.dates[0].date()), "yearly": f.yearly}
    if real:
        fixed, _ = plan.spend("fixed", mix, start, wish, years, f.plan.inflation, f.plan.fee, past=True)
        kept = np.minimum(fixed, wish).sum(axis=1)
        a.detail["hardest"] = f"{(first + int(np.argmin(kept))).to_timestamp():%B %Y}" if kept.min() < kept.max() - 1 else None
    return a


def headline(c: Ctx, detail: dict) -> str:
    d = detail.get("outlook") or {}
    if not d:
        return ""
    if d["take_out"]:
        return f"Taking ${d['take_out']:,.0f} a month for {d['years'] - d['pay_years']} years runs out in {'under 1%' if d['fails'] < 0.01 else format(d['fails'], '.0%')} of futures" + (f", {d['gap_years']:.0f} years short on average" if d["fails"] >= 0.01 else "")
    return f"${d['middle']:,.0f} in the middle future after {d['years']} years, ${d['low']:,.0f} in a poor one, in today's money"
