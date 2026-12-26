"""Overview: which factors are working now, and is that unusual?"""

from __future__ import annotations

import numpy as np
import pandas as pd
from numba import prange

from app.services.shared.cores import every_core

from ..core import record
from ..core.market import FILES
from .base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    INPUTS,
    PCT,
    RATIO,
    RECIPE,
    TEXT,
    YEAR_,
    Answer,
    Ctx,
    Opt,
    card,
    library,
    market,
    out,
    published,
)

INPUTS["now"] = RECIPE
SPANS = (("own", "My dates"), ("1", "Day"), ("5", "Week"), ("21", "Month"), ("63", "3 months"), ("ytd", "This year"), ("252", "Year"), ("756", "3 years"))
SIDES = Opt("side", "Show", "both", kind="choice", choices=(("both", "Bought less sold"), ("long", "What it buys"), ("short", "What it sells")))


def headline(c: Ctx, d: dict) -> str:
    r = d.get("f_ranked") or {}
    if not r.get("best"):
        return ""
    odd = r.get("oddest")
    return f"{r['best']} led over the last {r['said']}, {r['best_made']:+.1%}; {r['worst']} trailed, {r['worst_made']:+.1%}" + (f". {odd['name']} is having its {odd['said']} since {odd['from']}" if odd else "")


def own_dates(o: dict) -> tuple[pd.Timestamp, pd.Timestamp]:
    try:
        a, b = pd.Timestamp(o["start"]), pd.Timestamp(o["end"]) if o["end"] else pd.Timestamp.max
    except ValueError as e:
        raise ValueError("Write dates as 2020-02-19") from e
    if pd.isna(a) or a >= b:
        raise ValueError("Give a first day, and a last one after it")
    return a, b


def span_days(dates: pd.DatetimeIndex, span: str) -> int:
    return int((dates.year == dates[-1].year).sum()) if span == "ytd" else int(span)


def nth(n: int) -> str:
    return "" if n == 1 else f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')} "


def told(p: record.Place, days: int) -> str:
    """Its place in words, when it is far out."""
    low = p.worse < p.better
    n = min(p.worse, p.better) // max(days, 1) + 1  # windows overlap: a rank among those that do not
    of = p.of / max(days, 1)
    if of < 20 or n > max(of * 0.03, 1):
        return ""
    return f"{nth(n)}{'worst' if low else 'best'}"


@card("now", "f_ranked", {"f_ranked": out("Factor returns", "faRanked", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), made=("Return", PCT, "value"), share=("Better than", PCT, "value"), z=("Standard score", RATIO, "value"), swing=("Usual size", PCT, "value"), said=("Place", TEXT, "group"), since=("Last this far", DATE, "x"), yearly=("A year, all along", PCT, "value"), published=("A year, published", PCT, "value"), pinned=("Pinned", BOOL, "group"))},
      (Opt("span", "Over", "21", kind="choice", choices=SPANS), SIDES, Opt("against", "Compared with", "all", kind="choice", choices=(("all", "All its past"), ("year", "The past year"))), Opt("where", "Country", "usa", kind="choice", choices=(("usa", "United States"), ("india", "India"))), Opt("start", "From", "", kind="text", needs=("span", "own")), Opt("end", "To", "", kind="text", needs=("span", "own")), Opt("pin", "Pinned", "", kind="text")))
