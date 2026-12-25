"""Overview, further: who leads, how cheap each factor is, what changed since the last visit, what it did to the reader, the lines the reader set, and whether crowding came before falls."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core import combine as K
from ..core import ideas
from ..core import risk_model as R
from ..core.market import label
from ..core.statements import source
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
    library,
    market,
    out,
)
from .now import signs


def _lines(c: Ctx) -> pd.DataFrame:
    if "_lines" not in c.__dict__:
        c.__dict__["_lines"] = pd.concat({k: pd.Series(b.side(), b.dates) for k, b in c.all.items()}, axis=1, sort=True)
    return c.__dict__["_lines"]


@card("now", "f_lead", {"f_lead": out("Who leads, and who led before", "faLeads", name=("Factor", TEXT, "group"), side=("Place", TEXT, "group"), start=("From", DATE, "x"), end=("To", DATE, "x"), days=("Days", DAYS, "value"), made=("Return meanwhile", PCT, "value"))},
      (Opt("days", "By the return of the last", 63, 5, 252, 1, unit="days"), Opt("back", "Shown", 504, 63, 2520, 21, unit="days")))
def leaders(c: Ctx, o: dict) -> Answer:
    """The factor with the best return over the last days, on each day, and the one with the worst. A lead of under a week between two others is left out."""
    a = Answer()
    s = np.log1p(_lines(c)).cumsum()
    t = (s - s.shift(o["days"])).dropna(how="all").iloc[-o["back"] :]
    full = t.notna().sum(axis=1) >= 2
    t = t[full]
    if t.empty:
        raise ValueError("The record is too short")
    grown = _lines(c).reindex(t.index)
    for side, who in (("Leads", t.idxmax(axis=1)), ("Trails", t.idxmin(axis=1))):
        spell = (who != who.shift()).cumsum()
        size = spell.map(spell.value_counts())
        who = who.where((size >= 5) | (spell == spell.iloc[-1])).ffill().bfill()
        spell = (who != who.shift()).cumsum()
        for _, its in who.groupby(spell):
            k, r = its.iloc[0], grown.loc[its.index, its.iloc[0]].dropna()
            a.tables.setdefault("f_lead", []).append({"key": k, "name": library.ALL[k].name, "side": side, "start": str(its.index[0].date()), "end": str(its.index[-1].date()), "days": len(its), "made": float(np.prod(1 + r) - 1)})
    now = {side: [x for x in a.tables["f_lead"] if x["side"] == side] for side in ("Leads", "Trails")}
    a.detail = {"leader": now["Leads"][-1], "laggard": now["Trails"][-1], "before": now["Leads"][-2]["name"] if len(now["Leads"]) > 1 else None}
    return a


LENGTHS = (5, 21, 63, 252)


@card("now", "f_lengths", {"f_lengths": out("Volatility at four lengths", "faLengths", name=("Factor", TEXT, "group"), length=("Over", TEXT, "x"), share=("Calmer than now", PCT, "value"), now=("Now", PCT, "value"), low=("Calmest", PCT, "low"), high=("Wildest", PCT, "high"))})
def lengths(c: Ctx, o: dict) -> Answer:
    """How much each factor swung over the last week, month, quarter and year, and the share of its past that was calmer over as many days."""
    a = Answer()
    said = dict(zip(LENGTHS, ("A week", "A month", "A quarter", "A year"), strict=True))
    for k, b in c.all.items():
        s = np.concatenate([[0], np.cumsum(b.side() ** 2)])
        for n in LENGTHS:
            if len(s) > 4 * n:
                v = np.sqrt(np.maximum(s[n:] - s[:-n], 0) / n * 252)
                a.tables.setdefault("f_lengths", []).append({"name": library.ALL[k].name, "length": said[n], "share": float((v[:-1] < v[-1]).mean()), "now": float(v[-1]), "low": float(np.quantile(v, 0.02)), "high": float(np.quantile(v, 0.98))})
    return a


@card("now", "f_cheap", {"f_cheap": out("How cheap each factor is", "faCheap", name=("Factor", TEXT, "group"), share=("Dearer than now", PCT, "value"), gap=("Bought against sold", RATIO, "value"), usual=("Usual", RATIO, "was"), inside=("Inside sectors", PCT, "value"), after=("A year on, when as cheap", PCT, "value"), cases=("Months like that", COUNT, "group")), "f_cheap_line": out("Through time", "faCheapLine", date=("Date", DATE, "x"), value=("Bought against sold", RATIO, "value"), inside=("Inside sectors", RATIO, "value"))}, (Opt("factor", "Factor", "mom_12", kind="text"),))
def cheapness(c: Ctx, o: dict) -> Answer:
    """How cheap the names a factor buys are against those it sells, by their average place on book, earnings, sales and cash flow to price, one at the same place and up to one half when all it buys is cheap. The place is among the factor's own past months. Inside sectors, names are ranked only against their own sector first. The last figure is what the factor made over the year after months when it was at least as cheap, or as dear, as now."""
    a = Answer()
    if source() is None:
        raise ValueError("Needs company figures, which are not on this computer yet")
    m, whole = market.market(), {}
    for k, b in c.all.items():
        at = b.starts + len(m.dates) - len(b.dates) - b.recipe.delay
        among, within = K.cheap(at)
        t = pd.DataFrame({"value": K.cheaper(among, b), "inside": K.cheaper(within, b)}, m.dates[at]).dropna()
        if len(t) < 36:
            continue
        whole[k] = t
        now, past = t.iloc[-1], t.iloc[:-1]
        cheap = now["value"] >= past["value"].median()
        s = np.r_[0, np.cumsum(np.log1p(b.side()))]
        i = b.dates.searchsorted(t.index)
        ok = i + 252 < len(s)
        year = np.expm1(s[np.minimum(i + 252, len(s) - 1)] - s[np.minimum(i, len(s) - 1)])
        like = ok & ((t["value"] >= now["value"] - 0.005) if cheap else (t["value"] <= now["value"] + 0.005)).to_numpy()
        a.tables.setdefault("f_cheap", []).append({"key": k, "name": library.ALL[k].name, "share": float((past["value"] < now["value"]).mean()), "gap": float(now["value"]), "usual": float(past["value"].median()), "inside": float((past["inside"] < now["inside"]).mean()), "after": float(year[like].mean()) if like.sum() >= 6 else None, "cases": int(like.sum())})
    if not whole:
        raise ValueError("Fewer than three years of company figures")
    a.tables["f_cheap"].sort(key=lambda x: -x["share"])
    k = o["factor"] if o["factor"] in whole else a.tables["f_cheap"][0]["key"]
    t = whole[k]
    a.tables["f_cheap_line"] = [{"date": str(d.date()), "value": float(u), "inside": float(v)} for d, u, v in t.itertuples()]
    rows = a.tables["f_cheap"]
    a.detail = {"cheapest": rows[0]["name"], "cheapest_share": rows[0]["share"], "dearest": rows[-1]["name"], "dearest_share": rows[-1]["share"], "factor": k, "choices": [[x["key"], x["name"]] for x in rows], "from": str(t.index[0].date())}
    return a


