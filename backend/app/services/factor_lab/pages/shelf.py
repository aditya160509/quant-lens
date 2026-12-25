"""Library, the list of every factor, and Factor, everything about one of them: does it work, and does it still?"""

from __future__ import annotations

from dataclasses import astuple, replace
from functools import lru_cache
from itertools import pairwise, product

import numpy as np
import pandas as pd

from ..core import build as B
from ..core import record
from ..core.build import Built, Recipe
from ..core.scores import Scores
from ..core.statements import Statements, ranks
from .base import (
    COUNT,
    DATE,
    DAYS,
    INPUTS,
    PCT,
    RATIO,
    RECIPE,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    library,
    market,
    out,
    published,
)

INPUTS["library"] = ()
INPUTS["factor"] = RECIPE
WHERE = Opt("where", "Country", "usa", kind="choice", choices=(("usa", "United States"), ("india", "India")))


def listed(c: Ctx, d: dict) -> str:
    f = d.get("fl_all")
    return f"{f['count']} published factors made {f['then']:.1%} a year on average in their papers' years and {f['after']:.1%} since. {f['alive']} have done more than luck explains since they were published" if f else ""


def headline(c: Ctx, d: dict) -> str:
    r = d.get("fl_record") or {}
    if not r.get("sentence"):
        return c.name
    return r["sentence"]


def _of(c: Ctx) -> tuple[np.ndarray, pd.DatetimeIndex, int, tuple[int, int], int, bool]:
    """The record to judge: the published one, else what is built here. The years are those of the paper the page names."""
    try:
        s, f = c.series, library.ALL.get(c.key)
        return s.r, s.dates, s.per_year, f.sample if f else s.sample, f.year if f else s.year, True
    except ValueError:
        b, f = c.built, library.ALL[c.key]
        return b.side(), b.dates, 252, f.sample, f.year, False


@card("library", "fl_all", {"fl_all": out("Every factor", "faAll", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), paper=("Paper", TEXT, "group"), then=("In its paper's years", PCT, "value"), after=("Since it was published", PCT, "value"), ten=("Last 10 years", PCT, "value"), sharpe=("Sharpe since published", RATIO, "value"), luck=("Chance that is luck", PCT, "value"), volatility=("Volatility", PCT, "value"), fall=("Worst fall", PCT, "value"), ours=("Built here", TEXT, "group")), "fl_map": out("Before and after publication", "faMap", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), then=("In its paper's years", PCT, "x"), after=("Since it was published", PCT, "value")), "fl_themes_all": out("By theme", "faByTheme", theme=("Theme", TEXT, "group"), after=("Since published, on average", PCT, "value"), then=("In the papers' years", PCT, "was"), alive=("More than luck since", COUNT, "value"), count=("Factors", COUNT, "value"))}, (WHERE,))
def every(c: Ctx, o: dict) -> Answer:
    """Every published factor on this computer, with what it earned in the years its paper looked at and after it came out. Returns are averages a year, before costs."""
    a, rows = Answer(), []
    by = {f"{f.twin[0]}:{f.twin[1]}": k for k, f in library.ALL.items() if f.twin[0]}
    keys = published.factors(o["where"])
    if not keys:
        raise ValueError(f"The factor files are not on this computer. {published.HOW}")
    for k in keys:
        s = published.series(k)
        y = s.dates.year.to_numpy()
        then, after, ten = s.r[(y >= s.sample[0]) & (y <= s.sample[1])], s.r[y > s.year], s.r[y > y[-1] - 10]
        f = record.figures(after, s.per_year)
        whole = record.figures(s.r, s.per_year)
        rows.append({"key": k, "name": s.name, "theme": s.theme, "paper": published.short(s.paper, s.year), "then": float(then.mean() * s.per_year) if len(then) else None, "after": f["yearly"], "ten": float(ten.mean() * s.per_year), "sharpe": f["sharpe"], "luck": f["luck"], "volatility": whole["volatility"], "fall": whole["fall"], "ours": "Yes" if k in by and by[k] in c.usable else ""})
    rows.sort(key=lambda x: -(x["sharpe"] or -9))
    a.tables["fl_all"] = rows
    a.tables["fl_map"] = [{k: x[k] for k in ("key", "name", "theme", "then", "after")} for x in rows if x["then"] is not None and x["after"] is not None]
    themes = []
    for t in dict.fromkeys(x["theme"] for x in rows):
        its = [x for x in rows if x["theme"] == t and x["after"] is not None]
        if its:
            old = [x["then"] for x in its if x["then"] is not None]
            themes.append({"theme": t, "after": float(np.mean([x["after"] for x in its])), "then": float(np.mean(old)) if old else None, "alive": sum((x["luck"] or 1) < 0.05 and x["after"] > 0 for x in its), "count": len(its)})
    a.tables["fl_themes_all"] = sorted(themes, key=lambda x: -x["after"])
    both = [(x["then"], x["after"]) for x in rows if x["then"] is not None and x["after"] is not None]
    a.detail = {"count": len(rows), "then": float(np.mean([x for x, _ in both])), "after": float(np.mean([x for _, x in both])), "alive": sum((x["luck"] or 1) < 0.05 and x["after"] > 0 for x in rows if x["after"] is not None), "to": str(max(published.series(k).dates[-1] for k in keys[:3]).date())}
    return a


@card("factor", "fl_growth", {"fl_growth": out("Growth", "faGrowth", date=("Date", DATE, "x"), published=("Published", RATIO, "value"), built=("Built here", RATIO, "value"), net=("Built here, after costs", RATIO, "value"))},
      (Opt("since", "From", "all", kind="choice", choices=(("all", "The start"), ("sample", "Its paper's years"), ("year", "Publication"), ("2000", "2000"), ("10", "Ten years ago"))), Opt("risk", "Same swings for each line", False, kind="switch")))
