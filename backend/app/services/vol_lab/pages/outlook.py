"""Forecast: how right is it?"""

from __future__ import annotations

import io
import math

from ..core import board, forecast, looks, models
from ..core.panel import FAMILIES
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
    curve,
    heat,
    inp,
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
    table,
    tell,
)

HORIZON = (("1", "Day"), ("5", "Week"), ("21", "Month"), ("63", "3 months"), ("126", "6 months"))
INPUTS["forecast"] = (
    inp("Judged on", "h", "Over the next", "5", kind="choice", choices=HORIZON),
    inp("Judged on", "how", "Scored by", "qlike", kind="choice", choices=tuple(board.LOSSES.items())),
    inp("Judged on", "last", "Last days", 2000, 250, 6000, 50, unit="days"),
    inp("Judged on", "market", "Names of", "share", kind="choice", choices=tuple(FAMILIES.items())),
)
SAID = dict(HORIZON)


def _score(how: str, v: float) -> str:
    return pc(v, 2) if how == "worth" else number(v, 3)


def _f(c: Ctx) -> str:
    return "pct2" if c.p["how"] == "worth" else "f3"


def headline(c: Ctx, d: dict) -> str:
    x = d.get("vw_all") or {}
    if "less" not in x:
        return ""
    return f"Over {x['names']:,} names our forecast for the next {SAID[c.p['h']].lower()} was {x['less']:.0%} less wrong than the figure most sites show, on days it had not seen"


@card("forecast", "vw_all", {"vw_all": out("All names", way=("Method", TEXT, "group"), score=("Error", RATIO, "value"), less=("Less than closing prices", PCT, "value"), usual=("Error on the middle name", RATIO, "value"), wins=("Names where ours is better", PCT, "value"))},
      (Opt("most", "Only the names that trade most", 0, 0, 1500, 50),))
def all_names(c: Ctx, o: dict) -> Answer:
    """Error on days no method had seen, averaged over every name and day. Lower is better and 0 is perfect. Every method is judged on the same days."""
    a, h = Answer(), int(c.p["h"])
    p, rows, f, y = board.everyone(c.p["market"], h, c.p["last"])
    its = np.argsort(-np.nan_to_num(p.dollars[-60:]).mean(0))[: o["most"] or None]
    ok = np.isfinite(y[:, its])
    for x in f.values():
        ok &= x[:, its] > 0
    many = ok.sum(0) >= 60
    if not many.any():
        raise ValueError("No name of this market has enough days")
    got, by_day = {}, {}
    for k, x in f.items():
        q = np.where(ok, board.loss(np.where(ok, x[:, its], 1), np.where(ok, y[:, its], 1), c.p["how"]), 0)
        got[k] = (float(q[ok].mean()), q.sum(0)[many] / ok.sum(0)[many])
        by_day[k] = q.sum(1)[ok.any(1)] / ok.sum()
    base = got["closes"][0]
    out_ = [{"way": board.WAYS[k][0], "says": board.WAYS[k][1], "score": s, "less": 1 - s / base, "usual": float(np.median(e)), "wins": float((got["ours"][1] < e).mean()) if k != "ours" else None} for k, (s, e) in sorted(got.items(), key=lambda t: t[1][0])]
    put(a, "vw_all", out_, table("way", {"key": "score", "fmt": _f(c), "heat": True}, {"key": "less", "fmt": "pct0"}, {"key": "usual", "fmt": _f(c)}, {"key": "wins", "fmt": "pct0"}, note="says"))
    first = min(got, key=lambda k: got[k][0])
    say = ""
    if first != "ours":
        d = (by_day["ours"] - by_day[first]) * len(by_day[first])
        lo = looks.spread_of_mean(d, max(21, 2 * h), 300)[0]
        say = f"{board.WAYS[first][0]} is {d.mean() / got['ours'][0]:.1%} less wrong than ours, {'more than chance explains' if lo > 0 else 'which may be chance'}."
    tell(a, (pc(1 - got["ours"][0] / base, 0), "Less error than the last month's closing prices"), (pc(float((got["ours"][1] < got["closes"][1]).mean()), 1), f"Of {many.sum():,} names are better forecast"), say=say, less=1 - got["ours"][0] / base, names=int(many.sum()), days=int(ok.any(1).sum()), **{"from": str(p.dates[rows][0].date()), "to": str(p.dates[-1].date())})
    return a


