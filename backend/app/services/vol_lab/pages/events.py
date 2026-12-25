"""Events: what does this date add?"""

from __future__ import annotations

import math

from ..core import chains, dates, forecast, looks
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
    heat,
    lines,
    names,
    np,
    out,
    pc,
    pd,
    put,
    ref,
    subject,
    table,
    tell,
)

INPUTS["events"] = ()
KINDS = (("results", "Its results"), *((k, dates.KINDS[k]) for k in ("fed", "inflation", "jobs", "output", "election", "expiry", "quarter")), ("own", "My dates"))


def headline(c: Ctx, d: dict) -> str:
    x = d.get("ve_results") or {}
    if x.get("usual"):
        return f"{c.s.label} usually moves {x['usual']:.1%} on its results, {x['times']:.1f} times an ordinary day" + (f". The next are likely on {x['next']}" if x.get("next") else "")
    x = d.get("ve_kinds") or {}
    return f"{x['top']} moves {x['of']} most" if x.get("top") else ""


def own_dates(text: str) -> pd.DatetimeIndex:
    d = pd.to_datetime(pd.Series([x for x in text.replace(",", " ").replace(";", " ").split()]), errors="coerce").dropna()
    if len(d) < 3:
        raise ValueError("Give at least three dates, such as 2020-03-15 2022-06-10")
    return pd.DatetimeIndex(d.dt.normalize().unique()).sort_values()


def rows_on(s, kind: str, text: str = "") -> np.ndarray:
    """The rows of a name's days on which this kind of date was answered."""
    if kind == "results":
        i = np.flatnonzero(s.reports)
        if not len(i):
            raise ValueError(f"No results of {s.label} are here. They are known for US companies, from their filings")
        return i
    d = own_dates(text) if kind == "own" else dates.known(kind)
    i = np.searchsorted(s.dates, d)
    ok = (i < len(s.dates)) & (i > 0)
    i, d = i[ok], d[ok]
    return np.unique(i[(s.dates[i] - d).days <= 4])


@card("events", "ve_results", {"ve_results": out("Its results", month=("Answered in", TEXT, "x"), move=("Move", PCT, "value"), size=("Size", PCT, "value")), "ve_results_table": out("Each time", date=("Answered on", DATE, "x"), when=("Out", TEXT, "group"), move=("Move", PCT, "value"), steps=("Ordinary days", RATIO, "value"), gap=("At the open", PCT, "value"), rest=("After it", PCT, "value"), week=("Next 5 days", PCT, "value"))},
      (Opt("count", "Reports", 20, 4, 60, 1),))
def results(c: Ctx, o: dict) -> Answer:
    """How the market answered each of the company's results: the day of the filing, or the next one when it came after the close. An ordinary day is what was forecast for that day without results."""
    a, s = Answer(), c.s
    i = rows_on(s, "results")[-o["count"] :]
    hour = _hours(s)
    f = np.sqrt(_plain(s))
    c_ = s.close
    rows = []
    for k in i:
        rows.append({"month": f"{s.dates[k]:%b %y}", "date": str(s.dates[k].date()), "when": hour.get(k, ""), "move": float(c_[k] / c_[k - 1] - 1), "size": abs(float(c_[k] / c_[k - 1] - 1)), "steps": abs(float(s.r[k] / f[k - 1])), "gap": math.expm1(s.gap[k]), "rest": float(c_[k] / s.open[k] - 1), "week": float(c_[k + 5] / c_[k] - 1) if k + 5 < len(c_) else None})
    put(a, "ve_results", rows, bars("month", "move", "spct0", signed=True))
    put(a, "ve_results_table", rows[::-1], table("date", "when", {"key": "move", "fmt": "spct1", "tone": True}, {"key": "steps", "fmt": "f1", "heat": True}, {"key": "gap", "fmt": "spct1", "tone": True}, {"key": "rest", "fmt": "spct1", "tone": True}, {"key": "week", "fmt": "spct1", "tone": True}))
    size = np.array([r["size"] for r in rows])
    plain = float(np.mean(np.abs(s.r[-504:][~s.reports[-504:]])))
    nxt = dates.next_report(s.name)
    tell(a, (pc(size.mean(), 1), f"Usual move, {size.mean() / plain:.1f} times an ordinary day"), (pc(size.max(), 1), "Largest"), (f"{sum(r['move'] > 0 for r in rows)} of {len(rows)}", "Were rises"), (f"{nxt:%-d %b %Y}" if nxt is not None else None, "Next ones are likely"), key="ve_results", usual=float(size.mean()), times=float(size.mean() / plain), next=f"{nxt:%-d %b}" if nxt is not None else None)
    return a


