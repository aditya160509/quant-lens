"""Screen: which names are loud or quiet for them?"""

from __future__ import annotations

import math
from functools import lru_cache

from ..core import board, dates, forecast, looks
from ..core.panel import FAMILIES, find
from .base import (
    COUNT,
    DATE,
    INPUTS,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    choice,
    files,
    inp,
    lines,
    names,
    np,
    number,
    out,
    panel,
    pc,
    pd,
    put,
    ref,
    rows_of,
    scatter,
    table,
    tell,
)

INPUTS["screen"] = (
    inp("Names", "market", "Names of", "share", kind="choice", choices=tuple(FAMILIES.items())),
    inp("Names", "most", "Only the names that trade most", 0, 0, 1500, 50, help="0 for all"),
    inp("Names", "sector", "Only one sector", "", kind="text"),
    inp("Names", "universe", "Only a saved universe", "", kind="text"),
    inp("Names", "mine", "Only what I hold", False, kind="switch"),
    inp("Names", "list", "Only these", "", kind="text", help="Tickers, one after another"),
    inp("Limits", "least", "Volatility from", 0, 0, 10, 0.01, kind="share"),
    inp("Limits", "top", "Volatility up to", 10, 0, 10, 0.01, kind="share"),
    inp("Limits", "place_from", "Place in its past from", 0, 0, 1, 0.01, kind="share"),
    inp("Limits", "place_to", "Place in its past up to", 1, 0, 1, 0.01, kind="share"),
    inp("Limits", "past", "Its past is", 5, 1, 20, 1, unit="years"),
)


@lru_cache(maxsize=6)
def _facts(family: str, kind: str, years: int, back: int, stamp: tuple) -> pd.DataFrame:
    """One row for each name, as it stood `back` rows ago."""
    from app.services.factor_lab.core import market as fm

    fc = forecast.forecasts(family)
    p = fc.panel
    t = len(p.dates) - back
    v = p.variance(kind)[:t]
    v21, v5 = board.past_mean(v, 21), board.past_mean(v, 5)
    of = fm.sector_of()
    last = np.where(np.isfinite(v21).any(0), t - 1 - np.isfinite(v21)[::-1].argmax(0), -1)
    rows = []
    per = p.per_year
    like, week = (fc.likely(21), fc.likely(5)) if not back else (None, None)
    f1 = fc.said[1]
    spans = years * per
    for j, n in enumerate(p.names):
        i = last[j]
        if i < t - 8 or i < 60:
            continue  # it no longer trades
        x = v21[max(0, i - spans) : i + 1, j].astype(float)
        x = x[np.isfinite(x)]
        if len(x) < 60:
            continue
        r = p.r[i, j]
        day = math.sqrt(f1[i, j]) if f1[i, j] > 0 else np.nan
        was = math.sqrt(f1[i - 1, j]) if i and f1[i - 1, j] > 0 else np.nan
        rows.append((n, p.label(n), of.get(n, "") if family == "share" else "", math.sqrt(x[-1] * per), math.sqrt(v5[i, j] * per) if v5[i, j] > 0 else np.nan, looks.rank_now(x), math.sqrt(x[-1] / x[-6]) - 1 if len(x) > 6 else np.nan, math.sqrt(x[-1] / x[-22]) - 1 if len(x) > 22 else np.nan,
                     float(week[j]) if week is not None else np.nan, float(like[j]) if like is not None else np.nan, day * 0.65, float(p.dollars[max(0, i - 20) : i + 1, j].mean()), abs(r) / was if was else np.nan, float(r), j, float(p.close[i, j])))
    return pd.DataFrame(rows, columns=["name", "said", "sector", "vol", "vol5", "place", "d5", "d21", "week", "month", "day", "dollars", "steps", "ret", "col", "price"])


