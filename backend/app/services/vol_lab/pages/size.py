"""Size: what should I do about it?"""

from __future__ import annotations

import math

from ..core import cboe, chains, forecast, implied, looks, sizing, states
from ..core.models import fading, mean_of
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
    hist,
    inp,
    lines,
    money,
    names,
    np,
    number,
    out,
    pairs,
    pc,
    pd,
    put,
    ref,
    rows_of,
    subject,
    table,
    tell,
)

INPUTS["size"] = (
    inp("Rule", "target", "Volatility to hold", 0.12, 0.01, 1, 0.005, kind="share"),
    inp("Rule", "most", "Most exposure", 1.5, 0.1, 5, 0.05, unit="times", help="Above 1 is borrowed at the cash rate"),
    inp("Rule", "band", "Trade only when off by", 0.1, 0, 0.5, 0.01, kind="share"),
    inp("Rule", "every", "Look every", 5, 1, 63, unit="days"),
    inp("Rule", "by", "Forecast by", "ours", kind="choice", choices=(("ours", "Ours, next week"), ("month", "Ours, next month"), ("last", "Last 21 days"), ("fading", "Recent days first"), ("long", "Last half year"))),
    inp("Test", "cost", "Cost of a trade", 3.0, 0, 100, 0.5, unit="bps"),
    inp("Test", "since", "From", 1994, 1990, 2025, 1),
)


def cash_of(d: pd.DatetimeIndex) -> np.ndarray:
    from app.services.portfolio_v2.core.panel import cash_returns

    return cash_returns(d)


def vols(s, by: str) -> np.ndarray:
    """A forecast of volatility a year, known each evening."""
    v = {"ours": lambda: s.said[5], "month": lambda: s.said[21], "last": lambda: mean_of(s.v, 21), "fading": lambda: fading(s.v, 11), "long": lambda: mean_of(s.v, 126)}[by]()
    return np.sqrt(v * s.per_year)


def setup(c: Ctx, s=None):
    """The days of the test: returns, cash, and the first day with a forecast by every way."""
    s = s or c.s
    v = {k: vols(s, k) for k in ("ours", "month", "last", "fading", "long")}
    ok = np.isfinite(np.array(list(v.values()))).all(0)
    k = max(int(np.argmax(ok)), int(np.searchsorted(s.dates, pd.Timestamp(c.p["since"], 1, 1))))
    if len(s.dates) - k < 500:
        raise ValueError(f"{s.label} has under two years of days to test on")
    r = np.expm1(s.r[k:])
    return s, s.dates[k:], r, cash_of(s.dates[k:]), {q: np.nan_to_num(x[k:]) for q, x in v.items()}


def headline(c: Ctx, d: dict) -> str:
    x = d.get("vz_steady") or {}
    if "now" not in x:
        return ""
    return f"To hold {c.p['target']:.0%} volatility in {c.s.label}, own {x['now']:.0%} of your money in it now. The worst fall would have been {x['fall']:.0%} instead of {x['alone']:.0%}"


