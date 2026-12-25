"""Name: how much does this move, and how much will it?"""

from __future__ import annotations

import math
from itertools import pairwise

from ..core import dates as days_of
from ..core import forecast, looks, models
from ..core.panel import KINDS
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
    bars,
    card,
    choice,
    curve,
    files,
    forest,
    hist,
    lines,
    money,
    names,
    np,
    number,
    out,
    pc,
    pd,
    put,
    ref,
    rows_of,
    stack,
    subject,
    table,
    tell,
)

INPUTS["name"] = ()
SPANS = choice("span", "Show", "3", ("1", "1 year"), ("3", "3 years"), ("10", "10 years"), ("0", "All"))
MARKET = {"share": "SPY", "fund": "SPY", "world": "SPY", "mix": "SPY", "india": "^NSEI", "coin": "BTC-USD"}


def since(dates: pd.DatetimeIndex, span: str) -> int:
    return 0 if span == "0" else int(np.searchsorted(dates, dates[-1] - pd.DateOffset(years=int(span))))


def usual_day(s) -> tuple[float, float]:
    """The middle and the 95th percentile of the size of a day in steps of its own forecast, from its last five years: fat tails and all."""
    f, r = np.sqrt(s.said[1][:-1]), np.abs(s.r[1:])
    ok = np.isfinite(f)
    z = (r[ok] / f[ok])[-1260:]
    return (float(np.quantile(z, 0.5)), float(np.quantile(z, 0.95))) if len(z) > 250 else (0.62, 2.0)


def headline(c: Ctx, d: dict) -> str:
    v = d.get("v_line") or {}
    if "next" not in v:
        return ""
    word = "louder than usual" if v["place"] > 0.8 else "quieter than usual" if v["place"] < 0.2 else "about as loud as usual"
    return f"{c.s.label} is {word}. The next month looks like {c.say(v['next'], c.s.per_year)} {c.said_unit}, against {c.say(v['now'], c.s.per_year)} over the last one"


@card("name", "v_line", {"v_line": out("Volatility and what comes next", date=("Day", DATE, "x"), now=("So far", PCT, "value"), said=("Forecast", PCT, "value"), lo=("Low", PCT, "low"), hi=("High", PCT, "high")), "v_ahead": out("Forecast by horizon", over=("Over the next", TEXT, "group"), vol=("Volatility", PCT, "value"), low50=("Half the time from", PCT, "low"), high50=("to", PCT, "high"), low90=("9 times in 10 from", PCT, "low"), high90=("to ", PCT, "high"), move=("Usual move", PCT, "value"), held50=("Half range held", PCT, "value"), held90=("9 in 10 held", PCT, "value"), worst=("Held when it was loudest", PCT, "value"))},
      (SPANS, Opt("days", "Days in each point", 21, 2, 252, 1, unit="days")), ("span",))