def _hours(s) -> dict[int, str]:
    e = dates.reports(s.family)[2]
    g = e[e["ticker"] == s.name]
    at = {int(r): i for i, r in enumerate(s.rows)}
    return {at[int(r)]: "After the close" if t.hour >= 16 else "Before the open" if t.hour * 60 + t.minute < 570 else "During the day" for r, t in zip(g["row"], g["at"], strict=True) if int(r) in at}


def _plain(s) -> np.ndarray:
    """The forecast of the next day's variance with nothing due."""
    if s.mixed:
        return s.said[1]
    fc = forecast.forecasts(s.family)
    want = dates.reports(s.family)[1]
    n = want[s.rows + 1, s.col] if want.any() else np.zeros(len(s.rows))
    return s.said[1] / (1 + fc.adds[s.rows, s.col] * n)


@card("events", "ve_ahead", {"ve_ahead": out("The next days, one by one", date=("Day", DATE, "x"), plain=("Ordinary", PCT, "value"), event=("With what is due", PCT, "value"), what=("Due", TEXT, "group"))},
      (Opt("days", "Days ahead", 45, 10, 120, 1),))
def ahead(c: Ctx, o: dict) -> Answer:
    """What each coming day is likely to move, a usual day in percent, with the days that hold something marked: results from the company's own history, and Fed, inflation and jobs days from how they moved this name before. A month that holds a report is not the same month."""
    a, s = Answer(), c.s
    from .name import usual_day

    mid = usual_day(s)[0]
    p0 = float(_plain(s)[-1])
    h = np.array(forecast.HORIZONS)
    w = np.array([float(s.said[x][-1]) for x in h])
    fc = forecast.forecasts(s.family) if not s.mixed else None
    add = float(fc.adds[s.rows[-1], s.col]) if fc and s.family == "share" else 0.0
    want = dates.reports(s.family)[1] if fc and s.family == "share" else None
    if want is not None:
        n = np.array([want[s.rows[-1] + 1 : s.rows[-1] + 1 + x, s.col].sum() for x in h])
        w = w / (1 + add * n / h)
    w[0] = p0
    total = np.interp(np.arange(1, o["days"] + 1), h, w * h)
    day = np.maximum(np.diff(np.r_[0, total]), 0.2 * p0)
    coming = dates.coming(s.family, s.dates[-1], o["days"])
    extra, what = np.zeros(o["days"]), [""] * o["days"]
    for k in ("fed", "inflation", "jobs", "election"):
        if not files.path("events").exists():
            break
        if not len(due := _coming(k, coming[-1])):
            continue
        try:
            more = max(_extra(s, k)[0] ** 2 - 1, 0)
        except ValueError:
            continue  # too few such days in its life
        for d in due:
            i = int(np.searchsorted(coming, d))
            if i < len(coming) and coming[i] == d:
                extra[i] += more
                what[i] = ", ".join(x for x in (what[i], dates.KINDS[k]) if x)
    if want is not None:
        for i in range(o["days"]):
            if s.rows[-1] + 1 + i < len(want) and want[s.rows[-1] + 1 + i, s.col]:
                extra[i] += add
                what[i] = ", ".join(x for x in (what[i], "Its results, likely") if x)
    rows = [{"date": str(d.date()), "plain": mid * math.sqrt(v), "event": mid * math.sqrt(v * (1 + e)), "what": t} for d, v, e, t in zip(coming, day, extra, what, strict=True)]
    put(a, "ve_ahead", rows, lines(("event", "Usual day, with what is due", {"kind": "bars", "plain": True}), said="what", limits=[0, None]))
    tot, plain = float((day * (1 + extra)).sum()), float(day.sum())
    top = max(rows, key=lambda r: r["event"])
    tell(a, (pc(1 - plain / tot, 0), f"Of the next {o['days']} days' movement comes from what is due"), (f"{pd.Timestamp(top['date']):%-d %b}", f"The largest day, {top['what'] or 'nothing special due'}"), (c.say(math.sqrt(tot / o["days"] * s.per_year), s.per_year), f"Volatility with them, {c.say(math.sqrt(plain / o['days'] * s.per_year), s.per_year)} without"))
    return a