def ranked(c: Ctx, o: dict) -> Answer:
    """Each factor's return over the span, and where that stands among every earlier span of the same length. The ones you pin stay on top. For India the published factors are used, since no Indian names are here."""
    a, rows = Answer(), []
    pinned = [x.strip() for x in o["pin"].split(",") if x.strip()]
    if o["where"] == "india":
        lines = {k: published.series(k) for k in published.factors("india") if k.startswith("india:")}
        if not lines:
            raise ValueError(f"The factor files are not on this computer. {published.HOW}")
        every = {k: (s.dates, s.r, s.name, s.theme) for k, s in lines.items()}
    else:
        every = {k: (b.dates, b.side(o["side"]), library.ALL[k].name, library.ALL[k].theme) for k, b in c.all.items()}
    for k, (dates, r, name, theme) in every.items():
        if o["span"] == "own":
            first, last = own_dates(o)
            keep = dates <= last
            dates, r = dates[keep], r[keep]
            days = int((dates > first).sum())
            if days < 1:
                continue  # it began later
        else:
            days = span_days(dates, o["span"])
        p = record.place(r, dates, days, 252 if o["against"] == "year" else None)
        if p is None:
            continue
        t = published.twin(k)
        rows.append({"key": k, "name": name, "theme": theme, "pinned": k in pinned, "made": p.now, "share": p.share, "z": p.z, "swing": float(r.std() * np.sqrt(days)), "said": told(p, days), "since": p.since, "yearly": float(r.mean() * 252), "published": float(t.r.mean() * t.per_year) if t and o["side"] == "both" else None})
        last_day, began = dates[-1], dates[0]
    if not rows:
        raise ValueError("No factor has a record around these dates" if o["span"] == "own" else "No factor could be built from the names that pass these settings")
    rows.sort(key=lambda x: -x["made"])
    a.tables["f_ranked"] = sorted(rows, key=lambda x: pinned.index(x["key"]) if x["pinned"] else len(pinned))
    odd = max((x for x in rows if x["said"]), key=lambda x: abs(x["z"]), default=None)
    a.detail = {"best": rows[0]["name"], "best_made": rows[0]["made"], "worst": rows[-1]["name"], "worst_made": rows[-1]["made"], "said": "days you chose" if o["span"] == "own" else dict(SPANS)[o["span"]].lower() if o["span"] != "ytd" else "year so far", "oddest": odd and {"name": odd["name"], "said": f"{odd['said']} {'stretch of such a length' if o['span'] == 'own' else dict(SPANS)[o['span']].lower()}", "from": began.year}, "to": str(last_day.date()), "names": int((next(iter(c.all.values())).group[-1] >= 0).sum()) if o["where"] == "usa" else None}
    return a


@card("now", "f_quilt", {"f_quilt": out("Ranking by period", "faQuilt", period=("Period", TEXT, "x"), place=("Place", COUNT, "group"), name=("Factor", TEXT, "group"), made=("Return", PCT, "value"))},
      (Opt("by", "By", "month", kind="choice", choices=(("month", "Month"), ("quarter", "Quarter"), ("year", "Year"))), Opt("count", "Periods", 12, 4, 30, 1), SIDES, Opt("only", "Factors", "themes", kind="choice", choices=(("themes", "One for each theme"), ("all", "All")))))
def quilt(c: Ctx, o: dict) -> Answer:
    """Factors sorted by return in each period, the best on top. The last period is still running."""
    a, seen, rows = Answer(), set(), []
    freq = {"month": "M", "quarter": "Q", "year": "Y"}[o["by"]]
    lines = {}
    for k, b in c.all.items():
        f = library.ALL[k]
        if o["only"] == "themes" and f.theme in seen:
            continue
        seen.add(f.theme)
        s = pd.Series(b.side(o["side"]), b.dates)
        lines[k] = (1 + s).groupby(b.dates.to_period(freq)).prod().sub(1).tail(o["count"])
    t = pd.DataFrame(lines)
    for p, row in t.iterrows():
        said = p.strftime("%b %Y") if freq == "M" else f"Q{p.quarter} {p.year}" if freq == "Q" else str(p.year)
        for i, (k, v) in enumerate(row.dropna().sort_values(ascending=False).items()):
            rows.append({"period": said, "place": i + 1, "key": k, "name": library.ALL[k].theme if o["only"] == "themes" else library.ALL[k].name, "made": float(v)})
    a.tables["f_quilt"] = rows
    return a


@card("now", "f_swings", {"f_swings": out("Volatility", "faSwings", name=("Factor", TEXT, "group"), now=("Now", PCT, "value"), usual=("Usual", PCT, "was"), low=("Calmest", PCT, "low"), high=("Wildest", PCT, "high"), share=("Calmer than now", PCT, "value"))},
      (Opt("days", "Days", 21, 5, 252, 1, unit="days"), SIDES))