# --- the reader --------------------------------------------------------------


def _which(o: dict) -> str:
    """The portfolio a card names, or the one saved last."""
    from app.services.portfolio_v2.core import store

    return o["portfolio"].strip() or next((p["id"] for p in store.listing() if p["holdings"]), "")


def _mine(pid: str):
    """The risk model's view of a saved portfolio."""
    from .model import held, today

    if not pid:
        raise ValueError("Save a portfolio in Portfolio to see what factors did to it")
    q = Ctx("exposure", {"portfolio_id": pid})
    return held(q), *today(q)


@card("now", "f_mine", {"f_mine": out("What it did to you", "faMine", name=("Factor", TEXT, "group"), moved=("It moved", PCT, "value"), hold=("You hold", RATIO, "value"), made=("It added", PCT, "value"), odd=("Its size against usual", RATIO, "value"), said=("In words", TEXT, "group"))}, (Opt("portfolio", "Portfolio", "", kind="text"), Opt("days", "Over", 5, 1, 252, 1, unit="days")))
def to_you(c: Ctx, o: dict) -> Answer:
    """Each factor's move over the days times what your portfolio holds of it today, by the risk model, above what the market's own mix holds. The factors here are the model's, which are free of one another."""
    from .holdings import usual

    a = Answer()
    h, m, _, s = _mine(_which(o))
    n = o["days"]
    f = m.f[-n:]
    move, swing = np.prod(1 + f, axis=0) - 1, m.f[m.begin :].std(0) * np.sqrt(n)
    base, _ = usual(m)
    lean = s.b - base * np.r_[h.w, h.v].sum()
    lean[0] = s.b[0]
    word = {1: "today", 5: "this week", 21: "this month"}.get(n, f"over {n} days")
    for i, name in enumerate(m.names):
        a.tables.setdefault("f_mine", []).append({"name": name, "moved": float(move[i]), "hold": float(lean[i]), "made": float(move[i] * lean[i]), "odd": float(abs(move[i]) / swing[i]), "said": f"{name} {'rose' if move[i] >= 0 else 'fell'} {abs(move[i]):.1%} {word}; you hold {lean[i]:+.1f} of it"})
    rows = sorted(a.tables["f_mine"], key=lambda x: -abs(x["made"]))
    a.tables["f_mine"] = rows[:10]
    a.detail = {"name": h.name, "all": float(sum(x["made"] for x in rows)), "said": [x["said"] for x in rows[:3]], "to": str(m.m.dates[-1].date())}
    return a


