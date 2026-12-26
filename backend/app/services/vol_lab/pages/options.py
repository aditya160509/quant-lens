"""Options: what does the market charge for movement?"""

from __future__ import annotations

import math

from ..core import board, cboe, chains, forecast, implied, looks, models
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
    facts,
    lines,
    np,
    number,
    out,
    pairs,
    pc,
    pd,
    put,
    ref,
    rows_of,
    scatter,
    subject,
    table,
    tell,
)

INPUTS["options"] = ()
SPANS = choice("span", "Show", "5", ("1", "1 year"), ("5", "5 years"), ("10", "10 years"), ("0", "All"))
MARKETS = tuple((k, cboe.SAID[k]) for k in ("VIX", "VXN", "RVX", "GVZ", "OVX", "VXTLT", "VXEEM", "INDIAVIX", "BTC", "ETH", "VXAPL", "VXAZN", "VXGOG", "VXGS", "VXIBM"))


def since(d: pd.DatetimeIndex, span: str) -> int:
    return 0 if span == "0" else int(np.searchsorted(d, d[-1] - pd.DateOffset(years=int(span))))


def day_of(text: str) -> pd.Timestamp | None:
    if not text.strip():
        return None
    try:
        return pd.Timestamp(text)
    except ValueError as e:
        raise ValueError("Write a date as 2020-03-16") from e


def headline(c: Ctx, d: dict) -> str:
    x, p = d.get("vx_curve") or {}, d.get("vx_premium") or {}
    if "vix" not in x:
        return ""
    said = "upside down: the near future is feared more than the far one" if x["ratio"] > 1 else "the usual way up"
    return f"The VIX is {x['vix']:.1f} and its curve is {said}." + (f" Options have cost {p['gap']:.1f} points more than what followed since 2012" if p.get("gap") else "")


# --- the curve ------------------------------------------------------------------


@card("options", "vx_curve", {"vx_curve": out("What the next year costs", days=("Days ahead", COUNT, "x"), now=("Now", RATIO, "value"), week=("A week before", RATIO, "value"), month=("A month before", RATIO, "value"), low=("Low quarter of its past", RATIO, "low"), high=("High quarter", RATIO, "high"), place=("Place", PCT, "value"))},
      (Opt("day", "On the day", "", kind="text"),), ("day",))
def the_curve(c: Ctx, o: dict) -> Answer:
    """The VIX for 9 days to a year ahead: what options on the S&P 500 charge for movement over each. The band is the middle half of each index's own past. A curve that falls to the right means the near future is feared more."""
    a, t = Answer(), cboe.table()
    keys = {k: v for k, v in cboe.AGES.items() if k in t and k != "VIX1D"}
    t = t[list(keys)].dropna(subset=["VIX"])
    day = day_of(o["day"])
    if day is not None:
        t = t[t.index <= day]
        if t.empty:
            raise ValueError("The VIX begins in 1990")
    rows = []
    at = lambda back: t[t.index <= t.index[-1] - pd.Timedelta(days=back)].iloc[-1]
    for k, n in keys.items():
        x = t[k].dropna()
        if x.empty or x.index[-1] < t.index[-1] - pd.Timedelta(days=10):
            continue
        q = np.quantile(x, [0.25, 0.75])
        rows.append({"days": n, "now": float(x.iloc[-1]), "week": at(7)[k] if len(t) > 6 else None, "month": at(30)[k] if len(t) > 25 else None, "low": q[0], "high": q[1], "place": looks.rank_now(x.to_numpy())})
    put(a, "vx_curve", rows, curve("days", ("now", "Now" if day is None else f"{t.index[-1]:%-d %b %Y}", {"lo": "low", "hi": "high"}), ("week", "A week before", {"dash": True}), ("month", "A month before", {"dash": True}), fmt="f1", x_said="Days ahead", log_x=True))
    v = float(t["VIX"].iloc[-1])
    v3 = t["VIX3M"].dropna()
    ratio = v / float(v3.iloc[-1]) if len(v3) else None
    tell(a, (number(v), "VIX, the next 30 days"), (pc(looks.rank_now(t["VIX"].to_numpy()), 0), f"Of days since {t.index[0].year} were lower"), (f"{ratio:.2f}" if ratio else None, "30 days over 3 months, upside down above 1", "down" if ratio and ratio > 1 else None), vix=v, ratio=ratio or 0, to=str(t.index[-1].date()))
    return a


@card("options", "vx_futures", {"vx_futures": out("VIX futures", days=("Days to its end", COUNT, "x"), now=("Now", RATIO, "value"), week=("A week before", RATIO, "value"), month=("A month before", RATIO, "value")), "vx_futures_table": out("Each contract", expiry=("Ends", DATE, "x"), days=("Days", COUNT, "value"), settle=("Price", RATIO, "value"), change=("Day", RATIO, "value"), over=("Over the one before", PCT, "value"), volume=("Traded", COUNT, "value"), open=("Open", COUNT, "value"))},
      (Opt("day", "On the day", "", kind="text"),), ("day",))
def the_futures(c: Ctx, o: dict) -> Answer:
    """What the market pays today for the VIX on each settlement day. Unlike the VIX itself these can be held. When each month costs more than the one before, a holder loses as time passes."""
    a, t = Answer(), cboe.futures()
    day = day_of(o["day"]) or t["date"].max()
    days = np.sort(t["date"].unique())
    i = int(np.searchsorted(days, np.datetime64(day), side="right")) - 1
    if i < 25:
        raise ValueError("VIX futures here begin in 2004")
    pick = lambda j: t[t["date"] == days[j]].sort_values("expiry").head(8)
    now, week, month, before = pick(i), pick(i - 5), pick(i - 21), pick(i - 1).set_index("expiry")["settle"]
    rows = [{"days": int(r["days"]), key: float(r["settle"])} for key, x in (("now", now), ("week", week), ("month", month)) for _, r in x.iterrows()]
    spot = cboe.index("VIX")
    s = float(spot[spot.index <= pd.Timestamp(days[i])].iloc[-1])
    rows.append({"days": 0, "now": s})
    rows.sort(key=lambda r: r["days"])
    put(a, "vx_futures", rows, curve("days", ("now", "Now"), ("week", "A week before", {"dash": True}), ("month", "A month before", {"dash": True}), fmt="f1", x_said="Days to the end of the contract"))
    last, table_ = None, []
    for _, r in now.iterrows():
        table_.append({"expiry": str(r["expiry"].date()), "days": int(r["days"]), "settle": float(r["settle"]), "change": float(r["settle"] - before[r["expiry"]]) if r["expiry"] in before.index else None, "over": float(r["settle"] / last - 1) if last else None, "volume": float(r["volume"]), "open": float(r["open"])})
        last = r["settle"]
    put(a, "vx_futures_table", table_, table("expiry", {"key": "settle", "fmt": "f2"}, "days", {"key": "change", "fmt": "sf2", "tone": True}, {"key": "over", "fmt": "spct1"}, {"key": "volume", "fmt": "int"}, {"key": "open", "fmt": "int"}))
    q = cboe.steady().loc[pd.Timestamp(days[i])]
    tell(a, (number(float(q["m30"]), 1), f"A future 30 days out, the VIX is {s:.1f}"), (f"{q['carry'] * 100:+.2f}%", "A day for holding it if nothing changes", "up" if q["carry"] > 0 else "down"), (f"{q['slope'] * 100:+.1f}%", "Second month over the first"), key="vx_futures", to=str(pd.Timestamp(days[i]).date()))
    return a