@card("size", "vz_steady", {"vz_steady": out("Steady risk against leaving it alone", date=("Day", DATE, "x"), steady=("Steady", RATIO, "value"), same=("Same exposure, never changed", RATIO, "value"), alone=("Left alone", RATIO, "value")), "vz_figures": out("What it did", what=("Held", TEXT, "group"), ret=("A year", PCT, "value"), vol=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), bad=("Worst months", PCT, "value"), good=("Best months", PCT, "value"), wobble=("Volatility wobbles by", PCT, "value"), trades=("Traded a year", RATIO, "value")), "vz_exposure": out("How much was held", date=("Day", DATE, "x"), held=("Exposure", PCT, "value"))}, ())
def steady(c: Ctx, o: dict) -> Answer:
    """Holding more when calm and less when loud, so that risk stays the same, decided each evening and traded at the next day's close, after costs. The fair rival is the same average exposure never changed, not the name held in full. Worst and best months are the average of the twentieth part at each end."""
    a = Answer()
    s, d, r, cash, v = setup(c)
    p = c.p
    w = sizing.exposures(v[p["by"]], p["target"], p["most"], p["band"], p["every"])
    x, trades = sizing.ran(w, r, cash, p["cost"] / 1e4)
    flat = float(w.mean())
    y, t2 = sizing.ran(np.full(len(w), flat), r, cash, p["cost"] / 1e4)
    alone = np.r_[0.0, r[1:]]
    put(a, "vz_steady", rows_of(d, 1000, steady=np.cumprod(1 + x), same=np.cumprod(1 + y), alone=np.cumprod(1 + alone)), lines(("steady", "Steady risk"), ("same", f"{flat:.0%} held all along"), ("alone", "Left alone", {"muted": True}), fmt="f2", log=True))
    q = {"Steady risk": (x, trades), f"{flat:.0%} held all along": (y, t2), "Left alone": (alone, 0.0)}
    f = {k: sizing.figures(z[1:], cash[1:], s.per_year) for k, (z, _) in q.items()}
    put(a, "vz_figures", [{"what": k, **f[k], "trades": q[k][1]} for k in q], table("what", {"key": "ret", "fmt": "pct1"}, {"key": "vol", "fmt": "pct1"}, {"key": "sharpe", "fmt": "f2"}, {"key": "fall", "fmt": "pct0"}, {"key": "bad", "fmt": "pct1"}, {"key": "good", "fmt": "pct1"}, {"key": "wobble", "fmt": "pct1"}, {"key": "trades", "fmt": "f1"}))
    put(a, "vz_exposure", rows_of(d, 900, held=w), lines(("held", "Exposure", {"kind": "step"}), fmt="pct0", refs=[ref(flat, "On average")]))
    one, two, three = f.values()
    e, g = x[1:] - cash[1:], y[1:] - cash[1:]
    diff = e - g * (e.std() / g.std())
    lo, hi = looks.spread_of_mean(diff, 21, 300)
    tell(a, (pc(w[-1], 0), "To hold now"), (f"{one['fall']:.0%}", f"Worst fall, {two['fall']:.0%} for the same exposure never changed", "up" if one["fall"] > two["fall"] else "down"), (f"{one['sharpe']:.2f}", f"Sharpe, against {two['sharpe']:.2f}"), say=f"At the same risk it made {diff.mean() * 252 * 100:+.1f}% a year more, between {lo * 25200:+.1f} and {hi * 25200:+.1f}: {'more than chance explains' if lo * 25200 > 0.25 else 'less than nothing changed' if hi < 0 else 'not clearly more than chance'}.", key="vz_steady", now=float(w[-1]), fall=one["fall"], alone=three["fall"], **{"from": str(d[0].date()), "to": str(d[-1].date()), "days": len(d)})
    return a


@card("size", "vz_rules", {"vz_rules": out("Other rules, same test", rule=("Rule", TEXT, "group"), sharpe=("Sharpe", RATIO, "value"), ret=("A year", PCT, "value"), vol=("Volatility", PCT, "value"), fall=("Worst fall", PCT, "value"), bad=("Worst months", PCT, "value"), trades=("Traded a year", RATIO, "value"), held=("Held on average", PCT, "value"))}, ())
def rules(c: Ctx, o: dict) -> Answer:
    """Every sensible version of the rule on the same days, after costs. Look at the range and not at the best one: the best of many is partly luck."""
    a = Answer()
    s, _, r, cash, v = setup(c)
    p, cost = c.p, c.p["cost"] / 1e4
    base = lambda x, **k: sizing.exposures(x, k.get("target", p["target"]), k.get("most", p["most"]), k.get("band", p["band"]), k.get("every", p["every"]))
    f = v[p["by"]]
    q90 = pd.Series(f).expanding(250).quantile(0.8).bfill().to_numpy()
    down = np.sqrt(fading(np.where(s.r < 0, s.r**2 * 2, 0), 21) * s.per_year)[-len(r) :]
    ways = {"As set": base(f), "Never above 1": base(f, most=1.0), "Every day, no band": base(f, band=0.0, every=1), "Once a month": base(f, every=21), "Wide band, a quarter": base(f, band=0.25),
            "Only less when loud": np.where(f > q90, np.minimum(p["target"] / f, 1), 1.0), "By falls alone": base(down), "By last 21 days": base(v["last"]), "By the last half year": base(v["long"]), "By ours, a month": base(v["month"]), "Half the target": base(f, target=p["target"] / 2), "Square of it, variance": np.minimum((p["target"] / f) ** 2, p["most"]), "Held in full": np.ones(len(r))}
    rows = []
    for k, w in ways.items():
        x, t = sizing.ran(w, r, cash, cost)
        g = sizing.figures(x[1:], cash[1:], s.per_year)
        rows.append({"rule": k, **{z: g[z] for z in ("sharpe", "ret", "vol", "fall", "bad")}, "trades": t if k != "Held in full" else 0.0, "held": float(np.mean(w))})
    put(a, "vz_rules", rows, table("rule", {"key": "sharpe", "fmt": "f2", "heat": True}, {"key": "ret", "fmt": "pct1"}, {"key": "vol", "fmt": "pct1"}, {"key": "fall", "fmt": "pct0"}, {"key": "bad", "fmt": "pct1"}, {"key": "held", "fmt": "pct0"}, {"key": "trades", "fmt": "f1"}))
    z = [q["sharpe"] for q in rows[:-1]]
    tell(a, (f"{min(z):.2f} to {max(z):.2f}", f"Sharpe over {len(z)} versions, {rows[-1]['sharpe']:.2f} held in full"))
    return a