def facts_of(c: Ctx, back: int = 0) -> pd.DataFrame:
    p = c.p
    t = _facts(p["market"], c.kind, p["past"], back, (panel.version(p["market"]), files.stamp("earnings")))
    only = [names(p["list"], 500)] if p["list"].strip() else []
    if p["universe"].strip():
        from app.services.screener_v2.core.state import list_universes

        kept = next((u for u in list_universes() if u["universe_id"] == p["universe"]), None)
        if kept is None:
            raise ValueError("That universe is no longer kept in the Screener")
        only.append(kept["symbols"])
    if p["mine"]:
        from .mine import weights

        only.append([ref for ref, _, _ in weights(c)])
    for asked in only:
        want = set()
        for n in asked:
            try:
                q, j = find(n)
                want.add(q.names[j])
            except ValueError:
                continue
        t = t[t["name"].isin(want)]
    if p["sector"].strip():
        t = t[t["sector"].str.lower() == p["sector"].strip().lower()]
    if p["most"]:
        t = t.nlargest(p["most"], "dollars")
    t = t[t["vol"].between(p["least"], p["top"]) & t["place"].between(p["place_from"], p["place_to"])]
    if t.empty:
        raise ValueError("No name passes these limits")
    return t


def headline(c: Ctx, d: dict) -> str:
    x = d.get("vs_all") or {}
    return f"{x['count']:,} names, {x['loud']} of them louder than on nine days in ten of their past, {x['quiet']} quieter" if x.get("count") else ""


@card("screen", "vs_all", {"vs_all": out("Every name", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), sector=("Sector", TEXT, "group"), vol=("Last 21 days", PCT, "value"), place=("Place in its past", PCT, "value"), week=("Next week", PCT, "value"), month=("Next month", PCT, "value"), d5=("In 5 days", PCT, "value"), d21=("In 21 days", PCT, "value"), day=("Usual day", PCT, "value"), money=("On my money", RATIO, "value"), dollars=("Traded a day, $M", RATIO, "value"))},
      (choice("sort", "First", "loud", ("loud", "Loudest for themselves"), ("quiet", "Quietest for themselves"), ("up", "Rising fastest"), ("down", "Falling fastest"), ("most", "Loudest"), ("least", "Quietest")), Opt("count", "Rows", 100, 10, 1500, 10)), ("sort",))
def everything(c: Ctx, o: dict) -> Answer:
    """Every name with its volatility over the last 21 days, where that stands in its own past, and our forecast. A utility at 30% is news and a biotech at 60% is not, so the first order is by place and not by size."""
    a, t = Answer(), facts_of(c)
    key, up = {"loud": ("place", False), "quiet": ("place", True), "up": ("d5", False), "down": ("d5", True), "most": ("vol", False), "least": ("vol", True)}[o["sort"]]
    x = t.sort_values([key, "vol"], ascending=[up, up]).head(o["count"])
    per = 365 if c.p["market"] == "coin" else 252
    rows = [{"name": r.name_, "said": r.said, "sector": r.sector, "vol": c.u(r.vol, per), "place": r.place, "week": c.u(r.week, per), "month": c.u(r.month, per), "d5": r.d5, "d21": r.d21, "day": r.day, "money": r.day * c.hold, "dollars": r.dollars / 1e6} for r in x.rename(columns={"name": "name_"}).itertuples()]
    put(a, "vs_all", rows, table("name", "said", "sector", {"key": "vol", "fmt": c.fmt}, {"key": "place", "place": True}, {"key": "week", "fmt": c.fmt}, {"key": "month", "fmt": c.fmt}, {"key": "d5", "fmt": "spct0"}, {"key": "d21", "fmt": "spct0"}, {"key": "day", "fmt": "pct1"}, {"key": "money", "fmt": "int"}, {"key": "dollars", "fmt": "int"}, link="name"))
    tell(a, (f"{len(t):,}", "Names"), (str(int((t["place"] > 0.9).sum())), "Louder than on nine days in ten"), (str(int((t["place"] < 0.1).sum())), "Quieter"), count=len(t), loud=int((t["place"] > 0.9).sum()), quiet=int((t["place"] < 0.1).sum()))
    return a