@card("options", "vx_slope", {"vx_slope": out("Is the curve upside down?", date=("Day", DATE, "x"), ratio=("Near over far", RATIO, "value")), "vx_slope_after": out("The month that followed", when=("Curve", TEXT, "group"), vol=("Volatility", PCT, "value"), ret=("Return", PCT, "value"), up=("Times up", PCT, "value"), days=("Days", COUNT, "value"), spells=("Spells", COUNT, "value"))},
      (choice("of", "Near over far", "vix3m", ("vix3m", "VIX over 3 months"), ("vix9d", "9 days over VIX"), ("m1m2", "First future over second"), ("m4m7", "Fourth future over seventh")), SPANS), ("of",))
def slope(c: Ctx, o: dict) -> Answer:
    """Near fear over far fear, above 1 when the curve is upside down, and what the S&P 500 did over the 21 days after. Days in one spell are one event, so count the spells and not the days. This describes; it is not a rule to trade."""
    a, t = Answer(), cboe.table()
    f = cboe.steady() if o["of"].startswith("m") else None
    x = {"vix3m": lambda: t["VIX"] / t["VIX3M"], "vix9d": lambda: t["VIX9D"] / t["VIX"], "m1m2": lambda: 1 / (1 + f["slope"]), "m4m7": lambda: 1 / (1 + f["far"])}[o["of"]]().dropna()
    k = since(x.index, o["span"])
    put(a, "vx_slope", rows_of(x.index[k:], ratio=x.to_numpy()[k:]), lines(("ratio", "Near over far"), fmt="f2", refs=[ref(1, "Upside down above")]))
    m = subject("^GSPC")
    ret = pd.Series(m.close, m.dates)
    ahead = (ret.shift(-21) / ret - 1).reindex(x.index)
    vol = pd.Series(np.sqrt(m.outcome(21) * 252), m.dates).reindex(x.index)
    ok = ahead.notna() & vol.notna()
    on = x > 1
    rows = [{"when": said, "vol": float(np.sqrt((vol[w] ** 2).mean())), "ret": float(ahead[w].mean()), "up": float((ahead[w] > 0).mean()), "days": int(w.sum()), "spells": len(looks.spells(w.reindex(x.index, fill_value=False).to_numpy()))} for said, w in (("Upside down", on & ok), ("The usual way", ~on & ok)) if w.sum() > 5]
    put(a, "vx_slope_after", rows, table("when", {"key": "vol", "fmt": "pct1"}, {"key": "ret", "fmt": "spct1"}, {"key": "up", "fmt": "pct0"}, {"key": "days", "fmt": "int"}, {"key": "spells", "fmt": "int"}))
    run = looks.spells((x > 1 if x.iloc[-1] > 1 else x <= 1).to_numpy(), 1)[-1]
    tell(a, (f"{x.iloc[-1]:.2f}", "Now"), (pc(float(on.mean()), 0), f"Of days since {x.index[0].year} it was upside down"), (f"{run[1] - run[0] + 1} days", "It has been this way up"), key="vx_slope", **{"from": str(x.index[0].date()), "to": str(x.index[-1].date()), "days": len(x)})
    return a


@card("options", "vx_family", {"vx_family": out("Dear or cheap against its own past", name=("Market", TEXT, "group"), now=("Now", RATIO, "value"), low=("Lowest", RATIO, "low"), high=("Highest", RATIO, "high"), usual=("Middle", RATIO, "value"), place=("Place", PCT, "value"), week=("Week", RATIO, "value"), month=("Month", RATIO, "value"), since_=("Since", COUNT, "value"))},
      (choice("past", "Against", "5", ("1", "1 year"), ("3", "3 years"), ("5", "5 years"), ("0", "All its past")),), ("past",))
def family(c: Ctx, o: dict) -> Answer:
    """Implied volatility of each market that has an index of it, and where it stands in its own past. The same number is high for bonds and low for Bitcoin."""
    a, rows = Answer(), []
    for k, said in {**dict(MARKETS), "MOVE": cboe.SAID["MOVE"], "VIXEQ": cboe.SAID["VIXEQ"]}.items():
        try:
            x = cboe.index(k)
        except ValueError:
            continue
        n = {"1": 252, "3": 756, "5": 1260, "0": 0}[o["past"]] * (365 / 252 if k in ("BTC", "ETH") else 1)
        z = x.iloc[-int(n) :] if n else x
        rows.append({"name": said, "now": float(x.iloc[-1]), "low": float(z.min()), "high": float(z.max()), "usual": float(z.median()), "place": looks.rank_now(x.to_numpy(), int(n)), "week": float(x.iloc[-1] - x.iloc[-6]), "month": float(x.iloc[-1] - x.iloc[-22]), "since_": int(z.index[0].year)})
    if not rows:
        cboe.index("SPX")  # says which file is missing
        raise ValueError("No market here has an index of its implied volatility")
    rows.sort(key=lambda r: -r["place"])
    put(a, "vx_family", rows, table("name", {"key": "now", "fmt": "f1"}, {"key": "usual", "fmt": "f1"}, {"key": "place", "place": True}, {"key": "week", "fmt": "sf1"}, {"key": "month", "fmt": "sf1"}, {"key": "low", "fmt": "f1"}, {"key": "high", "fmt": "f1"}))
    tell(a, (rows[0]["name"], f"Dearest for itself, above {rows[0]['place']:.0%} of days"), (rows[-1]["name"], f"Cheapest, above {rows[-1]['place']:.0%} of days"))
    return a


# --- the surface of one name ------------------------------------------------------


def _said(s) -> str:
    return f"{s.expiry:%-d %b %Y}" if s.years > 1 else f"{s.expiry:%-d %b}"


GRID = (0.8, 0.85, 0.9, 0.95, 0.975, 1.0, 1.025, 1.05, 1.1, 1.15, 1.2)


@card("options", "vx_surface", {"vx_surface": out("The surface", expiry=("Ends", TEXT, "group"), strike=("Strike", TEXT, "x"), vol=("Volatility", PCT, "value"), guess=("Past the last strike", RATIO, "value")), "vx_fit": out("Every maturity", expiry=("Ends", TEXT, "group"), days=("Days", COUNT, "value"), forward=("Forward", RATIO, "value"), atm=("At the forward", PCT, "value"), put25=("25 delta put", PCT, "value"), call25=("25 delta call", PCT, "value"), skew=("Put over call", PCT, "value"), tilt=("Tilt, one scale", PCT, "value"), bend=("Wings over middle", PCT, "value"), free=("All strikes", PCT, "value"), miss=("Fit misses by", PCT, "value"), strikes=("Strikes", COUNT, "value"), clean=("No arbitrage", TEXT, "group"))},
      (choice("way", "Smooth", "each", ("each", "Each maturity on its own"), ("one", "One surface for all")), Opt("day", "On the day", "", kind="text")), ("way",))
