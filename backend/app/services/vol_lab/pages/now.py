"""Overview: how nervous is the market, and is that unusual?"""

from __future__ import annotations

import math
from itertools import pairwise

from ..core import board, cboe, files, looks, models, states
from ..core.panel import panel as market_of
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
    heat,
    lines,
    np,
    number,
    out,
    pc,
    pd,
    put,
    ref,
    rows_of,
    subject,
    table,
    tell,
    tiles,
)
from .options import SPANS, since

INPUTS["now"] = ()
PARTS = {"level": "The VIX", "curve": "Near over far", "front": "Next days over next month", "premium": "Little charged over what is moving", "real": "The market's own movement", "vvix": "Volatility of the VIX", "together": "Shares moving together", "fall": "Distance below its high"}
ZONES = ((20, "Very calm"), (40, "Calm"), (60, "Normal"), (80, "Unquiet"), (101, "Stressed"))


def zone(v: float) -> str:
    return next(said for top, said in ZONES if v < top)


def parts() -> pd.DataFrame:
    """The raw figures behind the barometer, each turned so that more means more nervous."""
    t, m = cboe.table(), subject("^GSPC")
    d = pd.DataFrame(index=m.dates[m.dates >= "1990-01-01"])
    v = t.reindex(d.index).ffill(limit=3)
    close = pd.Series(m.close, m.dates)
    d["level"] = v["VIX"]
    d["curve"] = v["VIX"] / v["VIX3M"]
    d["front"] = v["VIX9D"] / v["VIX"]
    week = pd.Series(np.sqrt(models.mean_of(m.r**2, 5) * 252) * 100, m.dates)
    d["premium"] = -(v["VIX"] - week.reindex(d.index)).ewm(span=5).mean()
    d["real"] = pd.Series(m.rolling(21), m.dates).reindex(d.index) * 100
    d["vvix"] = v["VVIX"]
    d["together"] = v["COR3M"]
    d["fall"] = (1 - close / close.rolling(252).max()).reindex(d.index) * 100
    return d


def barometer(weights: dict[str, float], window: int = 756) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    """The average place of each part in its own last three years, days after it never used, from 0 to 100."""
    raw = parts()
    rank = pd.DataFrame({k: looks.place(raw[k].to_numpy(float), window, 252) for k in raw}, raw.index)
    w = pd.Series({k: weights.get(k, 1.0) for k in rank})
    ok = rank.notna() & (w > 0)
    total = (rank.fillna(0) * w).sum(axis=1) / (ok * w).sum(axis=1).where(ok.sum(axis=1) >= min(4, int((w > 0).sum())))
    return (total * 100).dropna(), rank, raw


def headline(c: Ctx, d: dict) -> str:
    x = d.get("vm_barometer") or {}
    if "now" not in x:
        return ""
    s = d.get("vm_state") or {}
    return f"Nervousness is {x['now']:.0f} of 100, {x['zone'].lower()}" + (f". The slower reading of the market's state has been {s['state'].lower()} for {s['days']} days" if s.get("state") else "")


@card("now", "vm_barometer", {"vm_barometer": out("Barometer", date=("Day", DATE, "x"), value=("Barometer", RATIO, "value"), market=("S&P 500", RATIO, "value")), "vm_parts": out("What it is made of", part=("Part", TEXT, "group"), now=("Now", RATIO, "value"), place=("Place, three years", PCT, "value"), all_=("Place, all its past", PCT, "value"), week=("A week before", PCT, "value"), begins=("Since", COUNT, "value"))},
      (SPANS, *(Opt(k, said, 1, 0, 5, 0.5) for k, said in PARTS.items())), ("span",))