def growth_of(c: Ctx, o: dict) -> Answer:
    """One dollar bought of what the factor buys and one sold of what it sells, put back to a dollar each day."""
    a = Answer()
    r, dates, per, sample, year, is_published = _of(c)
    start = {"all": dates[0], "sample": pd.Timestamp(max(sample[0], 1900), 1, 1), "year": pd.Timestamp(year + 1, 1, 1), "2000": pd.Timestamp(2000, 1, 1), "10": dates[-1] - pd.DateOffset(years=10)}[o["since"]]
    parts = {"published" if is_published else "built": pd.Series(r, dates)[start:]}
    try:
        b = c.built if c.key in library.ALL else None
    except ValueError:
        b = None
    if b is not None:
        parts["built"], parts["net"] = pd.Series(b.side(), b.dates)[start:], pd.Series(b.side(net=True), b.dates)[start:]
    if o["risk"]:
        parts = {k: s * 0.10 / (s.std() * np.sqrt(12 if k == "published" and per == 12 else 252)) for k, s in parts.items()}
    lead = parts.get("published", next(iter(parts.values())))
    grown = {k: (1 + s).cumprod() for k, s in parts.items()}
    if "published" in grown and "built" in grown:  # ours begins at the published line's height, so the two can be compared from there
        first = grown["built"].index[0]
        level = float(grown["published"].asof(first)) if first >= grown["published"].index[0] else 1.0
        for k in ("built", "net"):
            grown[k] = grown[k] * level
    t = pd.concat(grown, axis=1, sort=True)
    if per == 12 and "built" in grown:
        t["published"] = t["published"].interpolate(limit_area="inside")
    at = dated(t.index, 1400)
    a.tables["fl_growth"] = [{"date": str(d.date()), **{k: float(row[k]) if k in row and np.isfinite(row[k]) else None for k in ("published", "built", "net")}} for d, row in zip(t.index[at], t.iloc[at].to_dict("records"), strict=True)]
    f = record.figures(lead.to_numpy(), per if "published" in parts else 252)
    a.detail = {"sample": list(sample) if sample[0] else None, "year": None if c.own_line else year, "from": str(lead.index[0].date()), "to": str(lead.index[-1].date()), "source": c.series.source if is_published else "Built here", "downloaded": c.series.downloaded if is_published else "", **{k: f[k] for k in ("yearly", "sharpe", "fall", "wait", "volatility")}}
    return a