def surface(c: Ctx, o: dict) -> Answer:
    """Implied volatility by strike, as a share of the forward price, and by maturity, from strikes that traded that day, puts below the forward and calls above. Each maturity is smoothed with SVI, or all with one SSVI surface that cannot be arbitraged. Outlined cells lie past the last strike that traded: a drawing, not a price. Tilt is what a strike 10% lower adds, times the root of the months left, so that maturities can be compared: one that stands out breaks the usual pattern."""
    a = Answer()
    s = chains.fits(c.chain, day_of(o["day"]))
    one = chains.surface(s) if o["way"] == "one" else None
    if o["way"] == "one" and one is None:
        raise ValueError("One surface needs at least two maturities")
    wide = max(3 * np.median([x.atm * math.sqrt(x.years) for x in s]) / 0.2, 0.25)
    grid = [1 + (g - 1) * min(max(wide, 0.25), 2.5) for g in GRID]
    rows = []
    for i, x in enumerate(s):
        k = np.log(grid)
        w = implied.ssvi(k, one[0][i], *one[1:]) if one else implied.svi(k, x.p)
        v = np.sqrt(np.maximum(w, 1e-10) / x.years)
        for g, kk, vv in zip(grid, k, v, strict=True):
            near = abs(kk) <= 4.5 * x.atm * math.sqrt(x.years) and 1.3 * x.k[0] <= kk <= 1.3 * x.k[-1]  # further out the line is not even a drawing
            rows.append({"expiry": _said(x), "days": round(x.years * 365), "strike": pc(g, 0 if abs(g * 100 - round(g * 100)) < 0.05 else 1), "vol": float(vv) if near else None, "guess": int(near and not x.k[0] <= kk <= x.k[-1])})
    put(a, "vx_surface", rows, {"kind": "surface", "row": "expiry", "col": "strike", "value": "vol", "fmt": "pct1", "x_said": "Strike", "y_said": "Ends", "outline": "guess"})
    put(a, "vx_fit", [{"expiry": _said(x), "days": round(x.years * 365), "forward": x.forward, "atm": x.atm, "put25": (p := x.at(0.25, False)), "call25": (q := x.at(0.25, True)), "skew": p - q, "tilt": x.tilt, "bend": (p + q) / 2 - x.atm, "free": x.free, "miss": x.miss, "strikes": len(x.k), "clean": "Yes" if x.clean else "No"} for x in s],
        table("expiry", "days", {"key": "forward", "fmt": "f1"}, *({"key": k, "fmt": "pct1"} for k in ("atm", "put25", "call25")), {"key": "skew", "fmt": "spct1", "heat": True}, {"key": "tilt", "fmt": "spct1"}, {"key": "bend", "fmt": "spct1"}, {"key": "free", "fmt": "pct1"}, {"key": "miss", "fmt": "pct2"}, "strikes", "clean"))
    v30 = chains.steady(s, 30, lambda x: x.free)
    day = chains.days(c.chain)
    tell(a, (pc(v30, 1), f"{chains.label(c.chain)}, all strikes, 30 days ahead"), (pc(chains.steady(s, 30, lambda x: x.at(0.25, False)) - chains.steady(s, 30, lambda x: x.at(0.25, True)), 1), "25 delta puts over calls"), (str(sum(len(x.k) for x in s)), f"Strikes traded over {len(s)} maturities"), key="vx_surface", v30=v30, to=str((day_of(o["day"]) or day[-1]).date()))
    return a


@card("options", "vx_smile", {"vx_smile": out("One smile, close up", strike=("Strike over forward", PCT, "x"), traded=("Traded", PCT, "value"), fit=("Smooth", PCT, "value"), before=("Before", PCT, "value"))},
      (Opt("which", "Maturity", 2, 1, 20, 1), choice("beside", "Beside", "week", ("none", "Nothing"), ("day", "A day before"), ("week", "A week before"), ("month", "A month before"))), ("which", "beside"))
def smile(c: Ctx, o: dict) -> Answer:
    """The strikes that traded, the smooth smile through them, and the smile of the same maturity earlier."""
    a = Answer()
    s = chains.fits(c.chain)
    x = s[min(o["which"], len(s)) - 1]
    k = np.linspace(x.k[0], x.k[-1], 120)
    rows = [{"strike": float(math.exp(a_)), "fit": float(b)} for a_, b in zip(k, implied.smile(k, x.p, x.years), strict=True)]
    rows += [{"strike": float(math.exp(a_)), "traded": float(b)} for a_, b in zip(x.k, x.vol, strict=True)]
    old = None
    if o["beside"] != "none":
        d = chains.days(c.chain)
        want = d[-1] - pd.Timedelta(days={"day": 1, "week": 7, "month": 30}[o["beside"]])
        if d[0] <= want:
            old = next((y for y in chains.fits(c.chain, want) if y.expiry == x.expiry), None)
    if old is not None:
        z = k + math.log(x.forward / old.forward)  # the same strikes
        z = np.where((z >= old.k[0] * 1.05) & (z <= old.k[-1] * 1.05), z, np.nan)
        rows += [{"strike": float(math.exp(a_)), "before": float(b)} for a_, b in zip(k, implied.smile(z, old.p, old.years), strict=True) if np.isfinite(b)]
    rows.sort(key=lambda r: r["strike"])
    put(a, "vx_smile", rows, curve("strike", ("fit", "Smooth"), *((("before", f"{'A ' + o['beside']} before, same strikes", {"dash": True}),) if old else ()), fmt="pct1", fx="pct0", x_said="Strike over the forward", dots="traded", dots_said="Traded"))
    tell(a, (_said(x), f"Maturity {min(o['which'], len(s))} of {len(s)}, {round(x.years * 365)} days"), (pc(x.atm, 1), "At the forward"), (pc(x.miss, 2), "The smooth line misses by, on average"))
    return a


@card("options", "vx_forward", {"vx_forward": out("Volatility between two dates", span=("Between", TEXT, "group"), vol=("Charged", PCT, "value"), to_=("To the later date", PCT, "value"), days=("Days", COUNT, "value"))}, ())
def forwards(c: Ctx, o: dict) -> Answer:
    """What is charged for the days between one maturity and the next. A date that stands out holds something the market is waiting for."""
    a, s = Answer(), chains.fits(c.chain)
    rows, last, odd = [], None, 0
    for x in s:
        if x.years * 365 < 1.5:
            continue
        w = x.atm**2 * x.years
        if last is None:
            rows.append({"span": f"Now to {_said(x)}", "vol": x.atm, "to_": x.atm, "days": round(x.years * 365)})
        else:
            f = (w - last[1]) / (x.years - last[2])
            odd += f <= 0
            rows.append({"span": f"{_said(last[0])} to {_said(x)}", "vol": math.sqrt(f) if f > 0 else None, "to_": x.atm, "days": round((x.years - last[2]) * 365)})
        last = (x, w, x.years)
    put(a, "vx_forward", rows, bars("span", "vol", "pct1", flat=True))
    top = max((r for r in rows if r["vol"]), key=lambda r: r["vol"])
    tell(a, (pc(top["vol"], 1), f"{top['span']}, the dearest stretch"), say=f"{odd} {'stretch' if odd == 1 else 'stretches'} cannot be worked out: the later maturity costs less in total, which happens with thin trading." if odd else "")
    return a