@card("forecast", "vw_one", {"vw_one": out("One name, every method", way=("Method", TEXT, "group"), score=("Error", RATIO, "value"), less=("Less than last month carried on", PCT, "value"), stays=("Cannot be told from the best", TEXT, "group"), chance=("Chance it is as good", PCT, "value"), now=("Says now", PCT, "value"))},
      (Opt("count", "Draws", 1000, 200, 5000, 100),))
def one_name(c: Ctx, o: dict) -> Answer:
    """Each method learns from the name's past only up to each quarter and is judged on what followed. Methods that cannot be told from the best are marked: a lead smaller than chance explains is not a win (Hansen, Lunde and Nason 2011)."""
    a, s, h = Answer(), c.s, int(c.p["h"])
    f, y = board.ways(s, h), s.outcome(h)
    keys, q, its = board.scored(f, y, c.p["last"], c.p["how"])
    if len(its) < 200:
        raise ValueError(f"{s.label} has too few days that no method had seen")
    p = models.confidence_set(q, max(10, 2 * h), o["count"])
    mean = q.mean(0)
    base = mean[keys.index("last")]
    rows = [{"key": k, "way": board.WAYS[k][0], "says": board.WAYS[k][1], "score": float(mean[i]), "less": float(1 - mean[i] / base), "stays": "Yes" if p[i] >= 0.1 else "", "chance": float(p[i]), "now": c.u(math.sqrt(f[k][-1] * s.per_year), s.per_year) if np.isfinite(f[k][-1]) else None} for i, k in enumerate(keys)]
    rows.sort(key=lambda r: r["score"])
    put(a, "vw_one", rows, table("way", {"key": "score", "fmt": _f(c), "heat": True}, {"key": "less", "fmt": "spct0", "tone": True}, "stays", {"key": "now", "fmt": c.fmt}, note="says"))
    tell(a, (str(sum(r["stays"] == "Yes" for r in rows)), f"Of {len(rows)} methods cannot be told from the best for {s.name}"), (f"{rows[0]['now'] * 100:.0f}%" if rows[0]["now"] and c.unit == "year" else None, f"{rows[0]['way']}, {c.said_unit}"), days=len(its), **{"from": str(s.dates[its[0]].date()), "to": str(s.dates[its[-1]].date())})
    return a


@card("forecast", "vw_held", {"vw_held": out("Do the ranges hold?", when=("Days", TEXT, "group"), wide=("9 in 10 range held", PCT, "value"), half=("Half range held", PCT, "value"), days=("Share of days", PCT, "value")), "vw_held_line": out("Through time", date=("Day", DATE, "x"), wide=("9 in 10 range", PCT, "value"), half=("Half range", PCT, "value"))},
      ())