@card("screen", "vs_cloud", {"vs_cloud": out("Now against its own past", name=("Name", TEXT, "group"), sector=("Sector", TEXT, "group"), place=("Place in its past", PCT, "x"), vol=("Last 21 days", PCT, "value"))},
      (choice("across", "Across", "place", ("place", "Place in its past"), ("month", "Our forecast"), ("d21", "Change in 21 days")), Opt("count", "Names, the most traded first", 300, 20, 1500, 10)), ("across",))
def cloud(c: Ctx, o: dict) -> Answer:
    """Each dot is a name. Far right is loud for itself; high up is loud for anyone."""
    a, t = Answer(), facts_of(c).nlargest(o["count"], "dollars")
    x = o["across"]
    t = t[np.isfinite(t[x])]
    put(a, "vs_cloud", [{"name": n, "sector": s or "Other", x: float(p), "vol": float(v)} for n, s, p, v in zip(t["name"], t["sector"], t[x], t["vol"], strict=True)], scatter(x, "vol", "name", {"place": "Place in its own past", "month": "Our forecast for the next month", "d21": "Change in 21 days"}[x], "Volatility, last 21 days", "pct0", "pct0", log=True, group="sector" if c.p["market"] == "share" else "", diagonal=x == "month", name_points=False))
    return a


@card("screen", "vs_coiled", {"vs_coiled": out("Gone quiet", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), ratio=("Last 10 days over last half year", PCT, "value"), place=("Place of that", PCT, "value"), days=("Days this quiet", COUNT, "value"), month=("Next month", PCT, "value"), due=("Results likely", DATE, "x")), "vs_coiled_after": out("What followed such quiet", over=("Over the next", TEXT, "group"), more=("Volatility against the ten quiet days", PCT, "value"), usual=("Against the half year", PCT, "value"), said=("Against our forecast", PCT, "value"))},
      (Opt("place", "Quieter than", 0.95, 0.8, 0.99, 0.01, kind="share"), Opt("count", "Rows", 25, 5, 200, 5)))
def coiled(c: Ctx, o: dict) -> Answer:
    """Names whose last ten days were the quietest against their last half year, for them. Quiet does end, but mostly by going back to usual and not by a storm: the second table is what followed every such case in the past, against what we forecast on the day. It says nothing about direction."""
    a, t = Answer(), facts_of(c)
    fc = forecast.forecasts(c.p["market"])
    p = fc.panel
    s, half = board.past_mean(p.v, 10), board.past_mean(p.v, 126)
    with np.errstate(invalid="ignore", divide="ignore"):
        q = np.sqrt(s / half)
    its = t["col"].to_numpy()
    span = c.p["past"] * p.per_year
    rows = []
    for (n, said, m), j in zip(t[["name", "said", "month"]].itertuples(index=False), its, strict=True):
        x = q[-span:, j].astype(float)
        x = x[np.isfinite(x)]
        if len(x) < 250:
            continue
        at = looks.rank_now(x)
        if at <= 1 - o["place"]:
            low = np.quantile(x[:-1], 1 - o["place"])
            run = int((x[::-1] <= low).cumprod().sum())
            due = dates.next_report(n) if c.p["market"] == "share" else None
            rows.append({"name": n, "said": said, "ratio": float(x[-1]), "place": at, "days": run, "month": c.u(m, p.per_year), "due": str(due.date()) if due is not None else None})
    rows.sort(key=lambda r: r["ratio"])
    put(a, "vs_coiled", rows[: o["count"]], table("name", "said", {"key": "ratio", "fmt": "pct0", "heat": True}, {"key": "place", "fmt": "pct1"}, "days", {"key": "month", "fmt": c.fmt}, "due", link="name"))
    low = np.nanquantile(q[:-130][:, its], 1 - o["place"], axis=0)
    on = q[:, its] <= low
    on[1:] &= ~(q[:-1][:, its] <= low)  # the day it became so
    after = []
    for h in (5, 21, 63):
        y = forecast.ahead(p.v, h)[0][:, its]
        w = on & np.isfinite(y) & (fc.said[h][:, its] > 0)
        cap = np.minimum
        after.append({"over": forecast.SAID[h].removeprefix("Next ").capitalize(), "more": float(np.sqrt(cap(y[w] / s[:, its][w], 50).mean()) - 1), "usual": float(np.sqrt(cap(y[w] / half[:, its][w], 50).mean()) - 1), "said": float(np.sqrt(cap(y[w] / fc.said[h][:, its][w], 50).mean()) - 1)})
        cases = int(w.sum())
    put(a, "vs_coiled_after", after, table("over", {"key": "more", "fmt": "spct0"}, {"key": "usual", "fmt": "spct0"}, {"key": "said", "fmt": "spct0"}))
    tell(a, (str(len(rows)), "Names this quiet now"), (f"{cases:,}", "Past cases behind the second table"), key="vs_coiled")
    return a