@card("options", "vx_outcomes", {"vx_outcomes": out("Where the market thinks it ends", price=("Price", RATIO, "x"), market=("Options say", RATIO, "value"), ours=("Our forecast says", RATIO, "value")), "vx_chances": out("Chances", move=("Ends", TEXT, "group"), market=("Options", PCT, "value"), ours=("Our forecast", PCT, "value"))},
      (Opt("which", "Maturity", 4, 1, 20, 1), Opt("level", "A level", 0, 0, 1e9, 0.01)), ("which", "level"))
def outcomes(c: Ctx, o: dict) -> Answer:
    """The chance of each price on the day a maturity ends, taken from the prices of all strikes, beside a bell curve in logs with our forecast of volatility. Options add a charge for bad outcomes, so their chance of a crash is a price of protection and not a prediction."""
    a, s = Answer(), chains.fits(c.chain)
    x = s[min(o["which"], len(s)) - 1]
    sd = x.atm * math.sqrt(x.years)
    k = np.linspace(-5 * sd, 4 * sd, 361)
    d = implied.density(x.p, k)
    d /= np.trapezoid(d, k)
    own = _ours(c.chain, x.years)
    e = np.exp(-((k + own**2 * x.years / 2) ** 2) / (2 * own**2 * x.years)) / (own * math.sqrt(2 * math.pi * x.years)) if own else None
    price = x.forward * np.exp(k)
    put(a, "vx_outcomes", [{"price": float(p), "market": float(m / p * x.forward), **({"ours": float(e[i] / p * x.forward)} if own else {})} for i, (p, m) in enumerate(zip(price, d, strict=True))], curve("price", ("market", "Options say"), *((("ours", "Our forecast says", {"dash": True}),) if own else ()), fmt="f1", fx="int" if x.forward > 50 else "f2", x_said=f"Price on {_said(x)}", markers=[{"date": x.forward, "label": "Forward"}]))
    cdf_m = np.cumsum(d) * (k[1] - k[0])
    cdf_o = np.cumsum(e) * (k[1] - k[0]) if own else None
    below = lambda q, z: float(np.interp(q, k, z)) if z is not None else None
    moves = [(-0.2, "20% lower or worse"), (-0.1, "10% lower or worse"), (-0.05, "5% lower or worse"), (0.05, "5% higher or more"), (0.1, "10% higher or more"), (0.2, "20% higher or more")]
    rows = [{"move": said, "market": below(math.log1p(m), cdf_m) if m < 0 else 1 - below(math.log1p(m), cdf_m), "ours": None if not own else below(math.log1p(m), cdf_o) if m < 0 else 1 - below(math.log1p(m), cdf_o)} for m, said in moves]
    if o["level"] > 0:
        z = math.log(o["level"] / x.forward)
        rows.insert(0, {"move": f"Above {o['level']:,.6g}", "market": 1 - below(z, cdf_m), "ours": 1 - below(z, cdf_o) if own else None})
    put(a, "vx_chances", rows, pairs("move", "ours", "market", "Our forecast", "Options", "pct1"))
    lo, hi = (float(np.interp(q, cdf_m, price)) for q in (0.05, 0.95))
    f = ",.0f" if x.forward > 50 else ",.2f"
    tell(a, (f"{lo:{f}} to {hi:{f}}", f"9 times in 10, by {_said(x)}, as options see it"), (pc(own, 0) if own else None, f"Our forecast, options charge {pc(x.atm, 0)}"), key="vx_outcomes")
    return a


UNDER = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "BTC": "BTC-USD", "ETH": "ETH-USD"}


def _ours(key: str, years: float) -> float | None:
    """Our likely volatility of the name behind these options, over about as many days."""
    try:
        s = subject(UNDER.get(key, f"{key}.NS"))
    except ValueError:
        return None
    return float(np.interp(years * s.per_year, forecast.HORIZONS, [s.likely(h) for h in forecast.HORIZONS]))


@card("options", "vx_past", {"vx_past": out("30 days ahead, through time", date=("Day", DATE, "x"), atm=("At the forward", PCT, "value"), free=("All strikes", PCT, "value"), skew=("Put over call", PCT, "value"), came=("Came", PCT, "value"))},
      (choice("show", "Show", "vol", ("vol", "Volatility"), ("skew", "Puts over calls"), ("came", "Against what came")), SPANS), ("show",))
def past(c: Ctx, o: dict) -> Answer:
    """What options charged for the 30 days after each day, kept at the same age by going between two maturities; the price of 25 delta puts over calls; or what then came."""
    a, h = Answer(), chains.history(c.chain)
    k = since(pd.DatetimeIndex(h.index), o["span"])
    d = pd.DatetimeIndex(h.index)
    skew = (h["put25"] - h["call25"]).to_numpy()
    s = _behind(c.chain, h)
    came = pd.Series(np.sqrt(s.outcome(21) * 252), s.dates).reindex(d).to_numpy()
    ser = {"vol": (("atm", "At the forward"), ("free", "All strikes")), "skew": (("skew", "Puts over calls"),), "came": (("free", "Charged"), ("came", "Came"))}[o["show"]]
    x = {"atm": h["atm"].to_numpy(), "free": h["free"].to_numpy(), "skew": skew, "came": came}
    put(a, "vx_past", rows_of(d[k:], 1100, **{q: x[q][k:] for q, _ in ser}), lines(*ser, fmt="spct1" if o["show"] == "skew" else "pct1", refs=[ref(0)] if o["show"] == "skew" else []))
    y = skew if o["show"] == "skew" else h["free"].to_numpy()
    n = 252
    z = y[np.isfinite(y)][-n:]
    ok = np.isfinite(came) & np.isfinite(x["free"])
    tell(a, (pc(y[-1], 1), "Now"), (pc(looks.rank_now(y, n), 0), "Of days in the past year were lower"), (pc((z[-1] - z.min()) / (z.max() - z.min()), 0), "Between the year's lowest and highest"), (f"{(x['free'][ok] - came[ok]).mean() * 100:+.1f} points", "Charged over what came, on average") if o["show"] == "came" else (), **{"from": str(d[0].date()), "to": str(d[-1].date()), "days": len(d)})
    return a


def _behind(key: str, h: pd.DataFrame):
    try:
        return subject(UNDER.get(key, f"{key}.NS"))
    except ValueError:
        raise ValueError(f"There are no prices of {chains.label(key)} here") from None


@card("options", "vx_moves", {"vx_moves": out("What changed in the surface", expiry=("Ends", TEXT, "group"), strike=("Strike", TEXT, "x"), change=("Change", RATIO, "value"))},
      (choice("back", "Since", "week", ("day", "The day before"), ("week", "A week before"), ("month", "A month before")), choice("by", "Hold", "strike", ("strike", "The strike"), ("money", "The distance from the price"))), ("back", "by"))