def ranges_held(c: Ctx, o: dict) -> Answer:
    """How often outcomes fell inside the ranges we gave, over all names of the market. Right is 90% and 50%. The worst days are the hundredth part on which most names left their range at once: no range built from the past holds then."""
    a, h = Answer(), int(c.p["h"])
    p, rows, wide, half = board.held(c.p["market"], h, c.p["last"])
    with np.errstate(invalid="ignore"):
        n = np.isfinite(wide).sum(1)
        ok = n >= max(5, 0.1 * wide.shape[1])
        w, k = np.nansum(wide, 1)[ok] / n[ok], np.nansum(half, 1)[ok] / n[ok]
    if ok.sum() < 60:
        raise ValueError("There are too few days to judge the ranges on")
    y = board.everyone(c.p["market"], h, c.p["last"])[3][ok]
    med = np.nanmedian(y, 1)
    lo, hi = np.quantile(med, [0.33, 0.9])
    out_ = [{"when": said, "wide": float(w[on].mean()), "half": float(k[on].mean()), "days": float(on.mean())} for said, on in (("All days", np.ones(len(w), bool)), ("Calm markets", med <= lo), ("Usual markets", (med > lo) & (med < hi)), ("Loud markets", med >= hi), ("Worst hundredth of days", w <= np.quantile(w, 0.01)))]
    put(a, "vw_held", out_, pairs("when", "half", "wide", "Half range, 50% is right", "9 in 10 range, 90% is right", "pct0", top=1))
    d = p.dates[rows][ok]
    m = pd.DataFrame({"wide": w, "half": k}, d).rolling(21, min_periods=5).mean()
    put(a, "vw_held_line", rows_of(d, 900, wide=m["wide"].to_numpy(), half=m["half"].to_numpy()), lines(("wide", "9 in 10 range"), ("half", "Half range"), fmt="pct0", refs=[ref(0.9), ref(0.5)], limits=[0, 1]))
    tell(a, (pc(out_[0]["wide"], 0), "Held, of ranges meant to hold 90%"), (pc(out_[-1]["wide"], 0), "On the worst days"), key="vw_held")
    return a


@card("forecast", "vw_years", {"vw_years": out("Year by year", date=("Year", DATE, "x"), ours=("Ours", RATIO, "value"), last=("Last month carried on", RATIO, "was"), closes=("Closing prices", RATIO, "value"), less=("Less error", PCT, "value"))}, ())
def years(c: Ctx, o: dict) -> Answer:
    """The same error by calendar year, over all names of the market."""
    a, h, rows = Answer(), int(c.p["h"]), []
    p, at, f, y = board.everyone(c.p["market"], h, 6000)
    ok = np.isfinite(y)
    for k in ("ours", "last", "closes"):
        ok &= f[k] > 0
    q = {k: np.where(ok, board.loss(np.where(ok, f[k], 1), np.where(ok, y, 1), c.p["how"]), 0).sum(1) for k in ("ours", "last", "closes")}
    n, d = ok.sum(1), p.dates[at].year
    for t in np.unique(d):
        i = d == t
        if n[i].sum() > 500:
            r = {k: float(q[k][i].sum() / n[i].sum()) for k in q}
            rows.append({"date": f"{t}-07-01", "year": str(t), **r, "less": 1 - r["ours"] / r["last"]})
    put(a, "vw_years", rows, lines(("ours", "Ours"), ("last", "Last month carried on"), ("closes", "Closing prices"), x="date", fmt=_f(c), dots=True))
    tell(a, (f"{sum(r['less'] > 0 for r in rows)} of {len(rows)}", "Years ours was the better one"))
    return a


@card("forecast", "vw_where", {"vw_where": out("Where it is weak", group=("Group", TEXT, "group"), ours=("Ours", RATIO, "value"), last=("Last month carried on", RATIO, "was"), less=("Less error", PCT, "value"), names=("Names", COUNT, "value"))},
      (choice("by", "By", "sector", ("sector", "Sector"), ("size", "Dollars traded"), ("loud", "How loud the name is"), ("state", "State of the market"), ("age", "Years of prices")),), ("by",))
