"""Hidden factors: what moves these names that nobody named?"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from ..core import hidden as H
from ..core import mine, others, record
from .base import (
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
    market,
    out,
    published,
)

INPUTS["hidden"] = (
    inp("Names", "who", "Names", "traded", kind="choice", choices=(("traded", "Those that trade most"), ("sector", "One sector"), ("list", "My list"), ("portfolio", "A saved portfolio"), ("assets", "Funds, rates, currencies, commodities and crypto"))),
    inp("Names", "many", "How many", 150, 20, 600, 10, needs=("who", "traded")), inp("Names", "of", "Sector", "", kind="text", needs=("who", "sector")),
    inp("Names", "list", "Tickers", "", kind="text", needs=("who", "list")), inp("Names", "portfolio_id", "Portfolio", "", kind="text", needs=("who", "portfolio")),
    inp("Factors", "days", "Days", 504, 120, 2520, 21, unit="days"), inp("Factors", "count", "Factors used", 0, 0, 30, 1, help="0 for the number that stands above noise"),
    inp("Estimate", "how", "Estimate", "plain", kind="choice", choices=(("plain", "Plain"), ("shrunk", "Shrunk"), ("robust", "Wild days pulled in"), ("recent", "Recent days first"))), inp("Estimate", "half", "A day counts half after", 126, 10, 1260, 1, unit="days", needs=("how", "recent")),
    inp("Estimate", "scale", "Each name", "correlation", kind="choice", choices=(("correlation", "At the same swings"), ("covariance", "At its own swings"))), inp("Estimate", "step", "Returns", "day", kind="choice", choices=(("day", "By day"), ("week", "By week"), ("hour", "By hour, two years at most"))),
)
NAMED = {"french:Mkt-RF": "the market", "french:SMB": "small companies", "french:HML": "value", "french:RMW": "profitability", "french:CMA": "low investment", "french:Mom": "momentum"}


def headline(c: Ctx, d: dict) -> str:
    s, w = d.get("fh_strength"), d.get("fh_what") or {}
    if not s:
        return ""
    said = f"{s['fair']} factors stand above noise among {s['names']} names, where the textbook line would say {s['textbook']}"
    return said + (f". The first is {w['first']} and holds {w['first_share']:.0%} of all moves" if w.get("first") else "")


def place(c: Ctx):
    """Where the names come from: the shares, or the other kinds of assets."""
    return others.table() if c.p["who"] == "assets" else market.market()


def picked(c: Ctx) -> np.ndarray:
    """The names the page is about, as places in the market."""
    if c.p["who"] == "assets":
        return np.arange(len(others.table().names))
    m = market.market()
    p, last = c.p, np.nan_to_num(m.traded[-1])
    if p["who"] == "sector":
        want = p["of"] or (m.sector_names[0] if m.sector_names else "")
        if want not in m.sector_names:
            raise ValueError(f"Choose a sector: {', '.join(m.sector_names)}")
        its = np.flatnonzero(m.sectors == m.sector_names.index(want))
        return its[np.argsort(-last[its])][:600]
    if p["who"] in ("list", "portfolio"):
        if p["who"] == "portfolio":
            from app.services.portfolio_v2.core import panel

            if not p["portfolio_id"]:
                raise ValueError("Choose a portfolio in the settings")
            words = list(panel.book(p["portfolio_id"]).refs)
        else:
            words = [w for w in p["list"].replace(",", " ").upper().split() if w]
        its = [m.at[w.replace(".", "_").replace("-", "_")] for w in words if w.replace(".", "_").replace("-", "_") in m.at]
        if len(its) < 8:
            raise ValueError(f"Needs eight shares with prices here; {len(its)} of {len(words)} have them")
        return np.array(sorted(set(its)))
    return np.argsort(-last)[: int(p["many"])]


def est(c: Ctx) -> tuple:
    return c.p["how"], c.p["scale"], int(c.p["half"])


def weeks(r: np.ndarray, step: str) -> np.ndarray:
    """Returns over five days at a time, counted back from the last."""
    if step in ("day", "hour"):
        return r
    r = r[len(r) % 5 :]
    return np.prod(1 + r.reshape(-1, 5, *r.shape[1:]), axis=1) - 1


@lru_cache(maxsize=2)
def _hours(path: str, stamp: int, end: str) -> pd.DataFrame:
    t = pd.read_parquet(path).set_index("date").sort_index()
    return (t[: f"{end} 23:59"] if end else t).ffill(limit=2).pct_change(fill_method=None)


def hours() -> pd.DataFrame:
    """Returns by the hour. The first of a day holds the night before it."""
    path = published.FILES / "hours.parquet"
    if not path.exists():
        raise ValueError("Prices by the hour are not on this computer. Run scripts/company_files.py hours to download them")
    return _hours(str(path), path.stat().st_mtime_ns, market.view().end)


def _by_hour(m, names: np.ndarray, days: int) -> tuple[np.ndarray, np.ndarray]:
    """The returns of the hours of the last days, and of which names."""
    t = hours()
    t = t[t.index.normalize() >= t.index.normalize().unique()[-min(days, t.index.normalize().nunique() - 1)]]
    its = np.array([j for j in names if m.names[j] in t.columns and t[m.names[j]].notna().mean() >= 0.98], int)
    if len(its) < 8:
        raise ValueError("Fewer than eight of these names have prices by the hour here")
    return np.nan_to_num(t[[m.names[j] for j in its]].to_numpy(float)), its


@lru_cache(maxsize=16)
def _model(version: tuple, assets: bool, names: tuple, days: int, est_: tuple, step: str) -> tuple[np.ndarray, np.ndarray, H.Model, H.Counts]:
    m = others.table() if assets else market.market()
    r, who = _by_hour(m, np.array(names), days) if step == "hour" else H.whole(m, np.array(names), days)
    r = weeks(r, step)
    if r.shape[1] < 8 or r.shape[0] < 60:
        raise ValueError("Needs eight names with sixty returns each")
    found = H.fit(r, *est_)
    year = int(np.flatnonzero(m.dates.year == m.dates[-1].year)[0])  # the same names at the turn of the year hold each factor's side still
    old = np.nan_to_num(np.asarray(m.r)[max(year - days, 0) : year][:, who]).astype(float)
    if len(old) > 100 and step != "hour":
        found = H.steady(found, H.fit(weeks(old, step), *est_))
    return r, who, found, H.count(found)


def model(c: Ctx) -> tuple[np.ndarray, np.ndarray, H.Model, H.Counts, int]:
    r, who, m, n = _model(market.version(), c.p["who"] == "assets", tuple(picked(c).tolist()), int(c.p["days"]), est(c), c.p["step"])
    k = int(c.p["count"]) or max(n.fair, 1)
    return r, who, m, n, min(k, r.shape[1] - 1, r.shape[0] - 2)


def dates_of(c: Ctx, rows: int) -> pd.DatetimeIndex:
    """The last day of each return the factors were found from."""
    if c.p["step"] == "hour":
        return hours().index[-rows:]
    return place(c).dates[:: -5 if c.p["step"] == "week" else -1][:rows][::-1]


def label(names: np.ndarray, m) -> list[str]:
    return [market.label(m.names[j]) for j in names]


def keep(c: Ctx, i: int, name: str) -> dict[str, str]:
    """Keep the page's factor `i` by name."""
    if c.p["who"] == "assets":
        raise ValueError("Only factors found among shares can be kept, since the other labs trade shares")
    _, who, m, *_ = model(c)
    if i >= m.vector.shape[1]:
        raise ValueError(f"There are only {m.vector.shape[1]} factors")
    return mine.keep(name, [market.market().names[j] for j in who], m.vector[:, i], int(c.p["days"]), est(c))