def moves(c: Ctx, o: dict) -> Answer:
    """The last surface less an earlier one, in points of volatility. Level, tilt and bend are the three moves that make up most changes. Holding the strike shows what happened to an option one owns; holding the distance shows whether the shape itself moved."""
    a, d = Answer(), chains.days(c.chain)
    want = d[-1] - pd.Timedelta(days={"day": 1, "week": 7, "month": 30}[o["back"]])
    if d[0] > want:
        raise ValueError(f"The options of {chains.label(c.chain)} are kept from {d[0]:%-d %b %Y} on, so there is nothing earlier yet")
    now, old = chains.fits(c.chain), {x.expiry: x for x in chains.fits(c.chain, want)}
    rows = []
    for x in now:
        if (y := old.get(x.expiry)) is None or x.years * 365 < 3:
            continue
        for step in (-2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2):
            z = step * x.atm * math.sqrt(x.years)
            zz = z + (math.log(x.forward / y.forward) if o["by"] == "strike" else 0)
            rows.append({"expiry": _said(x), "strike": f"{step:+g}" if step else "0", "change": float(implied.smile(z, x.p, x.years) - implied.smile(zz, y.p, y.years)) * 100})
    if not rows:
        raise ValueError("The two days share no maturity")
    put(a, "vx_moves", rows, {"kind": "heat", "row": "expiry", "col": "strike", "value": "change", "fmt": "sf1", "centered": True})
    f = now[min(2, len(now) - 1)]
    was = old.get(f.expiry)
    before = tuple(old.values())
    at = lambda q, w: chains.steady(q, 30, (lambda x: x.atm) if w == "atm" else lambda x: x.at(0.25, w == "call"))
    (m0, p0, c0), (m1, p1, c1) = ([at(q, w) for w in ("atm", "put", "call")] for q in (before, now))
    level, tilt, bend = (100 * x for x in (m1 - m0, (p1 - c1) - (p0 - c0), (p1 + c1) / 2 - m1 - (p0 + c0) / 2 + m0))
    tell(a, (f"{level:+.1f}", "Level, points at 30 days"), (f"{tilt:+.1f}", "Tilt, puts over calls"), (f"{bend:+.1f}", "Bend, wings over middle"), (f"{(f.forward / was.forward - 1) * 100:+.1f}%", "The price meanwhile") if was else (), say="Across: steps from the forward, below it on the left.")
    return a


@card("options", "vx_follows", {"vx_follows": out("When the price moves, what does volatility do?", ret=("Price", PCT, "x"), change=("Volatility at the forward, points", RATIO, "value"))},
      (choice("days", "Over", "250", ("60", "3 months"), ("250", "1 year"), ("1000", "4 years")),), ("days",))
def follows(c: Ctx, o: dict) -> Answer:
    """Each dot is a day. The figure called stickiness compares the change of volatility at the forward with the slope of the smile (Bergomi 2009): at 1 each strike keeps its volatility, at 0 the smile moves along with the price, above 1 volatility reacts more than the smile says."""
    a, h = Answer(), chains.history(c.chain).iloc[-int(o["days"]) - 1 :]
    r = np.log(h["forward"] / h["forward"].shift(1)).to_numpy()[1:]
    v = h["atm"].diff().to_numpy()[1:] * 100
    # the slope of the smile at the middle, per unit of ln strike, from the 25 delta points
    width = 2 * 0.6745 * h["atm"].to_numpy()[:-1] * math.sqrt(30 / 365)
    s = -(h["put25"] - h["call25"]).to_numpy()[:-1] * 100 / width
    ok = np.isfinite(r) & np.isfinite(v) & np.isfinite(s) & (np.abs(r) < 0.15) & (np.abs(v) < 25)
    r, v, s = r[ok], v[ok], s[ok]
    if len(r) < 40:
        raise ValueError("There are too few days")
    beta = float((r @ v) / (r @ r))
    x = s * r
    stick = float((x @ v) / (x @ x))
    lo, hi = _range_of(x, v)
    put(a, "vx_follows", [{"ret": float(p), "change": float(q), "name": d} for p, q, d in zip(r, v, h.index[1:][ok].strftime("%-d %b %Y"), strict=True)], scatter("ret", "change", "name", "Price", "Volatility, points", "spct1", "sf1", name_points=False, refs=[ref(0)]))
    tell(a, (f"{beta / 100:+.2f} points", "For a rise of 1%"), (f"{stick:.1f}", f"Stickiness, between {lo:.1f} and {hi:.1f}"), days=len(r))
    return a