@card("size", "vz_where", {"vz_where": out("Where it helps and where not", name=("Market", TEXT, "group"), more=("Sharpe, gained", RATIO, "value"), bad=("Worst months, milder by", PCT, "value"), fall=("Worst fall, milder by", PCT, "value"), wobble=("Steadier by", PCT, "value"), years=("Years", COUNT, "value"))},
      (Opt("list", "Markets", "SPY, QQQ, IWM, EFA, EEM, HYG, LQD, TLT, IEF, GLD, SLV, USO, EURUSD=X, JPY=X, BTC-USD", kind="text"),), ("list",))
def where(c: Ctx, o: dict) -> Answer:
    """The rule on each market against the same average exposure never changed, set to the same risk. Steadier risk and milder worst months come almost everywhere; a better return for the risk comes mostly for shares and credit, where loud times are also falling ones (Harvey and others 2018)."""
    a, rows, p = Answer(), [], c.p
    for n in names(o["list"], 30):
        try:
            s, _, r, cash, v = setup(c, subject(n))
        except ValueError:
            continue
        w = sizing.exposures(v[p["by"]] * (p["target"] / np.median(v["long"][v["long"] > 0])), p["target"], 3.0, p["band"], p["every"])  # in steps of its own usual volatility, so a cap does not decide it
        x, _ = sizing.ran(w, r, cash, p["cost"] / 1e4)
        y, _ = sizing.ran(np.full(len(w), 1.0), r, cash, 0.0)
        e, g = x[1:] - cash[1:], y[1:] - cash[1:]
        e = e * (g.std() / e.std())
        f1, f2 = sizing.figures(e, np.zeros(len(e)), s.per_year), sizing.figures(g, np.zeros(len(g)), s.per_year)
        rows.append({"name": s.label, "more": f1["sharpe"] - f2["sharpe"], "bad": f1["bad"] - f2["bad"], "fall": f1["fall"] - f2["fall"], "wobble": 1 - f1["wobble"] / f2["wobble"], "years": len(r) / s.per_year})
    if not rows:
        raise ValueError("None of these has enough days")
    rows.sort(key=lambda q: -q["more"])
    put(a, "vz_where", rows, table("name", {"key": "more", "fmt": "sf2", "heat": True}, {"key": "bad", "fmt": "spct1", "tone": True}, {"key": "fall", "fmt": "spct0", "tone": True}, {"key": "wobble", "fmt": "spct0"}, {"key": "years", "fmt": "int"}))
    tell(a, (f"{sum(q['more'] > 0 for q in rows)} of {len(rows)}", "Better return for the risk"), (f"{sum(q['bad'] > 0 for q in rows)} of {len(rows)}", "Milder worst months"), (f"{sum(q['wobble'] > 0 for q in rows)} of {len(rows)}", "Steadier"))
    return a


@card("size", "vz_position", {"vz_position": out("How much to buy", name=("Name", TEXT, "group"), price=("Price", RATIO, "value"), day=("Usual day", PCT, "value"), stop=("Stop", RATIO, "value"), away=("Stop is away", PCT, "value"), shares=("Shares", COUNT, "value"), money=("Money", RATIO, "value"), share=("Of the account", PCT, "value"), chance=("Touched by chance", PCT, "value"))},
      (Opt("list", "Names", "", kind="text"), Opt("account", "Account", 100_000, 1, 1e12, 1), Opt("risk", "Lose at most, on each", 0.01, 0.0001, 0.2, 0.0005, kind="share"), Opt("steps", "Stop, usual days away", 3, 0.5, 20, 0.5), Opt("days", "Held for", 21, 1, 252, 1, unit="days"), Opt("top", "Most in one name", 0.25, 0.01, 2, 0.01, kind="share")), ("list", "account", "risk", "steps"))