def _coming(kind: str, end: pd.Timestamp) -> pd.DatetimeIndex:
    """Known days to come, and for jobs and inflation, whose calendar is not free to read by program, the usual ones: the first Friday, and the working day of the month they usually fall on."""
    d = dates.known(kind)
    now = pd.Timestamp.today().normalize() - pd.Timedelta(days=5)
    got = d[(d > now) & (d <= end)]
    if kind in ("jobs", "inflation"):
        last = d[d <= now]
        place = 0
        if kind == "inflation" and len(last) > 12:
            place = int(np.median([np.busday_count(np.datetime64(x.replace(day=1), "D"), np.datetime64(x, "D")) for x in last[-24:]]))
        for m in pd.period_range(now, end, freq="M"):
            days = pd.bdate_range(m.start_time, m.end_time)
            x = next(q for q in days if q.weekday() == 4 and not (q.month == 1 and q.day == 1)) if kind == "jobs" else days[min(place, len(days) - 1)]
            if now < x <= end and not any(g.to_period("M") == m for g in d):
                got = got.append(pd.DatetimeIndex([x]))
    return got


def _extra(s, kind: str, text: str = "") -> tuple[float, float, float, int]:
    """How many times an ordinary day this kind of day moves the name, with a 90% range. Ordinary is the average of the 21 days around, without the day itself."""
    i = rows_on(s, kind, text)
    i = i[(i > 12) & (i < len(s.v) - 1)]
    if len(i) < 5:
        raise ValueError("There are fewer than five such days")
    c = np.r_[0, np.cumsum(s.v)]
    lo, hi = np.maximum(i - 10, 0), np.minimum(i + 11, len(s.v))
    q = np.minimum(s.v[i] / ((c[hi] - c[lo] - s.v[i]) / (hi - lo - 1)), 100)
    a, b = looks.spread_of_mean(q, 1)
    return math.sqrt(q.mean()), math.sqrt(a), math.sqrt(b), len(i)


@card("events", "ve_kinds", {"ve_kinds": out("Which dates move what", kind=("Date", TEXT, "group"), market=("Market", TEXT, "x"), times=("Ordinary days", RATIO, "value"), sure=("More than chance", RATIO, "value"))},
      (Opt("list", "Markets", "SPY, QQQ, IWM, TLT, IEF, GLD, UUP, USO, HYG, EEM", kind="text"), choice("since", "Since", "2010", ("1994", "1994"), ("2010", "2010"), ("2020", "2020"))), ("list", "since"))
def kinds(c: Ctx, o: dict) -> Answer:
    """How many ordinary days each kind of date is worth for each market: the root of the day's variance over that of the 21 days around it. Outlined ones are above 1 beyond chance."""
    a, rows = Answer(), []
    who = [subject(n) for n in names(o["list"], 14)]
    for s in who:
        k0 = int(np.searchsorted(s.dates, pd.Timestamp(o["since"])))
        v = s.v
        c_ = np.r_[0, np.cumsum(v)]
        for k in ("fed", "inflation", "jobs", "output", "election", "expiry", "quarter"):
            i = rows_on(s, k)
            i = i[(i > max(12, k0)) & (i < len(v) - 11)]
            if len(i) < 8:
                continue
            q = np.minimum(v[i] / ((c_[i + 11] - c_[i - 10] - v[i]) / 20), 100)
            lo = looks.spread_of_mean(q, 1, 200)[0]
            rows.append({"kind": dates.KINDS[k], "market": s.name.replace("_", "-"), "times": math.sqrt(q.mean()), "sure": int(lo > 1)})
    if not rows:
        raise ValueError("The dates are not on this computer")
    put(a, "ve_kinds", rows, heat("kind", "market", "times", "f2", outline="sure"))
    top = max([r for r in rows if r["sure"]] or rows, key=lambda r: r["times"])
    tell(a, (f"{top['times']:.1f} days", f"{top['kind']} for {top['market']}, the largest"), top=top["kind"], of=top["market"])
    return a


@card("events", "ve_path", {"ve_path": out("Before, on and after", day=("Days from it", COUNT, "x"), mid=("On average", RATIO, "value"), lo=("From", RATIO, "low"), hi=("To", RATIO, "high"), chance=("Days drawn at random", RATIO, "value")), "ve_cases": out("Every case", date=("Day", DATE, "x"), move=("Move", PCT, "value"), before=("Volatility, 10 days before", PCT, "value"), after=("10 days after", PCT, "value"), ret=("Return, 10 days after", PCT, "value"))},
      (choice("kind", "Dates", "fed", *KINDS), Opt("dates", "My dates", "", kind="text", needs=("kind", "own")), Opt("days", "Days each way", 15, 5, 60, 1), Opt("count", "Cases listed", 12, 5, 300, 1)), ("kind", "dates"))