def line(c: Ctx, o: dict) -> Answer:
    """The day's range and the gap from the last close, averaged over the days you set. Ahead of today is our forecast: one regression for all names of the market on the last day, week, month and year, how loud the market is, and any company results that are due. The band is where 9 in 10 past outcomes fell around such a forecast; how often it held is in the table."""
    a, s = Answer(), c.s
    now = s.rolling(o["days"], c.kind)
    k = since(s.dates, o["span"])
    rows = [{**r, "said": None, "lo": None, "hi": None} for r in rows_of(s.dates[k:], 1000, now=c.u(now[k:], s.per_year))]
    if not np.isfinite(s.said[21][-1]):
        raise ValueError(f"{s.label} has too few days for a forecast")
    ahead, i = [], len(s.dates) - 1
    vol = lambda v: c.u(math.sqrt(v * s.per_year), s.per_year)
    step = pd.offsets.Day if s.family == "coin" else pd.offsets.BDay
    for h in forecast.HORIZONS:
        b, y, f = s.bands(h), s.outcome(h), s.said[h]
        ok = np.isfinite(y) & np.isfinite(f)
        ok[: min(500, len(ok) // 3)] = False
        q = np.flatnonzero(ok)
        if not len(q):
            continue
        in90, in50 = (y[q] >= b[q, 0]) & (y[q] <= b[q, 4]), (y[q] >= b[q, 1]) & (y[q] <= b[q, 3])
        loud = y[q] >= np.quantile(y[q], 0.95)
        ahead.append({"over": forecast.SAID[h].removeprefix("Next ").capitalize(), "vol": vol(b[i, 2]), "low50": vol(b[i, 1]), "high50": vol(b[i, 3]), "low90": vol(b[i, 0]), "high90": vol(b[i, 4]), "move": math.sqrt(f[i] * h) * 0.8, "held50": in50.mean(), "held90": in90.mean(), "worst": in90[loud].mean()})
        rows.append({"date": (s.dates[-1] + step(h)).strftime("%Y-%m-%d"), "now": None, "said": vol(b[i, 2]), "lo": vol(b[i, 0]), "hi": vol(b[i, 4])})
    put(a, "v_line", rows, lines(("now", f"Last {o['days']} days"), ("said", "Forecast", {"dash": True}), fmt=c.fmt, band=("lo", "hi", "9 times in 10"), regions=[{"from": str(s.dates[-1].date()), "to": rows[-1]["date"]}], unit=c.said_unit))
    mid, far = usual_day(s)
    d1, m1 = math.sqrt(s.said[1][i]), s.likely(21)
    at = looks.rank_now(now[np.isfinite(now)][-5 * s.per_year :])
    tell(a, (pc(mid * d1, 1), f"A usual day, {money(mid * d1 * c.hold, s.currency)} on {money(c.hold, s.currency)}"), (pc(far * d1, 1), "One day in twenty is larger"), (c.say(m1, s.per_year), f"Next month, {c.said_unit}"), (pc(at, 0), "Of the past five years was quieter"),
         key="v_line", now=float(now[-1]), next=m1, place=at, usual=mid * d1, far=far * d1, days=len(s.dates), **{"from": str(s.dates[0].date()), "to": str(s.dates[-1].date())})
    f = c.fmt
    put(a, "v_ahead", ahead, table("over", *({"key": x, "fmt": f} for x in ("vol", "low50", "high50", "low90", "high90")), {"key": "move", "fmt": "pct1"}, "held50", "held90", "worst"))
    if s.mixed:
        c.notes.append("A mix has closing prices only, so its days are measured from closes.")
    return a


@card("name", "v_measures", {"v_measures": out("Ways to measure it", way=("Measure", TEXT, "group"), vol=("Volatility", PCT, "value"), lo=("From", PCT, "low"), hi=("To", PCT, "high"), worth=("Worth in days of closes", COUNT, "value"), past=("Over all its days", PCT, "value"))},
      (Opt("days", "Days", 21, 5, 252, 1, unit="days"),))
def measures(c: Ctx, o: dict) -> Answer:
    """The same days measured five ways, each with the 90% range that so few days leave. The day's high and low say far more than its close: the column on the right is how many days of closing prices would be as exact, found from how much each measure jumps about on this name."""
    a, s, n, rows = Answer(), c.s, o["days"], []
    if s.mixed:
        raise ValueError("A mix has no high and low of its own, so there is only one way to measure it")
    noise = {}
    for k, (said, _) in KINDS.items():
        v = s.variance(k)
        level = models.mean_of(s.v, 21)
        z = (v[21:] / np.r_[level[20:-1]])[-2500:]
        noise[k] = float(np.var(np.minimum(z / z.mean(), 50)))
        lo, hi = looks.spread_of_mean(v[-n:], 1)
        rows.append({"key": k, "way": said, "vol": math.sqrt(v[-n:].mean() * s.per_year), "lo": math.sqrt(lo * s.per_year), "hi": math.sqrt(hi * s.per_year), "past": math.sqrt(v.mean() * s.per_year)})
    yz = lambda i: _yang_zhang(s, i)
    its = np.arange(len(s.dates) - n, len(s.dates))
    rng = np.random.default_rng(3)
    drawn = [yz(rng.choice(its, n)) for _ in range(400)]
    rows.insert(1, {"key": "yz", "way": "Yang and Zhang", "vol": math.sqrt(yz(its) * s.per_year), "lo": math.sqrt(np.quantile(drawn, 0.05) * s.per_year), "hi": math.sqrt(np.quantile(drawn, 0.95) * s.per_year), "past": math.sqrt(yz(np.arange(1, len(s.dates))) * s.per_year)})
    for r in rows:
        r["worth"] = round(n * noise["close"] / noise[r["key"]]) if r["key"] in noise else None
        for x in ("vol", "lo", "hi", "past"):
            r[x] = c.u(r[x], s.per_year)
    put(a, "v_measures", rows, forest("way", "vol", "lo", "hi", c.fmt, note="worth", zero=False, refs=None))
    tell(a, (f"{noise['close'] / noise['range']:.1f} times", "As exact as closing prices, for the same days"))
    return a


def _yang_zhang(s, its) -> float:
    g, u, d, x = s.gap[its], np.log(s.high[its] / s.open[its]), np.log(s.low[its] / s.open[its]), np.log(s.close[its] / s.open[its])
    n = len(its)
    k = 0.34 / (1.34 + (n + 1) / (n - 1))
    return float(g.var(ddof=1) + k * x.var(ddof=1) + (1 - k) * (u * (u - x) + d * (d - x)).mean())


@card("name", "v_cone", {"v_cone": out("Cone", span=("Days", COUNT, "x"), least=("Lowest", PCT, "low"), low=("Low quarter", PCT, "low"), mid=("Middle", PCT, "value"), high=("High quarter", PCT, "high"), most=("Highest", PCT, "high"), now=("Now", PCT, "value"), said=("Forecast", PCT, "value"), place=("Place", PCT, "value"))},
      (choice("past", "Compared with", "10", ("3", "3 years"), ("10", "10 years"), ("0", "All its past")),))
def cone(c: Ctx, o: dict) -> Answer:
    """For each length of stretch, the lowest, usual and highest volatility it has had, and where it is now. A longer stretch swings less, so a month at 40% is less rare than a year at 40%. Stretches overlap; the ranks count days, not separate stretches."""
    a, s, rows = Answer(), c.s, []
    v = s.variance(c.kind)
    k = since(s.dates, o["past"])
    for n in (5, 10, 21, 42, 63, 126, 252):
        x = np.sqrt(models.mean_of(v, n) * s.per_year)[max(k, n) :]
        x = x[np.isfinite(x)]
        if len(x) < 2 * n:
            continue
        q = c.u(np.quantile(x, [0, 0.25, 0.5, 0.75, 1]), s.per_year)
        f = np.interp(n, forecast.HORIZONS, [s.likely(h) for h in forecast.HORIZONS]) if n <= 126 else np.nan
        rows.append({"span": n, "least": q[0], "low": q[1], "mid": q[2], "high": q[3], "most": q[4], "now": c.u(x[-1], s.per_year), "said": c.u(float(f), s.per_year) if f > 0 else None, "place": looks.rank_now(x)})
    if not rows:
        raise ValueError(f"{s.label} has too few days")
    put(a, "v_cone", rows, curve("span", ("mid", "Middle", {"lo": "low", "hi": "high"}), ("most", "Highest", {"dash": True}), ("least", "Lowest", {"dash": True}), ("now", "Now"), ("said", "Forecast", {"dash": True}), fmt=c.fmt, x_said="Days", log_x=True, log=True))
    m = next((r for r in rows if r["span"] == 21), rows[0])
    tell(a, (c.fmt and pc(m["place"], 0), f"Of all {m['span']}-day stretches were quieter"))
    return a


@card("name", "v_night", {"v_night": out("Night and day", date=("Day", DATE, "x"), night=("Night", PCT, "value"), day=("Day", PCT, "value"), share=("Share at night", PCT, "value"))},
      (Opt("days", "Days in each point", 126, 21, 504, 1, unit="days"), SPANS))
def night(c: Ctx, o: dict) -> Answer:
    """Movement between the close and the next open, against movement while the market trades. The market is open about a quarter of the hours."""
    a, s = Answer(), c.s
    if s.mixed or s.family == "coin":
        raise ValueError("This trades around the clock, so it has no night" if s.family == "coin" else "A mix has no open of its own")
    g = models.mean_of(s.gap**2, o["days"])
    d = models.mean_of(np.maximum(s.v - s.gap**2, 0), o["days"])
    k = since(s.dates, o["span"])
    put(a, "v_night", rows_of(s.dates[k:], night=c.u(np.sqrt(g * s.per_year), s.per_year)[k:], day=c.u(np.sqrt(d * s.per_year), s.per_year)[k:], share=(g / (g + d))[k:]), lines(("day", "While open"), ("night", "While closed"), fmt=c.fmt))
    all_ = float((s.gap[1:] ** 2).sum() / s.v[1:].sum())
    tell(a, (pc(g[-1] / (g[-1] + d[-1]), 0), "Of its movement comes while the market is closed"), (pc(all_, 0), "Over all its days"))
    return a


BUCKET = {"5": 5, "15": 15, "30": 30, "60": 60}


@card("name", "v_clock", {"v_clock": out("Through the day", minute=("From", COUNT, "x"), usual=("Usual", RATIO, "value"), today=("Last day", RATIO, "value"), left=("Still to come", PCT, "value"))},
      (choice("size", "Bars", "30", ("5", "5 minutes"), ("15", "15 minutes"), ("30", "30 minutes"), ("60", "1 hour")), choice("over", "Past", "60", ("20", "20 days"), ("60", "60 days"), ("500", "2 years, by the hour"))), ("size",))
def clock(c: Ctx, o: dict) -> Answer:
    """The size of the move in each part of the day, as a share of an average part, from the last 60 days of 5 minute bars. The last day is drawn over it. The first bar holds the gap from the night only if you compare it with the close before; here it does not."""
    a, s = Answer(), c.s
    long = o["over"] == "500"
    t = files.table("bars_60m" if long else "bars_5m")
    t = t[t["ticker"] == s.name]
    if t.empty:
        raise ValueError(f"There are no bars within the day for {s.label}. They are kept for the names that trade most")
    size = 60 if long else BUCKET[o["size"]]
    t = t.assign(day=t["at"].dt.normalize())
    days = t["day"].unique()[-(500 if long else int(o["over"])) :]
    t = t[t["day"].isin(days)]
    u, d = np.log(t["high"] / t["open"]), np.log(t["low"] / t["open"])
    x = np.log(t["close"] / t["open"])
    t = t.assign(v=np.maximum(0.5 * (u - d) ** 2 - 0.386 * x * x, 0), slot=((t["at"] - t["day"]).dt.total_seconds() // 60 // size * size).astype(int))
    g = t.groupby(["day", "slot"])["v"].sum().unstack()
    g = g.loc[:, g.notna().mean() > 0.5]
    use = np.sqrt((g.iloc[:-1].fillna(0) if len(g) > 3 else g).mean())
    scale = float(np.sqrt((use**2).mean()))
    last = np.sqrt(g.iloc[-1]) / scale
    share = (use**2).cumsum() / (use**2).sum()
    rows = [{"minute": int(m), "at": f"{m // 60}:{m % 60:02d}", "usual": float(use[m] / scale), "today": float(last[m]) if np.isfinite(last[m]) else None, "left": float(1 - share[m])} for m in g.columns]
    put(a, "v_clock", rows, curve("minute", ("usual", "Usual"), ("today", f"{pd.Timestamp(days[-1]):%-d %b}"), fmt="x", fx="clock", refs=[ref(1, "Average")]))
    first = rows[0]
    half = next(r["at"] for r in rows if r["left"] <= 0.5)
    tell(a, (f"{first['usual']:.1f} times", f"An average part of the day, from {first['at']}"), (half, "Half of the day's movement is over by then"), **{"from": str(pd.Timestamp(days[0]).date()), "to": str(pd.Timestamp(days[-1]).date()), "days": len(days)})
    return a


@card("name", "v_season", {"v_season": out("Loud and quiet days", what=("When", TEXT, "group"), more=("Against its usual", PCT, "value"), lo=("From", PCT, "low"), hi=("To", PCT, "high"), days=("Days", COUNT, "value"))},
      (choice("by", "By", "kind", ("kind", "Kind of day"), ("week", "Day of the week"), ("month", "Month")),), ("by",))
def season(c: Ctx, o: dict) -> Answer:
    """How much louder each kind of day is than the 21 days around it, with a 90% range. Where the range crosses zero it cannot be told from chance."""
    a, s = Answer(), c.s
    # against the days around it, so that a year of crisis does not decide it
    z = pd.Series(s.v)
    usual = z.rolling(21, center=True, min_periods=11).mean().to_numpy()
    q = np.minimum(s.v / usual, 25)
    d, groups = s.dates, {}
    if o["by"] == "week":
        groups = {n: d.weekday == i for i, n in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"))}
    elif o["by"] == "month":
        year = z.rolling(252, center=True, min_periods=126).mean().to_numpy()
        q = np.minimum(s.v / year, 25)
        groups = {pd.Timestamp(2020, m, 1).strftime("%B"): d.month == m for m in range(1, 13)}
    else:
        if s.reports.any():
            groups["Company results"] = s.reports
        for k in ("fed", "inflation", "jobs", "expiry", "quarter"):
            groups[days_of.KINDS[k]] = np.isin(d, days_of.known(k))
        gap = np.busday_count(d[:-1].to_numpy().astype("datetime64[D]"), d[1:].to_numpy().astype("datetime64[D]")) > 1
        groups["Before a holiday"], groups["After a holiday"] = np.r_[gap, False], np.r_[False, gap]
        groups["After a weekend"] = np.r_[False, np.diff(d.to_numpy()).astype("timedelta64[D]").astype(int) == 3]
    rows = []
    for n, on in groups.items():
        x = q[np.asarray(on)]
        if len(x) < 15:
            continue
        lo, hi = looks.spread_of_mean(x, 1)
        rows.append({"what": n, "more": math.sqrt(x.mean()) - 1, "lo": math.sqrt(lo) - 1, "hi": math.sqrt(hi) - 1, "days": len(x)})
    if not rows:
        raise ValueError("There are too few of these days")
    put(a, "v_season", rows, forest("what", "more", "lo", "hi", "spct0", note="days"))
    top = max(rows, key=lambda r: r["lo"])
    if top["lo"] > 0:
        tell(a, (f"+{top['more'] * 100:.0f}%", f"{top['what']}, against the days around it"))
    return a


@card("name", "v_sides", {"v_sides": out("After a fall and after a rise", size=("Move", TEXT, "group"), fall=("After a fall", PCT, "was"), rise=("After a rise", PCT, "value"), falls=("Falls", COUNT, "value"), rises=("Rises", COUNT, "value"))},
      (choice("next", "Over the next", "5", ("1", "Day"), ("5", "Week"), ("21", "Month")),), ("next",))
def after_sides(c: Ctx, o: dict) -> Answer:
    """What volatility did after moves of the same size, down and up, against the month before. Sizes are in steps of the day's own forecast."""
    a, s, h = Answer(), c.s, int(o["next"])
    f, y = np.sqrt(s.said[1]), s.outcome(h)
    z = np.r_[np.nan, s.r[1:] / f[:-1]]
    base = np.r_[np.nan, models.mean_of(s.v, 21)[:-1]]
    more = y / base
    rows = []
    for lo, hi, said in ((0, 0.5, "Under half a usual day"), (0.5, 1, "Up to a usual day"), (1, 2, "1 to 2 usual days"), (2, 3, "2 to 3"), (3, 99, "More than 3")):
        d, u = ((z <= -lo) & (z > -hi), (z >= lo) & (z < hi))
        x, w = more[d & np.isfinite(more)], more[u & np.isfinite(more)]
        if min(len(x), len(w)) >= 8:
            rows.append({"size": said, "fall": math.sqrt(np.minimum(x, 30).mean()) - 1, "rise": math.sqrt(np.minimum(w, 30).mean()) - 1, "falls": len(x), "rises": len(w)})
    if not rows:
        raise ValueError(f"{s.label} has too few days")
    from .base import pairs

    put(a, "v_sides", rows, pairs("size", "fall", "rise", "After a fall", "After a rise", "spct0"))
    r = s.r[1:]
    dn, up = (float(np.sqrt((r[-252:][k] ** 2).sum() / min(len(r), 252) * 2 * s.per_year)) for k in (r[-252:] < 0, r[-252:] > 0))
    tell(a, (c.say(dn, s.per_year), "Volatility of falls, past year"), (c.say(up, s.per_year), "Volatility of rises"))
    return a


@card("name", "v_big", {"v_big": out("Largest days", date=("Day", DATE, "x"), move=("Move", PCT, "value"), steps=("Usual days", RATIO, "value"), market=("Market", PCT, "value"), why=("What was on", TEXT, "group"))},
      (Opt("count", "Days", 10, 5, 40, 1), choice("by", "Largest by", "steps", ("move", "Size"), ("steps", "Size against what was usual then")), choice("span", "Within", "10", ("1", "1 year"), ("3", "3 years"), ("10", "10 years"), ("0", "All"))), ("by",))
def big(c: Ctx, o: dict) -> Answer:
    """The largest days, with what was on: results filed with the SEC that day or the evening before, a Fed, inflation or jobs day, or a market that itself moved more than twice its usual day."""
    a, s = Answer(), c.s
    k = max(since(s.dates, o["span"]), 1)
    f = np.sqrt(s.said[1])
    z = np.r_[np.nan, s.r[1:] / f[:-1]]
    m = subject(MARKET.get(s.family, "SPY"))
    mr = pd.Series(m.r, m.dates).reindex(s.dates).to_numpy()
    mz = pd.Series(np.r_[np.nan, m.r[1:] / np.sqrt(m.said[1])[:-1]], m.dates).reindex(s.dates).to_numpy()
    score = np.abs(z if o["by"] == "steps" else s.r)
    score = np.where(np.isfinite(score), score, 0)[k:]
    top = np.sort(np.argsort(-score)[: o["count"]] + k)[::-1]
    kinds = {k_: set(days_of.known(k_)) for k_ in ("fed", "inflation", "jobs")} if files.path("events").exists() else {}
    rows = []
    for i in top:
        why = [w for w, on in (("Results", bool(s.reports[i])), *((days_of.KINDS[k_], s.dates[i] in d) for k_, d in kinds.items()), ("The market", s.name != m.name and abs(mz[i]) > 2)) if on]
        rows.append({"date": str(s.dates[i].date()), "move": math.exp(s.r[i]) - 1, "steps": abs(z[i]), "market": math.exp(mr[i]) - 1 if np.isfinite(mr[i]) else None, "why": ", ".join(why)})
    put(a, "v_big", rows, table("date", {"key": "move", "fmt": "spct1", "tone": True}, {"key": "steps", "fmt": "f1", "heat": True}, {"key": "market", "fmt": "spct1", "tone": True}, "why"))
    v = s.v[k:]
    left = np.delete(v, top - k)
    tell(a, (pc(1 - left.sum() / v.sum()), f"Of all movement came on these {len(top)} days, of {len(v):,}"), (c.say(math.sqrt(left.mean() * s.per_year), s.per_year), f"Volatility without them, against {c.say(math.sqrt(v.mean() * s.per_year), s.per_year)}"))
    return a


@card("name", "v_jumps", {"v_jumps": out("How much came in a few days", year=("Year", TEXT, "x"), few=("Five largest days", PCT, "value"), rest=("All others", PCT, "value"), vol=("Volatility", PCT, "value"))},
      (Opt("days", "Largest days of a year", 5, 1, 20, 1),))
def jumps(c: Ctx, o: dict) -> Answer:
    """The share of each year's movement that came on its few largest days. If every day were alike, five days would hold 2%."""
    a, s, rows = Answer(), c.s, []
    for y in np.unique(s.dates.year):
        v = np.sort(s.v[s.dates.year == y])[::-1]
        if len(v) >= 100 or y == s.dates[-1].year and len(v) > 40:
            rows.append({"year": str(y), "few": float(v[: o["days"]].sum() / v.sum()), "rest": float(v[o["days"] :].sum() / v.sum()), "vol": c.u(math.sqrt(v.mean() * s.per_year), s.per_year)})
    if not rows:
        raise ValueError("There is no whole year of prices")
    put(a, "v_jumps", rows, bars("year", "few", "pct0", height=340, refs=[ref(o["days"] / 252, "If days were alike")]))
    tell(a, (pc(np.mean([r["few"] for r in rows]), 0), f"Of a year's movement on {o['days']} days, on average"))
    return a


@card("name", "v_shock", {"v_shock": out("After a shock", day=("Days after", COUNT, "x"), mid=("On average", RATIO, "value"), lo=("From", RATIO, "low"), hi=("To", RATIO, "high"))},
      (Opt("size", "A shock is at least", 3, 1.5, 8, 0.5, unit="usual days"), Opt("days", "Days followed", 60, 10, 252, 1, unit="days")))
def shock(c: Ctx, o: dict) -> Answer:
    """Volatility after each shock, against the month before it, averaged over separate shocks with a 90% range. The half-life is the day by which half of the first week's rise is gone."""
    a, s, n = Answer(), c.s, o["days"]
    f = np.sqrt(s.said[1])
    z = np.abs(np.r_[np.nan, s.r[1:] / f[:-1]])
    on = np.flatnonzero(z >= o["size"])
    sep, last = [], -999
    for i in on:
        if i - last >= 21 and i > 30 and i + n < len(s.v):
            sep.append(i)
            last = i
    if len(sep) < 5:
        raise ValueError(f"{s.label} had only {len(sep)} separate shocks of this size. Try a smaller one")
    base = models.mean_of(s.v, 21)
    w = models.mean_of(s.v, 5)
    paths = np.array([w[i + 5 : i + n + 1] / base[i - 1] for i in sep])
    paths = np.minimum(paths, 60)
    rng = np.random.default_rng(3)
    drawn = np.sqrt(np.array([paths[rng.integers(0, len(sep), len(sep))].mean(0) for _ in range(400)]))
    mid = np.sqrt(paths.mean(0))
    rows = [{"day": 5 + i, "mid": mid[i], "lo": float(np.quantile(drawn[:, i], 0.05)), "hi": float(np.quantile(drawn[:, i], 0.95))} for i in range(len(mid))]
    put(a, "v_shock", rows, curve("day", ("mid", "Against the month before", {"lo": "lo", "hi": "hi"}), fmt="x", x_said="Days after", refs=[ref(1, "As before")]))
    under = np.flatnonzero(mid - 1 <= (mid[0] - 1) / 2)
    tell(a, (f"{mid[0]:.1f} times", "The month before, in the first week"), (f"{5 + under[0]} days" if len(under) else f"Over {n} days", "Until half of the rise is gone"), (str(len(sep)), "Separate shocks"))
    return a


@card("name", "v_hangs", {"v_hangs": out("Do loud days follow loud days?", lag=("Days apart", COUNT, "x"), size=("Size of the day", RATIO, "value"), move=("Direction", RATIO, "value"), noise=("Chance alone", RATIO, "high"))},
      (Opt("days", "Days apart, up to", 60, 10, 252, 1),))
def hanging(c: Ctx, o: dict) -> Answer:
    """How alike the size of two days is, by how far apart they are, beside the same for direction. Size hangs together for months; direction hardly at all."""
    a, s = Answer(), c.s
    x, y = looks.hangs(models._log(s.v)[21:], o["days"]), looks.hangs(s.r[1:], o["days"])
    line_ = 1.96 / math.sqrt(len(s.v))
    put(a, "v_hangs", [{"lag": i + 1, "size": x[i], "move": y[i], "noise": line_} for i in range(len(x))], curve("lag", ("size", "Size"), ("move", "Direction"), ("noise", "Chance alone", {"dash": True}), fmt="f2", x_said="Days apart"))
    gone = np.flatnonzero(x < line_)
    w = s.rolling(21)[21::21][-60:]
    tell(a, (f"{gone[0] + 1} days" if len(gone) else f"Over {o['days']} days", "Until size is forgotten"), (pc(float(np.std(np.diff(np.log(w)))), 0), "Its volatility changes by this much from month to month"))
    return a


@card("name", "v_long", {"v_long": out("The level underneath", date=("Month", DATE, "x"), month=("Month", PCT, "value"), level=("Level", PCT, "value"))},
      (choice("ease", "Breaks", "usual", ("few", "Only large ones"), ("usual", "Usual"), ("many", "Small ones too")),))
def long(c: Ctx, o: dict) -> Answer:
    """Monthly volatility, and the level it sat at between breaks. A break is kept where cutting the record in two there explains clearly more than chance would."""
    a, s = Answer(), c.s
    m = pd.Series(s.v, s.dates).groupby(s.dates.to_period("M")).agg(["mean", "size"])
    m = m[m["size"] >= 10]["mean"]
    if len(m) < 24:
        raise ValueError(f"{s.label} has fewer than two years of prices")
    x = np.log(m.to_numpy())
    hang = max(looks.hangs(x, 1)[0], 0)
    step = np.var(np.diff(x)) / 2 * (1 + hang) / (1 - min(hang, 0.9))
    cut = [0, *looks.breaks(x, 6, {"few": 4, "usual": 2, "many": 1}[o["ease"]] * step * math.log(len(x))), len(x)]
    level = np.empty(len(x))
    for p, q in pairwise(cut):
        level[p:q] = m.to_numpy()[p:q].mean()
    d = m.index.to_timestamp()
    put(a, "v_long", rows_of(pd.DatetimeIndex(d), month=c.u(np.sqrt(m.to_numpy() * s.per_year), s.per_year), level=c.u(np.sqrt(level * s.per_year), s.per_year)), lines(("month", "Month", {"muted": True}), ("level", "Level", {"kind": "step"}), fmt=c.fmt))
    tell(a, (c.say(math.sqrt(level[-1] * s.per_year), s.per_year), f"Level since {d[cut[-2]]:%b %Y}"), (str(len(cut) - 2), "Breaks"))
    return a


@card("name", "v_tails", {"v_tails": out("How odd are its odd days?", z=("Size in usual steps", RATIO, "value")), "v_tail_count": out("Days beyond", far=("Beyond", TEXT, "group"), falls=("Falls", COUNT, "value"), rises=("Rises", COUNT, "value"), bell=("A bell curve says", RATIO, "value"))},
      (choice("steps", "Measured in", "said", ("said", "Steps of its forecast"), ("all", "Steps of its average day")),))
def tails(c: Ctx, o: dict) -> Answer:
    """Each day's return in steps of what was forecast for it, against a bell curve. Most fat tails are only loud times; what is left here is real surprise."""
    from scipy import stats

    a, s = Answer(), c.s
    f = np.sqrt(s.said[1])
    z = np.r_[np.nan, s.r[1:] / f[:-1]] if o["steps"] == "said" else (s.r - s.r.mean()) / s.r.std()
    z = z[np.isfinite(z)]
    z = z / z.std() if o["steps"] == "said" else z
    n = len(z)
    if n < 250:
        raise ValueError(f"{s.label} has fewer than a year of days to look at")
    show = np.clip(z, -7, 7)
    its = np.linspace(0, n - 1, min(n, 4000)).astype(int)
    put(a, "v_tails", [{"z": float(v)} for v in np.sort(show)[its]], hist("z", "Steps", "f1", normal=True))
    put(a, "v_tail_count", [{"far": f"{k} steps", "falls": int((z < -k).sum()), "rises": int((z > k).sum()), "bell": float(n * stats.norm.sf(k))} for k in (2, 3, 4, 5, 6)], table("far", "falls", "rises", {"key": "bell", "fmt": "f1"}))
    k3 = int((np.abs(z) > 3).sum())
    tell(a, (f"{k3 / max(n * 2 * stats.norm.sf(3), 1e-9):.0f} times", "As many days beyond 3 steps as a bell curve has"), (number(float(stats.kurtosis(z)), 1), "Fat tails, 0 for a bell curve"), (number(float(stats.skew(z)), 2), "Leaning, below 0 towards falls"), key="v_tails")
    return a


@card("name", "v_drive", {"v_drive": out("What moves it", date=("Day", DATE, "x"), market=("Market", PCT, "value"), sector=("Sector", PCT, "value"), own=("Its own", PCT, "value")), "v_drive_vol": out("In volatility", part=("If only this moved", TEXT, "group"), vol=("Volatility", PCT, "value"))},
      (Opt("days", "Days in each point", 126, 42, 504, 1, unit="days"), SPANS))
def drive(c: Ctx, o: dict) -> Answer:
    """How its variance splits into what the market explains, what its sector adds to that, and what is its own, from a regression over the days you set. The sector is the average of the other shares in it."""
    a, s, n = Answer(), c.s, o["days"]
    m = subject(MARKET.get(s.family, "SPY"))
    if m.name == s.name:
        raise ValueError("This is the market itself")
    t = pd.DataFrame({"y": pd.Series(s.r, s.dates), "m": pd.Series(m.r, m.dates)})
    if s.sector:
        p = market_of("share")
        from app.services.factor_lab.core import market as fm

        of = fm.sector_of()
        its = [j for j, x in enumerate(p.names) if of.get(x) == s.sector and x != s.name]
        r = p.r[:, its]
        cnt = np.isfinite(r).sum(1)
        t["s"] = pd.Series(np.nansum(np.clip(r, -0.25, 0.25), 1) / np.maximum(cnt, 1), p.dates).where(pd.Series(cnt >= 5, p.dates))
    t = t.dropna()
    if len(t) < n + 20:
        raise ValueError("There are too few days shared with the market")
    x = t["s"] - _slope(t["s"], t["m"], n) * t["m"] if "s" in t else None
    bm = _slope(t["y"], t["m"], n)
    vy, vm = t["y"].rolling(n).var(), t["m"].rolling(n).var()
    pm = (bm**2 * vm / vy).clip(0, 1)
    ps = ((_slope(t["y"], x, n) ** 2 * x.rolling(n).var() / vy).clip(0, 1) if x is not None else pm * 0).clip(upper=1 - pm)
    own = 1 - pm - ps
    ok = pm.notna() & ps.notna()
    d = pd.DatetimeIndex(t.index[ok])
    k = since(d, o["span"])
    put(a, "v_drive", rows_of(d[k:], 800, market=pm[ok].to_numpy()[k:], sector=ps[ok].to_numpy()[k:], own=own[ok].to_numpy()[k:]), stack(("market", "Market"), ("sector", "Sector"), ("own", "Its own")))
    all_ = math.sqrt(float(vy.iloc[-1]) * s.per_year)
    put(a, "v_drive_vol", [{"part": q, "vol": c.u(all_ * math.sqrt(max(float(w[ok].iloc[-1]), 0)), s.per_year)} for q, w in (("Market", pm), ("Sector", ps), ("Its own", own)) if q != "Sector" or s.sector] + [{"part": "All together", "vol": c.u(all_, s.per_year)}], bars("part", "vol", c.fmt, flat=True))
    tell(a, (pc(float(own[ok].iloc[-1]), 0), "Is its own"), (number(float(bm.dropna().iloc[-1]), 2), "Beta to the market"), key="v_drive")
    return a


def _slope(y: pd.Series, x: pd.Series, n: int) -> pd.Series:
    return y.rolling(n).cov(x) / x.rolling(n).var()


@card("name", "v_alike", {"v_alike": out("Loud when it is loud", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), alike=("Together", RATIO, "value"), vol=("Its volatility", PCT, "value"), sector=("Sector", TEXT, "group"))},
      (choice("show", "Show", "most", ("most", "Most alike"), ("least", "Least alike")), Opt("years", "Over", 3, 1, 10, 1, unit="years"), Opt("count", "Names", 12, 5, 40, 1)), ("show",))
def alike(c: Ctx, o: dict) -> Answer:
    """Names whose volatility rises and falls with this one: weekly changes in the log of volatility, side by side. It says nothing about whether their prices move the same way."""
    a, s = Answer(), c.s
    fam = "share" if s.mixed or s.family in ("fund", "world") else s.family
    p = market_of(fam)
    k = o["years"] * p.per_year
    v = p.v[-k:]
    wk = len(v) // 5
    v = v[-wk * 5 :].reshape(wk, 5, -1)
    full = np.isfinite(v).all(1).mean(0) > 0.95
    x = np.log(np.maximum(np.nan_to_num(v[:, :, full]).sum(1) / np.maximum(np.isfinite(v[:, :, full]).sum(1), 1), 1e-8))
    ends = p.dates[-wk * 5 :][4::5]
    mine = pd.Series(np.log(np.maximum(models.mean_of(s.v, 5), 1e-9)), s.dates).reindex(ends, method="ffill").to_numpy()
    dx, dm = np.diff(x, axis=0), np.diff(mine)
    ok = np.isfinite(dm) & np.isfinite(dx).all(1)
    dx, dm = dx[ok] - dx[ok].mean(0), dm[ok] - dm[ok].mean()
    if len(dm) < 30:
        raise ValueError("There are too few shared weeks")
    q = dm @ dx / np.sqrt((dm @ dm) * (dx**2).sum(0) + 1e-300)
    its = np.flatnonzero(full)
    order = np.argsort(-q if o["show"] == "most" else q)
    f = forecast.forecasts(fam)
    from app.services.factor_lab.core import market as fm

    of = fm.sector_of()
    rows = [{"name": p.names[its[i]], "said": p.label(p.names[its[i]]), "alike": float(q[i]), "vol": c.u(float(f.likely(21)[its[i]]), p.per_year), "sector": of.get(p.names[its[i]], "")} for i in order if p.names[its[i]] != s.name and f.last[its[i]] >= 0][: o["count"]]
    put(a, "v_alike", rows, table("name", "said", {"key": "alike", "fmt": "f2", "heat": True}, {"key": "vol", "fmt": c.fmt}, "sector", link="name"))
    return a


@card("name", "v_adds", {"v_adds": out("In my portfolio", weight=("Share in this name", PCT, "x"), vol=("Volatility of the whole", PCT, "value"))},
      (Opt("days", "Days", 252, 60, 1260, 1, unit="days"), Opt("most", "Up to", 0.5, 0.1, 1, 0.05, kind="share")))
def adds(c: Ctx, o: dict) -> Answer:
    """What happens to the volatility of your portfolio as more of it goes into this name, the rest shrinking alike. The level is our forecast for the next month; how things move together is from the days you set."""
    from .mine import book

    a, s = Answer(), c.s
    b = book(c)
    r = pd.concat([pd.Series(s.r, s.dates, name="n"), pd.Series(b.r, b.dates, name="b")], axis=1, join="inner").dropna().iloc[-o["days"] :]
    if len(r) < 40:
        raise ValueError("Your portfolio and this name share too few days")
    vn, vb = (x.likely(21) for x in (s, b))
    rho = float(r["n"].corr(r["b"]))
    w = np.linspace(0, o["most"], 41)
    v = np.sqrt((w * vn) ** 2 + ((1 - w) * vb) ** 2 + 2 * w * (1 - w) * rho * vn * vb)
    put(a, "v_adds", [{"weight": float(x), "vol": c.u(float(y), 252)} for x, y in zip(w, v, strict=True)], curve("weight", ("vol", "The whole"), fmt=c.fmt, fx="pct0", x_said=f"In {s.name}", refs=[ref(c.u(vb, 252), "As it is")]))
    best = int(np.argmin(v))
    tell(a, (pc(float(w[best]), 0), f"Gives the calmest whole, {c.say(float(v[best]))}"), (number(rho, 2), "Moves with your portfolio"))
    return a


@card("name", "v_several", {"v_several": out("Beside others", "dataTable", date=("Day", DATE, "x"))},
      (Opt("list", "Names", "QQQ, GLD, TLT", kind="text"), choice("as_", "Show", "usual", ("usual", "Against its own usual"), ("vol", "Volatility")), Opt("days", "Days in each point", 21, 5, 252, 1, unit="days"), SPANS), ("list", "as_"))
def several(c: Ctx, o: dict) -> Answer:
    """Several names on one chart, each against its own average over all its days, so a quiet utility and a loud biotech can be compared."""
    a = Answer()
    who = [c.s, *(subject(n) for n in names(o["list"], 8))]
    cols = {}
    for s in who:
        v = pd.Series(s.rolling(o["days"], c.kind), s.dates)
        cols[s.name] = v / math.sqrt(s.v.mean() * s.per_year) if o["as_"] == "usual" else c.u(v, s.per_year)
    t = pd.DataFrame(cols).sort_index().ffill(limit=5)
    d = pd.DatetimeIndex(t.index)
    k = since(d, o["span"])
    keys = {n: f"s{i}" for i, n in enumerate(t.columns)}
    put(a, "v_several", rows_of(d[k:], 900, **{keys[n]: t[n].to_numpy()[k:] for n in t.columns}), lines(*((keys[n], s.label if len(s.label) < 24 else n) for n, s in zip(t.columns, who, strict=False)), fmt="x" if o["as_"] == "usual" else c.fmt, refs=[ref(1, "Its usual")] if o["as_"] == "usual" else []))
    return a


@card("name", "v_said", {"v_said": out("What we said and what came", date=("Said on", DATE, "x"), said=("Said", PCT, "value"), came=("Came", PCT, "value"), lo=("Low", PCT, "low"), hi=("High", PCT, "high"))},
      (choice("h", "Over the next", "21", *((str(h), forecast.SAID[h].removeprefix("Next ").capitalize()) for h in forecast.HORIZONS)), SPANS), ("h",))
def was_said(c: Ctx, o: dict) -> Answer:
    """Each day's forecast as it would have been made on that day, with its 9 in 10 range, against what then came. Both lines are dated on the day of the forecast."""
    a, s, h = Answer(), c.s, int(o["h"])
    f, y, b = s.said[h], s.outcome(h), s.bands(h)
    k = max(since(s.dates, o["span"]), int(np.argmax(np.isfinite(f))))
    vol = lambda x: c.u(np.sqrt(x * s.per_year), s.per_year)
    put(a, "v_said", rows_of(s.dates[k:], 1000, said=vol(b[:, 2])[k:], came=vol(y)[k:], lo=vol(b[:, 0])[k:], hi=vol(b[:, 4])[k:]), lines(("came", "Came"), ("said", "Said"), fmt=c.fmt, band=("lo", "hi", "9 times in 10")))
    ok = np.isfinite(y[k:]) & np.isfinite(f[k:])
    x, z = f[k:][ok], y[k:][ok]
    old = models.mean_of(s.v, 21)[k:][ok]
    better = 1 - forecast.qlike(x, z).mean() / forecast.qlike(old, z).mean()
    tell(a, (pc(((z >= b[k:, 0][ok]) & (z <= b[k:, 4][ok])).mean(), 0), "Inside the range"), (pc(better, 0), "Less error than the last 21 days carried on", "up" if better > 0 else "down"), (f"{math.sqrt(z.mean() / x.mean()):.2f}", "Average that came over average said, 1 is right"))
    return a