def gauge(c: Ctx, o: dict) -> Answer:
    """How nervous the market is, from 0 to 100: the average place of eight measures among their own last three years, each day ranked only against days before it. Weigh or drop any part. The parts tend to spike together, so it is a thermometer and not a forecast."""
    a = Answer()
    b, rank, raw = barometer({k: o[k] for k in PARTS})
    k = since(b.index, o["span"])
    m = subject("^GSPC")
    p = pd.Series(m.close, m.dates).reindex(b.index)
    put(a, "vm_barometer", rows_of(b.index[k:], 1100, value=b.to_numpy()[k:], market=p.to_numpy()[k:]), lines(("value", "Barometer"), ("market", "S&P 500", {"left": True, "muted": True, "fmt": "int"}), fmt="f0", limits=[0, 100], refs=[ref(80, "Stressed above"), ref(20, "Very calm below")]))
    now = float(b.iloc[-1])
    rows = [{"part": PARTS[q], "now": float(raw[q].dropna().iloc[-1]), "place": float(rank[q].dropna().iloc[-1]), "all_": looks.rank_now(raw[q].to_numpy(float)), "week": float(rank[q].dropna().iloc[-6]), "begins": int(raw[q].first_valid_index().year)} for q in PARTS if raw[q].notna().sum() > 260]
    put(a, "vm_parts", sorted(rows, key=lambda r: -r["place"]), table("part", {"key": "now", "fmt": "f2"}, {"key": "place", "place": True}, {"key": "all_", "place": True}, {"key": "week", "fmt": "pct0"}))
    z = b.map(zone)
    run = int((z[::-1] == z.iloc[-1]).cumprod().sum())
    tell(a, (f"{now:.0f}", zone(now)), (f"{b.iloc[-6]:.0f}", "A week before"), (f"{b.iloc[-22]:.0f}", "A month before"), (f"{run} {'day' if run == 1 else 'days'}", "In this zone"), key="vm_barometer", now=now, zone=zone(now), **{"from": str(b.index[0].date()), "to": str(b.index[-1].date()), "days": len(b)})
    return a


@card("now", "vm_state", {"vm_state": out("State of the market", date=("Day", DATE, "x"), vol=("Volatility, 21 days", PCT, "value"), state=("State", TEXT, "group")), "vm_state_table": out("What each state brought", state=("State", TEXT, "group"), share=("Of days", PCT, "value"), vol=("Volatility, next month", PCT, "value"), ret=("A year, in it", PCT, "value"), stay=("Usually lasts", COUNT, "value"), spells=("Times", COUNT, "value"))},
      (choice("way", "Read by", "jump", ("jump", "Jump model"), ("hmm", "Hidden Markov")), choice("of", "Market", "^GSPC", ("^GSPC", "S&P 500"), ("^NSEI", "NIFTY 50"), ("BTC-USD", "Bitcoin"), ("GC=F", "Gold"), ("TLT", "Long bonds")), Opt("cost", "Cost of a change", 20, 2, 200, 1), SPANS), ("way", "of"))
def state(c: Ctx, o: dict) -> Answer:
    """Calm, normal or stressed, as it would have been called on each evening, from fast and slow volatility and the weight of falls. The model is learned again each year from the days before. A jump model pays a price for each change, so it does not flicker; a hidden Markov model does."""
    a, s = Answer(), subject(o["of"])
    x = states.read(s, o["way"], o["cost"])
    v = pd.Series(s.rolling(21), s.dates).reindex(x.index)
    k = since(pd.DatetimeIndex(x.index), o["span"])
    rows = rows_of(pd.DatetimeIndex(x.index[k:]), 900, vol=v.to_numpy()[k:], q=x["state"].to_numpy()[k:])
    for r in rows:
        r["state"] = states.NAMES[int(r.pop("q"))]
    put(a, "vm_state", rows, lines(("vol", "Volatility, 21 days"), fmt="pct0", ribbon="state"))
    y = pd.Series(s.outcome(21) * s.per_year, s.dates).reindex(x.index)
    r = pd.Series(s.r, s.dates).reindex(x.index).shift(-1)
    out_ = []
    for i, n in enumerate(states.NAMES):
        w = x["state"] == i
        if not w.any():
            continue
        runs = looks.spells(w.to_numpy(), 1)
        out_.append({"state": n, "share": float(w.mean()), "vol": float(np.sqrt(y[w].mean())), "ret": float(np.expm1(r[w].mean() * s.per_year)), "stay": float(np.median([q - p + 1 for p, q in runs])), "spells": len(runs)})
    put(a, "vm_state_table", out_, table("state", {"key": "share", "fmt": "pct0"}, {"key": "vol", "fmt": "pct0"}, {"key": "ret", "fmt": "spct0", "tone": True}, {"key": "stay", "fmt": "int", "label": "Usual days in it"}, {"key": "spells", "fmt": "int"}))
    now = int(x["state"].iloc[-1])
    run = int((x["state"][::-1] == now).cumprod().sum())
    turns = float((x["state"].diff().fillna(0) != 0).sum() / (len(x) / s.per_year))
    tell(a, (states.NAMES[now], f"{s.label} now"), (f"{run} days", "In it"), (number(turns, 1), "Changes a year"), say="" if len(out_) < 2 or all(p["vol"] < 0.93 * q["vol"] for p, q in pairwise(out_)) else "Here the states barely tell the next month's volatility apart, so do not lean on them.", key="vm_state", state=states.NAMES[now], days=run)
    return a