def swings(c: Ctx, o: dict) -> Answer:
    """Swing of each factor over the last days, a year's worth, against every earlier stretch of that length."""
    a, rows = Answer(), []
    for k, b in c.all.items():
        r = b.side(o["side"])
        n = o["days"]
        if len(r) < n * 4:
            continue
        s = np.concatenate([[0], np.cumsum(r * r)])
        v = np.sqrt(np.maximum(s[n:] - s[:-n], 0) / n * 252)
        rows.append({"key": k, "name": library.ALL[k].name, "now": float(v[-1]), "usual": float(np.median(v)), "low": float(np.quantile(v, 0.02)), "high": float(np.quantile(v, 0.98)), "share": float((v[:-1] < v[-1]).mean())})
    a.tables["f_swings"] = sorted(rows, key=lambda x: -x["share"])
    a.detail = {"wild": sum(x["share"] > 0.9 for x in rows), "of": len(rows)}
    return a


@card("now", "f_links", {"f_links": out("Correlation", "faLinks", a=("Factor", TEXT, "x"), b=("With", TEXT, "group"), now=("Now", RATIO, "value"), was=("Before", RATIO, "was")), "f_turned": out("Largest changes in correlation", "faTurned", pair=("Pair", TEXT, "group"), now=("Now", RATIO, "value"), was=("Before", RATIO, "was"), moved=("Change", RATIO, "value"))},
      (Opt("days", "Days", 63, 21, 756, 21, unit="days"), Opt("ago", "Compared with", 252, 21, 1260, 21, unit="days ago"), SIDES))
def links(c: Ctx, o: dict) -> Answer:
    """Correlation of daily returns over the last days, and over as many days ending some time before."""
    a = Answer()
    keys = list(c.all)
    n, ago = o["days"], o["ago"]
    keep = [k for k in keys if len(c.all[k].dates) > n + ago]
    x = np.column_stack([c.all[k].side(o["side"])[-(n + ago) :] for k in keep])
    now, was = np.corrcoef(x[-n:].T), np.corrcoef(x[:n].T)
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform

    d = np.clip(1 - now, 0, 2)
    np.fill_diagonal(d, 0)
    order = leaves_list(linkage(squareform(d, checks=False), "average"))
    name = lambda i: library.ALL[keep[i]].name
    a.tables["f_links"] = [{"a": name(i), "b": name(j), "now": now[i, j], "was": was[i, j]} for i in order for j in order]
    pairs = sorted(((abs(now[i, j] - was[i, j]), i, j) for i in range(len(keep)) for j in range(i)), reverse=True)[:8]
    a.tables["f_turned"] = [{"pair": f"{name(j)} and {name(i)}", "now": now[i, j], "was": was[i, j], "moved": now[i, j] - was[i, j]} for _, i, j in pairs]
    a.detail = {"names": [name(i) for i in order]}
    return a


@card("now", "f_season", {"f_season": out("Seasonality", "faSeason", name=("Factor", TEXT, "group"), month=("Month", TEXT, "x"), made=("Average", PCT, "value"), middle=("Middle", PCT, "value"), hit=("Months up", PCT, "value"), years=("Years", YEAR_, "group"), luck=("Chance it is luck", PCT, "value"))},
      (Opt("since", "Since", 1963, 1926, 2010, 1),))
def season(c: Ctx, o: dict) -> Answer:
    """Average return of each published factor in each month of the year. With twelve months and many factors some will stand out by chance, so the chance shown counts them all."""
    from scipy import stats

    a, rows = Answer(), []
    names = ("french:Mkt-RF", "french:SMB", "french:HML", "french:RMW", "french:CMA", "french:Mom", "jkp_usa:ret_1_0", "french:LT_Rev", "aqr:QMJ", "aqr:BAB")
    have = [k for k in names if k in published.factors()]
    if not have:
        raise ValueError(f"The factor files are not on this computer. {published.HOW}")
    for k in have:
        s = published.series(k)
        m = record.monthly(s.r, s.dates) if s.per_year == 252 else pd.Series(s.r, s.dates)
        m = m[(m.index.year >= o["since"]) & ((s.per_year == 12) | (m.index < s.dates[-1].to_period("M").to_timestamp()))]
        for i in range(1, 13):
            x = m[m.index.month == i].to_numpy()
            alone = float(2 * stats.t.sf(abs((x.mean() - m.mean()) / (x.std(ddof=1) / np.sqrt(len(x)))), len(x) - 1))
            rows.append({"key": k, "name": s.name, "month": pd.Timestamp(2000, i, 1).strftime("%b"), "made": float(x.mean()), "middle": float(np.median(x)), "hit": float((x > 0).mean()), "years": len(x), "luck": min(1.0, alone * 12 * len(have))})
    a.tables["f_season"] = rows
    this = c.today.strftime("%b")
    mine = [r for r in rows if r["month"] == this]
    a.detail = {"month": this, "stand_out": sum(r["luck"] < 0.05 for r in rows), "best": max(mine, key=lambda r: r["made"])["name"], "best_made": max(r["made"] for r in mine)}
    return a