@card("now", "f_news", {"f_news": out("Since your last visit", "faNews", what=("What", TEXT, "group"), name=("Factor", TEXT, "group"), value=("Return of the month", PCT, "value"), kind=("Kind", TEXT, "group"))}, (Opt("since", "Since", "", kind="text"),))
def news(c: Ctx, o: dict) -> Answer:
    """Factors whose month became one of its most extreme five in a hundred since then, a new leader or laggard of the quarter, and lines of yours that were crossed."""
    a = Answer()
    t = _lines(c)
    try:
        since = pd.Timestamp(o["since"]) if o["since"] else t.index[-6]
    except ValueError as e:
        raise ValueError("Write the day as 2026-01-31") from e
    old = min(max(int(t.index.searchsorted(since, side="right")) - 1, 0), len(t) - 1)
    a.detail = {"since": str(t.index[old].date()), "to": str(t.index[-1].date()), "days": len(t) - 1 - old}
    a.tables["f_news"] = []
    if old == len(t) - 1:
        return a
    s = np.log1p(t).cumsum()
    month, quarter = np.expm1(s - s.shift(21)), np.expm1(s - s.shift(63))
    for k in t.columns:
        x = month[k].dropna()
        if len(x) < 504 or x.index[-1] != t.index[-1]:
            continue
        now, was = (x < x.iloc[-1]).mean(), (x < month[k].iloc[old]).mean()
        if (now > 0.975 and was <= 0.975) or (now < 0.025 and was >= 0.025):
            a.tables["f_news"].append({"key": k, "name": library.ALL[k].name, "kind": "extreme", "value": float(x.iloc[-1]), "what": f"{library.ALL[k].name} is having one of its {'best' if now > 0.5 else 'worst'} months"})
    for best, said in ((True, "leads"), (False, "trails")):
        pick = lambda row, best=best: row.dropna().idxmax() if best else row.dropna().idxmin()
        k, w = pick(quarter.iloc[-1]), pick(quarter.iloc[old])
        if k != w:
            a.tables["f_news"].append({"key": k, "name": library.ALL[k].name, "kind": "leader", "value": float(month[k].iloc[-1]), "what": f"{library.ALL[k].name} now {said} the quarter, in place of {library.ALL[w].name}"})
    for r in rules():
        try:
            on, key = _crossed(c, r)
        except ValueError:
            continue
        hit = on.index[on.to_numpy() & ~on.shift(fill_value=False).to_numpy()]
        if len(hit) and hit[-1] > t.index[old]:
            a.tables["f_news"].append({"key": key, "name": library.ALL[key].name, "kind": "line", "value": float(month[key].iloc[-1]) if key in month else None, "what": f"{said_of(r)}, on {hit[-1].date()}"})
    return a


# --- lines the reader sets ---------------------------------------------------

WHAT = {"move": "Return", "swing": "Volatility", "fade": "Rank agreement", "exposure": "Your exposure"}


def rules() -> list[dict]:
    return ideas.kv("alerts") or []


def said_of(r: dict) -> str:
    name = library.ALL[r["key"]].name if r["key"] in library.ALL else r["key"]
    line, way = float(r["line"]), "above" if float(r["line"]) >= 0 and r["what"] != "fade" else "below"
    if r["what"] == "move":
        return f"{name} over {r['days']} days {way} {line:+.1%}"
    if r["what"] == "swing":
        return f"{name} swings over {line:.0%} a year"
    if r["what"] == "fade":
        return f"{name}'s rank agreement over three years under {line:.3f}"
    return f"Your {name.lower()} is over {abs(line):g}"