@card("now", "vm_late", {"vm_late": out("Days late at each stress", from_=("Stress began", DATE, "x"), to=("Ended", DATE, "x"), days=("Days", COUNT, "value"), jump=("Jump model", COUNT, "value"), hmm=("Hidden Markov", COUNT, "value"))}, ())
def late(c: Ctx, o: dict) -> Answer:
    """Each stretch of stress in the S&P 500 as it looks today, with everything known, and how many trading days passed before each model, knowing only its past, said so. A blank means it never did."""
    a, s = Answer(), subject("^GSPC")
    truth = states.after(s)
    got = {}
    for w in ("jump", "hmm"):
        rows, _ = states.lateness(states.read(s, w)["state"], truth, 2)
        for r in rows:
            got.setdefault(r["from"], {"from_": r["from"], "to": r["to"], "days": r["days"]})[w] = r["late"]
    rows = sorted(got.values(), key=lambda r: r["from_"], reverse=True)
    put(a, "vm_late", rows, table("from_", "to", "days", "jump", "hmm"))
    x = [r["jump"] for r in rows if r.get("jump") is not None]
    if x:
        tell(a, (f"{np.median(x):.0f} days", "The jump model is usually late by"), (str(len(rows)), "Stretches of stress since 1993"))
    return a


@card("now", "vm_changed", {"vm_changed": out("What changed", name=("What", TEXT, "group"), now=("Now", RATIO, "value"), day=("Day", RATIO, "value"), week=("Week", RATIO, "value"), size=("Usual days", RATIO, "value"), place=("Place, five years", PCT, "value"))},
      (Opt("count", "Rows", 10, 4, 30, 1),))
def changed(c: Ctx, o: dict) -> Answer:
    """The indices that moved most in the last day, counted in their own usual days."""
    a, t, rows = Answer(), cboe.table(), []
    said = {**cboe.SAID, "VIX": "VIX", "VIX9D": "VIX, 9 days", "VIX3M": "VIX, 3 months", "VIX1Y": "VIX, 1 year", "VVIX": "Volatility of the VIX", "SKEW": "SKEW", "COR1M": "Implied correlation, 1 month", "COR3M": "Implied correlation, 3 months", "DSPX": "Dispersion"}
    for k, n in said.items():
        x = t[k].dropna() if k in t else pd.Series(dtype=float)
        if len(x) < 300 or x.index[-1] < t.index[-1] - pd.Timedelta(days=6):
            continue
        z = np.log(x / x.shift(1)).iloc[-252:]
        rows.append({"name": n, "now": float(x.iloc[-1]), "day": float(x.iloc[-1] - x.iloc[-2]), "week": float(x.iloc[-1] - x.iloc[-6]), "size": float(z.iloc[-1] / z.std()), "place": looks.rank_now(x.to_numpy(), 1260)})
    rows.sort(key=lambda r: -abs(r["size"]))
    put(a, "vm_changed", rows[: o["count"]], table("name", {"key": "now", "fmt": "f1"}, {"key": "day", "fmt": "sf2"}, {"key": "week", "fmt": "sf2"}, {"key": "size", "fmt": "sf1"}, {"key": "place", "fmt": "pct0", "label": "Place"}))
    up = [r for r in rows if r["size"] > 1.5]
    down = [r for r in rows if r["size"] < -1.5]
    tell(a, say=" ".join(x for x in (f"{', '.join(r['name'] for r in up[:4])} rose more than usual." if up else "", f"{', '.join(r['name'] for r in down[:4])} fell more than usual." if down else "") if x) or "Nothing moved more than usual.")
    return a