@card("factor", "fl_record", {"fl_record": out("Record by period", "faRecord", period=("Years", TEXT, "group"), yearly=("Average a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), net=("After costs", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), luck=("Chance it is luck", PCT, "value"), years=("Years counted", RATIO, "group"))},
      (Opt("spread", "Cost of a trade", 10.0, 0, 200, 1, unit="bps"),))
def then_and_now(c: Ctx, o: dict) -> Answer:
    """The same record cut at its paper's years, at publication, at 2005 and at ten years ago. Costs are what our own version trades, at the cost given, taken off the published return."""
    a = Answer()
    r, dates, per, sample, year, is_published = _of(c)
    y = dates.year.to_numpy()
    cuts = [("All", np.ones(len(y), bool))]
    if sample[0]:
        cuts += [(f"In its paper's years, {max(sample[0], y[0])} to {sample[1]}", (y >= sample[0]) & (y <= sample[1])), (f"After them, to {year}", (y > sample[1]) & (y <= year))]
    cuts += [*([] if c.own_line else [(f"Since it was published, {year}", y > year)]), ("Since 2005", y >= 2005), ("Last 10 years", y > y[-1] - 10), ("Last 3 years", y > y[-1] - 3)]
    try:
        b = c.built if c.key in library.ALL else None
        traded = float(b.traded[1:, [0, -1]].sum(1).mean() * len(b.starts) / (len(b.dates) / 252)) if b is not None else None
    except ValueError:
        traded = None
    rows = []
    for said, its in cuts:
        f = record.figures(r[its], per)
        if f["yearly"] is None:
            continue
        rows.append({"period": said, **f, "net": f["yearly"] - traded * o["spread"] / 1e4 if traded is not None else None})
    a.tables["fl_record"] = rows
    by = {x["period"].split(",")[0]: x for x in rows}
    now, then = by.get("Since it was published"), by.get("In its paper's years")
    sentence = c.name
    if c.own_line:
        sentence = f"{c.name} made {rows[0]['yearly']:.1%} a year from {dates[0].year}, {'and that could be luck' if (rows[0]['luck'] or 1) > 0.05 else 'more than luck explains'}"
    elif now:
        sure = "and that could be luck" if (now["luck"] or 1) > 0.05 else "more than luck explains"
        sentence = f"{c.name} made {now['yearly']:.1%} a year since it was published" + (f", against {then['yearly']:.1%} in its paper's years" if then else "") + f", {sure}"
    a.detail = {"sentence": sentence, "traded": traded, "published": is_published, "source": c.series.source if is_published else "Built here"}
    return a


@card("factor", "fl_groups", {"fl_groups": out("Return by group", "faGroups", group=("Group", TEXT, "x"), yearly=("Return a year", PCT, "value"), above=("Above all names", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), low=("A bad quarter of its names", PCT, "low"), high=("A good quarter of its names", PCT, "high"), names=("Names", COUNT, "value"))})
def groups(c: Ctx, o: dict) -> Answer:
    """Each group's return a year, and how far apart the names inside it end up over one holding period."""
    a, b = Answer(), c.built
    k = b.recipe.groups
    rows = []
    middle = b.returns.mean(1)
    m = market.market()
    at = b.starts + len(m.dates) - len(b.dates)
    ends = np.r_[at[1:], len(m.dates) - 1]
    made = m.level[ends] / m.level[at] - 1
    g = b.group[: len(at)]
    for i in range(k):
        r = b.returns[:, i]
        inside = made[(g == i) & np.isfinite(made)]
        rows.append({"group": "Sells" if i == 0 else "Buys" if i == k - 1 else str(i + 1), "yearly": float(r.mean() * 252), "above": float((r - middle).mean() * 252), "volatility": float(r.std() * np.sqrt(252)), "sharpe": float(r.mean() / r.std() * np.sqrt(252)), "low": float(np.quantile(inside, 0.25)), "high": float(np.quantile(inside, 0.75)), "names": int((b.group[-1] == i).sum())})
    a.tables["fl_groups"] = rows
    up, luck = record.rising(b.returns)
    f = record.figures(b.side())
    a.detail = {"rises": up, "luck": luck, "gap": f["yearly"], "gap_luck": f["luck"], "from": str(b.dates[0].date()), "to": str(b.dates[-1].date()), "ic": float(np.nanmean(b.ic)), "ic_up": float(np.nanmean(b.ic[np.isfinite(b.ic)] > 0)), "every": b.recipe.every}
    return a


@card("factor", "fl_names", {"fl_names": out("Holdings", "faNames", name=("Name", TEXT, "group"), company=("Company", TEXT, "group"), side=("Side", TEXT, "group"), sector=("Sector", TEXT, "group"), place=("Place", PCT, "value"), weight=("Weight", PCT, "value"), days=("Held for", DAYS, "value"), made=("Since the last change", PCT, "value")), "fl_came": out("Changes at the last rebalance", "faCame", name=("Name", TEXT, "group"), did=("Did", TEXT, "group"), when=("When", DATE, "x"), after=("After", DAYS, "value"))},
      (Opt("count", "Names a side", 25, 5, 500, 5),))
def names(c: Ctx, o: dict) -> Answer:
    """The names on each side since the last change, the strongest first, and how long each has been there without a break."""
    a, b, m = Answer(), c.built, market.market()
    k, g = b.recipe.groups, b.group
    live = len(b.starts)
    now, was = g[live - 1], g[live - 2] if live > 1 else np.full(g.shape[1], -1)
    start = b.starts[-1] + len(m.dates) - len(b.dates)
    place = ranks(b.score[None])[0]
    w = B.weigh(now[None], np.nan_to_num(place, nan=0.5)[None], m.traded[start - 1][None], b.recipe)[0]
    made = m.level[-1] / m.level[start] - 1
    rows, sectors, company = [], [*m.sector_names, ""], market.known_names()
    for side, i in (("Buys", k - 1), ("Sells", 0)):
        its = np.flatnonzero(now == i)
        its = its[np.argsort(-place[its] if i else place[its], kind="stable")][: o["count"]]
        for j in its:
            back = live - 1
            while back > 0 and g[back - 1, j] == i:
                back -= 1
            rows.append({"key": m.names[j], "name": market.label(m.names[j]), "company": company.get(m.names[j], ("",))[0], "side": side, "sector": sectors[m.sectors[j]], "place": float(place[j]), "weight": float(w[j]), "days": int(len(b.dates) - 1 - b.starts[back]), "made": float(made[j])})
    a.tables["fl_names"] = rows
    moved = [{"name": market.label(m.names[j]), "did": f"{'Added to' if new == i else 'Removed from'} what it {side}", "when": str(b.dates[b.starts[-1]].date()), "after": None} for side, i in (("buys", k - 1), ("sells", 0)) for j in np.flatnonzero((now == i) != (was == i)) for new in (now[j],)]
    a.tables["fl_came"] = moved
    size = [int((now == i).sum()) for i in (k - 1, 0)]
    a.detail = {"changed": str(b.dates[b.starts[-1]].date()), "buys": size[0], "sells": size[1], "new": float(np.mean([((now == i) & (was != i)).sum() / max((now == i).sum(), 1) for i in (0, k - 1)])), "made": float(b.side()[b.starts[-1] + 1 :].sum())}
    return a


WAYS = {"groups": (3, 5, 10), "weight": ("equal", "rank", "traded"), "neutral": ("none", "sector", "beta"), "every": ("month", "quarter"), "delay": (1, 5), "most": (0, 500)}
SAID = {"groups": "Number of groups", "weight": "Weights", "neutral": "What is taken out", "every": "How often it changes", "delay": "Days from score to trade", "most": "All names or the 500 that trade most"}


@lru_cache(maxsize=64)
def _ways(version: tuple, key: str, base: tuple) -> list[tuple[dict, dict]]:
    """Every combination of the choices, judged on what each made between changes."""
    m, r0, got = market.market(), Recipe(*base), []
    for often in WAYS["every"]:
        at = B.changes(m.dates, often)
        at = at[at >= 60]
        s = Scores(m, at)
        score = library.ALL[key].make(s, Statements(m, at))
        made, dollars = {d: B.between(m, at, d) for d in WAYS["delay"]}, m.traded[at].astype(float)
        for most, lean in product(WAYS["most"], WAYS["neutral"]):
            ok = B.counted(m, at, replace(r0, most=most))
            place = ranks(B.neutral(np.where(ok & np.isfinite(score), score, np.nan), lean, s))
            live = np.isfinite(place).sum(1) >= 50
            if not live.any():
                continue
            first = int(np.argmax(live))
            per = 252 / float(np.mean(np.diff(at[first:])))
            for delay, k, w in product(WAYS["delay"], WAYS["groups"], WAYS["weight"]):
                gap, traded = B.quick(place[first:], made[delay][first:], dollars[first:], k, w)
                net = gap - traded * r0.cost
                sd = gap.std() * np.sqrt(per)
                got.append(({"groups": k, "weight": w, "neutral": lean, "every": often, "delay": delay, "most": most}, {"yearly": float(gap.mean() * per), "net": float(net.mean() * per), "sharpe": float(gap.mean() * per / sd) if sd > 0 else 0.0}))
    return got


@card("factor", "fl_ways", {"fl_ways": out("Ways to build it", "faWays", way=("Way", TEXT, "group"), yearly=("Return a year", PCT, "value"), net=("After costs", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), mine=("Yours", TEXT, "group")), "fl_choice": out("Effect of each choice", "faChoice", choice=("Choice", TEXT, "group"), best=("Best on average", TEXT, "group"), worst=("Worst on average", TEXT, "group"), apart=("Apart a year", PCT, "value"))},
      (Opt("net", "After costs", True, kind="switch"),))
def ways(c: Ctx, o: dict) -> Answer:
    """The factor built with every mix of these choices: groups, weights, what is taken out, how often, how late, which names. The spread is what the choices alone do to the answer. Each is judged on what it made from one change to the next, so its figure can differ a little from the daily one on other cards."""
    a, b = Answer(), c.built
    base = replace(c.recipe, groups=5, weight="equal", neutral="none", every="month", delay=1, most=0)
    got = _ways(market.version(), c.key, astuple(base))
    what = "net" if o["net"] else "yearly"
    mine = {k: getattr(c.recipe, k) for k in WAYS}
    names_ = {"equal": "equal weights", "rank": "weights by rank", "traded": "weights by dollars traded", "none": "nothing taken out", "sector": "sector taken out", "beta": "beta taken out", "month": "monthly", "quarter": "quarterly"}
    said = lambda d: f"{d['groups']} groups, {names_[d['weight']]}, {names_[d['neutral']]}, {names_[d['every']]}, {d['delay']} day{'s' if d['delay'] > 1 else ''} later, {'500 names' if d['most'] else 'all names'}"
    a.tables["fl_ways"] = sorted(({"way": said(d), **v, "mine": "Yes" if d == mine else ""} for d, v in got), key=lambda x: x[what])
    x = np.array([v[what] for _, v in got])
    rows = []
    for k, choices in WAYS.items():
        means = {q: float(np.mean([v[what] for d, v in got if d[k] == q])) for q in choices if any(d[k] == q for d, _ in got)}
        if len(means) > 1:
            hi, lo = max(means, key=means.get), min(means, key=means.get)
            show = lambda q, k=k: {"most": {0: "All names", 500: "The 500 that trade most"}, "delay": {1: "The next day", 5: "Five days later"}}.get(k, {}).get(q) or names_.get(q, str(q)).capitalize()
            rows.append({"choice": SAID[k], "best": show(hi), "worst": show(lo), "apart": means[hi] - means[lo]})
    a.tables["fl_choice"] = sorted(rows, key=lambda q: -q["apart"])
    f = record.figures(b.side(net=o["net"]))
    at_mine = next((v[what] for d, v in got if d == mine), f["yearly"])
    a.detail = {"count": len(got), "low": float(x.min()), "middle": float(np.median(x)), "high": float(x.max()), "above": float((x > 0).mean()), "mine": at_mine, "chance": (f["high"] - f["low"]) / 2 if f["high"] is not None else None, "choices": float(x.std() * 1.645), "place": float((x < at_mine).mean())}
    return a


def scored(c: Ctx) -> np.ndarray:
    """The scores at each change as they were traded. A built factor keeps only its last ones, so they are made again."""
    b, m = c.built, market.market()
    at = b.starts + len(m.dates) - len(b.dates) - b.recipe.delay
    s = Scores(m, at)
    return B.neutral(np.where(b.group[: len(at)] >= 0, library.ALL[c.key].make(s, Statements(m, at)), np.nan), b.recipe.neutral, s)


def slower(c: Ctx, cost: float) -> list[tuple[str, float, np.ndarray, np.ndarray]]:
    """The page's factor traded less at each change: names kept until they fall well out of their group, or only a part of the way to the new weights. For each: its name, dollars traded a year, and its daily returns before and after `cost` on every dollar traded."""
    b, m, r = c.built, market.market(), c.recipe
    at = b.starts + len(m.dates) - len(b.dates)
    x, level = scored(c), pd.DataFrame(np.asarray(m.level)[at[0] :]).ffill().to_numpy()  # one that stops trading is worth its last price until the next change
    p, traded = ranks(x), m.traded[at - r.delay]
    start, days = at - at[0], len(m.dates) - at[0]

    def weights(stay: float) -> np.ndarray:
        g = np.where(np.isfinite(p), np.minimum((np.nan_to_num(p) * r.groups).astype(int), r.groups - 1), -1)
        for a in range(1, len(g)):  # one that was bought stays while its place is within `stay` groups of the edge
            here = np.isfinite(p[a])
            g[a] = np.where(here & (g[a - 1] == r.groups - 1) & (p[a] * r.groups >= r.groups - 1 - stay), r.groups - 1, np.where(here & (g[a - 1] == 0) & (p[a] * r.groups < 1 + stay), 0, g[a]))
        return B.weigh(g, np.nan_to_num(p, nan=0.5), traded, r, x), g

    def run(want: np.ndarray, part: float) -> tuple[np.ndarray, np.ndarray]:
        """One side: a dollar held, its daily returns, and what it traded on the day after each change."""
        made, turned, have = np.zeros(days), np.zeros(days), None
        for a, s in enumerate(start):
            e = start[a + 1] if a + 1 < len(start) else days - 1
            new = want[a] if have is None else have + part * (want[a] - have)
            if have is not None:
                turned[min(s + 1, days - 1)] += np.abs(new - have).sum()
            its = new > 0
            path = np.nan_to_num(level[s : e + 1, its] / level[s, its], nan=1.0)
            value = path @ new[its]
            made[s + 1 : e + 1] = value[1:] / value[:-1] - 1
            have = np.zeros_like(new)
            have[its] = new[its] * path[-1] / value[-1]
        return made, turned

    out = []
    for said, stay, part in (("Every change in full", 0.0, 1.0), ("Leaves half a group late", 0.5, 1.0), ("Leaves a group late", 1.0, 1.0), ("Half of the way", 0.0, 0.5), ("A third of the way", 0.0, 1 / 3)):
        if stay >= (r.groups - 1) / 2:  # the two ends would meet
            continue
        w, g = weights(stay)
        (up, bought), (down, sold) = (run(np.where(g == i, w, 0.0), part) for i in (r.groups - 1, 0))
        out.append((said, float((bought + sold).sum() / (days / 252)), up - down, up - down - (bought + sold) * cost))
    return out


@card("factor", "fl_fading", {"fl_fading": out("Decay", "faFading", days=("Days later", DAYS, "x"), ic=("Rank agreement", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), made=("Return a year if held so long", PCT, "value"))})
def fading(c: Ctx, o: dict) -> Answer:
    """Agreement between the score and the return over the following days, for longer and longer spans. Spans that overlap are allowed for in the bands."""
    a, b, m = Answer(), c.built, market.market()
    at = b.starts + len(m.dates) - len(b.dates)
    p = ranks(scored(c))
    rows = []
    step = float(np.median(np.diff(at)))
    for n in (1, 5, 10, 21, 42, 63, 126, 189, 252):
        ok = at + n < len(m.dates)
        made = m.level[at[ok] + n] / m.level[at[ok]] - 1
        ic = B._ic(p[ok], made)
        ic = ic[np.isfinite(ic)]
        if len(ic) < 24:
            continue
        se = record.error(ic, max(int(np.ceil(n / step)), 1))
        k = b.recipe.groups
        g = b.group[: len(at)][ok]
        gap = [np.nanmean(np.where(g[i] == k - 1, made[i], np.nan)) - np.nanmean(np.where(g[i] == 0, made[i], np.nan)) for i in range(len(made))]
        rows.append({"days": n, "ic": float(ic.mean()), "low": float(ic.mean() - 1.645 * se), "high": float(ic.mean() + 1.645 * se), "made": float(np.nanmean(gap) * 252 / n)})
    a.tables["fl_fading"] = rows
    # how strong it still is some days on: agreement with the days between two marks alone, made alike for their number
    marks, still = (0, 5, 10, 21, 42, 63, 126, 189, 252), []
    for lo, hi in pairwise(marks):
        ok = at + hi < len(m.dates)
        ic = B._ic(p[ok], m.level[at[ok] + hi] / m.level[at[ok] + lo] - 1)
        ic = ic[np.isfinite(ic)] / np.sqrt(hi - lo)
        if len(ic) >= 24:
            still.append(((lo + hi) / 2, float(ic.mean()), record.error(ic, max(int(np.ceil((hi - lo) / step)), 1))))
    half = None
    if still and abs(still[0][1]) > 1.645 * still[0][2]:  # only what began above luck can fade
        first = still[0][1]
        for (d0, v0, _), (d1, v1, _) in pairwise(still):
            if v1 / first <= 0.5:
                half = float(np.interp(0.5, [v1 / first, v0 / first], [d1, d0]))
                break
    best = max(rows, key=lambda q: abs(q["ic"]) / max((q["high"] - q["low"]), 1e-9)) if rows else None
    a.detail = {"best": best["days"] if best else None, "first": rows[0]["ic"] if rows else None, "half": half, "begins": bool(still and abs(still[0][1]) > 1.645 * still[0][2]), "sure": any(q["low"] > 0 or q["high"] < 0 for q in rows), "every": b.recipe.every, "sign": "with" if rows and rows[-1]["ic"] > 0 else "against"}
    return a


@card("factor", "fl_trading", {"fl_trading": out("Return after costs", "faTrading", cost=("Cost of a trade", RATIO, "x"), yearly=("Return a year", PCT, "value"), sharpe=("Sharpe", RATIO, "value")), "fl_less": out("Rebalancing less often", "faLess", way=("Way", TEXT, "group"), traded=("Traded a year", PCT, "value"), gross=("Before costs", PCT, "value"), net=("After costs", PCT, "value"), sharpe=("Sharpe after costs", RATIO, "value")), "fl_band": out("Trading less each time", "faLess", way=("Way", TEXT, "group"), traded=("Traded a year", PCT, "value"), gross=("Before costs", PCT, "value"), net=("After costs", PCT, "value"), sharpe=("Sharpe after costs", RATIO, "value"))},
      (Opt("cost", "Cost of a trade", 10.0, 0, 200, 1, unit="bps"),))
def trading(c: Ctx, o: dict) -> Answer:
    """Return after costs as a trade costs more, and what changing less often, leaving a group later than entering it, or going only part of the way saves. A trade's cost is taken off every dollar bought and sold on both sides."""
    a, b = Answer(), c.built
    gross = b.side()
    zero = replace(b.recipe, cost=0.0)
    year = len(b.dates) / 252
    traded = float(b.traded[1:, [0, -1]].sum() / year)
    free = float(gross.mean() * 252)
    rows = []
    for bps in (0, 2, 5, 10, 15, 20, 30, 40, 50):
        x = _costed(b, bps / 1e4)
        rows.append({"cost": bps, "yearly": float(x.mean() * 252), "sharpe": float(x.mean() / x.std() * np.sqrt(252))})
    a.tables["fl_trading"] = rows
    less = []
    for said, r in (("Every week", replace(zero, every="week")), ("Every month", replace(zero, every="month")), ("Every quarter", replace(zero, every="quarter"))):
        try:
            q = B.one(c.key, r)
        except ValueError:
            continue
        less.append((said, q))
    for said, q in less:
        x = _costed(q, o["cost"] / 1e4)
        g = q.side()
        a.tables.setdefault("fl_less", []).append({"way": said, "traded": float(q.traded[1:, [0, -1]].sum() / (len(q.dates) / 252)), "gross": float(g.mean() * 252), "net": float(x.mean() * 252), "sharpe": float(x.mean() / x.std() * np.sqrt(252))})
    for said, turned, g, x in slower(c, o["cost"] / 1e4):
        a.tables.setdefault("fl_band", []).append({"way": said, "traded": turned, "gross": float(g.mean() * 252), "net": float(x.mean() * 252), "sharpe": float(x.mean() / x.std() * np.sqrt(252))})
    a.detail = {"traded": traded, "nothing": free / traded * 1e4 if free > 0 and traded > 0 else None, "gross": free, "net": float(_costed(b, o["cost"] / 1e4).mean() * 252), "cost": o["cost"], "best": max(a.tables.get("fl_less", []), key=lambda q: q["net"], default={}).get("way")}
    return a


def _costed(b: Built, cost: float) -> np.ndarray:
    return replace(b, recipe=replace(b.recipe, cost=cost)).side(net=True)


@card("factor", "fl_where", {"fl_where": out("Where it works", "faWhere", part=("Part", TEXT, "group"), kind=("By", TEXT, "group"), yearly=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), sharpe=("Sharpe", RATIO, "value"), names=("Names", COUNT, "group"))},
      (Opt("by", "By", "sector", kind="choice", choices=(("sector", "Sector"), ("size", "Dollars traded"), ("market", "Rising and falling markets"), ("years", "Years"))),))
def where(c: Ctx, o: dict) -> Answer:
    """The factor made only of the names of one part, or its own days split by the market."""
    a, rows = Answer(), []
    if c.key not in c.usable and o["by"] in ("sector", "size"):  # a published record has no names to split
        o["by"] = "years"
    m = market.market() if o["by"] in ("sector", "size") else None

    def row(part: str, r: np.ndarray, n: int | None = None) -> None:
        f = record.figures(r)
        if f["yearly"] is not None:
            rows.append({"part": part, "kind": o["by"], "yearly": f["yearly"], "low": f["low"], "high": f["high"], "sharpe": f["sharpe"], "names": n})

    if o["by"] == "sector":
        for s in m.sector_names:
            try:
                b = B.one(c.key, replace(c.recipe, sector=s, groups=3, neutral="none"))
            except (ValueError, KeyError):
                continue
            row(s, b.side(), int((b.group[-1] >= 0).sum()))
        if not rows:
            raise ValueError("No sector has enough names")
    elif o["by"] == "size":
        b0 = c.built
        at = b0.starts + len(m.dates) - len(b0.dates) - c.recipe.delay
        s = Scores(m, at)
        score, size = library.ALL[c.key].make(s, Statements(m, at)), ranks(np.where(b0.group[: len(at)] >= 0, m.traded[at], np.nan))
        for said, lo, hi in (("Trade least", 0, 1 / 3), ("Middle", 1 / 3, 2 / 3), ("Trade most", 2 / 3, 1.01)):
            try:
                b = B.grouped(np.where((size >= lo) & (size < hi), score, np.nan), m, at, replace(c.recipe, groups=3, most=0), s)
            except ValueError:
                continue
            row(said, b.side(), int((b.group[-1] >= 0).sum()))
    elif o["by"] == "market":
        r, dates, per, *_ = _of(c)
        mk, column = (published.table("india"), "MF") if c.indian else (published.table("french"), "Mkt-RF")
        if mk is None:
            raise ValueError(f"The market's record is not on this computer. {published.HOW}")
        x = record.monthly(r, dates) if per == 252 else pd.Series(r, dates)
        k = record.monthly(mk[column].dropna().to_numpy(), mk[column].dropna().index)
        t = pd.concat([x.rename("x"), k.rename("m")], axis=1, sort=True).dropna()
        for said, its in (("Market down more than 3% in the month", t.m < -0.03), ("Down a little", (t.m >= -0.03) & (t.m < 0)), ("Up a little", (t.m >= 0) & (t.m < 0.03)), ("Up more than 3%", t.m >= 0.03)):
            y = t.x[its].to_numpy()
            if len(y) > 12:
                se = record.error(y, 0)
                rows.append({"part": said, "kind": "market", "yearly": float(y.mean() * 12), "low": float((y.mean() - 1.645 * se) * 12), "high": float((y.mean() + 1.645 * se) * 12), "sharpe": float(y.mean() / y.std() * np.sqrt(12)), "names": None})
    else:
        r, dates, per, *_ = _of(c)
        for ten in range(dates[0].year // 10 * 10, dates[-1].year + 1, 10):
            its = (dates.year >= ten) & (dates.year < ten + 10)
            f = record.figures(r[its], per)
            if f["yearly"] is not None:
                rows.append({"part": f"{ten}s", "kind": "years", "yearly": f["yearly"], "low": f["low"], "high": f["high"], "sharpe": f["sharpe"], "names": None})
    a.tables["fl_where"] = rows
    best = max(rows, key=lambda x: x["yearly"])
    a.detail = {"by": o["by"], "best": best["part"], "best_made": best["yearly"], "up": sum(x["yearly"] > 0 for x in rows), "of": len(rows)}
    return a


@card("factor", "fl_sides", {"fl_sides": out("Long side and short side", "faSides", date=("Date", DATE, "x"), long=("What it buys", RATIO, "value"), short=("What it sells", RATIO, "value"))})
def sides(c: Ctx, o: dict) -> Answer:
    """What it buys against the average name, and the average name against what it sells. Only the first is open to somebody who does not sell short."""
    a, b = Answer(), c.built
    long, short = b.side("long"), b.side("short")
    at = dated(b.dates, 1200)
    u, v = np.cumprod(1 + long), np.cumprod(1 + short)
    a.tables["fl_sides"] = [{"date": str(b.dates[i].date()), "long": float(u[i]), "short": float(v[i])} for i in at]
    x, y = record.figures(long), record.figures(short)
    a.detail = {"long": x["yearly"], "short": y["yearly"], "long_luck": x["luck"], "short_luck": y["luck"]}
    return a


MODELS = {"ff3": ("Fama and French, 3", ("french:Mkt-RF", "french:SMB", "french:HML")), "ff5": ("Fama and French, 5", ("french:Mkt-RF", "french:SMB", "french:HML", "french:RMW", "french:CMA")), "ff6": ("Fama and French, 5, and momentum", ("french:Mkt-RF", "french:SMB", "french:HML", "french:RMW", "french:CMA", "french:Mom")), "q5": ("q-factors", ("french:Mkt-RF", "q5:R_ME", "q5:R_IA", "q5:R_ROE", "q5:R_EG")), "market": ("Market only", ("french:Mkt-RF",))}
INDIA = ("The four Indian factors", ("india:MF", "india:SMB", "india:HML", "india:WML"))


@card("factor", "fl_adds", {"fl_adds": out("Alpha and exposures", "faAdds", driver=("Factor", TEXT, "group"), beta=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), made=("Return a year from it", PCT, "value"))},
      (Opt("model", "Against", "ff6", kind="choice", choices=tuple((k, n) for k, (n, _) in MODELS.items())), Opt("since", "Since", "all", kind="choice", choices=(("all", "The start"), ("year", "Publication"), ("2000", "2000")))))
def adds(c: Ctx, o: dict) -> Answer:
    """A regression of its monthly returns on the others'. What is left is what it brings that they do not, and the best mix with and without it says whether that is worth having."""
    a = Answer()
    r, dates, per, _, year, _ = _of(c)
    said, model = INDIA if c.indian else MODELS[o["model"]]
    keys = [k for k in model if k != (c.key if c.key not in library.ALL else c.series.key if library.ALL[c.key].twin[0] and published.twin(c.key) else "")]
    if any(published.table(k.split(":")[0]) is None for k in keys):
        raise ValueError(f"The factor files are not on this computer. {published.HOW}")
    y = record.monthly(r, dates) if per == 252 else pd.Series(r, dates)
    xs = {published.series(k).name: record.monthly(published.series(k).r, published.series(k).dates) for k in keys}
    t = pd.concat([y.rename("y"), pd.DataFrame(xs)], axis=1, sort=True).dropna()
    t = t[t.index.year > year] if o["since"] == "year" else t["2000":] if o["since"] == "2000" else t
    if len(t) < 36 or not keys:
        raise ValueError("Fewer than three years in common")
    import statsmodels.api as sm

    fit = sm.OLS(t["y"], sm.add_constant(t.drop(columns="y"))).fit(cov_type="HAC", cov_kwds={"maxlags": 6})
    rows = [{"driver": n, "beta": float(fit.params[n]), "low": float(fit.params[n] - 1.645 * fit.bse[n]), "high": float(fit.params[n] + 1.645 * fit.bse[n]), "made": float(fit.params[n] * t[n].mean() * 12)} for n in t.columns[1:]]
    a.tables["fl_adds"] = rows
    left, se = float(fit.params["const"] * 12), float(fit.bse["const"] * 12)

    def best(x: np.ndarray) -> float:  # the highest Sharpe ratio a mix of them had
        mean = x.mean(0)
        return float(np.sqrt(max(mean @ np.linalg.pinv(np.cov(x.T).reshape(len(mean), -1)) @ mean, 0) * 12))

    grs = None
    try:
        b = c.built if c.key in library.ALL and not c.indian else None
    except ValueError:
        b = None
    if b is not None and (cash := published.table("french")) is not None:
        q = pd.DataFrame({i: record.monthly(b.returns[:, i], b.dates) for i in range(b.recipe.groups)}).sub(record.monthly(cash["RF"].dropna().to_numpy(), cash["RF"].dropna().index), axis=0)
        j = q.join(pd.DataFrame(xs), how="inner").dropna()
        if len(j) > 60:
            grs = {**unexplained(j[list(range(b.recipe.groups))].to_numpy(), j[list(xs)].to_numpy()), "groups": b.recipe.groups}
    without, with_ = best(t.drop(columns="y").to_numpy()), best(t.to_numpy())
    a.detail = {"left": left, "low": left - 1.645 * se, "high": left + 1.645 * se, "total": float(t["y"].mean() * 12), "explained": float(fit.rsquared), "luck": float(fit.pvalues["const"]), "without": without, "with": with_, "months": len(t), "from": str(t.index[0].date()), "to": str(t.index[-1].date()), "model": said, "grs": grs}
    return a


def unexplained(y: np.ndarray, x: np.ndarray) -> dict[str, float]:
    """Whether what the factors `x` leave of every column of `y` could all be nothing at once (Gibbons, Ross and Shanken 1989)."""
    from scipy.stats import f as F

    t, n, k = len(y), y.shape[1], x.shape[1]
    z = np.column_stack([np.ones(t), x])
    coef = np.linalg.lstsq(z, y, rcond=None)[0]
    e = y - z @ coef
    mean, cov = x.mean(0), np.cov(x.T, ddof=0).reshape(k, k)
    stat = (t - n - k) / n * float(coef[0] @ np.linalg.solve(e.T @ e / t, coef[0])) / (1 + float(mean @ np.linalg.solve(cov, mean)))
    return {"stat": stat, "luck": float(F.sf(stat, n, t - n - k))}


@card("factor", "fl_twin", {"fl_twin": out("Built here against published", "faTwin", date=("Month", DATE, "x"), ours=("Built here", PCT, "value"), theirs=("Published", PCT, "value")), "fl_twin_line": out("Year by year", "faTwinYears", year=("Year", TEXT, "x"), ours=("Built here", PCT, "value"), theirs=("Published", PCT, "value")), "fl_twin_why": out("What brings it closer", "faTwinWhy", way=("Changed", TEXT, "group"), together=("Move together", RATIO, "value"))})
def twin(c: Ctx, o: dict) -> Answer:
    """Monthly returns of the two in the months both have. They use other names, weights and dates, so they should move together without being equal."""
    a, b = Answer(), c.built
    s = published.twin(c.key)
    if s is None:
        raise ValueError("Nobody publishes this one, or the factor files are not on this computer")
    x, y = record.monthly(b.side(), b.dates), record.monthly(s.r, s.dates) if s.per_year == 252 else pd.Series(s.r, s.dates)
    if c.key in ("down_beta",):  # they publish it the other way round
        y = -y
    t = pd.concat([x.rename("ours"), y.rename("theirs")], axis=1, sort=True).dropna().iloc[1:]
    if len(t) < 24:
        raise ValueError("Fewer than two years in common")
    a.tables["fl_twin"] = [{"date": str(d.date()), "ours": float(u), "theirs": float(v)} for d, u, v in t.itertuples()]
    y_ = t.groupby(t.index.year).apply(lambda q: (1 + q).prod() - 1)
    a.tables["fl_twin_line"] = [{"year": str(i), "ours": float(u), "theirs": float(v)} for i, u, v in y_.itertuples()]
    close = float(t.corr().iloc[0, 1])
    if close < 0.9:  # which of our choices keeps it away
        r0 = c.recipe
        a.tables["fl_twin_why"] = [{"way": "As it is", "together": close}]
        for said, r in (("Weights by dollars traded", replace(r0, weight="traded")), ("Edges set by the half that trades most", replace(r0, breaks="large")), ("The 500 that trade most", replace(r0, most=500)), ("Three groups", replace(r0, groups=3)), ("Ten groups", replace(r0, groups=10)), ("Weights by dollars traded, edges by the half that trades most", replace(r0, weight="traded", breaks="large"))):
            if r == r0:
                continue
            try:
                q = B.one(c.key, r)
            except ValueError:
                continue
            u = record.monthly(q.side(), q.dates).reindex(t.index)
            a.tables["fl_twin_why"].append({"way": said, "together": float(u.corr(t.theirs))})
        a.tables["fl_twin_why"].sort(key=lambda x: -x["together"])
    a.detail = {"together": close, "close": close >= 0.9, "ours": float(t.ours.mean() * 12), "theirs": float(t.theirs.mean() * 12), "months": len(t), "name": s.name, "source": s.source, "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


@lru_cache(maxsize=4)
def _months(version: tuple, where: str) -> pd.DataFrame:
    parts = {}
    for k in published.factors(where):
        s = published.series(k)
        parts[k] = record.monthly(s.r, s.dates) if s.per_year == 252 else pd.Series(s.r, s.dates)
    return pd.concat(parts, axis=1, sort=True)


@card("factor", "fl_alike", {"fl_alike": out("Most similar factors", "faAlike", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), together=("Move together", RATIO, "value"), yearly=("Return a year", PCT, "value"), months=("Months", COUNT, "group")), "fl_themes": out("Correlation with each theme", "faThemes", theme=("Theme", TEXT, "group"), together=("Move together", RATIO, "value"))},
      (Opt("since", "Since", 1990, 1930, 2020, 1), Opt("count", "Shown", 12, 5, 40, 1)))
def alike(c: Ctx, o: dict) -> Answer:
    """Correlation of monthly returns with every published factor. Above 0.7 two factors are nearly the same bet."""
    a = Answer()
    r, dates, per, *_ = _of(c)
    y = record.monthly(r, dates) if per == 252 else pd.Series(r, dates)
    own = c.key if c.key not in library.ALL else (published.twin(c.key).key if published.twin(c.key) else "")
    t = _months(tuple(sorted((k, v.get("downloaded", "")) for k, v in published.log().items())), "india" if c.indian else "usa")
    if t.empty:
        raise ValueError(f"The factor files are not on this computer. {published.HOW}")
    t = t[t.index.year >= o["since"]]
    y = y.reindex(t.index)
    rows = []
    for k in t.columns:
        q = t[k].to_numpy()
        ok = np.isfinite(q) & np.isfinite(y.to_numpy())
        if k == own or ok.sum() < 36:
            continue
        s = published.series(k)
        rows.append({"key": k, "name": s.name, "theme": s.theme, "together": float(np.corrcoef(q[ok], y.to_numpy()[ok])[0, 1]), "yearly": float(q[ok].mean() * 12), "months": int(ok.sum())})
    rows.sort(key=lambda x: -abs(x["together"]))
    a.tables["fl_alike"] = rows[: o["count"]]
    by = pd.DataFrame(rows).groupby("theme")["together"].mean().sort_values()
    a.tables["fl_themes"] = [{"theme": k, "together": float(v)} for k, v in by.items()]
    a.detail = {"copies": sum(abs(x["together"]) > 0.7 for x in rows), "of": len(rows), "closest": rows[0]["name"] if rows else None, "closest_by": rows[0]["together"] if rows else None}
    return a