def checked(given: list[dict]) -> list[dict]:
    """Lines as they are kept, or why one cannot be."""
    out_ = []
    for r in given[:50]:
        what, key = str(r.get("what")), str(r.get("key"))
        if what not in WHAT:
            raise ValueError("A line is on a return, volatility, rank agreement or your exposure")
        if key not in library.ALL and what != "exposure":
            raise ValueError(f"No factor built here is called {key}")
        line = float(r.get("line") or 0)
        if not np.isfinite(line):
            raise ValueError("A line needs a number")
        out_.append({"what": what, "key": key, "days": min(max(int(r.get("days") or 21), 1), 756), "line": line, "portfolio": str(r.get("portfolio") or ""), "made": str(r.get("made") or pd.Timestamp.now(tz="UTC").date())})
    return out_


def _crossed(c: Ctx, r: dict) -> tuple[pd.Series, str]:
    """On which days a line was crossed."""
    k, line = r["key"], float(r["line"])
    if k not in c.all:
        raise ValueError("This factor cannot be built from the names that pass the settings")
    b = c.all[k]
    x = pd.Series(b.side(), b.dates)
    if r["what"] == "move":
        s = np.expm1(np.log1p(x).rolling(r["days"]).sum())
        return (s >= line if line >= 0 else s <= line), k
    if r["what"] == "swing":
        return x.rolling(r["days"]).std() * np.sqrt(252) >= line, k
    ic = pd.Series(b.ic, b.dates[b.starts]).dropna().rolling(36).mean().dropna()
    return ic <= line, k


@card("now", "f_alerts", {"f_alerts": out("Lines you set", "faAlerts", line=("Line", TEXT, "group"), on=("Crossed now", BOOL, "value"), now=("Now", RATIO, "value"), times=("Times before", COUNT, "value"), after=("The factor a month after", PCT, "value"), right=("It went on that way", PCT, "value"), last=("Last crossed", DATE, "group"), since=("Crossed since you set it", COUNT, "value"))}, (Opt("kept", "Version", 0, 0, 1e13, 1),))
def alerts(c: Ctx, o: dict) -> Answer:
    """Each line, whether it is crossed today, how often it was before, and what the factor did in the month after. One that went on the same way half the time or less tells you nothing about what comes next. Crossings within a month of the last one are not counted again."""
    a = Answer()
    a.tables["f_alerts"] = []
    a.detail = {"rules": rules(), "choices": [[k, library.ALL[k].name] for k in c.all], "styles": [v[0] for v in R.STYLES.values()]}
    for i, r in enumerate(rules()):
        row = {"i": i, "line": said_of(r), "on": False, "now": None, "times": None, "after": None, "right": None, "last": None, "since": None}
        a.tables["f_alerts"].append(row)
        try:
            if r["what"] == "exposure":
                from .holdings import usual

                h, m, _, s = _mine(r["portfolio"])
                j = next(q for q, n in enumerate(m.names) if n.lower() == r["key"].lower())
                now = float(s.b[j] - usual(m)[0][j] * np.r_[h.w, h.v].sum())
                row |= {"now": now, "on": abs(now) > abs(r["line"])}
                continue
            on, k = _crossed(c, r)
        except (ValueError, KeyError, StopIteration) as e:
            row["line"] += f". {e}" if str(e) else ""
            continue
        x = pd.Series(c.all[k].side(), c.all[k].dates)
        value = np.expm1(np.log1p(x).rolling(r["days"]).sum()) if r["what"] == "move" else x.rolling(r["days"]).std() * np.sqrt(252) if r["what"] == "swing" else pd.Series(c.all[k].ic, c.all[k].dates[c.all[k].starts]).dropna().rolling(36).mean()
        days, last = [], None
        for d in on.index[on.to_numpy()]:
            if last is None or (d - last).days > 31:
                days.append(d)
            last = d
        s = np.r_[0, np.cumsum(np.log1p(x.to_numpy()))]
        i_ = x.index.searchsorted(days, side="right") if days else np.array([], int)
        ok = i_ + 21 < len(s)
        after = np.expm1(s[i_[ok] + 21] - s[i_[ok]]) if ok.any() else np.array([])
        way = 1.0 if r["what"] == "move" and r["line"] >= 0 else -1.0
        row |= {"on": bool(on.iloc[-1]), "now": float(value.dropna().iloc[-1]), "times": len(days), "after": float(after.mean()) if len(after) else None, "right": float((after * way > 0).mean()) if len(after) else None, "last": str(days[-1].date()) if days else None, "since": sum(d > pd.Timestamp(r["made"]) for d in days)}
    a.detail["on"] = sum(bool(x["on"]) for x in a.tables["f_alerts"])
    return a