@card("now", "vm_why", {"vm_why": out("Why the VIX moved", date=("Day", DATE, "x"), move=("VIX, points", RATIO, "value"), price=("From the price alone", RATIO, "value"), left=("Left over", RATIO, "value"), market=("S&P 500", PCT, "value")), "vm_beta": out("Points for a move of 1%", date=("Day", DATE, "x"), fall=("For a fall", RATIO, "value"), rise=("For a rise", RATIO, "value"))},
      (Opt("days", "Learned from", 126, 40, 504, 1, unit="days"), Opt("show", "Days shown", 15, 5, 60, 1)))
def why(c: Ctx, o: dict) -> Answer:
    """The VIX rises when the price falls. How much of each day is only that, from how it answered falls and rises over the days before, and what is left: real demand for protection, or its fading. Points are taken relative to the level, since a high VIX moves more."""
    a, m = Answer(), subject("^GSPC")
    x = pd.concat([cboe.index("VIX").rename("v"), pd.Series(m.close, m.dates).pct_change().rename("r")], axis=1, join="inner").dropna()
    dv, lag, r = x["v"].diff(), x["v"].shift(1), x["r"]
    n = o["days"]
    y = dv / lag
    f, u = r.clip(upper=0), r.clip(lower=0)
    # two slopes at once, from the days before
    sff, suu, sfy, suy = ((f * f).rolling(n).sum(), (u * u).rolling(n).sum(), (f * y).rolling(n).sum(), (u * y).rolling(n).sum())
    bf, bu = (sfy / sff).shift(1), (suy / suu).shift(1)
    price = (bf * f + bu * u) * lag
    d = pd.DataFrame({"move": dv, "price": price, "left": dv - price, "market": r}).dropna()
    put(a, "vm_why", [{"date": str(i.date()), **{k: float(v) for k, v in q.items()}} for i, q in d.iloc[-o["show"] :][::-1].iterrows()], table("date", {"key": "market", "fmt": "spct1", "tone": True}, {"key": "move", "fmt": "sf2"}, {"key": "price", "fmt": "sf2"}, {"key": "left", "fmt": "sf2", "heat": True}))
    b = pd.DataFrame({"fall": -bf * lag / 100, "rise": -bu * lag / 100}).dropna()
    put(a, "vm_beta", rows_of(pd.DatetimeIndex(b.index[-1260:]), fall=b["fall"].to_numpy()[-1260:], rise=b["rise"].to_numpy()[-1260:]), lines(("fall", "Rises on a fall of 1%"), ("rise", "Falls on a rise of 1%"), fmt="f2"))
    q = d.iloc[-1]
    share = 1 - float((d["left"].iloc[-n:] ** 2).sum() / (d["move"].iloc[-n:] ** 2).sum())
    tell(a, (f"{q['move']:+.2f}", f"The VIX on {d.index[-1]:%-d %b}"), (f"{q['left']:+.2f}", "Of it not from the price"), (pc(share, 0), "Of its moves are only the price, lately"), key="vm_why")
    return a


@card("now", "vm_noise", {"vm_noise": out("Calm made of loud shares", date=("Day", DATE, "x"), gap=("Average share less index, points", RATIO, "value"), cor=("Implied correlation, 3 months", RATIO, "value"))}, (SPANS,))
def noise(c: Ctx, o: dict) -> Answer:
    """How much more options charge for the average share of the S&P 500 than for the index, and the correlation between shares that this implies. A wide gap means loud shares that cancel out: calm as long as they do. It has not foretold returns; it says how fragile the calm is."""
    a, t = Answer(), cboe.table()
    x = pd.DataFrame({"gap": t["VIXEQ"] - t["VIX"], "cor": t["COR3M"]}).dropna(how="all")
    x = x[x.index >= "2006-01-03"]
    k = since(pd.DatetimeIndex(x.index), o["span"])
    put(a, "vm_noise", rows_of(pd.DatetimeIndex(x.index[k:]), gap=x["gap"].to_numpy()[k:], cor=x["cor"].to_numpy()[k:]), lines(("gap", "Average share less index"), ("cor", "Implied correlation", {"left": True}), fmt="f0"))
    g, q = x["gap"].dropna(), x["cor"].dropna()
    tell(a, (number(float(g.iloc[-1])), f"Points of gap, wider than on {looks.rank_now(g.to_numpy()):.0%} of days"), (number(float(q.iloc[-1])), f"Implied correlation, {q.mean():.0f} on average since 2006"), (number(float(q.min())), f"Lowest, on {q.idxmin():%-d %b %Y}"))
    return a


