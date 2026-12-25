"""Test: is my factor real?"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from ..core import build as B
from ..core import ideas, own, record
from ..core.build import Built, Recipe
from ..core.own import MIXES, Design, Part
from ..core.scores import BETA, Scores
from ..core.statements import Statements, ranks
from .base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    INPUTS,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    inp,
    library,
    market,
    out,
    published,
)
from .shelf import _costed, _months

COPY = 0.7  # above this two factors are called the same bet (WorldQuant BRAIN's line)
SURE = 0.95

INPUTS["test"] = (
    inp("Factor", "idea", "Saved as", "", kind="text"), inp("Factor", "parts", "Factors", "mom_12", kind="text", help="Names from the library, each with a weight: mom_12 2, low_vol 1. A weight below zero turns one round"),
    inp("Factor", "formula", "Formula", "", kind="text", help="Studio's language. A high number is bought"), inp("Factor", "file", "Your scores", "", kind="text"), inp("Factor", "mix", "Put together", "rank", kind="choice", choices=MIXES, help="By rank unless you know why not: no single wild number can decide it"),
    inp("1. Names", "most", "Only the names that trade most", 0, 0, 5000, 50, help="0 for all"), inp("1. Names", "dollars", "Least traded a day", 1.0, 0, 1000, 0.5, unit="$M", help="Below a million dollars a day even a small order moves the price"), inp("1. Names", "sector", "Only one sector", "", kind="text"),
    inp("2. Missing values", "missing", "A name without a score", "out", kind="choice", choices=(("out", "Is left out"), ("sector", "Gets the middle of its sector"), ("last", "Keeps its last one")), help="Left out, since a made-up score is still a bet"), inp("2. Missing values", "fill_days", "For at most", 63, 1, 756, 1, unit="days", needs=("missing", "last")),
    inp("3. Trimming", "trim", "Pull in the ends", "none", kind="choice", choices=(("none", "No"), ("share", "By share of names"), ("sd", "By standard deviations"), ("mad", "By middle distance (MAD)")), help="Not needed for ranks, which have no ends"), inp("3. Trimming", "trim_share", "On each side", 0.01, 0.001, 0.2, 0.001, kind="share", needs=("trim", "share")), inp("3. Trimming", "trim_sd", "At", 3.0, 1, 10, 0.5, unit="times", needs=("trim", ("sd", "mad"))),
    inp("4. Scaling", "scale", "Compare by", "rank", kind="choice", choices=(("rank", "Rank"), ("z", "Standard score"), ("sector_rank", "Rank inside its sector"), ("sector_z", "Standard score inside its sector")), help="A rank is safe with wild numbers. A standard score keeps how far apart they are"),
    inp("5. Take out", "neutral", "Lean on", "none", kind="choice", choices=(("none", "Nothing"), ("sector", "Sector"), ("industry", "Industry"), ("beta", "The market (beta)"), ("size", "Size, by dollars traded"), ("all", "Sector, beta and size")), help="Nothing at first, to see what the plain factor does"), inp("5. Take out", "out_factors", "And these factors", "", kind="text"), inp("5. Take out", "how", "By", "line", kind="choice", choices=(("line", "Regression"), ("groups", "Averages of names alike"))),
    inp("6. Groups", "groups", "Groups", 5, 2, 20, help="Five: enough names in each and a clear gap between the ends"), inp("6. Groups", "breaks", "Edges set by", "all", kind="choice", choices=(("all", "All names"), ("large", "The half that trades most"), ("nyse", "Names on the New York Stock Exchange")), help="With all names, small ones set most of the edges"),
    inp("7. Weights", "weight", "Weights in a group", "equal", kind="choice", choices=(("equal", "Equal"), ("rank", "By rank"), ("score", "By score"), ("value", "By market value"), ("traded", "By dollars traded"))), inp("7. Weights", "cap", "Most in one name", 1.0, 0.005, 1, 0.005, kind="share"),
    inp("8. Change days", "every", "Change", "month", kind="choice", choices=(("day", "Every day"), ("week", "Every week"), ("month", "Every month"), ("quarter", "Every quarter")), help="Monthly, as most papers do"), inp("8. Change days", "spread", "Books that change on other days", 1, 1, 12, 1, help="With several, the day chosen does not decide the answer"), inp("8. Change days", "smooth", "Smooth the score, half-life", 0, 0, 252, 1, unit="days"),
    inp("9. Delay and costs", "delay", "Trade at the close", 1, 1, 21, 1, unit="days later", help="The close the score was made from is never offered: nobody can trade on it"), inp("9. Delay and costs", "cost", "Cost of a trade", 5.0, 0, 200, 1, unit="bps"),
    inp("Judge", "have", "Factors I have already", "mom_12, low_vol, rev_1m", kind="text"), inp("Judge", "more_tries", "Tries made elsewhere", 0, 0, 100_000, 1),
)


def design(p: dict) -> Design:
    """The page's settings as a factor."""
    parts = own.parse(p["parts"]) if p["parts"].strip() else ()
    if p["formula"].strip():
        parts = (*parts, Part("formula", p["formula"].strip()))
    if p["file"].strip():
        parts = (*parts, Part("file", p["file"].strip()))
    r = Recipe(p["most"], p["dollars"] * 1e6, p["sector"], p["groups"], p["weight"], p["cap"], "none", p["every"], p["delay"], p["cost"] / 1e4, p["breaks"])
    return Design(parts, r, p["mix"], p["missing"], p["fill_days"], p["trim"], p["trim_share"], p["trim_sd"], p["scale"], p["neutral"], tuple(x.what for x in own.parse(p["out_factors"])), p["how"], p["smooth"], p["spread"])