@card("screen", "vs_woken", {"vs_woken": out("Broke out of their range", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), ret=("Last day", PCT, "value"), steps=("Usual days", RATIO, "value"), why=("What was on", TEXT, "group"), week=("Next week", PCT, "value"), before=("Said the day before", PCT, "was"))},
      (Opt("steps", "At least", 2.5, 1.5, 10, 0.5, unit="usual days"), Opt("count", "Rows", 25, 5, 200, 5)))
def woken(c: Ctx, o: dict) -> Answer:
    """Names whose last day was far larger than forecast for it, and what the forecast became. About one day in fifty is past 2.5 steps."""
    a, t = Answer(), facts_of(c)
    x = t[t["steps"] >= o["steps"]].sort_values("steps", ascending=False)
    fc = forecast.forecasts(c.p["market"])
    hit = dates.reports(c.p["market"])[0]
    per = fc.panel.per_year
    rows = []
    for r in x.head(o["count"]).rename(columns={"name": "n_"}).itertuples():
        i = fc.last[r.col]
        rows.append({"name": r.n_, "said": r.said, "ret": math.expm1(r.ret), "steps": r.steps, "why": "Results" if hit[i, r.col] else "", "week": c.u(r.week, per), "before": c.u(math.sqrt(fc.said[5][i - 1, r.col] / fc.said[5][i, r.col]) * r.week, per)})
    put(a, "vs_woken", rows, table("name", "said", {"key": "ret", "fmt": "spct1", "tone": True}, {"key": "steps", "fmt": "f1", "heat": True}, "why", {"key": "before", "fmt": c.fmt}, {"key": "week", "fmt": c.fmt}, link="name"))
    tell(a, (str(len(x)), f"Of {len(t):,} names"), (pc(len(x) / len(t), 1), "Of them, about 2% is usual" if o["steps"] == 2.5 else "Of them"))
    return a


@card("screen", "vs_due", {"vs_due": out("Results soon", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), due=("Likely on", DATE, "x"), when=("When", TEXT, "group"), move=("Usual move that day", PCT, "value"), worst=("Largest of the last 8", PCT, "value"), month=("Next month", PCT, "value"))},
      (Opt("days", "Within", 21, 3, 90, 1, unit="days"), Opt("count", "Rows", 40, 5, 300, 5)))
def due(c: Ctx, o: dict) -> Answer:
    """Companies likely to report soon, a year after the results of a year ago, with the usual size of the day the market answered over their last eight reports. Companies set the day themselves, so check it."""
    a, t = Answer(), facts_of(c)
    if c.p["market"] != "share":
        raise ValueError("Results are known for US shares only")
    p = forecast.forecasts("share").panel
    e = dates.reports("share")[2]
    end = p.dates[-1] + pd.Timedelta(days=o["days"])
    rows = []
    by = {k: g for k, g in e.groupby("ticker")}
    for r in t.sort_values("dollars", ascending=False).rename(columns={"name": "n_"}).itertuples():
        d = dates.next_report(r.n_)
        if d is None or d > end:
            continue
        g = by[r.n_]
        i = g["row"].to_numpy()
        i = i[(i > 0) & (i < len(p.dates))][-8:]
        m = np.abs(np.expm1(p.r[i, r.col]))
        m = m[np.isfinite(m)]
        rows.append({"name": r.n_, "said": r.said, "due": str(d.date()), "when": "After the close" if d.hour >= 16 else "Before the open" if d.hour * 60 + d.minute < 570 else "During the day", "move": float(m.mean()) if len(m) else None, "worst": float(m.max()) if len(m) else None, "month": c.u(r.month, 252)})
        if len(rows) >= o["count"]:
            break
    rows.sort(key=lambda r: r["due"])
    put(a, "vs_due", rows, table("name", "said", "due", "when", {"key": "move", "fmt": "pct1", "heat": True}, {"key": "worst", "fmt": "pct1"}, {"key": "month", "fmt": c.fmt}, link="name"))
    tell(a, (str(len(rows)), f"Likely within {o['days']} days"))
    return a