def path(c: Ctx, o: dict) -> Answer:
    """The size of each day around such dates, against the name's own average in that stretch, over all cases, with a 90% range. The dashed line is the same for dates drawn at random: what is inside its reach is not about the date."""
    a, s, n = Answer(), c.s, o["days"]
    i = rows_on(s, o["kind"], o["dates"])
    i = i[(i > n + 25) & (i < len(s.v) - n)]
    if len(i) < 3:
        raise ValueError(f"{s.label} has fewer than three such days")
    base = np.convolve(s.v, np.ones(2 * n + 1) / (2 * n + 1), "same")
    at = np.arange(-n, n + 1)
    take = lambda j: np.minimum(s.v[j[:, None] + at] / base[j][:, None], 60)
    x = take(i)
    rng = np.random.default_rng(3)
    drawn = np.sqrt(np.array([x[rng.integers(0, len(i), len(i))].mean(0) for _ in range(400)]))
    lucky = np.sqrt(np.array([take(rng.integers(n + 25, len(s.v) - n, len(i))).mean(0) for _ in range(200)]))
    mid = np.sqrt(x.mean(0))
    put(a, "ve_path", [{"day": int(d), "mid": float(mid[k]), "lo": float(np.quantile(drawn[:, k], 0.05)), "hi": float(np.quantile(drawn[:, k], 0.95)), "chance": float(np.quantile(lucky[:, k], 0.95))} for k, d in enumerate(at)], curve("day", ("mid", "These dates", {"lo": "lo", "hi": "hi"}), ("chance", "Reached by chance", {"dash": True}), fmt="x", x_said="Days from it", refs=[ref(1, "Average")]))
    p = float((lucky[:, n] >= mid[n]).mean())
    rows = [{"date": str(s.dates[k].date()), "move": math.expm1(s.r[k]), "before": math.sqrt(s.v[k - 10 : k].mean() * s.per_year), "after": math.sqrt(s.v[k + 1 : k + 11].mean() * s.per_year), "ret": float(s.close[min(k + 10, len(s.close) - 1)] / s.close[k] - 1)} for k in i[::-1][: o["count"]]]
    put(a, "ve_cases", rows, table("date", {"key": "move", "fmt": "spct1", "tone": True}, {"key": "before", "fmt": "pct0"}, {"key": "after", "fmt": "pct0"}, {"key": "ret", "fmt": "spct1", "tone": True}))
    tell(a, (f"{mid[n]:.1f} times", "An average day of that stretch"), (str(len(i)), "Cases"), ("Under 1%" if p < 0.01 else pc(p, 0), "Of random sets of dates do as much"), key="ve_path")
    return a


@card("events", "ve_calendar", {"ve_calendar": out("What is coming", date=("Day", DATE, "x"), what=("What", TEXT, "group"), who=("For", TEXT, "group"), size=("Usual move that day", PCT, "value"), times=("Ordinary days", RATIO, "value"), sure=("The day is", TEXT, "group"), ticker=("Ticker", TEXT, "group"))},
      (Opt("days", "Within", 45, 7, 200, 1, unit="days"), choice("whose", "Results of", "large", ("large", "The 60 most traded"), ("mine", "My portfolio"), ("list", "My list")), Opt("list", "My list", "", kind="text", needs=("whose", "list"))), ("whose", "list"))