def position(c: Ctx, o: dict) -> Answer:
    """Shares to buy so that a fall to the stop loses the same money in every name. The stop is so many usual days below the price, so a loud name gets a wider stop and fewer shares. The last column is the chance that noise alone touches the stop while you hold it."""
    from .name import usual_day

    a, rows = Answer(), []
    who = [subject(n) for n in names(o["list"], 40)] if o["list"].strip() else [c.s]
    for s in who:
        if s.mixed:
            raise ValueError("Type names one after another, not a mix")
        day = usual_day(s)[0] * math.sqrt(float(s.said[1][-1]))
        away = min(o["steps"] * day * 1.5, 0.95)  # a usual day is the middle one; the average one is about half as large again
        price = float(s.close[-1])
        cash = min(o["account"] * o["risk"] / away, o["account"] * o["top"])
        n = math.floor(cash / price) if s.family != "coin" else cash / price
        z = _steps(s)
        h = max(1, o["days"])
        path = np.full(h, float(np.interp(h, forecast.HORIZONS, [s.said[q][-1] for q in forecast.HORIZONS])))
        _, low = sizing.futures(z, path, 4000, 7)
        rows.append({"name": s.name.replace("_", "-"), "price": price, "day": day, "stop": price * (1 - away), "away": away, "shares": n, "money": n * price, "share": n * price / o["account"], "chance": float((low <= math.log1p(-away)).mean())})
    put(a, "vz_position", rows, table("name", {"key": "price", "fmt": "f2"}, {"key": "day", "fmt": "pct1"}, {"key": "stop", "fmt": "f2"}, {"key": "away", "fmt": "pct1"}, {"key": "shares", "fmt": "int" if all(s.family != "coin" for s in who) else "f3"}, {"key": "money", "fmt": "int"}, {"key": "share", "fmt": "pct0"}, {"key": "chance", "fmt": "pct0"}, link="name", sums=["money", "share"]))
    if len(rows) == 1:
        q = rows[0]
        tell(a, (f"{q['shares']:,.0f}" if q["shares"] >= 10 else f"{q['shares']:,.3g}", f"Of {q['name']}, for {money(q['money'], who[0].currency)}"), (money(q["stop"], who[0].currency), f"Stop, {q['away']:.1%} below"), (money(q["shares"] * (q["price"] - q["stop"]), who[0].currency), "Lost if it is hit there"))
    else:
        tell(a, (money(o["account"] * o["risk"]), "At risk in each"), (money(sum(q["money"] for q in rows)), "In all"))
    return a


def _steps(s) -> np.ndarray:
    """Past returns in steps of what was forecast for the day, their average taken out."""
    f = np.sqrt(s.said[1][:-1])
    z = s.r[1:] / f
    z = z[np.isfinite(z)][-2520:]
    return np.clip(z - z.mean(), -10, 10)


@card("size", "vz_limits", {"vz_limits": out("What could be lost", over=("Over", TEXT, "group"), var95=("1 time in 20 more than", PCT, "value"), var99=("1 in 100 more than", PCT, "value"), es99=("And then on average", PCT, "value"), money=("1 in 100, on my money", RATIO, "value")), "vz_broken": out("Were such limits right?", date=("Day", DATE, "x"), loss=("Day", PCT, "value"), limit=("Limit, 1 in 100", PCT, "value"))},
      (choice("way", "Tail", "fitted", ("fitted", "Fitted"), ("past", "Past days as they were")),), ("way",))
def limits(c: Ctx, o: dict) -> Answer:
    """Losses that a day passes 1 time in 20 and 1 in 100: past days rescaled to today's forecast, with a Pareto tail fitted to the worst tenth. Below, the limit that would have been set each evening against what came; a right one is passed on 1% of days, without clusters."""
    a, s = Answer(), c.s
    z = -_steps(s)
    f = np.sqrt(s.said[1])
    cut = lambda x, q: sizing.tail(x, q) if o["way"] == "fitted" else (float(np.quantile(x, 1 - q)), float(x[x >= np.quantile(x, 1 - q)].mean()))
    rows = []
    d1 = float(f[-1])
    v95, v99 = cut(z, 0.05), cut(z, 0.01)
    rows.append({"over": "One day", "var95": -math.expm1(-v95[0] * d1), "var99": -math.expm1(-v99[0] * d1), "es99": -math.expm1(-v99[1] * d1)})
    for h, said in ((5, "A week"), (10, "Two weeks"), (21, "A month")):
        path = np.full(h, float(np.interp(h, forecast.HORIZONS, [s.said[q][-1] for q in forecast.HORIZONS])))
        end, _ = sizing.futures(-z, path, 20000, 7)
        q5, q1 = np.quantile(end, [0.05, 0.01])
        rows.append({"over": said, "var95": -math.expm1(q5), "var99": -math.expm1(q1), "es99": -math.expm1(float(end[end <= q1].mean()))})
    for r in rows:
        r["money"] = r["var99"] * c.hold
    put(a, "vz_limits", rows, table("over", {"key": "var95", "fmt": "pct1"}, {"key": "var99", "fmt": "pct1"}, {"key": "es99", "fmt": "pct1"}, {"key": "money", "fmt": "int"}))
    r = s.r
    zz = np.r_[np.nan, -r[1:] / f[:-1]]
    k0 = int(np.argmax(np.isfinite(zz))) + 500
    lim, last = np.full(len(r), np.nan), math.nan
    for i in range(k0, len(r)):
        if (i - k0) % 63 == 0:
            x = zz[max(0, i - 2000) : i]
            last = cut(x[np.isfinite(x)], 0.01)[0]
        lim[i] = last * f[i - 1]
    ok = np.isfinite(lim)
    hit = ok & (-r > lim)
    k = max(len(r) - 1260, k0)
    put(a, "vz_broken", rows_of(s.dates[k:], 1300, loss=np.expm1(r)[k:], limit=np.expm1(-lim)[k:]), lines(("loss", "Day", {"kind": "bars"}), ("limit", "Limit"), fmt="pct1"))
    n, m = int(ok.sum()), int(hit.sum())
    from scipy import stats

    p = float(stats.binomtest(m, n, 0.01).pvalue)
    after = float(hit[1:][hit[:-1]].mean()) if hit[:-1].any() else 0.0
    tell(a, (pc(rows[0]["var99"], 1), f"1 day in 100 is worse, {money(rows[0]['money'], s.currency)} on {money(c.hold, s.currency)}"), (pc(m / n, 1), f"Of {n:,} days passed it, 1% is right", "up" if p > 0.05 else "down"), (pc(after, 0), "Of those were followed by another the next day"), key="vz_limits")
    return a