# --- crowding, further -------------------------------------------------------


def _history(c: Ctx) -> dict[str, pd.Series]:
    """The crowding score at every change, each sign against its own past only."""
    out_ = {}
    for k, got in signs(c).items():
        b = c.all[k]
        parts = []
        for v in got.values():
            s = pd.Series(v)
            parts.append((s - s.expanding(24).mean()) / s.expanding(24).std())
        t = pd.concat(parts, axis=1)
        score = t.mean(axis=1).where(t.notna().sum(axis=1) >= 2)
        out_[k] = pd.Series(score.to_numpy(), b.dates[b.starts]).dropna()
    return out_


@card("now", "f_before", {"f_before": out("Did high scores come before falls?", "faBefore", score=("Crowding score", TEXT, "x"), fell=("Fell so much within a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), made=("Return a year on", PCT, "value"), cases=("Months", COUNT, "group")), "f_before_each": out("Factor by factor", "faBeforeEach", name=("Factor", TEXT, "group"), high=("After a score above 1", PCT, "value"), low=("After a score below 0", PCT, "was"), cases=("Months above 1", COUNT, "group"))}, (Opt("fall", "A fall of", 0.1, 0.02, 0.5, 0.01, kind="share"),))
def before(c: Ctx, o: dict) -> Answer:
    """For every factor and month, the score as it stood, against its past only, and whether the factor then fell by so much from that level within a year. Months follow one another closely, so the range is drawn as if there were one case a year. In MSCI's own test, 2007 to 2017, a fall of 5% followed 23% of scores above 1 and 3% of low ones."""
    a, rows = Answer(), []
    for k, score in _history(c).items():
        b = c.all[k]
        line = np.r_[1.0, np.cumprod(1 + b.side())]
        for d, v in score.items():
            i = int(b.dates.searchsorted(d, side="right"))
            if i + 252 < len(line):
                ahead = line[i : i + 253] / line[i]
                rows.append((k, v, ahead.min() - 1 <= -o["fall"], ahead[-1] - 1))
    if len(rows) < 100:
        raise ValueError("The record is too short to tell")
    t = pd.DataFrame(rows, columns=["key", "score", "fell", "made"])
    bins = (("Below 0", t.score < 0), ("0 to 1", (t.score >= 0) & (t.score < 1)), ("Above 1", t.score >= 1))
    for said, its in bins:
        n = int(its.sum())
        if n >= 12:
            p, eff = float(t.fell[its].mean()), max(n / 12, 1)
            wide = 1.645 * np.sqrt(max(p * (1 - p), 0.25 / eff) / eff)
            a.tables.setdefault("f_before", []).append({"score": said, "fell": p, "low": max(p - wide, 0), "high": min(p + wide, 1), "made": float(t.made[its].mean()), "cases": n})
    for k, its in t.groupby("key"):
        up, down = its[its.score >= 1], its[its.score < 0]
        if len(up) >= 6 and len(down) >= 6:
            a.tables.setdefault("f_before_each", []).append({"key": k, "name": library.ALL[k].name, "high": float(up.fell.mean()), "low": float(down.fell.mean()), "cases": len(up)})
    a.tables.get("f_before_each", []).sort(key=lambda x: x["low"] - x["high"])
    by = {x["score"]: x for x in a.tables["f_before"]}
    hi, lo = by.get("Above 1"), by.get("Below 0")
    each = a.tables.get("f_before_each", [])
    a.detail = {"high": hi and hi["fell"], "low": lo and lo["fell"], "tells": bool(hi and lo and hi["low"] > lo["high"]), "more": sum(x["high"] > x["low"] for x in each), "of": len(each)}
    return a


@card("now", "f_held", {"f_held": out("Large managers", "faHeld", name=("Factor", TEXT, "group"), buys=("Hold what it buys", PCT, "value"), sells=("Hold what it sells", PCT, "was"), gap=("Apart", PCT, "value"), moved=("Apart a year before", PCT, "was"))})
def large_managers(c: Ctx, o: dict) -> Answer:
    """The share of managers with over $100 million who hold the usual name on each side, from their quarterly reports to the SEC (form 13F). They report up to 45 days after a quarter ends, so this is what they held then, not now, and they do not report what they sold short."""
    from ..core.market import FILES

    path = FILES / "managers.parquet"
    if not path.exists():
        raise ValueError("The reports of large managers are not on this computer. Set SEC_CONTACT and run scripts/factor_files.py managers")
    a, m = Answer(), market.market()
    t = pd.read_parquet(path)
    t = t[t["known"] <= m.dates[-1]]
    if t.empty:
        raise ValueError("No report of large managers was out by then")
    share = (t["holders"] / t["managers"]).groupby([t["end"], t["ticker"]]).last().unstack().reindex(columns=list(m.names))
    now, then = share.iloc[-1].to_numpy(float), share[share.index <= share.index[-1] - pd.Timedelta(days=350)]
    was = then.iloc[-1].to_numpy(float) if len(then) else np.full(len(now), np.nan)
    side = lambda x, its: float(np.median(np.nan_to_num(x[its]))) if its.any() else np.nan  # one that nobody reports is held by none
    for k, b in c.all.items():
        g = b.group[-1]
        up, down = g == b.recipe.groups - 1, g == 0
        gap = side(now, up) - side(now, down)
        a.tables.setdefault("f_held", []).append({"key": k, "name": library.ALL[k].name, "buys": side(now, up), "sells": side(now, down), "gap": gap, "moved": side(was, up) - side(was, down) if len(then) else None})
    rows = a.tables["f_held"]
    rows.sort(key=lambda x: -x["gap"])
    a.detail = {"end": str(share.index[-1].date()), "managers": int(t.loc[t["end"] == share.index[-1], "managers"].iloc[0]), "most": rows[0]["name"], "least": rows[-1]["name"]}
    return a


@card("now", "f_caught", {"f_caught": out("Your holdings in crowded factors", "faCaught", name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value"), factors=("Bought by", TEXT, "group"), score=("Highest score", RATIO, "value"), alone=("Days to sell alone", RATIO, "was"), crowd=("If others sell too", RATIO, "value"))}, (Opt("portfolio", "Portfolio", "", kind="text"), Opt("above", "Crowded above", 0.5, -1, 3, 0.1), Opt("others", "Others sell, of the company", 0.01, 0, 0.2, 0.0025, kind="share"), Opt("part", "Of a day's volume at most", 0.1, 0.01, 0.5, 0.01, kind="share")))
def caught(c: Ctx, o: dict) -> Answer:
    """Holdings that a factor with a high score buys, and how long it would take to sell them at a share of each day's volume: alone, and when holders of a share of the company sell on the same days."""
    a, m = Answer(), market.market()
    h, model, _, _ = _mine(_which(o))
    score = {k: float(v.iloc[-1]) for k, v in _history(c).items() if len(v)}
    hot = {k: v for k, v in score.items() if v > o["above"]}
    from app.services.portfolio_v2.core import panel

    money = float(panel.book(_which(o)).value)
    size = np.nan_to_num(model.size[-1]) if source() else np.zeros(len(m.names))
    a.tables["f_caught"] = []
    total = 0.0
    for j, w in sorted(zip(h.at, h.w, strict=True), key=lambda t: -t[1]):
        by = [k for k in hot if c.all[k].group[-1, j] == c.all[k].recipe.groups - 1]
        if w > 0 and by:
            day = o["part"] * float(m.traded[-1, j])
            total += w
            a.tables["f_caught"].append({"name": label(m.names[j]), "weight": float(w), "factors": ", ".join(library.ALL[k].name for k in sorted(by, key=lambda k: -hot[k])[:4]), "score": max(hot[k] for k in by), "alone": w * money / day, "crowd": (w * money + o["others"] * float(size[j])) / day})
    rows = sorted(a.tables["f_caught"], key=lambda x: -x["crowd"])
    a.tables["f_caught"] = rows[:40]
    a.detail = {"hot": [library.ALL[k].name for k in sorted(hot, key=lambda k: -hot[k])], "share": total, "longest": rows[0]["crowd"] if rows else None, "slowest": rows[0]["name"] if rows else None, "count": len(rows)}
    return a