def calendar(c: Ctx, o: dict) -> Answer:
    """Dates that usually move prices: Fed decisions, inflation and jobs with the usual move of the S&P 500, and company results with the usual move of the share. Results are guessed from a year ago; companies set the day themselves."""
    a, rows, now = Answer(), [], pd.Timestamp.today().normalize()
    end = now + pd.Timedelta(days=o["days"])
    spy = subject("SPY")
    day = float(np.mean(np.abs(spy.r[-252:])))
    for k in ("fed", "inflation", "jobs", "election"):
        t = _extra(spy, k)[0]
        rows += [{"date": str(d.date()), "what": dates.KINDS[k], "who": "S&P 500", "size": t * day, "times": t, "sure": "Known" if d in dates.known(k) else "Likely", "ticker": "SPY"} for d in _coming(k, end) if d >= now]
    p = market_of("share")
    if o["whose"] == "mine":
        from .mine import weights

        who = [r for r, _, _ in weights(c)]
    elif o["whose"] == "list":
        who = names(o["list"], 100)
    else:
        who = [p.names[j] for j in np.argsort(-np.nan_to_num(p.dollars[-60:]).mean(0))[:60]]
    e = dates.reports("share")[2]
    for n in who:
        d = dates.next_report(n) if n in p.at else None
        if d is None or d.normalize() > end or d.normalize() < now:
            continue
        i = e.loc[e["ticker"] == n, "row"].to_numpy()
        m = np.abs(p.r[i[(i > 0) & (i < len(p.dates))][-8:], p.at[n]])
        usual = np.nanmean(np.abs(p.r[-252:, p.at[n]]))
        rows.append({"date": str(d.date()), "what": "Results", "who": p.label(n), "size": float(np.nanmean(m)), "times": float(np.nanmean(m) / usual), "sure": "Likely", "ticker": n})
    rows.sort(key=lambda r: r["date"])
    put(a, "ve_calendar", rows, table("who", "what", "date", {"key": "size", "fmt": "pct1"}, {"key": "times", "fmt": "f1", "heat": True}, "sure", link="ticker"))
    tell(a, (str(len(rows)), f"Dates within {o['days']} days"))
    return a


@card("events", "ve_others", {"ve_others": out("Who else moves on its results", name=("Name", TEXT, "group"), said=("Company", TEXT, "group"), times=("Ordinary days", RATIO, "value"), same=("Same way", PCT, "value"), beta=("For 1% of its move", PCT, "value"), sector=("Sector", TEXT, "group"))},
      (Opt("count", "Names", 15, 5, 60, 1), Opt("reports", "Reports", 20, 8, 60, 1), Opt("most", "Among the most traded", 600, 50, 1500, 50)))
def others(c: Ctx, o: dict) -> Answer:
    """Names that move more than usual on the days this company's results are answered, their own results left out. Read the first few and not the last: among hundreds of names some do so by luck."""
    from app.services.factor_lab.core import market as fm

    a, s = Answer(), c.s
    i = s.rows[rows_on(s, "results")][-o["reports"] :]
    fc = forecast.forecasts("share")
    p, hit = fc.panel, dates.reports("share")[0]
    f = np.sqrt(fc.said[1][i - 1])
    z = p.r[i] / f
    z[hit[i]] = np.nan
    x = p.r[i]
    m = subject("SPY")
    mr = pd.Series(m.r, m.dates).reindex(p.dates).to_numpy()[i]
    with np.errstate(invalid="ignore"):
        n = np.isfinite(z).sum(0)
        times = np.sqrt(np.nanmean(np.minimum(z**2, 100), 0))
    top = np.zeros(len(p.names), bool)
    top[np.argsort(-np.nan_to_num(p.dollars[-60:]).mean(0))[: o["most"]]] = True
    ok = (n >= 0.6 * len(i)) & top
    ok[s.col] = False
    of = fm.sector_of()
    own = p.r[i, s.col] - mr
    rows = []
    for j in np.argsort(-np.where(ok, times, -1))[: o["count"]]:
        y = x[:, j] - mr
        g = np.isfinite(y) & np.isfinite(own) & np.isfinite(z[:, j])
        rows.append({"name": p.names[j], "said": p.label(p.names[j]), "times": float(times[j]), "same": float((np.sign(y[g]) == np.sign(own[g])).mean()), "beta": float(y[g] @ own[g] / (own[g] @ own[g])), "sector": of.get(p.names[j], "")})
    put(a, "ve_others", rows, table("name", "said", {"key": "times", "fmt": "f1", "heat": True}, {"key": "same", "fmt": "pct0"}, {"key": "beta", "fmt": "spct0"}, "sector", link="name"))
    tell(a, (str(len(i)), "Reports looked at"))
    return a


@card("events", "ve_charged", {"ve_charged": out("What options charge for one date", what=("Between", TEXT, "group"), vol=("A day, usual move", PCT, "value"), holds=("Holds the date", TEXT, "group"))},
      (Opt("date", "The date", "", kind="text"),), ("date",))