def where(c: Ctx, o: dict) -> Answer:
    """The error by kind of name or of market. A name with little history borrows its level from the others."""
    from app.services.factor_lab.core import market as fm

    a, h = Answer(), int(c.p["h"])
    p, at, f, y = board.everyone(c.p["market"], h, c.p["last"])
    ok = np.isfinite(y) & (f["ours"] > 0) & (f["last"] > 0)
    q = {k: np.where(ok, board.loss(np.where(ok, f[k], 1), np.where(ok, y, 1), c.p["how"]), 0) for k in ("ours", "last")}
    if o["by"] == "sector":
        of = fm.sector_of()
        lab = np.array([of.get(n, "Not known") for n in p.names])
        if c.p["market"] != "share":
            raise ValueError("Sectors are known for US shares only")
        masks = {k: np.broadcast_to(lab == k, ok.shape) for k in sorted(set(lab))}
    elif o["by"] in ("size", "loud"):
        x = np.nan_to_num(p.dollars[-250:]).mean(0) if o["by"] == "size" else np.nanmean(np.sqrt(np.maximum(p.v[-500:], 0)), 0)
        cut = np.nanquantile(x, [0, 0.2, 0.4, 0.6, 0.8, 1])
        said = ("Least", "Little", "Middle", "Much", "Most") if o["by"] == "size" else ("Quietest", "Quiet", "Middle", "Loud", "Loudest")
        masks = {said[i]: np.broadcast_to((x >= cut[i]) & (x <= cut[i + 1]), ok.shape) for i in range(5)}
    elif o["by"] == "state":
        m = np.nanmedian(f["last"], 1)
        cut = np.nanquantile(m, [0, 0.33, 0.67, 0.9, 1])
        masks = {k: np.broadcast_to(((m >= cut[i]) & (m <= cut[i + 1]))[:, None], ok.shape) for i, k in enumerate(("Calm", "Usual", "Unquiet", "Stressed"))}
    else:
        n = np.cumsum(p.close > 0, 0)[at] / p.per_year
        masks = {k: (n >= lo) & (n < hi) for k, lo, hi in (("Under 1 year", 0, 1), ("1 to 2", 1, 2), ("2 to 5", 2, 5), ("5 to 10", 5, 10), ("Over 10", 10, 99))}
    rows = []
    for k, m in masks.items():
        i = m & ok
        if i.sum() < 500:
            continue
        r = {j: float(q[j][i].mean()) for j in q}
        rows.append({"group": k, **r, "less": 1 - r["ours"] / r["last"], "names": int(i.any(0).sum())})
    if o["by"] == "sector":
        rows.sort(key=lambda r: r["ours"])
    put(a, "vw_where", rows, pairs("group", "last", "ours", "Last month carried on", "Ours", _f(c)))
    return a


@card("forecast", "vw_listens", {"vw_listens": out("What it listens to", input=("Input", TEXT, "group"), over=("Over the next", TEXT, "x"), weight=("Weight", RATIO, "value")), "vw_listens_line": out("Weights through time", date=("Day", DATE, "x"))},
      ())
def listens(c: Ctx, o: dict) -> Answer:
    """The weights of the regression. 0.2 on the last week means that a week 10% louder raises the forecast by about 2%. The further ahead, the more it leans on the long past."""
    a = Answer()
    f = forecast.forecasts(c.p["market"])
    show = [(1, "Last day"), (2, "Last week"), (3, "Last month"), (8, "Last half year"), (4, "Its own past"), (5, "Market this week"), (6, "Market today"), (7, "Falls this week")]
    put(a, "vw_listens", [{"input": n, "over": SAID[str(h)], "weight": float(f.beta[h][-1, k])} for k, n in show for h in forecast.HORIZONS], heat("input", "over", "weight", "f2", centered=True))
    b = f.beta[int(c.p["h"])]
    k0 = int(np.argmax(np.isfinite(b[:, 0]))) + 250
    put(a, "vw_listens_line", rows_of(f.panel.dates[k0:], 600, **{f"b{k}": b[k0:, k] for k, _ in show[:6]}), lines(*((f"b{k}", n) for k, n in show[:6]), fmt="f2", refs=[ref(0)]))
    return a


@card("forecast", "vw_what_if", {"vw_what_if": out("What if tomorrow moves this much?", over=("Over the next", TEXT, "group"), before=("As it is", PCT, "was"), after=("After it", PCT, "value"), more=("Change", PCT, "value"))},
      (Opt("move", "Tomorrow", -0.05, -0.5, 0.5, 0.005, kind="share"),), ("move",))