def _range_of(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    rng = np.random.default_rng(3)
    its = rng.integers(0, len(x), (500, len(x)))
    b = (x[its] * y[its]).sum(1) / (x[its] ** 2).sum(1)
    return float(np.quantile(b, 0.05)), float(np.quantile(b, 0.95))


@card("options", "vx_check", {"vx_check": out("Our index against the official one", date=("Day", DATE, "x"), ours=("Ours", PCT, "value"), official=("Official", PCT, "value"))}, (SPANS,))
def check(c: Ctx, o: dict) -> Answer:
    """The volatility of 30 days worked out here from every strike, as Cboe does the VIX, beside the index the exchange publishes. Only NIFTY, Bitcoin and Ether have an official one."""
    a = Answer()
    if c.chain != "NIFTY":
        if c.chain in ("BTC", "ETH"):
            s = chains.fits(c.chain)
            v, w = chains.steady(s, 30, lambda x: x.free), float(cboe.index(c.chain).iloc[-1]) / 100
            put(a, "vx_check", [], facts(("Ours", pc(v, 1)), ("Deribit's own index", pc(w, 1)), ("Apart by", f"{(v - w) * 100:+.1f} points")))
            tell(a, key="vx_check")
            return a
        raise ValueError("Nobody publishes an index of these options, so ours cannot be checked on them. It is checked on NIFTY")
    h, v = chains.history("NIFTY")["free"], cboe.index("INDIAVIX") / 100
    j = pd.concat([h.rename("a"), v.rename("b")], axis=1, join="inner").dropna()
    d = pd.DatetimeIndex(j.index)
    k = since(d, o["span"])
    put(a, "vx_check", rows_of(d[k:], ours=j["a"].to_numpy()[k:], official=j["b"].to_numpy()[k:]), lines(("ours", "Ours"), ("official", "India VIX"), fmt="pct1"))
    tell(a, (f"{(j['a'] - j['b']).abs().median() * 100:.2f} points", "Usually apart by"), (number(float(j["a"].corr(j["b"])), 3), f"Correlation over {len(j):,} days"))
    return a


@card("options", "vx_price", {"vx_price": out("Price an option", what=("What", TEXT, "group"))},
      (choice("side", "Kind", "call", ("call", "Call"), ("put", "Put")), Opt("spot", "Price now", 100, 0.0001, 1e9, 0.01), Opt("strike", "Strike", 100, 0.0001, 1e9, 0.01), Opt("days", "Days", 30, 0.05, 3650, 0.01), Opt("vol", "Volatility", 0.2, 0.001, 10, 0.001, kind="share"), Opt("rate", "Interest", 0.04, -0.1, 1, 0.001, kind="share"), Opt("carry", "Dividends", 0.0, -0.5, 1, 0.001, kind="share")), ("side", "spot", "strike", "days", "vol", "rate", "carry"))
def price(c: Ctx, o: dict) -> Answer:
    """Black, Scholes and Merton for an option that is used on its last day. Sensitivities are for one unit of price, one point of volatility, one day and one point of interest."""
    a = Answer()
    g = implied.greeks(o["spot"], o["strike"], o["days"] / 365, o["vol"], o["rate"], o["carry"], o["side"] == "call")
    side = 1 if o["side"] == "call" else -1
    even = o["strike"] + side * g["price"]
    need = side * (math.log(even / o["spot"])) / (o["vol"] * math.sqrt(o["days"] / 365)) if even > 0 else math.inf
    put(a, "vx_price", [], facts(("Delta", number(g["delta"], 3)), ("Gamma", number(g["gamma"], 4)), ("Vega", number(g["vega"], 3)), ("Theta", number(g["theta"], 3)), ("Rho", number(g["rho"], 3)), ("Vanna", number(g["vanna"], 4)), ("Volga", number(g["volga"], 4)), ("Breaks even at", number(even, 2)), ("Which is this many steps away", number(side * need, 2))))
    tell(a, (number(g["price"], 2), "Worth"), (pc(g["price"] / o["spot"], 1), "Of the price"))
    return a


# --- the premium ----------------------------------------------------------------------


def _premium(key: str) -> tuple[pd.DataFrame, object]:
    s = subject(cboe.OF[key])
    x = cboe.index(key) / 100
    n = 30 if s.family == "coin" else 21
    r = models.outcome(np.maximum(s.r**2, 1e-10), n)  # closes alone, which is what a variance contract pays
    j = pd.DataFrame({"iv": x, "came": pd.Series(np.sqrt(r * s.per_year), s.dates), "before": pd.Series(np.sqrt(models.mean_of(s.r**2, n) * s.per_year), s.dates)}).dropna(subset=["iv"])
    j["came"] = j["came"].interpolate(limit=3, limit_area="inside")  # the index is also worked out on some holidays
    return j, s


@card("options", "vx_premium", {"vx_premium": out("Charged and what came", date=("Day", DATE, "x"), iv=("Charged", PCT, "value"), came=("Came", PCT, "value")), "vx_premium_years": out("Has it shrunk?", year=("Year", TEXT, "x"), gap=("Charged over what came, points", RATIO, "value")), "vx_premium_eras": out("Before and after 2012", era=("Years", TEXT, "group"), iv=("Charged", PCT, "value"), came=("Came", PCT, "value"), gap=("Gap, points", RATIO, "value"), lo=("From", RATIO, "low"), hi=("To", RATIO, "high"), above=("Days dear", PCT, "value"), share=("Kept", PCT, "value"))},
      (choice("of", "Market", "VIX", *MARKETS), SPANS), ("of",))
def premium(c: Ctx, o: dict) -> Answer:
    """What options charged for the next month against what that month then brought, by the day it was charged. Most sites set the VIX against the month before, which is not what an option pays for. The premium on the S&P 500 was real, and it has shrunk: strategies that sell options have had no significant excess return since 2012 (Dew-Becker and Giglio 2026)."""
    a = Answer()
    j, _ = _premium(o["of"])
    full = j.dropna()
    d = pd.DatetimeIndex(j.index)
    k = since(d, o["span"])
    put(a, "vx_premium", rows_of(d[k:], 1100, iv=j["iv"].to_numpy()[k:], came=j["came"].to_numpy()[k:]), lines(("iv", "Charged"), ("came", "Came"), fmt="pct1"))
    gap = (full["iv"] - full["came"]) * 100
    y = gap.groupby(full.index.year).mean()
    put(a, "vx_premium_years", [{"year": str(t), "gap": float(v)} for t, v in y.items()], bars("year", "gap", "sf1"))
    rows = []
    for said, m in ((f"{full.index[0].year} to 2011", full.index < "2012"), ("2012 to now", full.index >= "2012")):
        g = full[m]
        if len(g) < 250:
            continue
        lo, hi = looks.spread_of_mean(gap[m].to_numpy(), 63)
        rows.append({"era": said, "iv": float(g["iv"].mean()), "came": float(g["came"].mean()), "gap": float(gap[m].mean()), "lo": lo, "hi": hi, "above": float((g["iv"] > g["came"]).mean()), "share": float(1 - (g["came"] ** 2).mean() / (g["iv"] ** 2).mean())})
    put(a, "vx_premium_eras", rows, table("era", {"key": "iv", "fmt": "pct1"}, {"key": "came", "fmt": "pct1"}, {"key": "gap", "fmt": "sf1"}, {"key": "lo", "fmt": "sf1"}, {"key": "hi", "fmt": "sf1"}, {"key": "above", "fmt": "pct0"}, {"key": "share", "fmt": "spct0"}))
    now = float(j["iv"].iloc[-1])
    tell(a, (pc(now, 1), "Charged now"), (f"{rows[-1]['gap']:+.1f} points", f"More than what came, {rows[-1]['era']}"), (f"{rows[0]['gap']:+.1f} points", rows[0]["era"]) if len(rows) > 1 else (), key="vx_premium", gap=rows[-1]["gap"] if o["of"] == "VIX" else None, **{"from": str(d[0].date()), "to": str(d[-1].date()), "days": len(full)})
    return a


@card("options", "vx_dear", {"vx_dear": out("Dear or cheap against our forecast", name=("Name", TEXT, "group"), group=("Where", TEXT, "group"), iv=("Charged", PCT, "value"), said=("Our forecast", PCT, "value"), gap=("Over it", PCT, "value"), usual=("Usually over it", PCT, "value"), odd=("Place of the gap", PCT, "value"), rank=("Place of the price", PCT, "value"), ticker=("Ticker", TEXT, "group"))},
      (choice("show", "Show", "all", ("all", "All"), ("market", "Markets"), ("india", "Indian shares")), choice("sort", "First", "odd", ("odd", "Dearest for itself"), ("cheap", "Cheapest for itself")), Opt("count", "Rows", 30, 10, 300, 10)), ("show", "sort"))
def dear(c: Ctx, o: dict) -> Answer:
    """What options charge for the next month over our forecast of it, for every name whose options are here, and whether that is more than such options usually cost over our forecast. Usual is the past two years of that name. Results due within the month raise the charge for good reason."""
    a, rows = Answer(), []
    if o["show"] != "india":
        for k, said in MARKETS:
            try:
                x, s = cboe.index(k) / 100, subject(cboe.OF[k])
            except ValueError:
                continue
            rows.append(_dear(said, "Markets", s.name, x, s.dates, s.bands(21)[:, 2], s.per_year))
    if o["show"] != "market":
        fc = forecast.forecasts("india")
        p = market_of("india")
        for x in chains.listing():
            if x["group"] != "India, NSE" or f"{x['key']}.NS" not in p.at:
                continue
            iv = board.month_of(x["key"])
            if iv is None or iv.index[-1] < p.dates[-1] - pd.Timedelta(days=10):
                continue
            j = p.at[f"{x['key']}.NS"]
            f = fc.said[21][:, j]
            up = fc.likely(21)[j] ** 2 / 252 / f[fc.last[j]]
            rows.append(_dear(p.label(p.names[j]), "India", p.names[j], iv, p.dates, f * up, 252))
    rows = [r for r in rows if r]
    if not rows:
        raise ValueError("No options are here to compare")
    rows.sort(key=lambda r: r["odd"], reverse=o["sort"] == "odd")
    put(a, "vx_dear", rows[: o["count"]], table("name", "group", {"key": "iv", "fmt": "pct1"}, {"key": "said", "fmt": "pct1"}, {"key": "gap", "fmt": "spct0"}, {"key": "usual", "fmt": "spct0"}, {"key": "odd", "place": True}, {"key": "rank", "place": True}, link="ticker"))
    tell(a, (str(sum(r["odd"] > 0.9 for r in rows)), f"Of {len(rows)} dearer than on 90% of days"), (str(sum(r["odd"] < 0.1 for r in rows)), "Cheaper than on 90%"))
    return a


def _dear(said: str, group: str, ticker: str, iv: pd.Series, dates: pd.DatetimeIndex, f: np.ndarray, per: int) -> dict | None:
    v = pd.Series(np.sqrt(f * per), dates).reindex(iv.index, method="ffill", limit=3)
    g = (iv / v - 1).dropna().iloc[-504:]
    if len(g) < 100:
        return None
    return {"name": said, "group": group, "ticker": ticker, "iv": float(iv.iloc[-1]), "said": float(v.dropna().iloc[-1]), "gap": float(g.iloc[-1]), "usual": float(g.median()), "odd": looks.rank_now(g.to_numpy()), "rank": looks.rank_now(iv.to_numpy(), 252)}


@card("options", "vx_sold", {"vx_sold": out("Real strategies, from the index maker", date=("Day", DATE, "x"), BXM=("Calls sold", RATIO, "value"), PUT=("Puts sold", RATIO, "value"), VXTH=("VIX calls bought", RATIO, "value"), SPX=("The index with dividends", RATIO, "value")), "vx_sold_eras": out("Before and after 2012", what=("Strategy", TEXT, "group"), before=("A year to 2011", PCT, "value"), after=("A year since 2012", PCT, "value"), vol=("Volatility since", PCT, "value"), sharpe=("Sharpe since", RATIO, "value"), fall=("Worst fall since", PCT, "value"), extra=("Return beyond its beta since", PCT, "value"), luck=("Chance that is luck", PCT, "value"))},
      (choice("start", "From", "2006", ("1991", "1991"), ("2002", "2002"), ("2006", "2006"), ("2012", "2012"), ("2020", "2020")),), ("start",))
def sold(c: Ctx, o: dict) -> Answer:
    """Cboe's records of holding the S&P 500 and selling a call on it each month, of selling puts, and of buying VIX calls for protection, against the index with dividends. What is left after their beta is what the options themselves earned."""
    from app.services.factor_lab.core import record

    a, t = Answer(), cboe.table()
    spy = subject("SPY")
    x = pd.DataFrame({k: t[k] for k in ("BXM", "PUT", "VXTH") if k in t}).join(pd.Series(spy.close, spy.dates, name="SPX"), how="inner")
    x = x[x.index >= o["start"]]
    keep = [k for k in x if x[k].first_valid_index() is not None and x[k].first_valid_index() <= x.index[0] + pd.Timedelta(days=100)]
    x = x[keep].dropna()
    g = x / x.iloc[0]
    said = {"BXM": "Calls sold", "PUT": "Puts sold", "VXTH": "VIX calls bought", "SPX": "The index with dividends"}
    put(a, "vx_sold", rows_of(pd.DatetimeIndex(g.index), 900, **{k: g[k].to_numpy() for k in g}), lines(*((k, said[k]) for k in ["SPX", *(k for k in keep if k != "SPX")]), fmt="f2", log=True))
    y = pd.DataFrame({k: t[k] for k in ("BXM", "PUT", "VXTH") if k in t}).join(pd.Series(spy.close, spy.dates, name="SPX"), how="inner")
    rows = []
    for k in ("SPX", "BXM", "PUT", "VXTH"):
        r = y[[k, "SPX"]].dropna().pct_change().dropna() if k != "SPX" else y[["SPX"]].dropna().pct_change().dropna()
        a1, a2 = r[r.index < "2012"], r[r.index >= "2012"]
        yearly = lambda z: float((1 + z).prod() ** (252 / len(z)) - 1) if len(z) > 250 else None
        q, m = a2[k].to_numpy(), a2["SPX"].to_numpy()
        w = np.cumprod(1 + q)
        row = {"what": said[k], "before": yearly(a1[k]), "after": yearly(a2[k]), "vol": float(q.std() * math.sqrt(252)), "sharpe": float(q.mean() / q.std() * math.sqrt(252)), "fall": float((w / np.maximum.accumulate(w) - 1).min())}
        if k != "SPX":
            b = np.cov(q, m)[0, 1] / m.var()
            e = q - b * m
            from scipy import stats

            row |= {"extra": float(e.mean() * 252), "luck": float(2 * stats.norm.sf(abs(e.mean() / record.error(e))))}
        rows.append(row)
    put(a, "vx_sold_eras", rows, table("what", {"key": "before", "fmt": "pct1"}, {"key": "after", "fmt": "pct1"}, {"key": "vol", "fmt": "pct1"}, {"key": "sharpe", "fmt": "f2"}, {"key": "fall", "fmt": "pct0"}, {"key": "extra", "fmt": "spct1", "tone": True}, {"key": "luck", "fmt": "pct0"}))
    return a


# --- funds ------------------------------------------------------------------------------


@card("options", "vx_roll", {"vx_roll": out("Why VIX funds lose", date=("Day", DATE, "x"), vix=("The VIX", RATIO, "value"), held=("30-day futures held", RATIO, "value"), fund=("The fund", RATIO, "value")), "vx_roll_years": out("Year by year", year=("Year", TEXT, "x"), held=("Futures held", PCT, "value"), spot=("The VIX", PCT, "value"), roll=("Lost on the curve", PCT, "value"))},
      (choice("fund", "Fund", "VXX", ("VXX", "VXX"), ("VIXY", "VIXY"), ("SVXY", "SVXY, the other way"), ("UVXY", "UVXY, one and a half times")), choice("from_", "From", "2018", ("2009", "Its start"), ("2018", "2018"), ("2022", "2022"))), ("fund",))
def rolled(c: Ctx, o: dict) -> Answer:
    """The VIX, futures 30 days out held all along, and a fund that does so. The VIX cannot be held; the futures can, and slide down the curve each day. Rebuilt here from every contract."""
    a, f = Answer(), cboe.steady()
    s = subject(o["fund"])
    v = cboe.index("VIX")
    j = pd.concat([v.rename("vix"), pd.Series(np.cumprod(1 + f["held"].to_numpy()), f.index, name="held"), pd.Series(s.close, s.dates, name="fund")], axis=1, join="inner").dropna()
    j = j[j.index >= f"{o['from_']}-02-06" if o["from_"] == "2018" else j.index >= f"{o['from_']}-01-01"]
    g = j / j.iloc[0]
    put(a, "vx_roll", rows_of(pd.DatetimeIndex(g.index), **{k: g[k].to_numpy() for k in g}), lines(("vix", "The VIX"), ("held", "30-day futures held"), ("fund", o["fund"]), fmt="f2", log=True))
    h = pd.concat([v.rename("v"), f["held"], f["m30"]], axis=1, join="inner").dropna()
    rows = []
    for y, q in h.groupby(h.index.year):
        if len(q) < 60:
            continue
        held, spot = float((1 + q["held"]).prod() - 1), float(q["m30"].iloc[-1] / q["m30"].iloc[0] - 1)
        rows.append({"year": str(y), "held": held, "spot": float(q["v"].iloc[-1] / q["v"].iloc[0] - 1), "roll": (1 + held) / (1 + spot) - 1})
    put(a, "vx_roll_years", rows, bars("year", "roll", "spct0", signed=True))
    n = len(j) / 252
    tell(a, (f"{(g['fund'].iloc[-1] ** (1 / n) - 1) * 100:+.0f}% a year", f"{o['fund']} since {j.index[0].year}", "down" if g["fund"].iloc[-1] < 1 else "up"), (f"{(g['held'].iloc[-1] ** (1 / n) - 1) * 100:+.0f}% a year", "Futures held"), (f"{float(f['carry'].iloc[-1]) * 100:+.2f}%", "A day on the curve as it is now"), key="vx_roll")
    return a


GEARED = {"UPRO": ("^GSPC", 3), "SSO": ("^GSPC", 2), "SPXU": ("^GSPC", -3), "SDS": ("^GSPC", -2), "TQQQ": ("QQQ", 3), "QLD": ("QQQ", 2), "SQQQ": ("QQQ", -3), "SOXL": ("SOXX", 3), "TNA": ("IWM", 3), "TMF": ("TLT", 3), "TSLL": ("TSLA", 2), "NVDL": ("NVDA", 2)}


@card("options", "vx_drag", {"vx_drag": out("What swings take from a geared fund", date=("Day", DATE, "x"), fund=("The fund", RATIO, "value"), plain=("The index", RATIO, "value"), dream=("Index return times the gearing", RATIO, "value")), "vx_drag_table": out("Every geared fund", name=("Fund", TEXT, "group"), times=("Times", RATIO, "value"), index=("Index, past year", PCT, "value"), fund=("Fund, past year", PCT, "value"), drag=("Lost to swings", PCT, "value"), vol=("Volatility of the index", PCT, "value"), need=("Index must rise to break even", PCT, "value"))},
      (choice("fund", "Fund", "TQQQ", *((k, k) for k in GEARED)), choice("years", "Over", "5", ("1", "1 year"), ("3", "3 years"), ("5", "5 years"), ("10", "10 years"))), ("fund", "years"))
def drag(c: Ctx, o: dict) -> Answer:
    """A fund that gives three times each day does not give three times a year: swings take about (L² - L) / 2 times the variance. Shown on real funds with the real path, and how much the index must rise in a year of the volatility we forecast for the fund to end where it began, costs left out."""
    a, rows = Answer(), []
    for k, (i, L) in GEARED.items():
        try:
            f, x = subject(k), subject(i)
        except ValueError:
            continue
        j = pd.concat([pd.Series(f.close, f.dates, name="f"), pd.Series(x.close, x.dates, name="i")], axis=1, join="inner").dropna().iloc[-253:]
        r = np.diff(np.log(j["i"]))
        var = float(r.var() * 252)
        v = x.likely(126)
        rows.append({"name": k, "times": L, "index": float(j["i"].iloc[-1] / j["i"].iloc[0] - 1), "fund": float(j["f"].iloc[-1] / j["f"].iloc[0] - 1), "drag": math.expm1(-(L * L - L) / 2 * var), "vol": math.sqrt(var), "need": math.expm1((L - 1) / 2 * v * v)})
        if k == o["fund"]:
            z = pd.concat([pd.Series(f.close, f.dates, name="fund"), pd.Series(x.close, x.dates, name="plain")], axis=1, join="inner").dropna()
            z = z[z.index >= z.index[-1] - pd.DateOffset(years=int(o["years"]))]
            g = z / z.iloc[0]
            g["dream"] = (1 + L * (g["plain"] - 1)).clip(lower=0.001)
            var2 = float(np.diff(np.log(z["plain"])).var() * 252)
            put(a, "vx_drag", rows_of(pd.DatetimeIndex(g.index), **{q: g[q].to_numpy() for q in g}), lines(("fund", k), ("plain", "The index"), ("dream", f"The index's return times {L}"), fmt="f2", log=True))
            tell(a, (f"{(g['fund'].iloc[-1] - 1) * 100:+.0f}%", f"{k} over {o['years']} years"), (f"{(g['plain'].iloc[-1] - 1) * 100:+.0f}%", "The index"), (f"{math.expm1(-(L * L - L) / 2 * var2) * 100:.0f}% a year", "Taken by swings"), key="vx_drag")
    if "vx_drag" not in a.tables:
        raise ValueError(f"There are no prices of {o['fund']} here")
    put(a, "vx_drag_table", rows, table("name", {"key": "times", "fmt": "int"}, {"key": "index", "fmt": "spct0", "tone": True}, {"key": "fund", "fmt": "spct0", "tone": True}, {"key": "drag", "fmt": "spct0"}, {"key": "vol", "fmt": "pct0"}, {"key": "need", "fmt": "spct1"}, link="name"))
    return a


TAILS = {"SKEW": "SKEW", "LTV": "Left tail", "VVIX": "Volatility of the VIX", "COR3M": "Implied correlation", "DSPX": "Dispersion"}


@card("options", "vx_tail", {"vx_tail": out("Fear of the tail", date=("Day", DATE, "x"), x=("Index", RATIO, "value")), "vx_tail_after": out("What came after", fifth=("Index then", TEXT, "group"), vol=("Volatility, next month", PCT, "value"), ret=("Return, next month", PCT, "value"), worst=("Worst month that followed", PCT, "value"), days=("Days", COUNT, "value"))},
      (choice("of", "Index", "SKEW", *TAILS.items()), SPANS), ("of",))
def tail(c: Ctx, o: dict) -> Answer:
    """What the market pays against a crash, and what the S&P 500 did in the month after each fifth of its range, each day ranked only against days before it. These measures say how dear protection is; they have been poor at saying when it is needed."""
    a, x = Answer(), cboe.index(o["of"])
    k = since(x.index, o["span"])
    put(a, "vx_tail", rows_of(x.index[k:], x=x.to_numpy()[k:]), lines(("x", TAILS[o["of"]]), fmt="f1"))
    q = looks.place(x.to_numpy(float), 0, 252)
    m = subject("^GSPC")
    p = pd.Series(m.close, m.dates)
    ret = (p.shift(-21) / p - 1).reindex(x.index).to_numpy()
    vol = pd.Series(m.outcome(21) * 252, m.dates).reindex(x.index).to_numpy()
    ok = np.isfinite(q) & np.isfinite(ret) & np.isfinite(vol)
    rows = []
    for i, said in enumerate(("Lowest fifth", "Low", "Middle", "High", "Highest fifth")):
        w = ok & (q >= i / 5) & (q < (i + 1) / 5 + (i == 4))
        if w.sum() > 30:
            rows.append({"fifth": said, "vol": float(np.sqrt(vol[w].mean())), "ret": float(ret[w].mean()), "worst": float(ret[w].min()), "days": int(w.sum())})
    put(a, "vx_tail_after", rows, table("fifth", {"key": "vol", "fmt": "pct1", "heat": True}, {"key": "ret", "fmt": "spct1"}, {"key": "worst", "fmt": "spct0"}, {"key": "days", "fmt": "int"}))
    tell(a, (number(float(x.iloc[-1]), 1), "Now"), (pc(looks.rank_now(x.to_numpy()), 0), f"Of days since {x.index[0].year} were lower"), key="vx_tail")
    return a