GROUPS = {"US shares": ("^GSPC", "^NDX", "^RUT", "^SOX"), "World shares": ("^STOXX50E", "^FTSE", "^GDAXI", "^N225", "^HSI", "000001.SS", "^NSEI", "^NSEBANK", "^BVSP", "^KS11", "^AXJO"), "Bonds": ("TLT", "IEF", "HYG", "LQD", "EMB"), "Commodities": ("GC=F", "SI=F", "HG=F", "CL=F", "NG=F", "ZC=F", "ZW=F", "ZS=F", "KC=F", "CC=F"), "Currencies": ("EURUSD=X", "GBPUSD=X", "JPY=X", "INR=X", "CNY=X", "MXN=X", "BRL=X"), "Crypto": ("BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD")}


@card("now", "vm_world", {"vm_world": out("Every market", name=("Market", TEXT, "group"), group=("Group", TEXT, "group"), vol=("Last 21 days", PCT, "value"), said=("Next month", PCT, "value"), place=("Place, five years", PCT, "value"), change=("Against a month before", PCT, "value"), ticker=("Ticker", TEXT, "group"))},
      (choice("show", "Group", "all", ("all", "All"), *((k, k) for k in GROUPS)),), ("show",))
def world(c: Ctx, o: dict) -> Answer:
    """Every market by how loud it is for itself: the last 21 days against its own past five years, with our forecast for the next month."""
    a, rows = Answer(), []
    for g, who in GROUPS.items():
        if o["show"] not in ("all", g):
            continue
        for n in who:
            try:
                s = subject(n)
            except ValueError:
                continue
            v = s.rolling(21, c.kind)
            rows.append({"name": s.label, "group": g, "vol": c.u(float(v[-1]), s.per_year), "said": c.u(s.likely(21), s.per_year), "place": looks.rank_now(v[-5 * s.per_year :]), "change": float(v[-1] / v[-22] - 1), "ticker": s.name})
    if not rows:
        raise ValueError("Prices of the markets are not on this computer. Run scripts/volatility_files.py prices to download them")
    rows.sort(key=lambda r: -r["place"])
    put(a, "vm_world", rows, table("name", "group", {"key": "vol", "fmt": c.fmt}, {"key": "said", "fmt": c.fmt}, {"key": "place", "place": True}, {"key": "change", "fmt": "spct0"}, link="ticker"))
    loud = sum(r["place"] > 0.8 for r in rows)
    tell(a, (f"{loud} of {len(rows)}", "Louder than on 80% of days"), (rows[0]["name"], "The loudest for itself"), (rows[-1]["name"], "The quietest"))
    return a


@card("now", "vm_breadth", {"vm_breadth": out("How many names are loud?", date=("Day", DATE, "x"), loud=("Louder than their usual", PCT, "value")), "vm_sectors": out("By sector", sector=("Sector", TEXT, "group"), when=("When", TEXT, "x"), loud=("Louder than usual", PCT, "value"))}, (SPANS,))
def breadth(c: Ctx, o: dict) -> Answer:
    """The share of US shares whose last 21 days were louder than their own past three years. A loud index with few loud names is about a few large ones; many loud names is about everything."""
    from app.services.factor_lab.core import market as fm

    a, p = Answer(), market_of("share")
    v, usual = board.past_mean(p.v, 21), board.past_mean(p.v, 756)
    on = np.where((v > 0) & (usual > 0), v > usual, np.nan)
    n = np.isfinite(on).sum(1)
    x = np.where(n > 100, np.nansum(on, 1) / np.maximum(n, 1), np.nan)
    k = max(since(p.dates, o["span"]), int(np.argmax(np.isfinite(x))))
    put(a, "vm_breadth", rows_of(p.dates[k:], loud=x[k:]), lines(("loud", "Louder than their usual"), fmt="pct0", limits=[0, 1], refs=[ref(0.5)]))
    of = fm.sector_of()
    lab = np.array([of.get(q, "") for q in p.names])
    rows = [{"sector": s, "when": w, "loud": float(np.nanmean(on[i][lab == s]))} for s in sorted(set(lab) - {""}) for w, i in (("Quarter ago", -64), ("Month ago", -22), ("Week ago", -6), ("Now", -1))]
    put(a, "vm_sectors", rows, heat("sector", "when", "loud", "pct0"))
    tell(a, (pc(x[-1], 0), "Of names are louder than their usual"), (pc(looks.rank_now(x), 0), "Of days had fewer"), key="vm_breadth")
    return a


