"""Hidden factors, further: every name's loads, turned loads, factors followed through time, before and after a change, sectors first, factors that also earn, one stretched name, groups left over, and which named factors they hold."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from ..core import hidden as H
from ..core import others, record, statements
from ..core import risk_model as R
from .base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    market,
    out,
)
from .unnamed import NAMED, dates_of, est, known, label, model, picked, place


@card("hidden", "fh_loads", {"fh_loads": out("Every name", "faLoads", name=("Name", TEXT, "group"), sector=("Sector", TEXT, "group"), factor=("Factor", COUNT, "x"), load=("Link", RATIO, "value"))},
      (Opt("turn", "Turned", "none", kind="choice", choices=(("none", "As found"), ("varimax", "Easier to read"), ("promax", "And let lean on each other"))), Opt("shown", "Factors shown", 7, 2, 30, 1)))
def loads(c: Ctx, o: dict) -> Answer:
    """How much each name moves with each factor, by sector. Each factor keeps its side up from one day to the next. Turned factors rest on fewer names each (varimax, promax). They hold the same moves together and are another picture of the same thing, so none of them is a finding by itself."""
    a, mk = Answer(), place(c)
    _, who, m, _, k = model(c)
    n = min(max(k, 2), int(o["shown"]))
    x = m.loads[:, :n] if o["turn"] == "none" else H.turned(m.loads[:, :max(k, 2)], o["turn"])[:, :n]
    names, kinds = label(who, mk), [*mk.sector_names, "Other"]
    order = sorted(range(len(who)), key=lambda j: (kinds[mk.sectors[who[j]]], names[j]))
    a.tables["fh_loads"] = [{"name": names[j], "sector": kinds[mk.sectors[who[j]]], "factor": i + 1, "load": float(x[j, i])} for j in order for i in range(n)]
    few = lambda y: float((np.abs(y) > 0.5).sum(1).mean())
    a.detail = {"turn": o["turn"], "factors": n, "few": few(x), "plain": few(m.loads[:, :n]), "held": float((x**2).sum(1).mean())}
    return a


def _long(c: Ctx, years: int) -> tuple[np.ndarray, pd.DatetimeIndex]:
    """The page's names over a longer past; one that was not there yet did not move."""
    mk = place(c)
    _, who, *_ = model(c)
    n = min(len(mk.dates), years * 252 + int(c.p["days"]))
    return np.nan_to_num(np.asarray(mk.r)[-n:][:, who]).astype(float), mk.dates[-n:]


@card("hidden", "fh_lines", {"fh_lines": out("The same factors through time", "faTracedLines", date=("Date", DATE, "x")), "fh_since": out("How long each has been there", "faFoundSince", factor=("Factor", COUNT, "x"), since=("Found since", DATE, "value"), alike=("Alike from month to month", RATIO, "value"), now=("Of all moves", PCT, "value"), usual=("Usually", PCT, "was"))}, (Opt("years", "Years", 8, 2, 20, 1, unit="years"), Opt("shown", "Factors", 5, 2, 10, 1)))
def lines_(c: Ctx, o: dict) -> Answer:
    """Factors are found again each month and matched one by one to the month after, back from today's, so each line is one factor. A line stops where nothing like it can be found before."""
    a = Answer()
    r, dates = _long(c, int(o["years"]))
    _, _, m, _, k = model(c)
    k = min(max(k, 2), int(o["shown"]))
    t = H.trace(r, k, min(int(c.p["days"]), 504), est=est(c), start=m.vector[:, :k])
    n = r.shape[1]
    a.tables["fh_lines"] = [{"date": str(dates[e].date()), **{f"f{i + 1}": float(v) / n if np.isfinite(v) else None for i, v in enumerate(row)}} for e, row in zip(t.at, t.value, strict=True)]
    for i in range(k):
        ok = np.isfinite(t.value[:, i])
        first = int(np.flatnonzero(~ok)[-1]) + 1 if (~ok).any() else 0
        whole = first == 0
        a.tables.setdefault("fh_since", []).append({"factor": i + 1, "since": str(dates[t.at[min(first, len(ok) - 1)]].date()), "whole": whole, "alike": float(np.nanmean(t.alike[:, i])) if ok.any() else None, "now": float(m.value[i] / n), "usual": float(np.nanmean(t.value[:, i]) / n) if ok.any() else None})
    a.detail = {"whole": sum(x["whole"] for x in a.tables["fh_since"]), "of": k, "from": str(dates[t.at[0]].date())}
    return a