@card("size", "vz_worst", {"vz_worst": out("The lowest point on the way", low=("Lowest point", PCT, "value")), "vz_worst_table": out("Chances", what=("Falls at some point by", TEXT, "group"), chance=("Chance", PCT, "value"), end=("Ends there or lower", PCT, "value"))},
      (Opt("days", "Held for", 63, 5, 504, 1, unit="days"), Opt("times", "Exposure", 1.0, 0.1, 5, 0.1, unit="times")), ("days", "times"))
def worst(c: Ctx, o: dict) -> Answer:
    """20,000 futures drawn from past days in today's size, loud days followed by louder ones, with no average gain assumed. A position must survive its lowest point and not only its end."""
    a, s = Answer(), c.s
    h = o["days"]
    v = np.interp(np.arange(1, h + 1), forecast.HORIZONS, [s.said[q][-1] for q in forecast.HORIZONS])
    end, low = sizing.futures(_steps(s) * o["times"], v, 20000, 7)
    low, end = np.expm1(low), np.expm1(end)
    put(a, "vz_worst", [{"low": float(x)} for x in np.sort(low)[::10]], hist("low", "Lowest point", "pct0"))
    put(a, "vz_worst_table", [{"what": f"{q:.0%}", "chance": float((low <= -q).mean()), "end": float((end <= -q).mean())} for q in (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5)], pairs("what", "end", "chance", "Ends there or lower", "Touches it", "pct0"))
    tell(a, (pc(float(np.median(low)), 0), "The middle lowest point"), (pc(float(np.quantile(low, 0.05)), 0), "1 time in 20 it is lower"), key="vz_worst")
    return a


@card("size", "vz_drag", {"vz_drag": out("What swings cost", what=("Over all its days", TEXT, "group"), v=("A year", PCT, "value")), "vz_drag_line": out("What they will cost", vol=("Volatility", PCT, "x"), need=("Needed to stand still", PCT, "value"))}, ())
def drag(c: Ctx, o: dict) -> Answer:
    """A fall of 50% needs a rise of 100%. The average day's return, times the days of a year, is more than what money really grew by; the difference is about half the variance."""
    a, s = Answer(), c.s
    r = np.expm1(s.r[1:])
    mean, grown = float(r.mean() * s.per_year), float(np.exp(s.r[1:].mean() * s.per_year) - 1)
    v = float(s.r[1:].var() * s.per_year)
    put(a, "vz_drag", [{"what": "Average day times the year", "v": mean}, {"what": "What money grew by", "v": math.log1p(grown)}, {"what": "Taken by swings", "v": -v / 2}], bars("what", "v", "spct1", flat=True, signed=True))
    x = np.linspace(0, 1, 51)
    now = s.likely(126)
    put(a, "vz_drag_line", [{"vol": float(q), "need": float(q * q / 2)} for q in x], curve("vol", ("need", "Average return a year needed to stand still"), fmt="pct0", fx="pct0", x_said="Volatility", markers=[{"date": now, "label": s.name}]))
    tell(a, (pc(v / 2, 1), f"A year taken by swings from {s.name}"), (pc(now * now / 2, 1), "At the volatility we forecast"), key="vz_drag")
    return a


@card("size", "vz_states", {"vz_states": out("Changing with the state of the market", date=("Day", DATE, "x"), switched=("Changed with the state", RATIO, "value"), same=("Same exposure, never changed", RATIO, "value"), alone=("Held in full", RATIO, "value")), "vz_states_table": out("Two ways to read the state", way=("Read by", TEXT, "group"), turns=("Changes a year", RATIO, "value"), late=("Days late at stress", RATIO, "value"), sharpe=("Sharpe", RATIO, "value"), same=("Sharpe, never changed", RATIO, "value"), fall=("Worst fall", PCT, "value"))},
      (Opt("calm", "Held when calm", 1.0, 0, 3, 0.1, kind="share"), Opt("normal", "Normal", 1.0, 0, 3, 0.1, kind="share"), Opt("stress", "Stressed", 0.3, 0, 3, 0.1, kind="share"), Opt("cost", "Cost of a change of state", 20, 2, 200, 1)), ("calm", "normal", "stress"))