@card("now", "vm_shock", {"vm_shock": out("Shocks to everything at once", date=("Day", DATE, "x"), size=("Size", RATIO, "value")), "vm_shock_days": out("The largest", date=("Day", DATE, "x"), size=("Size", RATIO, "value"), markets=("Markets that moved", PCT, "value"), sp=("S&P 500", PCT, "value"), gold=("Gold", PCT, "value"), bonds=("Long bonds", PCT, "value"))}, (SPANS, Opt("count", "Days listed", 12, 5, 40, 1)))
def shock(c: Ctx, o: dict) -> Answer:
    """How much markets all over moved together beyond what was forecast for each: 1 is a usual day. After Engle and Campos-Martins (2023), who found such days in elections, wars and the pandemic."""
    a = Answer()
    cols = {}
    for who in GROUPS.values():
        for n in who:
            try:
                s = subject(n)
            except ValueError:
                continue
            f = np.r_[np.nan, s.said[1][:-1]]
            cols[n] = pd.Series(np.minimum(s.r**2 / f, 36), s.dates)
    if len(cols) < 8:
        raise ValueError("Prices of the markets are not on this computer. Run scripts/volatility_files.py prices to download them")
    t = pd.DataFrame(cols)
    t = t[(t.index.weekday < 5) & (t.notna().sum(axis=1) >= 0.6 * t.shape[1])]
    by = pd.DataFrame({g: t[[n for n in who if n in t]].mean(axis=1) for g, who in GROUPS.items()})  # each kind of market counts once
    x = by.mean(axis=1).dropna()
    x = x / x.expanding(250).mean().shift(1)
    x = x.dropna()
    k = since(pd.DatetimeIndex(x.index), o["span"])
    put(a, "vm_shock", rows_of(pd.DatetimeIndex(x.index[k:]), 2600, size=x.to_numpy()[k:]), lines(("size", "Size", {"kind": "bars", "plain": True}), fmt="f1"))
    ret = lambda n, d: float(np.expm1(pd.Series(subject(n).r, subject(n).dates).get(d, np.nan)))
    top = x.iloc[k:].nlargest(o["count"])
    put(a, "vm_shock_days", [{"date": str(d.date()), "size": float(v), "markets": float((t.loc[d].dropna() > 4).mean()), "sp": ret("^GSPC", d), "gold": ret("GC=F", d), "bonds": ret("TLT", d)} for d, v in top.items()], table("date", {"key": "size", "fmt": "f1", "heat": True}, {"key": "markets", "fmt": "pct0"}, *({"key": q, "fmt": "spct1", "tone": True} for q in ("sp", "gold", "bonds"))))
    tell(a, (f"{x.iloc[-5:].mean():.1f}", "Past week, 1 is usual"), (f"{top.index[0]:%-d %b %Y}", "The largest shown"), key="vm_shock")
    return a