@card("hidden", "fh_strength", {"fh_strength": out("Strength of each factor", "faStrength", factor=("Factor", COUNT, "x"), value=("Strength", RATIO, "value"), share=("Of all moves", PCT, "value"), total=("In all", PCT, "value"), fair=("Noise, fair line", RATIO, "was"), textbook=("Noise, textbook line", RATIO, "was"))},
      (Opt("shown", "Factors shown", 20, 5, 60, 5),))
def strength(c: Ctx, o: dict) -> Answer:
    """How many names' worth of movement each factor holds. Above the fair line it is stronger than noise with the same calm and wild days; the textbook line takes every day as equally wild and counts too many."""
    a = Answer()
    r, _, m, n, k = model(c)
    share = m.value / m.value.sum()
    a.tables["fh_strength"] = [{"factor": i + 1, "value": float(m.value[i]), "share": float(share[i]), "total": float(share[: i + 1].sum()), "fair": n.line, "textbook": n.book} for i in range(min(int(o["shown"]), len(m.value)))]
    a.detail = {"fair": n.fair, "textbook": n.textbook, "bai_ng": n.bai_ng, "ratio": n.ratio, "onatski": n.onatski, "used": k, "names": r.shape[1], "days": r.shape[0], "line": n.line, "book": n.book, "held": float(share[:k].sum())}
    return a