def _it(c: Ctx) -> tuple[Design, own.Made]:
    if "_test" not in c.__dict__:
        d = design(c.p)
        gone = [x.what for x in d.parts if x.kind == "lib" and x.what not in c.usable] + [k for k in d.out_factors if k not in c.usable]
        if gone:
            raise ValueError(f"{library.ALL[gone[0]].name} needs company figures, which are not on this computer yet")
        c.__dict__["_test"] = (d, own.make(d, ideas.file))
    return c.__dict__["_test"]


def _alone(r: np.ndarray, dates: pd.DatetimeIndex) -> pd.Series:
    return record.monthly(r, dates)


def closest(c: Ctx, mine: pd.Series, d: Design) -> list[dict]:
    """Every known factor by how closely it moves with this one, month by month. One picked from the library is not compared with itself."""
    rows, own_key = [], d.parts[0].what if len(d.parts) == 1 else ""
    for k, b in build_usual(c).items():
        if k == own_key:
            continue
        rows.append((k, library.ALL[k].name, library.ALL[k].theme, True, _alone(b.side(), b.dates)))
    t = _months(published.version(), "usa") if published.factors("usa") else pd.DataFrame()
    for k in t.columns:
        s = published.series(k)
        rows.append((k, s.name, s.theme, False, t[k]))
    out_ = []
    for k, name, theme, ours, s in rows:
        q = pd.concat([mine, s], axis=1, sort=True).dropna().to_numpy()
        if len(q) >= 36 and q.std(0).min() > 0:
            out_.append({"key": k, "name": name, "theme": theme, "ours": ours, "together": float(np.corrcoef(q.T)[0, 1]), "months": len(q)})
    return sorted(out_, key=lambda x: -abs(x["together"]))


def build_usual(c: Ctx) -> dict[str, Built]:
    """Our factors built the usual way, to compare with."""
    return B.build(c.usable, Recipe())


def judged(c: Ctx) -> dict:
    """What the verdict stands on. Worked out once for the page."""
    if "_judged" in c.__dict__:
        return c.__dict__["_judged"]
    b = _it(c)[1].built
    gross, net = b.side(), b.side(net=True)
    f, n = record.figures(gross), record.figures(net)
    if f["yearly"] is None:
        raise ValueError("Less than half a year of returns, too little to judge")
    count, spread = ideas.tries(c.p["idea"], c.p)
    count += c.p["more_tries"]
    half = len(gross) // 2
    first, second = record.figures(gross[:half]), record.figures(gross[half:])
    near = closest(c, _alone(gross, b.dates), _it(c)[0])
    mine, chance, per = _chance(c, 1000)
    sharpe = mine.mean() / mine.std() * np.sqrt(per) if mine.std() > 0 else 0.0
    others = chance.mean(1) / np.maximum(chance.std(1), 1e-12) * np.sqrt(per)
    c.__dict__["_judged"] = out_ = {
        "gross": f, "net": n, "tries": count, "spread": spread, "sure": record.deflated(gross, count, spread), "alone": record.deflated(gross, 1), "first": first["yearly"], "second": second["yearly"], "near": near[0] if near else None,
        "beats": float((others < sharpe).mean()), "split": str(b.dates[half].date()),
    }
    return out_


def verdict(j: dict, failed: list[str]) -> tuple[str, str]:
    """A word and the sentence that says why."""
    f, n, near = j["gross"], j["net"], j["near"]
    made, tries = f"{f['yearly']:+.1%} a year before costs", f"{j['tries']:,} {'try' if j['tries'] == 1 else 'tries'}"
    if f["yearly"] <= 0:
        return "Loses", f"It loses money: {made}"
    if (j["sure"] or 0) < SURE:
        return "Too weak to tell", f"Too weak to tell: {made}, and after {tries} luck could do as well"
    if near and abs(near["together"]) >= COPY:
        return "A copy", f"A copy of {near['name']}: they move together {near['together']:.2f}"
    if n["yearly"] <= 0:
        return "Gone after costs", f"Gone after costs: {made} and {n['yearly']:+.1%} after them"
    if (n["luck"] or 1) > 0.05:
        return "Too weak to tell", f"Too weak to tell after costs: {made} and {n['yearly']:+.1%} after them, which luck could do as well"
    if failed:
        return "Shaky", f"Shaky: {n['yearly']:+.1%} a year after costs, more than luck explains, but it fails a check: {failed[0][0].lower()}{failed[0][1:]}"
    return "Works", f"It works so far: {n['yearly']:+.1%} a year after costs, more than luck explains after {tries}"


def headline(c: Ctx, d: dict) -> str:
    return (d.get("ft_verdict") or {}).get("sentence") or c.name


@card("test", "ft_verdict", {"ft_verdict": out("Verdict", "faVerdict", check=("Check", TEXT, "group"), value=("Found", TEXT, "value"), line=("Needed", TEXT, "value"), passed=("Passed", BOOL, "value"))})
def says(c: Ctx, o: dict) -> Answer:
    """Six checks, all of which it must pass. The first allows for how many ways you tried: with more tries the best one looks good by luck, so more is asked of it (Bailey and López de Prado 2014). Every setting changed and run counts as one try, and so do tries made elsewhere that you add."""
    a, j = Answer(), judged(c)
    near, f, n = j["near"], j["gross"], j["net"]
    a.tables["ft_verdict"] = [
        {"check": f"More than luck, after {j['tries']:,} {'try' if j['tries'] == 1 else 'tries'}", "value": f"{j['sure'] or 0:.0%} sure", "line": "95% sure", "passed": (j["sure"] or 0) >= SURE and f["yearly"] > 0},
        {"check": "Better than random picks that trade as much", "value": f"Beats {j['beats']:.0%} of them", "line": "95%", "passed": j["beats"] >= 0.95},
        {"check": "Not a copy of a known factor", "value": f"{near['together']:.2f} with {near['name']}" if near else "None to compare with", "line": f"Under {COPY}", "passed": near is None or abs(near["together"]) < COPY},
        {"check": "Something left after costs", "value": f"{n['yearly']:+.1%} a year", "line": "Above zero, more than luck", "passed": n["yearly"] > 0 and (n["luck"] or 1) <= 0.05},
        {"check": "Worked in both halves", "value": f"{j['first'] or 0:+.1%}, then {j['second'] or 0:+.1%}", "line": "Both above zero", "passed": (j["first"] or 0) > 0 and (j["second"] or 0) > 0},
        {"check": "Does not hang on five names", "value": f"{(left := _without(c, 5)):+.1%} a year without the best five", "line": "Above zero", "passed": left > 0},
    ]
    word, sentence = verdict(j, [x["check"] for x in a.tables["ft_verdict"] if not x["passed"]])
    b = _it(c)[1].built
    a.detail = {"word": word, "sentence": sentence, "tries": j["tries"], "sure": j["sure"], "alone": j["alone"], "yearly": f["yearly"], "net": n["yearly"], "sharpe": f["sharpe"], "from": str(b.dates[0].date()), "to": str(b.dates[-1].date()), "days": len(b.dates)}
    return a