@card("screen", "vs_groups", {"vs_groups": out("By sector", sector=("Sector", TEXT, "group"), vol=("21 days", PCT, "was"), month=("Next month", PCT, "value"), place=("Middle place", PCT, "value"), loud=("Very loud", PCT, "value"), names=("Names", COUNT, "value"))}, ())
def groups(c: Ctx, o: dict) -> Answer:
    """The middle name of each sector."""
    a, t = Answer(), facts_of(c)
    if t["sector"].eq("").all():
        raise ValueError("Sectors are known for US shares only")
    g = t[t["sector"] != ""].groupby("sector")
    x = pd.DataFrame({"vol": g["vol"].median(), "month": g["month"].median(), "place": g["place"].median(), "loud": g["place"].apply(lambda v: (v > 0.9).mean()), "names": g.size()}).sort_values("place", ascending=False)
    put(a, "vs_groups", [{"sector": k, **{q: float(v) for q, v in r.items()}} for k, r in x.iterrows()], table("sector", {"key": "place", "place": True}, {"key": "vol", "fmt": "pct0"}, {"key": "month", "fmt": "pct0"}, {"key": "loud", "fmt": "pct0", "heat": True}, {"key": "names", "fmt": "int"}))
    return a


@card("screen", "vs_moved", {"vs_moved": out("Who came in, who left", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), what=("What", TEXT, "group"), vol=("Now", PCT, "value"), was=("Before", PCT, "was"), place=("Place now", PCT, "value"))},
      (choice("since", "Since", "5", ("1", "The day before"), ("5", "A week before"), ("21", "A month before")), choice("list", "List", "loud", ("loud", "Loud for themselves"), ("quiet", "Quiet for themselves"), ("limits", "The limits I set"))), ("since", "list"))
def moved(c: Ctx, o: dict) -> Answer:
    """The same screen run on the prices of an earlier day and on today's: the names that are new to it and the ones that dropped out."""
    a, back = Answer(), int(o["since"])
    pick = {"loud": lambda t: t[t["place"] > 0.9], "quiet": lambda t: t[t["place"] < 0.1], "limits": lambda t: t}[o["list"]]
    now, old = facts_of(c), facts_of(c, back)
    x, y = pick(now).set_index("name"), pick(old).set_index("name")
    all_, was = now.set_index("name"), old.set_index("name")
    per = 365 if c.p["market"] == "coin" else 252
    row = lambda n, what: {"name": n, "said": (all_ if n in all_.index else was).loc[n, "said"], "what": what, "vol": c.u(all_.loc[n, "vol"], per) if n in all_.index else None, "was": c.u(was.loc[n, "vol"], per) if n in was.index else None, "place": all_.loc[n, "place"] if n in all_.index else None}
    came, left = [n for n in x.index if n not in y.index], [n for n in y.index if n not in x.index]
    put(a, "vs_moved", [row(n, "Came in") for n in came[:25]] + [row(n, "Left") for n in left[:25]], table("name", "said", "what", {"key": "was", "fmt": c.fmt}, {"key": "vol", "fmt": c.fmt}, {"key": "place", "place": True}, link="name"))
    tell(a, (str(len(came)), "Came in"), (str(len(left)), "Left"), (str(len(x)), "On the list now"))
    return a