@card("now", "f_room", {"f_room": out("Breadth", "faRoom", name=("Factor", TEXT, "group"), now=("Gap now", PCT, "value"), usual=("Usual", PCT, "was"), share=("Narrower than now", PCT, "value"), breadth=("Names pulling their way", PCT, "value"))}, (Opt("days", "Days", 63, 21, 252, 21, unit="days"),))
def room(c: Ctx, o: dict) -> Answer:
    """How far apart the best and worst fifth of names were over the last days, by theme, and what share of each factor's names went its way."""
    a, rows = Answer(), []
    m = market.market()
    n = o["days"]
    made = m.level[-1] / m.level[-1 - n] - 1
    for k, b in c.all.items():
        g = b.group[-min(len(b.group), max(1, n // 21)) - 1] if len(b.group) > n // 21 else b.group[0]
        top, low = made[(g == b.recipe.groups - 1) & np.isfinite(made)], made[(g == 0) & np.isfinite(made)]
        if len(top) < 5 or len(low) < 5:
            continue
        middle = np.median(made[(g >= 0) & np.isfinite(made)])
        s = np.concatenate([[0], np.cumsum(np.log1p(b.side()))])
        gap = np.abs(np.expm1(s[n:] - s[:-n]))
        rows.append({"key": k, "name": library.ALL[k].name, "now": float(gap[-1]), "usual": float(np.median(gap)), "share": float((gap[:-1] < gap[-1]).mean()), "breadth": float(((top > middle).sum() + (low < middle).sum()) / (len(top) + len(low)))})
    a.tables["f_room"] = sorted(rows, key=lambda x: -x["breadth"])
    at = np.arange(n, len(m.dates), 21)
    ok = [np.nanquantile(m.level[i] / m.level[i - n] - 1, [0.1, 0.9]) if np.isfinite(m.level[i] / m.level[i - n]).sum() > 30 else [np.nan, np.nan] for i in at]
    wide = np.array([hi - lo for lo, hi in ok])
    a.detail = {"spread": float(wide[-1]), "spread_usual": float(np.nanmedian(wide)), "spread_share": float(np.nanmean(wide[:-1] < wide[-1])), "days": n}
    return a


PARTS = {"dear": "What it buys is dear", "together": "Its names move as one", "swing": "It swings more than the market", "ran": "It rose for three years", "shorts": "What it sells is shorted"}


@card("now", "f_crowd", {"f_crowd": out("Crowding", "faCrowd", name=("Factor", TEXT, "group"), score=("Score", RATIO, "value"), **{k: (v, RATIO, "value") for k, v in PARTS.items()})})
def crowd(c: Ctx, o: dict) -> Answer:
    """Up to five signs that many hold the same trade, each as standard deviations from the factor's own past, and their average, after MSCI (2018). How closely names move is measured once the market, beta and size are out. How dear what it buys is comes from the four value measures. A sign without data here is left out and named."""
    a, rows = Answer(), []
    for k, got in signs(c).items():
        last = {p: _score(v) for p, v in got.items()}
        have = [v for v in last.values() if v is not None]
        if len(have) >= 2:
            rows.append({"key": k, "name": library.ALL[k].name, "score": float(np.mean(have)), **{p: last.get(p) for p in PARTS}})
    if not rows:
        raise ValueError("The record is too short to tell what is usual")
    a.tables["f_crowd"] = sorted(rows, key=lambda x: -x["score"])
    a.detail = {"lost": [v.lower() for p, v in PARTS.items() if all(x[p] is None for x in rows)], "crowded": [x["name"] for x in rows if x["score"] > 1]}
    return a


def signs(c: Ctx) -> dict[str, dict[str, np.ndarray]]:
    """Each sign of crowding at every change of every factor with five years of them."""
    if "_signs" in c.__dict__:
        return c.__dict__["_signs"]
    from ..core import combine as K

    m = market.market()
    mk1, own, shorts, out_ = record_market(m), alone(m), _shorts(m), {}
    for k, b in c.all.items():
        side = b.side()
        at = b.starts + len(m.dates) - len(b.dates)
        if len(at) < 60:
            continue
        s2, mk = np.concatenate([[0], np.cumsum(side**2)]), np.concatenate([[0], np.cumsum(mk1[-len(side) :] ** 2)])
        day = np.minimum(b.starts, len(side))
        back = np.maximum(day - 63, 0)
        with np.errstate(invalid="ignore", divide="ignore"):
            swing = np.where(day >= 63, np.sqrt((s2[day] - s2[back]) / (mk[day] - mk[back])), np.nan)
        s = np.concatenate([[0], np.cumsum(np.log1p(np.maximum(side, -0.9)))])
        got = {"together": _together(own, at, b.group[: len(at)], b.recipe.groups - 1), "swing": swing, "ran": np.where(day >= 756, s[day] - s[np.maximum(day - 756, 0)], np.nan)}
        if shorts:
            got["shorts"] = shorts(b)
        if (dear := K.dearness(k)) is not None:
            got["dear"] = dear.reindex(b.dates[b.starts], method="ffill").to_numpy()
        out_[k] = got
    c.__dict__["_signs"] = out_
    return out_


def alone(m: market.Market) -> np.ndarray:
    """Returns of names once the market, beta and size are out, by the risk model where it can be made, else less the average name."""
    from ..core import risk_model as R

    r = np.nan_to_num(m.r)
    try:
        o = R.model(R.Spec())
    except ValueError:
        return np.asfortranarray(r - record_market(m)[:, None])
    out_ = r - record_market(m)[:, None]
    which = [i for i, n in enumerate(o.names) if n in ("Beta", "Size")]
    begin, end = o.at + 1, np.r_[o.at[1:] + 1, len(m.dates)]
    k = 1 + o.sectors
    for a in range(len(o.at)):
        z = slice(begin[a], end[a])
        out_[z] = r[z] - o.f[z, :1] - o.f[z][:, which] @ o.x[a][:, [i - k for i in which]].T
    return np.asfortranarray(out_.astype(np.float32))


@every_core
def _together(own, at, group, last):
    """Average correlation of the names on each side with one another over the 63 days to each change, the two sides averaged. The square of their summed standard scores holds every pair at once."""
    out = np.full(len(at), np.nan)
    for i in prange(len(at)):
        lo = at[i] - 62
        if lo < 0:
            continue
        got, sides = 0.0, 0
        for side in (0, last):
            total, k = np.zeros(63), 0
            for j in range(group.shape[1]):
                if group[i, j] != side:
                    continue
                x = own[lo : lo + 63, j]
                mean = x.mean()
                sd = np.sqrt(((x - mean) ** 2).mean())
                if sd > 1e-6:
                    k += 1
                    for d in range(63):
                        total[d] += (x[d] - mean) / sd
            if k >= 5:
                got += ((total**2).mean() - k) / (k * (k - 1))
                sides += 1
        if sides:
            out[i] = got / sides
    return out


def record_market(m: market.Market) -> np.ndarray:
    from ..core.scores import average

    return average(m)


def _score(x: np.ndarray) -> float | None:
    x = x[np.isfinite(x)]
    return float((x[-1] - x.mean()) / x.std()) if len(x) >= 24 and x.std() > 0 else None


def _shorts(m: market.Market):
    """How much more the sold side is shorted than the bought one, in days of trading, against its own past. None without the file."""
    path = FILES / "shorts.parquet"
    if not path.exists():
        return None
    t = pd.read_parquet(path, columns=["known", "ticker", "days_to_cover"])
    t["ticker"] = t["ticker"].str.replace(r"[.\-/]", "_", regex=True)
    t = t[t["ticker"].isin(m.at)].pivot_table(index="known", columns="ticker", values="days_to_cover").reindex(columns=list(m.names)).sort_index()

    def score(b) -> np.ndarray:
        dates = b.dates[b.starts]
        at = t.index.searchsorted(dates, side="right") - 1
        x = np.full(len(dates), np.nan)
        for i, j in enumerate(at):
            if j >= 0:
                row = t.to_numpy()[j]
                x[i] = np.nanmean(row[b.group[i] == 0]) - np.nanmean(row[b.group[i] == b.recipe.groups - 1])
        return x

    return score


__all__ = ["DAYS", "PARTS", "headline"]