def known(dates: pd.DatetimeIndex, step: str = "day") -> dict[str, np.ndarray]:
    """Factors with names on the same days, where the files reach them."""
    if step == "hour" or (t := published.table("french")) is None:  # nobody publishes them by the hour
        return {}
    got = {k: weeks(t[k.split(":")[1]].reindex(dates).to_numpy(float), step) for k in NAMED if k.split(":")[1] in t}
    return {k: v for k, v in got.items() if np.isfinite(v).sum() > 100}


@card("hidden", "fh_what", {"fh_what": out("What each one is", "faWhat", factor=("Factor", COUNT, "x"), name=("Name", TEXT, "group"), share=("Of all moves", PCT, "value"), up=("On one side", TEXT, "group"), down=("On the other", TEXT, "group"), like=("Moves most like", TEXT, "group"), alike=("How alike", RATIO, "value"), named=("Named ones explain", PCT, "value"), stays=("Comes back", PCT, "value")),
                            "fh_sectors": out("By sector", "faSectors", factor=("Factor", COUNT, "x"), sector=("Sector", TEXT, "group"), load=("Average link", RATIO, "value"))},
      (Opt("shown", "Factors shown", 8, 2, 30, 1),))
def what(c: Ctx, o: dict) -> Answer:
    """The strongest names on both sides of each factor, the sectors that part most, and the published factor it follows closest. The names offered are made from these. How often it comes back is the share of redrawn histories that hold a factor with nearly the same names."""
    a = Answer()
    mk = place(c)
    r, who, m, _, k = model(c)
    n = min(max(k, 1), int(o["shown"]))
    names, sectors = np.array(label(who, mk)), mk.sectors[who]
    loads, moves = m.loads, m.moves
    have, back = known(mk.dates[-int(c.p["days"]) :], c.p["step"]), H.repeated(r, m, n, est=est(c))
    rows = []
    for i in range(n):
        v = loads[:, i]
        order = np.argsort(-v)
        by = {s: float(v[sectors == j].mean()) for j, s in enumerate(mk.sector_names) if (sectors == j).sum() >= 3}
        a.tables.setdefault("fh_sectors", []).extend({"factor": i + 1, "sector": s, "load": x} for s, x in by.items())
        best, alike, explained = None, 0.0, None
        if have:
            y = np.column_stack(list(have.values()))
            ok = np.isfinite(y).all(1)
            links = [float(np.corrcoef(moves[ok, i], y[ok, j])[0, 1]) for j in range(y.shape[1])]
            j = int(np.argmax(np.abs(links)))
            best, alike = list(NAMED.values())[[*NAMED].index(list(have)[j])], links[j]
            z = np.column_stack([np.ones(ok.sum()), y[ok]])
            left = moves[ok, i] - z @ np.linalg.lstsq(z, moves[ok, i], rcond=None)[0]
            explained = float(1 - left.var() / moves[ok, i].var())
        one_way = (v > 0).mean() > 0.9
        if one_way:
            name = "The market"
        elif len(by) >= 2 and max(by.values()) - min(by.values()) > 0.15:
            name = f"{max(by, key=by.get)} against {min(by, key=by.get)}"
        elif best and abs(alike) > 0.4:
            name = best[0].upper() + best[1:]
        else:
            name = f"{names[order[0]]} and {names[order[1]]} against {names[order[-1]]}"
        if any(x["name"] == name for x in rows):  # two factors part the same sectors: their names tell them apart
            name = f"{names[order[0]]} and {names[order[1]]} against {names[order[-1]]} and {names[order[-2]]}"
        rows.append({"factor": i + 1, "name": name, "share": float(m.value[i] / m.value.sum()), "up": ", ".join(names[order[:5]]), "down": "" if one_way else ", ".join(names[order[::-1][:5]]), "like": (("" if alike > 0 else "The opposite of ") + best) if best and abs(alike) > 0.25 else "Nothing named" if have else "Not known by the hour", "alike": abs(alike) if best else None, "named": explained, "stays": float(back[i])})
    a.tables["fh_what"] = rows
    a.detail = {"first": rows[0]["name"][0].lower() + rows[0]["name"][1:] if rows else None, "first_share": rows[0]["share"] if rows else None, "firm": sum(x["stays"] >= 0.8 for x in rows), "of": n}
    return a