def what_if(c: Ctx, o: dict) -> Answer:
    """The forecast after one more day with this move, the market as it is today. A day in which the name moved by less than usual lowers it."""
    a, s = Answer(), c.s
    if s.mixed:
        raise ValueError("Choose one name for this")
    fc = forecast.forecasts(s.family)
    r = math.log1p(max(o["move"], -0.95))
    usual = s.said[1][-1]
    v = np.r_[s.v, max(r * r, 0.35 * usual)][:, None].astype(np.float32)
    rr = np.r_[s.r, r][:, None].astype(np.float32)
    none = np.zeros((len(v), 1), np.bool_)
    x, _, _ = forecast._features(np.asfortranarray(v), np.asfortranarray(rr), none)
    w, _, _ = forecast._features(np.asfortranarray(v[:-1]), np.asfortranarray(rr[:-1]), none[:-1])
    rows = []
    for h in forecast.HORIZONS:
        b = fc.beta[h][-1]
        own = [1, 2, 3, 4, 7, 8]  # the market's own inputs stay as they are
        up = float((x[-1, 0, own] - w[-1, 0, own]) @ b[own])
        f = float(s.said[h][-1])
        rows.append({"over": SAID[str(h)], "before": c.u(math.sqrt(f * s.per_year), s.per_year), "after": c.u(math.sqrt(f * math.exp(up) * s.per_year), s.per_year), "more": math.exp(up / 2) - 1})
    put(a, "vw_what_if", rows, pairs("over", "before", "after", "As it is", f"After {o['move'] * 100:+.1f}%", c.fmt))
    tell(a, (f"{rows[1]['more'] * 100:+.0f}%", f"{s.name} over the next week"), (f"{rows[2]['more'] * 100:+.0f}%", "Over the next month"))
    return a


@card("forecast", "vw_implied", {"vw_implied": out("Do options know more?", way=("Method", TEXT, "group"), score=("Error", RATIO, "value"), less=("Less than HAR", PCT, "value"))}, ())
def with_implied(c: Ctx, o: dict) -> Answer:
    """Forecasts from the name's past, from what options charge, and from both, on the same days. It works for names with an index of their options: SPY, QQQ, IWM, GLD, USO, TLT, EEM, Apple, Amazon, Alphabet, Goldman, IBM, NIFTY and the Indian shares with options, Bitcoin and Ether."""
    a, s, h = Answer(), c.s, int(c.p["h"])
    got = board.implied_of(s)
    if got is None:
        raise ValueError(f"No free index of the options on {s.label} is here")
    y = s.outcome(h)
    x = np.log(got[1].reindex(s.dates).ffill(limit=3).to_numpy() ** 2 / s.per_year)
    har = models.har_inputs(s.v, s.r, s.gap, "har")
    f = {"Its past (HAR)": models.regress(np.where(np.isfinite(x)[:, None], har, np.nan), y, h), f"Options alone ({got[0]})": models.regress(np.column_stack([np.ones(len(x)), x]), y, h), "Both": models.regress(np.column_stack([har, x]), y, h), "Ours": s.said[h]}
    f = {k: models.level(z, y, h) if k != "Ours" else z for k, z in f.items()}
    keys, q, its = board.scored(f, y, c.p["last"], c.p["how"])
    if len(its) < 200 or "Both" not in keys:
        raise ValueError(f"{got[0]} is too short to judge")
    m = dict(zip(keys, q.mean(0), strict=True))
    p = dict(zip(keys, models.confidence_set(q, max(10, 2 * h)), strict=True))
    rows = sorted(({"way": k, "score": float(v), "less": float(1 - v / m["Its past (HAR)"]), "stays": "Yes" if p[k] >= 0.1 else ""} for k, v in m.items()), key=lambda r: r["score"])
    put(a, "vw_implied", rows, table("way", {"key": "score", "fmt": _f(c), "heat": True}, {"key": "less", "fmt": "spct0", "tone": True}, {"key": "stays", "label": "Cannot be told from the best"}))
    tell(a, (pc(1 - m["Both"] / m["Its past (HAR)"], 0), f"Less error for {s.name} once options are added", "up" if m["Both"] < m["Its past (HAR)"] else "down"), days=len(its))
    return a