def switched(c: Ctx, o: dict) -> Answer:
    """How much is held follows the state read an evening before the trade, after costs, against the same average exposure never changed. A model that flickers pays for it in trades. How dear a change of state is was chosen on the S&P 500 over these same years, which flatters the jump model a little."""
    a, s = Answer(), c.s
    p = np.array([o["calm"], o["normal"], o["stress"]])
    truth, rows = states.after(s), []
    for w, said in (("jump", "Jump model"), ("hmm", "Hidden Markov")):
        x = states.read(s, w, o["cost"])
        k = int(np.searchsorted(s.dates, x.index[0]))
        r, d = np.expm1(s.r[k:]), s.dates[k:]
        cash = cash_of(d)
        e = p[x["state"].to_numpy()]
        g, _ = sizing.ran(e, r, cash, c.p["cost"] / 1e4)
        y, _ = sizing.ran(np.full(len(e), e.mean()), r, cash, 0.0)
        f, q = sizing.figures(g[1:], cash[1:], s.per_year), sizing.figures(y[1:], cash[1:], s.per_year)
        rows.append({"way": said, "turns": float((np.diff(x["state"]) != 0).sum() / (len(x) / s.per_year)), "late": states.lateness(x["state"], truth, 2)[1], "sharpe": f["sharpe"], "same": q["sharpe"], "fall": f["fall"]})
        if w == "jump":
            put(a, "vz_states", rows_of(d, 900, switched=np.cumprod(1 + g), same=np.cumprod(1 + y), alone=np.cumprod(1 + np.r_[0, r[1:]])), lines(("switched", "Changed with the state"), ("same", f"{e.mean():.0%} held all along"), ("alone", "Held in full", {"muted": True}), fmt="f2", log=True))
            tell(a, (f"{f['sharpe']:.2f}", f"Sharpe, against {q['sharpe']:.2f} never changed", "up" if f["sharpe"] > q["sharpe"] else "down"), (pc(f["fall"], 0), f"Worst fall, against {pc(q['fall'], 0)}"), (states.NAMES[int(x['state'].iloc[-1])], "Now"), key="vz_states")
    put(a, "vz_states_table", rows, table("way", {"key": "turns", "fmt": "f1"}, {"key": "late", "fmt": "f0"}, {"key": "sharpe", "fmt": "f2"}, {"key": "same", "fmt": "f2"}, {"key": "fall", "fmt": "pct0"}))
    return a


@card("size", "vz_protect", {"vz_protect": out("Protection, or simply less", ends=("If the price ends", TEXT, "x"), put_=("With a put", PCT, "value"), less=("Holding less", PCT, "value"), full=("Neither", PCT, "value"))},
      (Opt("floor", "Lose at most", 0.1, 0.01, 0.6, 0.01, kind="share"), Opt("days", "For", 63, 5, 252, 1, unit="days")), ("floor", "days"))
def protect(c: Ctx, o: dict) -> Answer:
    """What a put that caps the loss costs, and how much less one could hold instead for the same money saved in a bad month. The price comes from options where they are here; elsewhere it is a guess from our forecast plus the usual premium, and says so."""
    a, s = Answer(), c.s
    y, k = o["days"] / 252, 1 - o["floor"]
    vol, src = None, ""
    key = {"^NSEI": "NIFTY", "^NSEBANK": "BANKNIFTY", "BTC-USD": "BTC", "ETH-USD": "ETH"}.get(s.name, s.name.removesuffix(".NS") if s.family == "india" else "")
    if key:
        try:
            g = chains.fits(key)
            x = min(g, key=lambda q: abs(q.years - o["days"] / 252))
            vol, src = float(implied.smile(np.array([math.log(k)]), x.p, x.years)[0]), f"From options on {chains.label(key)} that end {x.expiry:%-d %b %Y}"
        except ValueError:
            pass
    if vol is None:
        base = s.likely(min(forecast.HORIZONS, key=lambda q: abs(q - o["days"])))
        vol, src = base * 1.2 * (1 + 0.9 * o["floor"]), "A guess: our forecast, a fifth more for the seller, and more for the distance"
    cost = implied.greeks(1.0, k, y, vol, 0.03, 0.0, False)["price"]
    lo = k - 1 - cost  # the worst with the put
    z = _steps(s)
    v = np.full(o["days"], float(np.interp(o["days"], forecast.HORIZONS, [s.said[q][-1] for q in forecast.HORIZONS])))
    end = np.expm1(sizing.futures(z, v, 20000, 7)[0])
    bad = float(np.quantile(end, 0.01))
    less = min(max(lo / bad, 0.05), 1) if bad < lo else 1.0
    pts = [-0.5, -0.3, -0.2, -0.1, -0.05, 0, 0.05, 0.1, 0.2, 0.3]
    put(a, "vz_protect", [{"ends": q, "put_": max(q, k - 1) - cost, "less": less * q, "full": q} for q in pts], curve("ends", ("put_", "With a put"), ("less", f"Holding {less:.0%}"), ("full", "Neither", {"dash": True}), fmt="spct0", fx="spct0", x_said="The price ends"))
    pay = float(np.maximum(k - 1 - end, 0).mean())
    tell(a, (pc(cost, 1), f"Cost of the put, {cost / y * 100:.1f}% a year"), (pc(pay, 1), "What it pays back on average, by our forecast"), (pc(less, 0), "Held without it risks the same 1 time in 100"), say=f"{src}, {vol:.0%} volatility.")
    return a