@card("hidden", "fh_change", {"fh_change": out("Before and after it changed most", "faChange", factor=("Factor", TEXT, "group"), before=("Of all moves before", PCT, "was"), after=("After", PCT, "value"), same=("Same factor", RATIO, "value"))}, (Opt("window", "Days on each side", 252, 63, 756, 21, unit="days"), Opt("years", "Years looked at", 8, 2, 20, 1, unit="years")))
def change(c: Ctx, o: dict) -> Answer:
    """The day on which the factors of the days before and of the days after differ the most, and what differs. The names are the same on both sides. How much two halves of one calm stretch differ by chance is drawn from mixed-up days, and allows for picking the largest of many days."""
    a = Answer()
    r, dates = _long(c, int(o["years"]))
    w = int(o["window"])
    _, _, _, _, k = model(c)
    k = min(max(k, 2), 8)
    if len(r) < 2 * w + 21:
        raise ValueError("Needs more days than two such windows hold")
    ends = np.arange(w, len(r) - w + 1, 21)
    fits = {}

    def at(s: int) -> np.ndarray:
        if s not in fits:
            fits[s] = H.fit(r[s : s + w], *est(c))
        return fits[s]

    far = np.array([H.angle(at(e - w).vector[:, :k], at(e).vector[:, :k]) for e in ends])
    e = int(ends[int(np.argmax(far))])
    old, new = at(e - w), at(e)
    both, rng = r[e - w : e + w], np.random.default_rng(3)
    chance = []
    for _ in range(30):
        mixed = both[rng.permutation(2 * w)]
        chance.append(H.angle(H.fit(mixed[:w], *est(c)).vector[:, :k], H.fit(mixed[w:], *est(c)).vector[:, :k]))
    from scipy import stats

    line = float(np.mean(chance) + stats.norm.ppf(1 - 0.05 * w / len(r)) * np.std(chance))
    col, link = H.paired(new.vector[:, : k + 5], old.vector[:, :k])
    n = r.shape[1]
    a.tables["fh_change"] = [{"factor": f"Factor {i + 1}", "before": float(old.value[i] / n), "after": float(new.value[col[i]] / n), "same": float(abs(link[i]))} for i in range(k)]
    a.detail = {"date": str(dates[e].date()), "turned": float(far.max()), "chance": line, "real": bool(far.max() > line), "before": float(old.value[:k].sum() / n), "after": float(new.value[:k].sum() / n), "lost": int((np.abs(link) < 0.6).sum()), "of": k}
    return a


@card("hidden", "fh_sector_first", {"fh_sector_first": out("Sectors first", "faSectorFirst", sector=("Sector", TEXT, "group"), names=("Names", COUNT, "group"), own=("Its own factor holds", PCT, "value"), plain=("Seen by the plain factors", PCT, "was"), first=("Seen with sectors first", PCT, "value"))})
def sector_first(c: Ctx, o: dict) -> Answer:
    """One factor inside each sector first, then factors across the sectors through those (Avellaneda 2019). What the market leaves of each sector's own factor is compared with as many plain ones: a small sector's can be lost among those of large ones."""
    a, mk = Answer(), place(c)
    _, who, m, _, k = model(c)
    group = mk.sectors[who]
    many = [g for g in np.unique(group) if g >= 0 and (group == g).sum() >= 3]
    if len(many) < 2:
        raise ValueError("Needs two sectors with three names each")
    tall, own = H.by_group(m, group, k)
    market_ = m.moves[:, 0]

    def held(f: np.ndarray, moves: np.ndarray) -> float:
        z = np.column_stack([np.ones(len(f)), market_])
        y = f - z @ np.linalg.lstsq(z, f, rcond=None)[0]
        x = moves - z @ np.linalg.lstsq(z, moves, rcond=None)[0]
        return float(1 - (y - x @ np.linalg.lstsq(x, y, rcond=None)[0]).var() / y.var())

    ahead = m.x @ tall.vector
    for g in many:
        its = np.flatnonzero(group == g)
        f = m.x[:, its] @ own[int(g)]
        a.tables.setdefault("fh_sector_first", []).append({"sector": mk.sector_names[g], "names": len(its), "own": float(f.var() / len(its)), "plain": held(f, m.moves[:, 1:k] if k > 1 else np.zeros((len(f), 1))), "first": held(f, ahead)})
    rows = a.tables["fh_sector_first"]
    rows.sort(key=lambda x: x["plain"])
    a.detail = {"lost": rows[0]["sector"], "lost_plain": rows[0]["plain"], "lost_first": rows[0]["first"], "better": sum(x["first"] > x["plain"] for x in rows), "of": len(rows), "factors": k}
    return a