@card("now", "vm_news", {"vm_news": out("The news and the market", date=("Day", DATE, "x"), policy=("US policy uncertainty", PCT, "value"), world=("Geopolitical risk", PCT, "value"), vix=("VIX", PCT, "value"))}, (SPANS, Opt("days", "Days averaged", 30, 5, 120, 1)))
def news(c: Ctx, o: dict) -> Answer:
    """Two counts of worried words in newspapers, US policy uncertainty (Baker, Bloom and Davis) and geopolitical risk (Caldara and Iacoviello), beside the VIX, each as its place in the past ten years. News that is loud while the VIX is quiet has mostly meant nothing; sometimes it was early."""
    a, t = Answer(), files.table("news").set_index("date")
    x = pd.concat([t["policy"], t["world"], cboe.index("VIX").rename("vix")], axis=1).sort_index()
    x = x.rolling(f"{o['days']}D").mean().loc[cboe.index("VIX").index]
    r = pd.DataFrame({k: looks.place(x[k].ffill(limit=5).to_numpy(float), 2520, 504) for k in x}, x.index).dropna()
    k = since(pd.DatetimeIndex(r.index), o["span"])
    put(a, "vm_news", rows_of(pd.DatetimeIndex(r.index[k:]), 800, **{q: r[q].to_numpy()[k:] for q in r}), lines(("policy", "US policy uncertainty"), ("world", "Geopolitical risk"), ("vix", "VIX"), fmt="pct0", limits=[0, 1]))
    q = r.iloc[-1]
    tell(a, (pc(q["policy"], 0), "Policy uncertainty, place in ten years"), (pc(q["world"], 0), "Geopolitical risk"), (pc(q["vix"], 0), "VIX"))
    return a


@card("now", "vm_like", {"vm_like": out("What came after days like today", over=("Over the next", TEXT, "group"), vol=("Volatility after", PCT, "value"), vol_all=("Usually", PCT, "was"), ret=("Return after", PCT, "value"), ret_all=("Usually ", PCT, "was"), up=("Times up", PCT, "value"), up_all=("Usually  ", PCT, "was")), "vm_like_days": out("Those days", date=("Day", DATE, "x"), baro=("Barometer", RATIO, "value"), vix=("VIX", RATIO, "value"), vol=("Volatility, next month", PCT, "value"), ret=("Return, next month", PCT, "value"))},
      (Opt("count", "Days taken", 20, 5, 60, 1),))
def like(c: Ctx, o: dict) -> Answer:
    """The past days whose eight parts of the barometer looked most like today's, at least 21 trading days apart so that each is its own case, and what the S&P 500 did after. A handful of cases says little: compare with the usual column before reading much into it."""
    a, m = Answer(), subject("^GSPC")
    b, rank, _ = barometer({})
    now = rank.iloc[-1]
    use = [k for k in rank if np.isfinite(now[k])]
    z = rank[use]
    old = z.iloc[: -21 - 1]
    ok = old.notna().sum(axis=1) >= 4
    d = np.sqrt(((old - now[use]) ** 2).mean(axis=1))[ok]
    pick: list = []
    pos = {t: i for i, t in enumerate(rank.index)}
    for t in d.sort_values().index:
        if all(abs(pos[t] - pos[q]) >= 21 for q in pick):
            pick.append(t)
        if len(pick) == o["count"]:
            break
    p = pd.Series(m.close, m.dates)
    rows = []
    for h, said in ((21, "Month"), (63, "3 months"), (126, "6 months"), (252, "Year")):
        ret = (p.shift(-h) / p - 1).reindex(rank.index)
        vol = pd.Series(m.outcome(h) * 252, m.dates).reindex(rank.index)
        i = [t for t in pick if np.isfinite(ret.get(t, np.nan))]
        if i:
            rows.append({"over": said, "vol": float(np.sqrt(vol[i].mean())), "vol_all": float(np.sqrt(vol.mean())), "ret": float(ret[i].mean()), "ret_all": float(ret.mean()), "up": float((ret[i] > 0).mean()), "up_all": float((ret.dropna() > 0).mean())})
    put(a, "vm_like", rows, table("over", {"key": "vol", "fmt": "pct1"}, {"key": "vol_all", "fmt": "pct1", "label": "Usually"}, {"key": "ret", "fmt": "spct1"}, {"key": "ret_all", "fmt": "spct1", "label": "Usually"}, {"key": "up", "fmt": "pct0"}, {"key": "up_all", "fmt": "pct0", "label": "Usually"}))
    v = cboe.index("VIX")
    ret = (p.shift(-21) / p - 1)
    vol = pd.Series(np.sqrt(m.outcome(21) * 252), m.dates)
    put(a, "vm_like_days", [{"date": str(t.date()), "baro": float(b.get(t, np.nan)), "vix": float(v.get(t, np.nan)), "vol": float(vol.get(t, np.nan)), "ret": float(ret.get(t, np.nan))} for t in pick], table("date", {"key": "baro", "fmt": "f0"}, {"key": "vix", "fmt": "f1"}, {"key": "vol", "fmt": "pct1"}, {"key": "ret", "fmt": "spct1", "tone": True}))
    tell(a, (str(len(pick)), "Separate days like today"), key="vm_like")
    return a