@card("test", "ft_groups", {"ft_groups": out("Return by group", "faTestGroups", group=("Group", TEXT, "x"), yearly=("Return a year", PCT, "value"), above=("Above all names", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), names=("Names", COUNT, "value"))})
def groups(c: Ctx, o: dict) -> Answer:
    """What each group made a year above the average of all groups, with a 90% range that allows for days that hang together."""
    a, b = Answer(), _it(c)[1].built
    k, middle = b.returns.shape[1], b.returns.mean(1)
    for i in range(k):
        r = b.returns[:, i]
        f, x = record.figures(r), record.figures(r - middle)
        a.tables.setdefault("ft_groups", []).append({"group": "Sells" if i == 0 else "Buys" if i == k - 1 else str(i + 1), "yearly": f["yearly"], "above": x["yearly"], "low": x["low"], "high": x["high"], "volatility": f["volatility"], "sharpe": f["sharpe"], "names": int((b.group[-1] == i).sum())})
    up, luck = record.rising(b.returns)
    f = record.figures(b.side())
    a.detail = {"rises": up, "luck": luck, "gap": f["yearly"], "low": f["low"], "high": f["high"], "tries": judged(c)["tries"], "traded": float(b.traded[1:, [0, -1]].sum() / (len(b.dates) / 252)), "from": str(b.dates[0].date()), "to": str(b.dates[-1].date())}
    return a