@card("size", "vz_budget", {"vz_budget": out("My risk budget", name=("Holding", TEXT, "group"), share=("Of the money", PCT, "was"), risk=("Of the risk", PCT, "value"), vol=("Its volatility ahead", PCT, "value"), fits=("Share for equal risk", PCT, "value"), ticker=("Ticker", TEXT, "group"))},
      (Opt("allowed", "Volatility I allow", 0.12, 0.01, 1, 0.005, kind="share"),), ("allowed",))
def budget(c: Ctx, o: dict) -> Answer:
    """How much of the volatility you allow your portfolio uses over the next month, which holdings use it, and the shares that would make each use the same."""
    from .mine import book, weights

    a, b = Answer(), book(c)
    kept = []
    for t, n, w in weights(c)[:40]:
        try:
            kept.append((subject(t), n, w))
        except ValueError:
            continue
    if len(kept) < 2:
        raise ValueError("At least two holdings with prices here are needed")
    r = pd.concat([pd.Series(s.r, s.dates, name=i) for i, (s, _, _) in enumerate(kept)], axis=1, join="inner").iloc[-504:]
    from ..core.links import shrunk

    v = np.array([s.likely(21) for s, _, _ in kept])
    cov = shrunk(r.to_numpy()) * np.outer(v, v)
    w = np.array([x[2] for x in kept])
    part = w * (cov @ w)
    e = 1 / v
    for _ in range(200):  # shares at which each adds the same (Maillard, Roncalli and Teiletche 2010)
        m = e * (cov @ e)
        e = e * np.sqrt(m.mean() / m)
    e = e / e.sum() * w.sum()
    rows = [{"name": n, "ticker": s.name, "share": x, "risk": float(p / part.sum()), "vol": float(q), "fits": float(z)} for (s, n, x), p, q, z in zip(kept, part, v, e, strict=True)]
    rows.sort(key=lambda q: -q["risk"])
    put(a, "vz_budget", rows, table("name", {"key": "share", "fmt": "pct0"}, {"key": "risk", "fmt": "pct0", "heat": True}, {"key": "vol", "fmt": "pct0"}, {"key": "fits", "fmt": "pct0"}, link="ticker"))
    now = b.likely(21)
    tell(a, (pc(now / o["allowed"], 0), "Of the allowed volatility is used", "down" if now > o["allowed"] else "up"), (pc(now, 1), "Next month, likely"), (pc(min(o["allowed"] / now, 9.99), 0), "Of today's size would use all of it"))
    return a


@card("size", "vz_kelly", {"vz_kelly": out("Size for the fastest growth", times=("Exposure", RATIO, "x"), grow=("Middle growth a year", PCT, "value"), fall=("Chance of halving", PCT, "value"))},
      (Opt("ret", "Return I expect, over cash", 0.05, -0.5, 2, 0.005, kind="share"), Opt("doubt", "Give or take", 0.05, 0, 1, 0.005, kind="share"), Opt("years", "Over", 10, 1, 40, 1, unit="years")), ("ret", "doubt"))
def kelly(c: Ctx, o: dict) -> Answer:
    """Growth by how much is held, with your own guess of the return and how unsure you are of it. The peak is Kelly's size. Beyond it one takes more risk and grows slower, and doubt about the return moves the peak down: that is why half of it, or less, is what people use."""
    a, s = Answer(), c.s
    v = s.likely(126)
    y = o["years"]
    x = np.linspace(0, max(3.0, min(2.2 * max(o["ret"], 0.01) / v**2, 8)), 61)
    rng = np.random.default_rng(3)
    mu = o["ret"] + o["doubt"] * rng.standard_normal(4000)
    z = rng.standard_normal((4000, int(y * 12))) / math.sqrt(12)
    grow, half = [], []
    for w in x:
        path = np.cumsum((w * mu[:, None] - w * w * v * v / 2) / 12 + w * v * z, axis=1)
        grow.append(float(np.median(path[:, -1]) / y))
        half.append(float((path.min(1) < math.log(0.5)).mean()))
    full = max(o["ret"], 0) / v**2
    seen = max(o["ret"], 0) / (v**2 + o["doubt"] ** 2 * y)
    put(a, "vz_kelly", [{"times": float(w), "grow": g, "fall": q} for w, g, q in zip(x, grow, half, strict=True)], curve("times", ("grow", "Middle growth a year"), ("fall", "Chance of halving on the way", {"dash": True}), fmt="pct0", fx="x", x_said="Exposure", refs=[ref(0)]))
    tell(a, (f"{full:.2f}", f"Kelly's size at {v:.0%} volatility"), (f"{seen:.2f}", "With your doubt about the return"), (f"{seen / 2:.2f}", "Half of that, what most who use it hold"))
    return a