@card("screen", "vs_two", {"vs_two": out("Two groups side by side", date=("Day", DATE, "x"), a=("First", RATIO, "value"), b=("Second", RATIO, "value"))},
      (Opt("first", "First", "XLU, KO, PG, JNJ", kind="text"), Opt("second", "Second", "NVDA, AMD, TSLA, AVGO", kind="text"), choice("as_", "Show", "usual", ("usual", "Against their usual"), ("vol", "Volatility")), choice("span", "Over", "3", ("1", "1 year"), ("3", "3 years"), ("10", "10 years"))), ("first", "second", "as_"))
def two(c: Ctx, o: dict) -> Answer:
    """The middle volatility of two groups of names you type, each name against its own average, or as it is."""
    from .base import subject

    a, got = Answer(), {}
    for k, text in (("a", o["first"]), ("b", o["second"])):
        x = [subject(n) for n in names(text, 30)]
        if not x:
            raise ValueError("Give at least one name in each group")
        t = pd.concat([pd.Series(s.rolling(21, c.kind) / (math.sqrt(s.v.mean() * s.per_year) if o["as_"] == "usual" else 1), s.dates) for s in x], axis=1).sort_index().ffill(limit=5)
        got[k] = t.median(axis=1)
    t = pd.DataFrame(got).dropna()
    d = pd.DatetimeIndex(t.index)
    k = int(np.searchsorted(d, d[-1] - pd.DateOffset(years=int(o["span"]))))
    put(a, "vs_two", rows_of(d[k:], a=t["a"].to_numpy()[k:], b=t["b"].to_numpy()[k:]), lines(("a", "First"), ("b", "Second"), fmt="x" if o["as_"] == "usual" else "pct0", refs=[ref(1, "Usual")] if o["as_"] == "usual" else []))
    tell(a, (number(float(np.corrcoef(np.diff(np.log(t["a"].iloc[k::5])), np.diff(np.log(t["b"].iloc[k::5])))[0, 1]), 2), "How alike their weekly changes are"))
    return a


@card("screen", "vs_own", {"vs_own": out("Own noise or the market's?", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), own=("Its own part", PCT, "value"), beta=("Beta", RATIO, "value"), vol=("Volatility", PCT, "value"), alone=("Without the market", PCT, "value"))},
      (choice("sort", "First", "own", ("own", "Most its own"), ("market", "Most the market's")), Opt("days", "Days", 126, 40, 756, 1, unit="days"), Opt("count", "Rows", 30, 10, 300, 10)), ("sort",))
def own_noise(c: Ctx, o: dict) -> Answer:
    """How much of each name's movement is not explained by the average of all names here."""
    a, t = Answer(), facts_of(c)
    p = forecast.forecasts(c.p["market"]).panel
    r = np.clip(p.r[-o["days"] :], -0.5, 0.5)
    m = np.nanmean(r, 1)
    x = r[:, t["col"].to_numpy()]
    good = np.isfinite(x).mean(0) > 0.9
    x = np.where(np.isfinite(x), x, 0)
    mm = m - m.mean()
    b = mm @ x / (mm @ mm)
    v = x.var(0)
    share = np.clip(1 - b * b * m.var() / np.maximum(v, 1e-12), 0, 1)
    d = pd.DataFrame({"name": t["name"].to_numpy(), "said": t["said"].to_numpy(), "own": share, "beta": b, "vol": np.sqrt(v * p.per_year), "alone": np.sqrt(v * share * p.per_year)})[good].sort_values("own", ascending=o["sort"] == "market")
    put(a, "vs_own", d.head(o["count"]).to_dict("records"), table("name", "said", {"key": "own", "fmt": "pct0", "heat": True}, {"key": "beta", "fmt": "f2"}, {"key": "vol", "fmt": "pct0"}, {"key": "alone", "fmt": "pct0"}, link="name"))
    tell(a, (pc(float(d["own"].median()), 0), "Own part of the middle name"))
    return a