@card("test", "ft_growth", {"ft_growth": out("Growth", "faTestGrowth", date=("Date", DATE, "x"), gross=("Before costs", RATIO, "value"), net=("After costs", RATIO, "value"), buys=("What it buys", RATIO, "value"), sells=("What it sells", RATIO, "value")), "ft_years": out("Year by year", "faTestYears", year=("Year", TEXT, "x"), made=("Return", PCT, "value"), net=("After costs", PCT, "value")), "ft_rolling": out("Rolling return", "faTestRolling", date=("Date", DATE, "x"), value=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"))},
      (Opt("sides", "Show the two sides apart", False, kind="switch"), Opt("window", "Rolling window", 756, 126, 2520, 21, unit="days")))
def grown(c: Ctx, o: dict) -> Answer:
    """One dollar bought of what it buys and one sold of what it sells, put back to a dollar each day. The line in the middle splits the days in two halves. The rolling return has a 90% range."""
    a, b = Answer(), _it(c)[1].built
    parts = {"gross": b.side(), "net": b.side(net=True)} | ({"buys": b.side("long"), "sells": b.side("short")} if o["sides"] else {})
    lines = {k: np.cumprod(1 + v) for k, v in parts.items()}
    a.tables["ft_growth"] = [{"date": str(b.dates[i].date()), **{k: float(lines[k][i]) if k in lines else None for k in ("gross", "net", "buys", "sells")}} for i in dated(b.dates, 1200)]
    t = pd.DataFrame({"made": parts["gross"], "net": parts["net"]}, index=b.dates)
    y = t.groupby(t.index.year).apply(lambda q: (1 + q).prod() - 1)
    a.tables["ft_years"] = [{"year": str(i), "made": float(u), "net": float(v)} for i, u, v in y.itertuples()]
    w, r = min(o["window"], len(b.dates) // 2), pd.Series(parts["gross"], b.dates)
    mean, sd = r.rolling(w).mean(), r.rolling(w).std()
    whole = record.error(parts["gross"]) / (parts["gross"].std(ddof=1) / np.sqrt(len(r)))  # how much wider days that hang together make it
    wide = 1.645 * sd / np.sqrt(w) * whole
    keep = np.flatnonzero(np.isfinite(mean))
    keep = keep[dated(b.dates[keep], 700)]
    a.tables["ft_rolling"] = [{"date": str(b.dates[i].date()), "value": float(mean.iloc[i] * 252), "low": float((mean - wide).iloc[i] * 252), "high": float((mean + wide).iloc[i] * 252)} for i in keep]
    half = len(r) // 2
    x, z = record.figures(parts["gross"][:half]), record.figures(parts["gross"][half:])
    f = record.figures(parts["net"])
    a.detail = {"split": str(b.dates[half].date()), "first": x["yearly"], "second": z["yearly"], "first_sharpe": x["sharpe"], "second_sharpe": z["sharpe"], "up": int((y["made"] > 0).sum()), "of": len(y), "net": f["yearly"], "sharpe": f["sharpe"], "fall": f["fall"], "window": w, "from": str(b.dates[0].date()), "to": str(b.dates[-1].date())}
    return a


@card("test", "ft_steps", {"ft_steps": out("Steps", "faSteps", step=("Step", TEXT, "group"), said=("What it does", TEXT, "group"), names=("Names left", COUNT, "value"), touched=("Names changed or dropped", COUNT, "value"))})
def steps(c: Ctx, o: dict) -> Answer:
    """What each step did to the scores of the last change, in the order they are made."""
    a = Answer()
    d, got = _it(c)
    b, r = got.built, d.recipe
    rows = [{"step": s.name, "said": s.said, "names": int(s.names), "touched": int(s.touched)} for s in got.steps]
    last = b.group[len(b.starts) - 1]
    ends = int(((last == 0) | (last == r.groups - 1)).sum())
    rows.append({"step": "Groups", "said": f"{r.groups} groups, edges set by {'all names' if r.breaks == 'all' else {'large': 'the half that trades most', 'nyse': 'names on the New York Stock Exchange'}[r.breaks]}", "names": ends, "touched": int((last >= 0).sum()) - ends})
    rows.append({"step": "Weights", "said": {"equal": "Equal", "rank": "By rank", "score": "By score", "value": "By market value", "traded": "By dollars traded"}[r.weight] + (f", {r.cap:.1%} at most" if r.cap < 1 else ""), "names": ends, "touched": 0})
    rows.append({"step": "Trading", "said": f"Every {r.every}{f', in {d.spread} books' if d.spread > 1 else ''}, at the close {'a day' if r.delay == 1 else f'{r.delay} days'} later, {r.cost * 1e4:g} bps a trade", "names": ends, "touched": 0})
    a.tables["ft_steps"] = rows
    a.detail = {"filled": next((int(s.touched) for s in got.steps if s.name == "Missing"), 0), "day": str(b.dates[b.starts[-1]].date())}
    return a


def _chance(c: Ctx, draws: int) -> tuple[np.ndarray, np.ndarray, float]:
    """This factor from change to change with equal weights, random ones that trade as much, and changes a year."""
    if ("_chance", draws) in c.__dict__.setdefault("_by", {}):
        return c.__dict__["_by"]["_chance", draws]
    d, got = _it(c)
    b, m = got.books[0], market.market()
    at = b.starts + len(m.dates) - len(b.dates)
    end = np.r_[at[1:], len(m.dates) - 1]
    with np.errstate(invalid="ignore"):
        made = np.asarray(m.level)[end] / np.asarray(m.level)[at] - 1
    group = b.group[: len(at)]
    made = np.where(group >= 0, np.nan_to_num(made), np.nan)  # one that stopped on the way is flat from there
    mine, others = own.by_chance(group, made, b.recipe.groups - 1, draws, m.sectors if d.out in ("sector", "all") or d.scale.startswith("sector") else None)
    c.__dict__["_by"]["_chance", draws] = got_ = (mine, others, 252 * len(at) / len(b.dates))
    return got_


@card("test", "ft_random", {"ft_random": out("Against random factors", "faRandom", sharpe=("Sharpe of a random factor", RATIO, "value"))}, (Opt("draws", "Random factors", 1000, 100, 10_000, 100),))
def randoms(c: Ctx, o: dict) -> Answer:
    """The same factor with the names swapped at random and kept swapped all the way through, so that each random one holds as many names as long and trades as much. All with equal weights and before costs. Where sectors are taken out, names swap inside their own."""
    a = Answer()
    mine, others, per = _chance(c, o["draws"])
    s = others.mean(1) / np.maximum(others.std(1), 1e-12) * np.sqrt(per)
    me = float(mine.mean() / mine.std() * np.sqrt(per)) if mine.std() > 0 else 0.0
    a.tables["ft_random"] = [{"sharpe": float(v)} for v in s]
    a.detail = {"mine": me, "beats": float((s < me).mean()), "line": float(np.quantile(s, 0.95)), "draws": len(s)}
    return a


@card("test", "ft_alike", {"ft_alike": out("Closest known factors", "faTestAlike", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), together=("Move together", RATIO, "value"), months=("Months", COUNT, "group"))}, (Opt("count", "Shown", 10, 3, 40, 1),))
def alike(c: Ctx, o: dict) -> Answer:
    """Correlation of monthly returns with each factor in the library, ours and published. Above 0.7, or below -0.7, the two are the same bet."""
    a, b = Answer(), _it(c)[1].built
    near = closest(c, _alone(b.side(), b.dates), _it(c)[0])
    if not near:
        raise ValueError("Fewer than three years in common with any known factor")
    a.tables["ft_alike"] = near[: o["count"]]
    a.detail = {"copies": sum(abs(x["together"]) >= COPY for x in near), "of": len(near), "closest": near[0]["name"], "by": near[0]["together"]}
    return a


@card("test", "ft_adds", {"ft_adds": out("With and without it", "faTestAdds", way=("Mix", TEXT, "group"), without=("Without it", RATIO, "was"), with_=("With it", RATIO, "value"), kind=("Measure", TEXT, "group")), "ft_beside": out("Beside each of yours", "faTestBeside", name=("Factor", TEXT, "group"), together=("Move together", RATIO, "value"), beta=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"))})
def adds(c: Ctx, o: dict) -> Answer:
    """Your list of factors mixed with and without this one, each at the same swings. The best mix looks back and flatters; the mix chosen on the days before each year does not. The test asks whether what the others leave unexplained is more than luck."""
    import statsmodels.api as sm

    a, b = Answer(), _it(c)[1].built
    d = _it(c)[0]
    keys = [p.what for p in own.parse(c.p["have"]) if len(d.parts) > 1 or p.what != d.parts[0].what]  # not beside itself
    gone = [k for k in keys if k not in c.usable]
    if gone:
        raise ValueError(f"{library.ALL[gone[0]].name} needs company figures, which are not on this computer yet")
    if not keys:
        raise ValueError("Name the factors you have in the settings, under Judge")
    usual = B.build(keys, Recipe())
    t = pd.concat({"y": _alone(b.side(), b.dates)} | {k: _alone(v.side(), v.dates) for k, v in usual.items()}, axis=1, sort=True).dropna()
    keys = [k for k in keys if k in usual]
    if len(t) < 36 or not keys:
        raise ValueError("Fewer than three years in common with the factors you have")
    fit = sm.OLS(t["y"], sm.add_constant(t[keys])).fit(cov_type="HAC", cov_kwds={"maxlags": 6})
    a.tables["ft_beside"] = [{"name": library.ALL[k].name, "together": float(t[["y", k]].corr().iloc[0, 1]), "beta": float(fit.params[k]), "low": float(fit.params[k] - 1.645 * fit.bse[k]), "high": float(fit.params[k] + 1.645 * fit.bse[k])} for k in keys]
    x = t / t.std()

    def sharpe(r: np.ndarray) -> float:
        return float(r.mean() / r.std() * np.sqrt(12)) if r.std() > 0 else 0.0

    def best(q: pd.DataFrame) -> float:
        mean = q.mean().to_numpy()
        return float(np.sqrt(max(mean @ np.linalg.pinv(np.atleast_2d(np.cov(q.T))) @ mean, 0) * 12))

    def ahead(q: pd.DataFrame) -> float | None:  # weights from the months before each year, none below zero
        got, years = [], sorted(set(q.index.year))
        for y in years:
            past, now = q[q.index.year < y], q[q.index.year == y]
            if len(past) < 36:
                continue
            cov = np.atleast_2d(np.cov(past.T))
            w = np.maximum(np.linalg.solve(cov + 0.2 * np.trace(cov) / len(cov) * np.eye(len(cov)), past.mean().to_numpy()), 0)
            got.append(now.to_numpy() @ (w / w.sum() if w.sum() else np.full(len(w), 1 / len(w))))
        return sharpe(np.concatenate(got)) if got else None

    ways = [("Equal parts", sharpe(x[keys].mean(axis=1).to_numpy()), sharpe(x.mean(axis=1).to_numpy())), ("Best mix, looking back", best(x[keys]), best(x))]
    if (w := ahead(x[keys])) is not None:
        ways.insert(1, ("Best mix, chosen beforehand", w, ahead(x)))
    a.tables["ft_adds"] = [{"way": n, "without": u, "with_": v, "kind": "Sharpe"} for n, u, v in ways]
    left, se = float(fit.params["const"] * 12), float(fit.bse["const"] * 12)
    a.detail = {"left": left, "low": left - 1.645 * se, "high": left + 1.645 * se, "explained": float(fit.rsquared), "luck": float(fit.pvalues["const"]), "months": len(t), "better": ways[-2][2] > ways[-2][1], "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


def _made_by(c: Ctx) -> tuple[np.ndarray, float]:
    """What each name added to the return, in all, and the years."""
    if "_by_name" not in c.__dict__:
        got, m = _it(c)[1], market.market()
        b = got.books[0]
        at = b.starts + len(m.dates) - len(b.dates)
        end = np.r_[at[1:], len(m.dates) - 1]
        g = b.group[: len(at)]
        x = own_score(got, b, at)
        with np.errstate(invalid="ignore"):
            made = np.nan_to_num(np.asarray(m.level)[end] / np.asarray(m.level)[at] - 1)
        w = B.weigh(g, ranks(x), m.traded[at - b.recipe.delay] if (size := own.sizes(b.recipe, m, at - b.recipe.delay)) is None else size, b.recipe, x)
        side = np.where(g == b.recipe.groups - 1, 1.0, np.where(g == 0, -1.0, 0.0))
        c.__dict__["_by_name"] = ((w * side * made).sum(0), len(b.dates) / 252, w * side, made)
    return c.__dict__["_by_name"]


def own_score(got: own.Made, b: Built, at: np.ndarray) -> np.ndarray:
    """The scores behind each change of a book."""
    x = got.score[np.searchsorted(got.at, at - b.recipe.delay)]
    return np.where(b.group[: len(at)] >= 0, x, np.nan)


def _without(c: Ctx, count: int) -> float:
    """Return a year between changes when the names that made the most are never held."""
    by, years, w, made = _made_by(c)
    best = np.argsort(-by)[:count]
    q = w.copy()
    q[:, best] = 0
    for up in (True, False):  # the others take the money
        its = np.where((q > 0) if up else (q < 0), q, 0)
        size = np.abs(its).sum(1, keepdims=True)
        q = np.where(its != 0, its / np.where(size > 0, size, 1), q)
    return float((q * made).sum() / years)


@card("test", "ft_names", {"ft_names": out("Names that made the return", "faTestNames", name=("Name", TEXT, "group"), company=("Company", TEXT, "group"), sector=("Sector", TEXT, "group"), made=("Added to the return", PCT, "value"), share=("Share of the return", PCT, "value"), held=("Time held", PCT, "value"), side=("Mostly", TEXT, "group"))},
      (Opt("count", "Left out", 5, 1, 50, 1, unit="best names"), Opt("shown", "Names shown", 30, 10, 5000, 10)))
def by_name(c: Ctx, o: dict) -> Answer:
    """The names that helped and that hurt the most: what each added a year, bought or sold, added up from change to change, and the return when the best ones are never held and the rest take their money."""
    a, m = Answer(), market.market()
    by, years, w, _ = _made_by(c)
    ever, whole = np.flatnonzero((w != 0).any(0)), by.sum()
    company, sectors = market.known_names(), [*m.sector_names, ""]
    rows = [{"name": market.label(m.names[j]), "company": company.get(m.names[j], ("",))[0], "sector": sectors[m.sectors[j]], "made": float(by[j] / years), "share": float(by[j] / whole) if whole > 0 else None, "held": float((w[:, j] != 0).mean()), "side": "Bought" if (w[:, j] > 0).sum() >= (w[:, j] < 0).sum() else "Sold"} for j in ever]
    rows.sort(key=lambda x: -x["made"])
    k = o["shown"] // 2
    a.tables["ft_names"] = rows if len(rows) <= 2 * k else rows[:k] + rows[-k:]
    a.detail = {"all": float(whole / years), "without": _without(c, o["count"]), "count": o["count"], "up": sum(x["made"] > 0 for x in rows) / max(len(rows), 1), "names": len(rows)}
    return a


@card("test", "ft_agree", {"ft_agree": out("Rank agreement through time", "faAgree", date=("Date", DATE, "x"), rank=("By rank", RATIO, "value"), plain=("Plain", RATIO, "value"), ends=("Weighted to the ends", RATIO, "value")), "ft_kinds": out("Three ways to measure it", "faAgreeKinds", kind=("Measure", TEXT, "group"), mean=("Average", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), up=("Above zero", PCT, "value"), steady=("Average over its swing", RATIO, "value"))},
      (Opt("window", "Average of", 12, 1, 60, 1, unit="changes"),))
def agreement(c: Ctx, o: dict) -> Answer:
    """How well the score of a day lines up with the return until the next change. By rank is the usual one. Plain uses the figures themselves, so wild ones count for more. Weighted to the ends counts most the names that are bought and sold."""
    a, got, m = Answer(), _it(c)[1], market.market()
    b = got.books[0]
    at = b.starts + len(m.dates) - len(b.dates)
    end = np.r_[at[1:], len(m.dates) - 1]
    x = own_score(got, b, at)
    with np.errstate(invalid="ignore"):
        made = np.asarray(m.level)[end] / np.asarray(m.level)[at] - 1
    ok = np.isfinite(x) & np.isfinite(made)
    x, y = np.where(ok, x, np.nan), np.where(ok, made, np.nan)
    p, q = ranks(x), ranks(y)

    def agree(u: np.ndarray, v: np.ndarray, w: np.ndarray) -> np.ndarray:
        w = np.where(ok, w, 0)
        u, v, size = np.where(ok, u, 0), np.where(ok, v, 0), w.sum(1, keepdims=True)
        with np.errstate(invalid="ignore", divide="ignore"):
            u, v = u - (w * u).sum(1, keepdims=True) / size, v - (w * v).sum(1, keepdims=True) / size
            return np.where(ok.sum(1) >= B.LEAST, (w * u * v).sum(1) / np.sqrt((w * u * u).sum(1) * (w * v * v).sum(1)), np.nan)

    whole = np.ones_like(p)
    kinds = {"rank": agree(p, q, whole), "plain": agree(x, y, whole), "ends": agree(p, q, np.abs(np.nan_to_num(p) - 0.5) * 2)}
    if m.dates[-1] <= m.dates[at[-1]] + pd.Timedelta(days=7):  # the last one has hardly begun
        kinds = {k: np.r_[v[:-1], np.nan] for k, v in kinds.items()}
    t = pd.DataFrame(kinds, index=m.dates[at]).dropna()
    if len(t) < 12:
        raise ValueError("Fewer than twelve changes to measure")
    s = t.rolling(o["window"]).mean().dropna()
    a.tables["ft_agree"] = [{"date": str(d.date()), **{k: float(v) for k, v in row.items()}} for d, row in s.iloc[dated(s.index, 700)].iterrows()]
    said = {"rank": "By rank", "plain": "Plain", "ends": "Weighted to the ends"}
    for k, name in said.items():
        v = t[k].to_numpy()
        se = record.error(v)
        a.tables.setdefault("ft_kinds", []).append({"kind": name, "mean": float(v.mean()), "low": float(v.mean() - 1.645 * se), "high": float(v.mean() + 1.645 * se), "up": float((v > 0).mean()), "steady": float(v.mean() / v.std())})
    a.detail = {"changes": len(t), "mean": float(t["rank"].mean()), "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


@card("test", "ft_smooth", {"ft_smooth": out("Smoothing the score", "faSmooth", half=("Half-life", DAYS, "x"), traded=("Traded a year", RATIO, "value"), gross=("Before costs", PCT, "value"), net=("After costs", PCT, "value"), ic=("Rank agreement", RATIO, "value"), mine=("Yours", BOOL, "group"))})
def smoothing(c: Ctx, o: dict) -> Answer:
    """The same factor with its score mixed more and more with its own past. Trading falls, and so may its strength."""
    a = Answer()
    d, _ = _it(c)
    for half in sorted({0, 5, 10, 21, 42, 63, 126, d.smooth}):
        b = own.make(replace(d, smooth=half), ideas.file).built
        a.tables.setdefault("ft_smooth", []).append({"half": half, "traded": float(b.traded[1:, [0, -1]].sum() / (len(b.dates) / 252)), "gross": float(b.side().mean() * 252), "net": float(b.side(net=True).mean() * 252), "ic": float(np.nanmean(b.ic)), "mine": half == d.smooth})
    rows = a.tables["ft_smooth"]
    best = max(rows, key=lambda r: r["net"])
    a.detail = {"best": best["half"], "best_net": best["net"], "plain_net": rows[0]["net"], "saved": 1 - best["traded"] / rows[0]["traded"] if rows[0]["traded"] else 0}
    return a


@card("test", "ft_days", {"ft_days": out("Luck of the day it changes", "faDayLuck", late=("Days after the usual one", DAYS, "x"), gross=("Before costs", PCT, "value"), net=("After costs", PCT, "value"), sharpe=("Sharpe", RATIO, "value"))})
def day_luck(c: Ctx, o: dict) -> Answer:
    """The same factor changed some days later each time. The spread is luck and nothing else. Several books that change on different days get the average of them."""
    a = Answer()
    d, _ = _it(c)
    if d.recipe.every == "day":
        raise ValueError("It changes every day, so there is no day to be lucky with")
    for k in own.shifts(d.recipe.every, 5 if d.recipe.every == "week" else 7):
        b = own.make(replace(d, shift=k, spread=1), ideas.file).built
        x = _costed(b, d.recipe.cost)
        a.tables.setdefault("ft_days", []).append({"late": k, "gross": float(b.side().mean() * 252), "net": float(x.mean() * 252), "sharpe": float(x.mean() / x.std() * np.sqrt(252))})
    v = [r["net"] for r in a.tables["ft_days"]]
    a.detail = {"low": min(v), "high": max(v), "mean": float(np.mean(v)), "books": d.spread}
    return a


SECOND = (("size", "Dollars traded"), ("sector", "Sector"), ("beta", "Beta"), ("factor", "Another factor"))


@card("test", "ft_two", {"ft_two": out("Two-way groups", "faTwoWay", other=("Group of the other", TEXT, "group"), group=("Group of this one", TEXT, "x"), made=("Return a year", PCT, "value"), names=("Names", COUNT, "value"), at=("Row", COUNT, "group"))},
      (Opt("by", "Inside", "size", kind="choice", choices=SECOND), Opt("factor", "The other factor", "low_vol", kind="text", needs=("by", "factor")), Opt("cells", "Groups each way", 5, 2, 10, 1)))
def two_way(c: Ctx, o: dict) -> Answer:
    """Names are first put in groups by the other measure and then, inside each, by this factor. If the gap is there in every row, the factor is not the other one under a new name. Returns are from change to change, above the average of all names."""
    a, m = Answer(), market.market()
    _, got = _it(c)
    b = got.books[0]
    at = b.starts + len(m.dates) - len(b.dates)
    x = own_score(got, b, at)
    n, s = o["cells"], Scores(m, at - b.recipe.delay)
    if o["by"] == "sector":
        other, names_ = np.broadcast_to(m.sectors, x.shape), list(m.sector_names)
    else:
        if o["by"] == "factor":
            key = own.parse(o["factor"])
            if len(key) != 1 or key[0].what not in c.usable:
                raise ValueError("Name one factor that can be built here")
            with np.errstate(all="ignore"):
                score = library.ALL[key[0].what].make(s, Statements(m, s.at))
            said = library.ALL[key[0].what].name
        else:
            score, said = (s.dollars(), "traded") if o["by"] == "size" else (s.window(252, BETA), "beta")
        place = ranks(np.where(np.isfinite(x), score, np.nan))
        other = np.where(np.isfinite(place), np.minimum((np.nan_to_num(place) * n).astype(int), n - 1), -1)
        names_ = [f"{'Least' if i == 0 else 'Most' if i == n - 1 else i + 1}" for i in range(n)]
    end = np.r_[at[1:], len(m.dates) - 1]
    with np.errstate(invalid="ignore"):
        made = np.asarray(m.level)[end] / np.asarray(m.level)[at] - 1
    made = np.where(np.isfinite(x), np.nan_to_num(made), np.nan)
    per, middle = 252 * len(at) / len(b.dates), np.nanmean(made, 1, keepdims=True)
    gaps = []
    for i, name in enumerate(names_):
        inside = ranks(np.where(other == i, x, np.nan))
        g = np.where(np.isfinite(inside), np.minimum((np.nan_to_num(inside) * n).astype(int), n - 1), -1)
        if np.median((g >= 0).sum(1)) < 2 * n:
            continue
        cell = []
        for j in range(n):
            its = np.where(g == j, made - middle, np.nan)
            k = np.isfinite(its).sum(1)
            r = np.where(k > 0, np.nansum(its, 1) / np.maximum(k, 1), np.nan)
            cell.append(float(np.nanmean(r) * per))
            a.tables.setdefault("ft_two", []).append({"other": name, "group": "Sells" if j == 0 else "Buys" if j == n - 1 else str(j + 1), "made": cell[-1], "names": int((g[-1] == j).sum()), "at": i})
        gaps.append((name, cell[-1] - cell[0]))
    if not gaps:
        raise ValueError(f"Too few names for {n} groups inside each. Ask for fewer")
    a.detail = {"up": sum(v > 0 for _, v in gaps), "of": len(gaps), "mean": float(np.mean([v for _, v in gaps])), "by": o["by"], "said": dict(SECOND)[o["by"]] if o["by"] != "factor" else said, "gaps": [[k, v] for k, v in gaps]}
    return a


@card("test", "ft_mixes", {"ft_mixes": out("Ways to put them together", "faMixes", way=("Way", TEXT, "group"), gross=("Before costs", PCT, "value"), net=("After costs", PCT, "value"), sharpe=("Sharpe after costs", RATIO, "value"), traded=("Traded a year", RATIO, "value"), mine=("Yours", BOOL, "group")), "ft_weights": out("Weights through time", "faMixWeights", date=("Date", DATE, "x"))},
      ())
def mixes(c: Ctx, o: dict) -> Answer:
    """Your scores put together in each way, and each score alone. Weights from the record use only changes that had ended by then, and start equal until there are twelve."""
    a = Answer()
    d, got = _it(c)
    if len(d.parts) < 2:
        raise ValueError("One score has nothing to be put together with. Add another factor, a formula or your scores")

    def row(way: str, x: Design, mine: bool) -> None:
        b = own.make(x, ideas.file).built
        net = b.side(net=True)
        a.tables.setdefault("ft_mixes", []).append({"way": way, "gross": float(b.side().mean() * 252), "net": float(net.mean() * 252), "sharpe": float(net.mean() / net.std() * np.sqrt(252)), "traded": float(b.traded[1:, [0, -1]].sum() / (len(b.dates) / 252)), "mine": mine})

    for k, said in MIXES:
        row(said, replace(d, mix=k), k == d.mix)
    names_ = _part_names(d)
    for p, name in zip(d.parts, names_, strict=True):
        row(f"{name} alone", replace(d, parts=(p,), scale=d.scale), False)
    if got.weights is not None:
        days = market.market().dates[got.at]
        a.tables["ft_weights"] = [{"date": str(days[i].date()), **{f"w{j}": float(got.weights[i, j]) for j in range(len(d.parts))}} for i in dated(days, 400)]
    best = max(a.tables["ft_mixes"][: len(MIXES)], key=lambda r: r["sharpe"])
    a.detail = {"best": best["way"], "names": names_}
    return a


def _part_names(d: Design) -> list[str]:
    return [("Against " if p.weight < 0 else "") + p.name for p in d.parts]


@card("test", "ft_many", {"ft_many": out("Many at once", "faMany", name=("Factor", TEXT, "group"), kept=("Kept", BOOL, "group"), why=("Why", TEXT, "group"), ic=("Rank agreement", RATIO, "value"), sharpe=("Sharpe after costs", RATIO, "value"), sure=("Sure, after all tries", PCT, "value"), nearest=("Closest kept one", TEXT, "group"), together=("Move together", RATIO, "value"))},
      (Opt("list", "Factors", "", kind="text"), Opt("most", "Keep at most", 10, 1, 40, 1), Opt("ic", "Least rank agreement", 0.01, 0, 0.2, 0.005), Opt("apart", "Most they may move together", 0.5, 0.1, 1, 0.05)))
def many(c: Ctx, o: dict) -> Answer:
    """Each factor built by the steps of this page and ranked by its Sharpe ratio after costs. One is kept when its rank agreement is high enough and it does not move with one kept before it. A line holds a factor of the library or a formula. “all” means every factor that can be built here. How sure each one is allows for the length of the list."""
    a = Answer()
    d, _ = _it(c)
    lines_ = [x.strip() for x in o["list"].replace(";", "\n").split("\n") if x.strip()]
    if not lines_:
        raise ValueError("Write factors or formulas, one on each line")
    if lines_ == ["all"]:
        lines_ = list(c.usable)
    if len(lines_) > 60:
        raise ValueError("Give sixty lines at most")
    rows = []
    for line in lines_:
        try:
            try:
                part = own.parse(line)[0]
            except ValueError:
                part = Part("formula", line)
            if part.kind == "lib" and part.what not in c.usable:
                raise ValueError("Needs company figures")
            b = own.make(replace(d, parts=(part,)), ideas.file).built
            net = b.side(net=True)
            rows.append({"name": part.name if part.kind == "lib" else line, "ic": float(np.nanmean(b.ic)), "sharpe": float(net.mean() / net.std() * np.sqrt(252)), "sure": record.deflated(net, len(lines_)), "_m": _alone(net, b.dates)})
        except ValueError as e:
            rows.append({"name": line, "ic": None, "sharpe": None, "sure": None, "why": str(e), "kept": False, "nearest": None, "together": None})
    kept: list[dict] = []
    for r in sorted((x for x in rows if "_m" in x), key=lambda x: -x["sharpe"]):
        near = max(((abs(v := float(pd.concat([r["_m"], k["_m"]], axis=1, sort=True).dropna().corr().iloc[0, 1])), v, k["name"]) for k in kept), default=None)
        r["nearest"], r["together"] = (near[2], near[1]) if near else (None, None)
        r["why"] = f"Rank agreement under {o['ic']:g}" if r["ic"] < o["ic"] else "Loses after costs" if r["sharpe"] <= 0 else f"Moves with {near[2]}" if near and near[0] > o["apart"] else f"Already {o['most']}" if len(kept) >= o["most"] else "Kept"
        r["kept"] = r["why"] == "Kept"
        if r["kept"]:
            kept.append(r)
    rows.sort(key=lambda x: (not x["kept"], -(x["sharpe"] if x["sharpe"] is not None else -99)))
    a.tables["ft_many"] = [{k: v for k, v in r.items() if k != "_m"} for r in rows]
    a.detail = {"kept": len(kept), "of": len(rows)}
    return a


@card("test", "ft_since", {"ft_since": out("Since it was frozen", "faSince", date=("Date", DATE, "x"), value=("After costs", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"))})
def since(c: Ctx, o: dict) -> Answer:
    """Returns after costs on days that had not happened when the factor was frozen, inside the range its earlier record leads one to expect nine times in ten."""
    a = Answer()
    if not c.p["idea"]:
        raise ValueError("Save the factor and follow it from today. It is then judged on days that have not happened yet")
    i = ideas.get(c.p["idea"])
    if not i["frozen"]:
        raise ValueError("Follow it from today to judge it on days that have not happened yet")
    b = _it(c)[1].built
    day = pd.Timestamp(i["frozen"], unit="s").normalize()
    r, new = b.side(net=True), b.dates > day
    if new.sum() < 2:
        raise ValueError(f"Followed since {day.date()}. The first days after that are not in the prices yet, which end on {b.dates[-1].date()}")
    old, x = r[~new], r[new]
    n = np.arange(1, len(x) + 1)
    mean, sd = old.mean(), old.std()
    line = np.cumprod(1 + x)
    a.tables["ft_since"] = [{"date": str(d.date()), "value": float(line[k]), "low": float(np.exp(mean * n[k] - 1.645 * sd * np.sqrt(n[k]))), "high": float(np.exp(mean * n[k] + 1.645 * sd * np.sqrt(n[k])))} for k, d in enumerate(b.dates[new])]
    inside = a.tables["ft_since"][-1]
    a.detail = {"since": str(day.date()), "days": int(new.sum()), "made": float(line[-1] - 1), "inside": inside["low"] <= inside["value"] <= inside["high"], "as_before": float(mean * 252)}
    return a