@card("size", "vz_alerts", {"vz_alerts": out("My lines", line=("Line", TEXT, "group"), now=("Now", TEXT, "group"), on=("Crossed", TEXT, "group"), last=("Last crossed", DATE, "x"), times=("Times", COUNT, "value"), vol=("Volatility, month after", PCT, "value"), usual=("Usually", PCT, "was"), ret=("Return, month after", PCT, "value"))},
      (Opt("lines", "Lines", "SPY vol > 25%; SPY place > 90%; VIX > 30; curve > 1; SPY move > 3; SPY state = Stressed", kind="text"),), ("lines",))
def alerts(c: Ctx, o: dict) -> Answer:
    """Your own lines, whether they are crossed now, and what followed each time they were, counting crossings at least 21 days apart. Write one as a name, a measure and a number: SPY vol > 25%, NVDA place > 90%, AAPL move > 3, VIX > 30, curve > 1, SPY state = Stressed. Measures are vol, place, move and state."""
    a, rows = Answer(), []
    for text in (x.strip() for x in o["lines"].replace("\n", ";").split(";")):
        if text:
            rows.append(_line(text))
    if not rows:
        raise ValueError("Write at least one line, such as SPY vol > 25%")
    put(a, "vz_alerts", rows, table("line", "now", {"key": "on", "label": "Crossed now"}, "last", {"key": "times", "fmt": "int"}, {"key": "vol", "fmt": "pct0"}, {"key": "usual", "fmt": "pct0"}, {"key": "ret", "fmt": "spct1", "tone": True}))
    tell(a, (str(sum(r["on"] == "Yes" for r in rows)), f"Of {len(rows)} crossed now"))
    return a


def _line(text: str) -> dict:
    import re

    m = re.fullmatch(r"\s*(.+?)\s*(>|<|=)\s*(-?[\d.]+%?|[A-Za-z]+)\s*", text)
    if not m:
        raise ValueError(f"This line could not be read: {text}")
    left, sign, right = m[1], m[2], m[3]
    word = left.split()
    if left.upper() in ("VIX", "CURVE"):
        t, s = cboe.table(), subject("SPY")
        x = (t["VIX"] if left.upper() == "VIX" else t["VIX"] / t["VIX3M"]).dropna().reindex(s.dates).dropna()
        said = lambda v: number(v, 1 if left.upper() == "VIX" else 2)
    else:
        what = word[-1].lower()
        if len(word) < 2 or what not in ("vol", "place", "move", "state"):
            raise ValueError(f"This line needs a name and one of vol, place, move or state: {text}")
        s = subject(" ".join(word[:-1]))
        if what == "vol":
            x, said = pd.Series(s.rolling(21), s.dates).dropna(), pc
        elif what == "place":
            x, said = pd.Series(looks.place(s.rolling(21), 5 * s.per_year, 250), s.dates).dropna(), pc
        elif what == "move":
            x, said = pd.Series(np.r_[np.nan, np.abs(s.r[1:]) / np.sqrt(s.said[1][:-1])], s.dates).dropna(), number
        else:
            x, said = states.read(s)["state"].astype(float), lambda v: states.NAMES[int(v)]
    if right[0].isalpha():
        if right.capitalize() not in states.NAMES:
            raise ValueError(f"A state is one of {', '.join(states.NAMES)}")
        level = float(states.NAMES.index(right.capitalize()))
    else:
        level = float(right.rstrip("%")) / (100 if right.endswith("%") else 1)
    on = x > level if sign == ">" else x < level if sign == "<" else x == level
    runs = looks.spells(on.to_numpy(), 21)
    begin = [x.index[p] for p, _ in runs]
    y = pd.Series(s.outcome(21) * s.per_year, s.dates)
    r = pd.Series(s.close, s.dates)
    r = r.shift(-21) / r - 1
    vol = y.reindex(begin).dropna()
    return {"line": text, "now": said(float(x.iloc[-1])), "on": "Yes" if on.iloc[-1] else "", "last": str(begin[-1].date()) if begin else None, "times": len(runs), "vol": float(np.sqrt(vol.mean())) if len(vol) else None, "usual": float(np.sqrt(y.mean())), "ret": float(r.reindex(begin).mean()) if len(vol) else None}