@card("now", "vm_mine", {"vm_mine": out("My portfolio", name=("Holding", TEXT, "group"), weight=("Share", PCT, "value"), vol=("Its volatility ahead", PCT, "value"), place=("Place, five years", PCT, "value"), adds=("Of the portfolio's risk", PCT, "value"), change=("Against a month before", PCT, "value"), ticker=("Ticker", TEXT, "group"))}, ())
def mine(c: Ctx, o: dict) -> Answer:
    """Your portfolio's volatility over the next month, against the market's, and what each holding adds to it."""
    from .mine import book, weights

    a, b, m = Answer(), book(c), subject("SPY")
    rows, r, wt = [], [], []
    for ref_, said, w in weights(c)[:40]:
        try:
            s = subject(ref_)
        except ValueError:
            continue
        v = s.rolling(21)
        rows.append({"name": said, "ticker": s.name, "weight": w, "vol": c.u(s.likely(21), s.per_year), "raw": s.likely(21), "place": looks.rank_now(v[-1260:]), "change": float(v[-1] / v[-22] - 1)})
        r.append(pd.Series(s.r, s.dates, name=len(r)))
        wt.append(w)
    if not rows:
        raise ValueError("None of these holdings has prices here")
    t = pd.concat(r, axis=1, join="inner").iloc[-252:]
    cor = np.nan_to_num(np.corrcoef(t.to_numpy().T)) if len(rows) > 1 else np.ones((1, 1))
    x = np.array(wt) * np.array([q.pop("raw") for q in rows])
    part = x * (np.atleast_2d(cor) @ x)
    for q, y in zip(rows, part / part.sum(), strict=True):
        q["adds"] = float(y)
    put(a, "vm_mine", rows, table("name", {"key": "weight", "fmt": "pct0"}, {"key": "vol", "fmt": c.fmt}, {"key": "place", "place": True}, {"key": "adds", "fmt": "pct0", "heat": True}, {"key": "change", "fmt": "spct0"}, link="ticker"))
    v = b.likely(21)
    tell(a, (c.say(v), f"{b.label}, next month"), (c.say(m.likely(21)), "The market"), (c.say(float(b.rolling(21)[-1])), "Your last month"))
    return a


@card("now", "vm_map", {"vm_map": out("Map of US shares", name=("Name", TEXT, "group"), sector=("Sector", TEXT, "group"), place=("Place, three years", PCT, "value"), dollars=("Dollars traded", COUNT, "value"), change=("Against a month before", PCT, "value"))},
      (Opt("count", "Names", 250, 50, 600, 10), choice("colour", "Colour", "place", ("place", "Loud for itself"), ("change", "Change in a month"))), ("colour",))
def the_map(c: Ctx, o: dict) -> Answer:
    """The most traded US shares by sector, sized by the dollars traded, coloured by how loud they are for themselves or by how that changed."""
    from app.services.factor_lab.core import market as fm

    a, p = Answer(), market_of("share")
    d = np.nan_to_num(p.dollars[-21:]).mean(0)
    its = np.argsort(-d)[: o["count"]]
    of = fm.sector_of()
    v = board.past_mean(p.v, 21)
    rows = []
    for j in its:
        x = v[-757:, j]
        if np.isfinite(x[-1]) and np.isfinite(x).sum() > 200:
            rows.append({"name": p.names[j], "sector": of.get(p.names[j], "Other"), "dollars": float(d[j]), "place": looks.rank_now(x.astype(float)), "change": float(math.sqrt(x[-1] / x[-22]) - 1) if np.isfinite(x[-22]) else 0.0})
    put(a, "vm_map", rows, tiles("name", o["colour"], "dollars", "sector", "pct0" if o["colour"] == "place" else "spct0", even=o["colour"] == "place"))
    tell(a, (pc(float(np.mean([r["place"] > 0.8 for r in rows])), 0), "Of them louder than on 80% of their days"))
    return a