@card("hidden", "fh_map", {"fh_map": out("Names on two factors", "faNamesMap", name=("Name", TEXT, "group"), sector=("Sector", TEXT, "group"), x=("Across", RATIO, "x"), y=("Up", RATIO, "value"), explained=("Explained", PCT, "value"))},
      (Opt("across", "Across", 2, 1, 30, 1), Opt("up", "Up", 3, 1, 30, 1)))
def name_map(c: Ctx, o: dict) -> Answer:
    """Each name's link with two of the factors. Names that sit together move together beyond what the other factors explain."""
    a = Answer()
    mk = place(c)
    _, who, m, _, k = model(c)
    i, j = min(int(o["across"]), len(m.value)) - 1, min(int(o["up"]), len(m.value)) - 1
    held = (m.loads[:, :k] ** 2).sum(1)
    kinds = [*mk.sector_names, "Other"]
    a.tables["fh_map"] = [{"name": n, "sector": kinds[s], "x": float(u), "y": float(v), "explained": float(e)} for n, s, u, v, e in zip(label(who, mk), mk.sectors[who], m.loads[:, i], m.loads[:, j], held, strict=True)]
    a.detail = {"across": i + 1, "up": j + 1}
    return a


@lru_cache(maxsize=8)
def _few(version: tuple, assets: bool, names: tuple, days: int, years: int, est_: tuple) -> list[dict]:
    m = others.table() if assets else market.market()
    r, _ = H.whole(m, np.array(names), min(days + years * 252, len(m.dates)))
    t, n = r.shape
    if t < days + 252:
        raise ValueError("Needs a year of days beyond those the factors are found on")
    most = [k for k in (1, 3, 5, 10, 17, 25, 40) if k < min(n - 1, days // 3)]
    lines: dict[str, list] = {str(k): [] for k in most} | {"all": [], "equal": []}
    for at in range(days, t - 20, 63):
        past, ahead = r[at - days : at], r[at : at + 63]
        m_ = H.fit(past, *est_)
        for k in most:
            lines[str(k)].append(ahead @ H.least_risk(past, k, m_))
        lines["all"].append(ahead @ H.least_risk(past, None))
        lines["equal"].append(ahead.mean(1))
    rows = []
    for k, parts in lines.items():
        x = np.concatenate(parts)
        rows.append({"used": k, "volatility": float(x.std() * np.sqrt(252)), "yearly": float(x.mean() * 252), "sharpe": float(x.mean() / x.std() * np.sqrt(252)), "days": len(x)})
    return rows


@card("hidden", "fh_few", {"fh_few": out("The price of using few", "faFew", used=("Factors used", TEXT, "x"), volatility=("Volatility, unseen days", PCT, "value"), yearly=("Return a year", PCT, "value"), sharpe=("Sharpe", RATIO, "value"))}, (Opt("years", "Years tested", 5, 1, 20, 1, unit="years"),))
def few(c: Ctx, o: dict) -> Answer:
    """The mix of these names with the least risk, worked out from so many factors on the days before each quarter and held through it. If a few were enough, using more would not lower what it swings."""
    a = Answer()
    rows = _few(market.version(), c.p["who"] == "assets", tuple(picked(c).tolist()), int(c.p["days"]), int(o["years"]), est(c))
    a.tables["fh_few"] = rows
    best = min((x for x in rows if x["used"] not in ("equal",)), key=lambda x: x["volatility"])
    five = next((x for x in rows if x["used"] == "5"), None)
    a.detail = {"best": best["used"], "best_volatility": best["volatility"], "five": five and five["volatility"], "days": rows[0]["days"], "equal": rows[-1]["volatility"]}
    return a


@card("hidden", "fh_grip", {"fh_grip": out("How much they rule, through time", "faGrip", date=("Date", DATE, "x"), first=("The first", PCT, "value"), used=("All that are used", PCT, "value"), turned=("Turned from a year before", PCT, "value"))}, (Opt("window", "Days in each", 252, 63, 756, 21, unit="days"),))
def grip(c: Ctx, o: dict) -> Answer:
    """The share of all moves held by the first factor and by those used, over the days before each month, and how far the factors have turned from those of a year before. A description: tests find that it does not call falls."""
    a = Answer()
    mk = place(c)
    *_, k = model(c)
    w = int(o["window"])
    r, _ = H.whole(mk, picked(c), min(len(mk.dates), 2520 + w))
    dates = mk.dates[-len(r) :]
    rows, kept = [], []
    for at in range(w, len(r) + 1, 21):
        m = H.fit(r[at - w : at], *est(c))
        v = m.vector[:, :k]
        rows.append({"date": str(dates[at - 1].date()), "first": float(m.value[0] / r.shape[1]), "used": float(m.value[:k].sum() / r.shape[1]), "turned": H.angle(kept[-12], v) if len(kept) >= 12 else None})
        kept.append(v)
    a.tables["fh_grip"] = rows
    first, turned = np.array([x["first"] for x in rows]), [x for x in rows if x["turned"] is not None]
    a.detail = {"now": rows[-1]["first"], "usual": float(np.median(first)), "share": float((first[:-1] < first[-1]).mean()) if len(first) > 1 else None, "break": max(turned, key=lambda x: x["turned"])["date"] if turned else None, "names": r.shape[1]}
    return a


@card("hidden", "fh_left", {"fh_left": out("Stretched names", "faStretched", name=("Name", TEXT, "group"), sector=("Sector", TEXT, "group"), score=("Distance", RATIO, "value"), side=("Against its factors", TEXT, "group"), half=("Days to half way", DAYS, "value"), gap=("Back to its middle", PCT, "value"), after=("Half way, after costs", PCT, "value"), explained=("Explained", PCT, "value"))},
      (Opt("fit", "Days", 60, 30, 252, 5, unit="days"), Opt("cost", "Cost of a trade", 5.0, 0, 100, 1, unit="bps"), Opt("least", "Distance of at least", 1.25, 0, 4, 0.25)))
def left(c: Ctx, o: dict) -> Answer:
    """What each name did beyond its factors, added up over the last days, as a distance from its own middle in its own usual swings. Some have moved for good reason and will not come back. After Avellaneda and Lee (2010)."""
    a = Answer()
    mk = place(c)
    _, who, m, _, k = model(c)
    r = np.nan_to_num(np.asarray(mk.r)[-int(c.p["days"]) :][:, who]).astype(float)
    v = m.vector[:, :k] / np.where(m.swing > 1e-9, m.swing, np.inf)[:, None]
    n = min(int(o["fit"]), len(r))
    s = H.stretch(r[-n:], r[-n:] @ (v / np.abs(v).sum(0)))
    kinds, names = [*mk.sector_names, ""], label(who, mk)
    rows = []
    for j in np.argsort(-np.abs(np.nan_to_num(s.score))):
        if not np.isfinite(s.score[j]) or abs(s.score[j]) < o["least"]:
            continue
        rows.append({"name": names[j], "sector": kinds[mk.sectors[who[j]]], "score": float(s.score[j]), "side": "Cheap" if s.score[j] < 0 else "Dear", "half": float(s.half[j]), "gap": float(s.gap[j]), "after": float(abs(s.gap[j]) / 2 - 2 * o["cost"] / 1e4), "explained": float(s.explained[j])})
    if not rows:
        raise ValueError("No name is this far from its factors now")
    a.tables["fh_left"] = rows
    a.detail = {"cheap": sum(x["score"] < 0 for x in rows), "dear": sum(x["score"] > 0 for x in rows), "of": len(who), "factors": k, "expected": float(2 * 0.1056 * len(who)) if o["least"] == 1.25 else None}
    return a


@lru_cache(maxsize=8)
def _trade(version: tuple, assets: bool, names: tuple, k: int, years: int, cost: float, enter: float) -> tuple[pd.DatetimeIndex, H.Traded]:
    m = others.table() if assets else market.market()
    r, _ = H.whole(m, np.array(names), min(len(m.dates), years * 252 + 252))
    t = H.trade(r, min(k, r.shape[1] // 3), 252, cost=cost, enter=enter)
    return m.dates[-len(r) :][t.at], t


@card("hidden", "fh_traded", {"fh_traded": out("Trading them all", "faTraded", date=("Date", DATE, "x"), net=("After costs", RATIO, "value"), gross=("Before costs", RATIO, "value")), "fh_traded_years": out("By year", "faTradedYears", year=("Year", TEXT, "x"), net=("After costs", PCT, "value"), gross=("Before costs", PCT, "value"))},
      (Opt("years", "Years", 5, 1, 20, 1, unit="years"), Opt("cost", "Cost of a trade", 5.0, 0, 100, 1, unit="bps"), Opt("enter", "Enter at a distance of", 1.25, 0.5, 4, 0.25)))
def traded(c: Ctx, o: dict) -> Answer:
    """Every stretched name bought or sold against its factors, a close after the signal, left half way back, one dollar of positions in all. Each month's factors come only from the year before it. The names are those that trade most today, which flatters the past. The best known version made a Sharpe ratio of 1.44 after costs from 1997 to 2007, most of it before 2003."""
    a = Answer()
    *_, k = model(c)
    dates, t = _trade(market.version(), c.p["who"] == "assets", tuple(picked(c).tolist()), k, int(o["years"]), o["cost"] / 1e4, o["enter"])
    at = dated(dates, 1000)
    net, gross = np.cumprod(1 + t.returns), np.cumprod(1 + t.gross)
    a.tables["fh_traded"] = [{"date": str(dates[i].date()), "net": float(net[i]), "gross": float(gross[i])} for i in at]
    s = pd.DataFrame({"net": t.returns, "gross": t.gross}, index=dates)
    a.tables["fh_traded_years"] = [{"year": str(y), "net": float(g["net"].add(1).prod() - 1), "gross": float(g["gross"].add(1).prod() - 1)} for y, g in s.groupby(s.index.year)]
    f, before = record.figures(t.returns), record.figures(t.gross)
    a.detail = {"yearly": f["yearly"], "sharpe": f["sharpe"], "sharpe_low": f["sharpe_low"], "sharpe_high": f["sharpe_high"], "fall": f["fall"], "luck": f["luck"], "before": before["sharpe"], "held": float(t.held.mean()), "factors": k, "from": str(dates[0].date()), "to": str(dates[-1].date())}
    return a


@card("hidden", "fh_pairs", {"fh_pairs": out("Still move together", "faLeftPairs", pair=("Pair", TEXT, "group"), sector=("Sector", TEXT, "group"), link=("What is left moves together", RATIO, "value"), plain=("Before", RATIO, "was"), began=("Since", TEXT, "group"), chance=("Chance it is luck", PCT, "value"))}, (Opt("shown", "Pairs", 12, 5, 50, 1),))
def pairs(c: Ctx, o: dict) -> Answer:
    """Pairs whose returns stay linked once every factor used is taken out: something else they share. The chance counts every pair looked at. Since is the day the link changed the most, where that is more than chance."""
    from scipy import stats

    a = Answer()
    mk = place(c)
    _, who, m, _, k = model(c)
    e = m.left(k)
    x, y = np.corrcoef(e.T), np.corrcoef(m.x.T)
    i, j = np.triu_indices(len(x), 1)
    order = np.argsort(-np.abs(x[i, j]))[: int(o["shown"])]
    names, kinds = label(who, mk), [*mk.sector_names, ""]
    t, many = len(e), len(i)
    dates = dates_of(c, t)

    def since(z: np.ndarray) -> str:
        at, real = H.began(z)
        return f"{dates[at]:%-d %b %Y}" if real and z[at:].mean() > z[:at].mean() else "All along"

    said = lambda u, v: kinds[mk.sectors[who[u]]] if mk.sectors[who[u]] == mk.sectors[who[v]] else f"{kinds[mk.sectors[who[u]]]} and {kinds[mk.sectors[who[v]]]}"
    a.tables["fh_pairs"] = [{"pair": f"{names[u]} and {names[v]}", "sector": said(u, v), "link": float(x[u, v]), "plain": float(y[u, v]), "began": since(e[:, u] * e[:, v]), "chance": float(min(1.0, many * 2 * stats.norm.sf(abs(np.arctanh(np.clip(x[u, v], -0.9999, 0.9999))) * np.sqrt(max(t - k - 3, 1)))))} for u, v in ((i[q], j[q]) for q in order)]
    a.detail = {"left": float(np.abs(x[i, j]).mean()), "was": float(np.abs(y[i, j]).mean()), "factors": k}
    return a