@card("forecast", "vw_refit", {"vw_refit": out("How often to learn again", every=("Learned again", TEXT, "group"), score=("Error", RATIO, "value"), worse=("Worse than every day", PCT, "value"))}, ())
def refit(c: Ctx, o: dict) -> Answer:
    """Our regression with weights that are left alone for a while, over all names. Ours learns again every day because it costs nothing here."""
    a, h = Answer(), int(c.p["h"])
    fc = forecast.forecasts(c.p["market"])
    p = fc.panel
    from ..core import dates

    hit, want, _ = dates.reports(p.family)
    k0 = max(len(p.dates) - c.p["last"], 700)
    x, adds, _ = forecast._features(p.v, p.r, hit)
    forecast._market(x)
    y = np.maximum(forecast.ahead(p.v, h)[0][k0:], board.FLOOR)
    add = 1 + (adds * forecast.due_in(want, p.v, h) / h)[k0:]
    rows, b = [], fc.beta[h]
    ours = forecast._say(x[k0:], b[k0:]) * add
    up = fc.said[h][k0:] / ours
    ok = np.isfinite(ours) & np.isfinite(y) & np.isfinite(up)
    for said, n in (("Every day", 1), ("Every month", 21), ("Every quarter", 63), ("Every year", 252), ("Never again", 10**6)):
        at = k0 + (np.arange(len(p.dates) - k0) // n) * n
        f = forecast._say(x[k0:], b[at]) * add * up
        rows.append({"every": said, "score": float(board.loss(f[ok], y[ok], c.p["how"]).mean())})
    for r in rows:
        r["worse"] = r["score"] / rows[0]["score"] - 1
    put(a, "vw_refit", rows, table("every", {"key": "score", "fmt": "f3"}, {"key": "worse", "fmt": "spct1", "tone": False}))
    return a


BUILD = {"day": ("Last day", lambda s: np.log(np.maximum(s.v, 1e-8))), "week": ("Last week", lambda s: np.log(models.mean_of(s.v, 5))), "two": ("Last two weeks", lambda s: np.log(models.mean_of(s.v, 10))), "month": ("Last month", lambda s: np.log(models.mean_of(s.v, 21))), "quarter": ("Last quarter", lambda s: np.log(models.mean_of(s.v, 63))), "year": ("Last year", lambda s: np.log(models.mean_of(s.v, 252))),
         "falls": ("Falls this week", lambda s: np.log(models.mean_of(np.where(s.r < 0, s.v, 0), 5) + 1e-7)), "gap": ("Gaps this month", lambda s: np.log(models.mean_of(s.gap**2, 21) + 1e-7)), "memory": ("Long memory", lambda s: np.log(models.memory(s.v, 5))), "trend": ("Return this month", lambda s: pd.Series(s.r).rolling(21).sum().to_numpy() / np.sqrt(21 * models.mean_of(s.v, 252))), "options": ("What options charge", None)}


@card("forecast", "vw_own", {"vw_own": out("Your own", input=("Input", TEXT, "group"), weight=("Weight now", RATIO, "value"), out_=("Error without it", RATIO, "value"))},
      (Opt("inputs", "Inputs", "day, week, month, falls", kind="text"), Opt("tries", "Tries so far", 1, 1, 10_000, 1)), ("inputs",))
def own(c: Ctx, o: dict) -> Answer:
    """A regression on the inputs you choose, learned and judged as the others are, with its place among them. Every set you try makes a lucky one likelier, so the lead you need grows with the tries."""
    a, s, h = Answer(), c.s, int(c.p["h"])
    want = [k for k in (x.strip() for x in o["inputs"].split(",")) if k]
    if not want or any(k not in BUILD for k in want):
        raise ValueError(f"The inputs are {', '.join(BUILD)}")
    y, col = s.outcome(h), {}
    for k in dict.fromkeys(want):
        if k == "options":
            got = board.implied_of(s)
            if got is None:
                raise ValueError(f"No index of the options on {s.label} is here")
            col[k] = np.log(got[1].reindex(s.dates).ffill(limit=3).to_numpy() ** 2 / s.per_year)
        else:
            col[k] = BUILD[k][1](s)
    run = lambda ks: models.level(models.regress(np.column_stack([np.ones(len(y)), *(col[k] for k in ks)]), y, h), y, h)
    f = board.ways(s, h)
    mine = run(list(col))
    keys, q, its = board.scored({"mine": mine, **f}, y, c.p["last"], c.p["how"])
    if "mine" not in keys:
        raise ValueError("These inputs leave too few days")
    m = q.mean(0)
    x = np.column_stack([np.ones(len(y)), *col.values()])
    ok = np.isfinite(x).all(1) & np.isfinite(y)
    b = np.linalg.lstsq(x[ok], np.log(y[ok]), rcond=None)[0]
    rows = []
    for i, k in enumerate(col):
        less = run([z for z in col if z != k])
        rows.append({"input": BUILD[k][0], "weight": float(b[i + 1]), "out_": float(board.loss(less[its], y[its], c.p["how"]).mean())})
    put(a, "vw_own", rows, table("input", {"key": "weight", "fmt": "f2"}, {"key": "out_", "fmt": _f(c)}))
    i = keys.index("mine")
    place = int((m < m[i]).sum()) + 1
    best = min((k for k in keys if k != "mine"), key=lambda k: m[keys.index(k)])
    d = q[:, keys.index(best)] - q[:, i]
    from app.services.factor_lab.core import record

    t = float(d.mean() / record.error(d, 2 * h))
    from scipy import stats

    need = float(stats.norm.ppf(1 - 0.05 / o["tries"]))
    tell(a, (_score(c.p["how"], float(m[i])), "Error"), (f"{place} of {len(keys)}", "Place"), ("Better" if t > need else "Not told apart" if t > -1.64 else "Worse", f"Than {board.WAYS[best][0]}, the best of ours"), choices=[[k, v[0]] for k, v in BUILD.items()], chosen=list(col))
    return a


@card("forecast", "vw_upload", {"vw_upload": out("Score forecasts from elsewhere", way=("Method", TEXT, "group"), score=("Error", RATIO, "value"), stays=("Cannot be told from the best", TEXT, "group"))},
      (Opt("text", "Rows of date and volatility", "", kind="text"),), ("text",))
def upload(c: Ctx, o: dict) -> Answer:
    """Paste a date and a yearly volatility in percent on each row, dated on the day it was said. It is scored on the same days as ours."""
    a, s, h = Answer(), c.s, int(c.p["h"])
    if not o["text"].strip():
        tell(a, key="vw_upload")
        put(a, "vw_upload", [], table("way"))
        return a
    try:
        t = pd.read_csv(io.StringIO(o["text"]), header=None, sep=None, engine="python").iloc[:, :2]
        t[1] = pd.to_numeric(t[1].astype(str).str.rstrip("%"), errors="coerce")
        t[0] = pd.to_datetime(t[0], errors="coerce")
        t = t.dropna()
    except (ValueError, KeyError, IndexError) as e:
        raise ValueError("Each row needs a date and a number, such as 2026-03-02, 18.5") from e
    if len(t) < 30:
        raise ValueError(f"{len(t)} rows could be read. At least 30 are needed to say anything")
    f = (t.drop_duplicates(0, keep="last").set_index(0)[1].reindex(s.dates).to_numpy(float) / 100) ** 2 / s.per_year
    y = s.outcome(h)
    w = {"theirs": f, **{k: v for k, v in board.ways(s, h).items() if k in ("ours", "har", "gjr", "last")}}
    x = np.array(list(w.values()))
    ok = np.isfinite(x).all(0) & np.isfinite(y)
    if ok.sum() < 30:
        raise ValueError(f"Only {int(ok.sum())} of these days can be scored for {s.label}")
    q = board.loss(x[:, ok], y[ok], c.p["how"]).T
    p = models.confidence_set(q, max(5, 2 * h))
    rows = sorted(({"way": "Yours" if k == "theirs" else board.WAYS[k][0], "score": float(q[:, i].mean()), "stays": "Yes" if p[i] >= 0.1 else ""} for i, k in enumerate(w)), key=lambda r: r["score"])
    put(a, "vw_upload", rows, table("way", {"key": "score", "fmt": _f(c), "heat": True}, "stays"))
    tell(a, (str(int(ok.sum())), "Days scored"), (f"{math.sqrt(y[ok].mean() / f[ok].mean()):.2f}", "Came over yours, 1 is right"))
    return a


@card("forecast", "vw_record", {"vw_record": out("The record from launch", date=("Said on", DATE, "x"), names=("Names", COUNT, "value"), score=("Error", RATIO, "value"), last=("Last month carried on", RATIO, "value"), held=("9 in 10 range held", PCT, "value"))}, ())
def record_(c: Ctx, o: dict) -> Answer:
    """Forecasts written down on the day they were made and never worked out again. Each is scored once its days have passed."""
    a, h = Answer(), int(c.p["h"])
    t = forecast.written(c.p["market"])
    if t is None or t.empty:
        raise ValueError("Nothing has been written down yet. The first entry is made when prices are next refreshed")
    fc = forecast.forecasts(c.p["market"])
    p = fc.panel
    y = forecast.ahead(p.v, h)[0]
    before = board.past_mean(p.v, 21)
    rows = []
    for d, g in t[t["h"] == h].groupby("date"):
        i = int(np.searchsorted(p.dates, d))
        j = np.array([p.at.get(n, -1) for n in g["name"]])
        if i >= len(p.dates) or p.dates[i] != d:
            continue
        came = np.where(j >= 0, y[i, j], np.nan)
        ok = np.isfinite(came) & (before[i, j] > 0)
        q = g[ok]
        came = np.maximum(came[ok], board.FLOOR)
        rows.append({"date": str(d.date()), "names": len(g), "score": float(board.loss(q["said"].to_numpy(), came, c.p["how"]).mean()) if len(q) else None, "last": float(board.loss(before[i, j][ok], came, c.p["how"]).mean()) if len(q) else None, "held": float(((came >= q["lo"]) & (came <= q["hi"])).mean()) if len(q) else None})
    done = [r for r in rows if r["score"] is not None]
    put(a, "vw_record", rows[-60:], table("date", "names", {"key": "score", "fmt": _f(c)}, {"key": "last", "fmt": _f(c)}, {"key": "held", "fmt": "pct0"}))
    tell(a, (str(len(rows)), "Days written down"), (str(len(done)), "Of them scored"), say="" if done else "The first scores come when the first forecasts have run out.")
    return a


@card("forecast", "vw_direct", {"vw_direct": out("How far can it see?", days=("Days ahead", COUNT, "x"), ours=("Ours", RATIO, "value"), last=("Last month carried on", RATIO, "value"), none=("Its average, no forecast", RATIO, "value"))}, ())
def far(c: Ctx, o: dict) -> Answer:
    """How much less wrong each is, in squared logs of volatility, than saying that a name will be as loud as it was over the past three years. At 0 it knows no more than that."""
    a, rows = Answer(), []
    fam = c.p["market"]
    for h in forecast.HORIZONS:
        _, _, f, y = board.everyone(fam, h, c.p["last"])
        p = forecast.forecasts(fam).panel
        base = board.past_mean(p.v, 756)[max(len(p.dates) - c.p["last"], 0) :]
        ok = np.isfinite(y) & (f["ours"] > 0) & (f["last"] > 0) & (base > 0)
        miss = {k: float(np.var(np.log(y[ok] / g[ok]))) for k, g in (("ours", f["ours"]), ("last", f["last"]), ("base", base))}  # one level for all is not a miss
        res = {k: 1 - miss[k] / miss["base"] for k in ("ours", "last")}
        rows.append({"days": h, **res, "none": 0.0})
    put(a, "vw_direct", rows, curve("days", ("ours", "Ours"), ("last", "Last month carried on"), fmt="pct0", x_said="Days ahead", log_x=True, refs=[ref(0, "No forecast")]))
    tell(a, (pc(rows[1]["ours"], 0), "Less wrong than its usual level, a week ahead"), (pc(rows[-1]["ours"], 0), "Half a year ahead"))
    return a