@lru_cache(maxsize=2)
def _priced(version: tuple, k: int, reward: float) -> tuple[dict[str, np.ndarray], pd.DatetimeIndex]:
    o = R.model(R.Spec())
    m, at = o.m, o.at
    start = at + 1  # exposures of a close, traded at the next one
    level = pd.DataFrame(np.asarray(m.level)).ffill(limit=30).to_numpy()
    w, x, days = [], [], []
    for a in range(len(at) - 1):
        ok = o.ok[a] & np.isfinite(level[start[a]]) & np.isfinite(level[start[a + 1]])
        z = np.column_stack([np.ones(ok.sum()), o.x[a][ok]]).astype(float)
        r = np.clip(level[start[a + 1]][ok] / level[start[a]][ok] - 1, -0.9, 3)
        w.append(z.T @ z / len(z))
        x.append(z.T @ r / len(z))
        days.append(m.dates[start[a + 1]])
    begin = max(60, len(x) // 3)
    if len(x) < begin + 36:
        raise ValueError("Needs eight years of months: five to learn from and three it has not seen")
    return {n: v[begin:] for n, v in H.priced(np.array(w), np.array(x), k, begin, reward=reward).items()}, pd.DatetimeIndex(days[begin:])


KINDS = {"slopes": "Plain slopes, one for each figure", "pca": "The strongest mixes of them", "reward": "Those that also earn", "ipca": "Loads tied to company figures"}


@card("hidden", "fh_priced", {"fh_priced": out("Factors that also earn", "faPriced", way=("Kind", TEXT, "group"), sharpe=("Sharpe, unseen months", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), yearly=("Return a year at 10% swings", PCT, "value"), ahead=("Beats plain slopes, chance it is luck", PCT, "value"), kept=("Kept", BOOL, "group")), "fh_priced_line": out("Growth on unseen months", "faPricedLine", date=("Date", DATE, "x"), slopes=("Plain slopes", RATIO, "value"), pca=("Strongest mixes", RATIO, "value"), reward=("Those that also earn", RATIO, "value"), ipca=("Tied to figures", RATIO, "value"))}, (Opt("factors", "Factors", 5, 2, 10, 1), Opt("reward", "Weight on what they earn", 10.0, 0, 100, 1)))
def priced(c: Ctx, o: dict) -> Answer:
    """Strong factors need not pay. Two kinds also look at the average return: those that are found from moves and averages together (Lettau and Pelger 2020), and loads that follow from each name's figures (Kelly, Pruitt and Su 2019). Each is the best mix of its factors from the months before, over all shares here and before costs. One is kept only where it beats plain monthly slopes on months it had not seen by more than luck."""
    a = Answer()
    got, dates = _priced(market.version(), int(o["factors"]), float(o["reward"]))
    base = got["slopes"]
    for k, said in KINDS.items():
        f = record.figures(got[k], 12)
        d = got[k] - base
        luck = None
        if k != "slopes":
            from scipy import stats

            luck = float(stats.norm.sf(d.mean() / max(record.error(d, 3), 1e-12)))
        a.tables.setdefault("fh_priced", []).append({"way": said, "sharpe": f["sharpe"], "low": f["sharpe_low"], "high": f["sharpe_high"], "yearly": f["yearly"], "ahead": luck, "kept": k == "slopes" or luck < 0.05})
    line = {k: np.cumprod(1 + v) for k, v in got.items()}
    a.tables["fh_priced_line"] = [{"date": str(d.date()), **{k: float(v[i]) for k, v in line.items()}} for i, d in enumerate(dates)]
    kept = [x["way"] for x in a.tables["fh_priced"][1:] if x["kept"]]
    a.detail = {"kept": kept, "best": max(a.tables["fh_priced"], key=lambda x: x["sharpe"])["way"], "from": str(dates[0].date()), "to": str(dates[-1].date()), "months": len(dates)}
    return a


@card("hidden", "fh_one", {"fh_one": out("One stretched name", "faOne", date=("Date", DATE, "x"), score=("Distance", RATIO, "value")), "fh_one_trades": out("Its past trades", "faOneTrades", entered=("Entered", DATE, "x"), side=("Side", TEXT, "group"), left=("Left", DATE, "group"), days=("Held", DAYS, "value"), made=("After costs", PCT, "value"), how=("Ended", TEXT, "group"))},
      (Opt("name", "Name", "", kind="text"), Opt("years", "Years", 3, 1, 10, 1, unit="years"), Opt("enter", "Enter at a distance of", 1.25, 0.5, 4, 0.25), Opt("leave", "Leave at", 0.5, 0, 2, 0.25), Opt("stop", "Give up at", 4.0, 1.5, 10, 0.25), Opt("most", "Days held at most", 60, 5, 252, 5, unit="days"), Opt("cost", "Cost of a trade", 5.0, 0, 100, 1, unit="bps")))
def one(c: Ctx, o: dict) -> Answer:
    """How far one name stood from what its factors explain, each day by the 60 days before it, and what a dollar in it against its factors made, with the cost of both: in a close after the signal, out half way back, given up at the stop or when it takes too long. What happened on its largest day of late says whether news moved it, in which case it may simply be right to have moved."""
    a, mk = Answer(), place(c)
    _, who, m, _, k = model(c)
    names = label(who, mk)
    r, dates = _long(c, int(o["years"]))
    window, fit = min(int(c.p["days"]), 252), 60
    if not o["name"]:
        v = m.vector[:, :k] / np.where(m.swing > 1e-9, m.swing, np.inf)[:, None]
        s = H.stretch(r[-fit:], r[-fit:] @ (v / np.abs(v).sum(0))).score
        j = int(np.nanargmax(np.abs(s)))
    elif (want := o["name"].strip().upper().replace(".", "-").replace("_", "-")) in names:
        j = names.index(want)
    else:
        raise ValueError(f"{o['name']} is not among the names of this page")
    score, left, hedge = (np.full(len(r), np.nan) for _ in range(3))
    v = None
    for d in range(max(window, len(r) - int(o["years"]) * 252), len(r)):
        if v is None or d % 21 == 0:
            f_ = H.fit(r[d - window + 1 : d + 1], *est(c))
            v = f_.vector[:, :k] / np.where(f_.swing > 1e-9, f_.swing, np.inf)[:, None]
            v = v / np.abs(v).sum(0)
        f = r[d - fit + 1 : d + 1] @ v
        s = H.stretch(r[d - fit + 1 : d + 1, [j]], f)
        score[d] = alone(r[d - fit + 1 : d + 1, j], f)
        if d + 2 < len(r):
            hedge[d] = np.abs(v @ s.beta[:, 0]).sum()
            left[d] = float(r[d + 2, j] - r[d + 2] @ v @ s.beta[:, 0])  # what a dollar in it against its factors makes a day after it is traded
    trades, side, came = [], 0, 0
    made = paid = 0.0
    for d in range(len(r) - 2):
        if not np.isfinite(score[d]):
            continue
        if side:
            made_now = side * left[d]
            why = "Came back" if side * score[d] > -o["leave"] else "Given up" if side * score[d] < -o["stop"] else "Took too long" if d - came >= o["most"] else ""
            if why:
                trades.append({"entered": str(dates[came].date()), "side": "Bought" if side > 0 else "Sold", "left": str(dates[d].date()), "days": d - came, "made": made - paid, "how": why})
                side = 0
            else:
                made += made_now
        elif o["enter"] < abs(score[d]) < o["stop"]:
            side, came = -int(np.sign(score[d])), d
            made, paid = side * left[d], 2 * o["cost"] / 1e4 * (1 + hedge[d])
    a.tables["fh_one"] = [{"date": str(dates[d].date()), "score": float(score[d])} for d in np.flatnonzero(np.isfinite(score))]
    a.tables["fh_one_trades"] = trades[::-1]
    y = np.array([t["made"] for t in trades])
    a.detail = {"name": names[j], "now": float(score[-1]) if np.isfinite(score[-1]) else None, "in": bool(side), "trades": len(trades), "back": sum(t["how"] == "Came back" for t in trades), "average": float(y.mean()) if len(y) else None, "won": float((y > 0).mean()) if len(y) else None, "enter": o["enter"], "leave": o["leave"], "stop": o["stop"], "news": news(mk, int(who[j]), r[:, j], r @ v, dates) if mk is not None and c.p["who"] != "assets" else None}
    return a


def alone(y: np.ndarray, f: np.ndarray) -> float:
    """The distance of one name, without the average distance that is taken off when many are looked at together."""
    z = np.column_stack([np.ones(len(f)), f])
    x = np.cumsum(y - z @ np.linalg.lstsq(z, y, rcond=None)[0])
    was, now = x[:-1], x[1:]
    var = was.var()
    pull = ((was - was.mean()) * (now - now.mean())).mean() / var if var > 0 else np.nan
    if not 0 < pull < 1:
        return np.nan
    a = now.mean() - pull * was.mean()
    usual = np.sqrt((now - a - pull * was).var() / (1 - pull**2))
    return float((x[-1] - a / (1 - pull)) / usual)


def news(m, j: int, y: np.ndarray, f: np.ndarray, dates: pd.DatetimeIndex) -> dict:
    """Its largest day beyond its factors in the last 60, how much was traded then, and whether figures came out around it."""
    z = np.column_stack([np.ones(252), f[-252:]])
    e = y[-252:] - z @ np.linalg.lstsq(z, y[-252:], rcond=None)[0]
    d = int(np.argmax(np.abs(e[-60:]))) + 192
    day = dates[-252:][d]
    at = int(m.dates.get_loc(day))
    money = np.asarray(m.dollars)[max(at - 63, 0) : at, j]
    busy = float(m.dollars[at, j] / np.nanmedian(money)) if np.isfinite(money).any() else None
    filed = None
    if statements.source() == "filed":
        t = statements.table()
        near = (t.loc[t["ticker"] == m.names[j], "known"] - day).dt.days
        near = near[near.abs() <= 5]
        filed = bool(len(near))
    size = float(abs(e[d]) / e.std())
    return {"date": str(day.date()), "moved": float(e[d]), "size": size, "busy": busy, "filed": filed, "likely": bool(size > 4 and ((busy or 0) > 2 or filed))}


@card("hidden", "fh_groups", {"fh_groups": out("Groups that still move together", "faKnots", names=("Names", TEXT, "group"), count=("How many", COUNT, "value"), link=("Average link", RATIO, "value"), since=("Since", TEXT, "group"))}, (Opt("least", "Link of at least", 0.3, 0.1, 0.9, 0.05),))
def groups(c: Ctx, o: dict) -> Answer:
    """Three names or more that move together once every factor used is taken out: a factor too small for the count to see. Every name in a group is linked to the others by at least so much on average."""
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform

    a, mk = Answer(), place(c)
    _, who, m, _, k = model(c)
    e = m.left(k)
    x = np.corrcoef(e.T)
    gap = np.clip(1 - x, 0, 2)
    np.fill_diagonal(gap, 0)
    cut = fcluster(linkage(squareform((gap + gap.T) / 2, checks=False), "average"), 1 - o["least"], "distance")
    names, dates = np.array(label(who, mk)), dates_of(c, len(e))
    for g in np.unique(cut):
        its = np.flatnonzero(cut == g)
        if len(its) >= 3:
            z = e[:, its]
            both = (z.sum(1) ** 2 - (z**2).sum(1)) / (len(its) * (len(its) - 1))
            at, real = H.began(both)
            up = real and both[at:].mean() > both[:at].mean()
            a.tables.setdefault("fh_groups", []).append({"names": ", ".join(names[its]), "count": len(its), "link": float(x[np.ix_(its, its)][np.triu_indices(len(its), 1)].mean()), "since": f"{dates[at]:%-d %b %Y}" if up else "All along"})
    if "fh_groups" not in a.tables:
        raise ValueError("No three names are linked this much once the factors are out")
    a.tables["fh_groups"].sort(key=lambda q: -q["count"] * q["link"])
    a.detail = {"groups": len(a.tables["fh_groups"]), "names": sum(q["count"] for q in a.tables["fh_groups"]), "of": len(who), "factors": k}
    return a


@card("hidden", "fh_named", {"fh_named": out("Named factors in the hidden ones", "faNamed", name=("Factor", TEXT, "group"), held=("Held by those used", PCT, "value"), chance=("As many of pure noise", PCT, "was"), best=("Most by", TEXT, "group"))})
def named(c: Ctx, o: dict) -> Answer:
    """How much of each published factor's moves the hidden ones used explain, once the number of them is allowed for. What is missing is a factor these names do not show."""
    a, mk = Answer(), place(c)
    _, _, m, _, k = model(c)
    have = known(mk.dates[-int(c.p["days"]) :], c.p["step"])
    if not have:
        raise ValueError("Named factors are published by day, so they cannot be set beside hours" if c.p["step"] == "hour" else "The published factors do not reach these days, or their files are not on this computer")
    for key, y in have.items():
        y = y[-len(m.x) :]
        ok = np.isfinite(y)
        z = np.column_stack([np.ones(ok.sum()), m.moves[ok, :k]])
        left = y[ok] - z @ np.linalg.lstsq(z, y[ok], rcond=None)[0]
        n = ok.sum()
        share = 1 - left.var() / y[ok].var()
        links = [abs(np.corrcoef(m.moves[ok, i], y[ok])[0, 1]) for i in range(k)]
        a.tables.setdefault("fh_named", []).append({"name": NAMED[key][0].upper() + NAMED[key][1:], "held": float(max(1 - (1 - share) * (n - 1) / (n - k - 1), 0)), "chance": float(k / (n - 1)), "best": f"Factor {int(np.argmax(links)) + 1}"})
    rows = a.tables["fh_named"]
    rows.sort(key=lambda x: -x["held"])
    a.detail = {"most": rows[0]["name"], "most_held": rows[0]["held"], "least": rows[-1]["name"], "least_held": rows[-1]["held"], "factors": k}
    return a


@card("hidden", "fh_kinds", {"fh_kinds": out("What is looked at", "faKinds", kind=("Kind", TEXT, "group"), names=("Held here", TEXT, "group"), count=("How many", COUNT, "value"))})
def kinds(c: Ctx, o: dict) -> Answer:
    """What the factors were found among, by kind, and what was asked for and is in no file here. A future marked raw joins its contracts as they come, so its jumps at each change are not returns."""
    a, mk = Answer(), place(c)
    _, who, *_ = model(c)
    names, all_ = np.array(label(who, mk)), [*mk.sector_names, "Other"]
    group = mk.sectors[who]
    a.tables["fh_kinds"] = [{"kind": all_[g], "names": ", ".join(names[group == g][:40]), "count": int((group == g).sum())} for g in np.unique(group)]
    a.detail = {"missing": list(others.table().missing) if c.p["who"] == "assets" else [], "raw": list(others.table().raw) if c.p["who"] == "assets" else [], "asked": len(picked(c)), "used": len(who), "days": len(model(c)[0])}
    return a