def charged(c: Ctx, o: dict) -> Answer:
    """The move that options charge for one day, from the two maturities around it: what is charged between them beyond ordinary days there. Ordinary is the middle of the other stretches. For the options chosen on the Options page."""
    a = Answer()
    s = chains.fits(c.chain)
    s = [x for x in s if x.years * 365 >= 1.5]
    if len(s) < 3:
        raise ValueError("At least three maturities are needed")
    day = chains.days(c.chain)[-1]
    w = [0.0, *(x.atm**2 * x.years for x in s)]
    d = [day, *(x.expiry for x in s)]
    per = 365 if c.chain in chains.COINS else 252
    count = lambda p, q: max((q - p).days if per == 365 else int(np.busday_count(p.date(), q.date())), 1)
    st = [((w[i + 1] - w[i]) / count(d[i], d[i + 1]), d[i], d[i + 1]) for i in range(len(s))]
    st = [x for x in st if x[0] > 0]
    if not st:
        raise ValueError("The maturities do not agree with each other today")
    if o["date"].strip():
        from .options import day_of

        want = day_of(o["date"])
    else:
        want = next(iter([x for x in dates.known("fed") if x > day] or [max(st[1:] or st, key=lambda x: x[0])[2]]))
    its = [i for i, x in enumerate(st) if x[1] < want <= x[2]]
    if not its:
        raise ValueError(f"No maturity of {chains.label(c.chain)} lies after {want:%-d %b %Y}")
    i = its[0]
    plain = float(np.median([x[0] for j, x in enumerate(st) if j != i]))
    n = count(st[i][1], st[i][2])
    extra = st[i][0] * n - plain * (n - 1)
    put(a, "ve_charged", [{"what": f"{x[1]:%-d %b} to {x[2]:%-d %b}", "vol": 0.8 * math.sqrt(x[0]), "holds": "Yes" if j == i else ""} for j, x in enumerate(st)], table("what", {"key": "vol", "fmt": "pct2", "heat": True}, "holds"))
    tell(a, (pc(0.8 * math.sqrt(extra), 1) if extra > 0 else "Nothing", f"Usual move charged for {want:%-d %b %Y}"), (pc(0.8 * math.sqrt(plain), 1), f"An ordinary day of {chains.label(c.chain)}"), say="" if extra > plain else "No more than an ordinary day: options do not single this date out.")
    return a


@card("events", "ve_clock", {"ve_clock": out("Around the hour of a release", hour=("From", COUNT, "x"), on=("On such days", RATIO, "value"), off=("On other days", RATIO, "value"))},
      (choice("kind", "Dates", "fed", ("fed", "Fed decision, 14:00"), ("inflation", "Inflation, 8:30"), ("jobs", "Jobs, 8:30")), Opt("name", "Market", "SPY", kind="text")), ("kind", "name"))
def clock(c: Ctx, o: dict) -> Answer:
    """The size of each hour on such days over the past two years, against other days, from hourly bars. The largest move comes in the hour of the release."""
    a, s = Answer(), subject(o["name"])
    t = files.table("bars_60m")
    t = t[t["ticker"] == s.name]
    if t.empty:
        raise ValueError(f"There are no hourly bars of {s.label}")
    t = t.assign(day=t["at"].dt.normalize(), hour=(t["at"].dt.hour * 60 + t["at"].dt.minute))
    u, d, x = np.log(t["high"] / t["open"]), np.log(t["low"] / t["open"]), np.log(t["close"] / t["open"])
    t = t.assign(v=np.maximum(0.5 * (u - d) ** 2 - 0.386 * x * x, 0))
    on = t["day"].isin(dates.known(o["kind"]))
    many = t.groupby("hour").size()
    keep = many[many > 0.5 * many.max()].index
    p, q = np.sqrt(t[on].groupby("hour")["v"].mean()).reindex(keep), np.sqrt(t[~on].groupby("hour")["v"].mean()).reindex(keep)
    k = float(np.sqrt((q**2).mean()))
    put(a, "ve_clock", [{"hour": int(h), "on": float(p[h] / k), "off": float(q[h] / k)} for h in keep if np.isfinite(p[h])], curve("hour", ("on", "On such days"), ("off", "On other days", {"dash": True}), fmt="x", fx="clock", x_said="Hour that begins"))
    top = (p / q).idxmax()
    tell(a, (f"{float((p / q).max()):.1f} times", f"Other days, in the hour from {top // 60}:{top % 60:02d}"), (str(int(t.loc[on, "day"].nunique())), "Such days in two years"))
    return a


