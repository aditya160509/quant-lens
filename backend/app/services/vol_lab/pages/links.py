"""Together: do things move at once?"""

from __future__ import annotations

import math

from ..core import board, cboe, links, looks, models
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
    forest,
    heat,
    lines,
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
from .options import SPANS, since

INPUTS["together"] = ()
MARKETS = "SPY, QQQ, IWM, EFA, EEM, HYG, TLT, GLD, USO, UUP"
LIST = Opt("list", "Names", MARKETS, kind="text")


def who(text: str, most: int = 20, least: int = 2) -> list:
    out_ = [subject(n) for n in dict.fromkeys(names(text, most))]
    if len(out_) < least:
        raise ValueError(f"Give at least {least} names")
    return out_


def headline(c: Ctx, d: dict) -> str:
    x = d.get("vt_implied") or {}
    if "now" not in x:
        return ""
    return f"Options imply that shares of the S&P 500 will move together at {x['now']:.0f}, against {x['mean']:.0f} on average since 2006" + (". The calm rests on shares cancelling out" if x["now"] < 20 else "")


@card("together", "vt_implied", {"vt_implied": out("Shares moving together", date=("Day", DATE, "x"), implied=("Implied by options", RATIO, "value"), came=("Came", RATIO, "value"))}, (SPANS,))
def implied_(c: Ctx, o: dict) -> Answer:
    """Cboe's implied correlation of the 50 largest shares over the next three months, and the average correlation of the 50 largest shares that then came. Options usually charge for more togetherness than comes: that is part of what selling the index and buying its shares earns."""
    a, x = Answer(), cboe.index("COR3M")
    p = market_of("share")
    k0 = int(np.searchsorted(p.dates, x.index[0])) - 70
    d = np.nan_to_num(board.size()[k0:])
    r = np.full((len(p.dates) - k0, 50), np.nan)
    big = None
    for i in range(len(r)):
        if i % 21 == 0:
            big = np.argsort(-d[i])[:50]
        r[i] = p.r[k0 + i, big]
    came = pd.Series(links.average(np.clip(r, -0.3, 0.3), 63), p.dates[k0:]).shift(-63) * 100
    j = pd.DataFrame({"implied": x, "came": came}).loc[x.index]
    k = since(x.index, o["span"])
    put(a, "vt_implied", rows_of(x.index[k:], 900, implied=j["implied"].to_numpy()[k:], came=j["came"].to_numpy()[k:]), lines(("implied", "Implied by options"), ("came", "Came"), fmt="f0"))
    f = j.dropna()
    tell(a, (number(float(x.iloc[-1])), "Implied now"), (pc(looks.rank_now(x.to_numpy()), 0), f"Of days since {x.index[0].year} were lower"), (f"{(f['implied'] - f['came']).mean():+.0f}", "Implied over what came, on average"), (number(float(x.min())), f"Lowest, on {x.idxmin():%-d %b %Y}"), now=float(x.iloc[-1]), mean=float(x.mean()), **{"from": str(x.index[0].date()), "to": str(x.index[-1].date()), "days": len(x)})
    return a


@card("together", "vt_average", {"vt_average": out("Average correlation", date=("Day", DATE, "x"), cor=("Average correlation", RATIO, "value")), "vt_matrix": out("Every pair", a=("Name", TEXT, "group"), b=("With", TEXT, "x"), now=("Now", RATIO, "value"), usual=("All along", RATIO, "value"), change=("Change", RATIO, "value"))},
      (LIST, Opt("days", "Days in each point", 63, 15, 504, 1, unit="days"), choice("show", "Table shows", "now", ("now", "Now"), ("usual", "All along"), ("change", "Change")), SPANS), ("list", "show"))
def average(c: Ctx, o: dict) -> Answer:
    """The average correlation of every pair of the names you choose, and each pair now against its whole past."""
    a, s = Answer(), who(o["list"])
    d, r = links.together(s)
    x = links.average(r, o["days"]) if r.shape[1] >= 3 else pd.Series(r[:, 0]).rolling(o["days"]).corr(pd.Series(r[:, 1])).to_numpy()
    k = max(since(d, o["span"]), o["days"])
    put(a, "vt_average", rows_of(d[k:], cor=x[k:]), lines(("cor", "Average correlation"), fmt="f2", refs=[ref(0)]))
    now, all_ = np.corrcoef(r[-o["days"] :].T), np.corrcoef(r.T)
    n = [q.name.replace("_", "-") for q in s]
    put(a, "vt_matrix", [{"a": n[i], "b": n[j], "now": float(now[i, j]) if i != j else None, "usual": float(all_[i, j]) if i != j else None, "change": float(now[i, j] - all_[i, j]) if i != j else None} for i in range(len(n)) for j in range(len(n))], heat("a", "b", o["show"], "f2", centered=True))
    tell(a, (number(float(x[-1]), 2), "Now"), (pc(looks.rank_now(x), 0), "Of days were lower"), (number(float(np.nanmean(x)), 2), "On average"), key="vt_average", days=len(d))
    return a


@card("together", "vt_fall", {"vt_fall": out("When it falls", pair=("With the first name", TEXT, "group"), usual=("Usual days", RATIO, "was"), worst=("Its worst days", RATIO, "value"), fair=("Worst days, corrected", RATIO, "value"))},
      (LIST, Opt("share", "Worst days", 0.1, 0.02, 0.4, 0.01, kind="share")), ("list", "share"))
def in_a_fall(c: Ctx, o: dict) -> Answer:
    """How each name moves with the first one on that name's worst days, against the other days. Loud days raise any correlation by themselves; the last column takes that out (Forbes and Rigobon 2002), so what is left is a real change."""
    a, s = Answer(), who(o["list"])
    _, r = links.together(s)
    m = r[:, 0]
    bad = m <= np.quantile(m, o["share"])
    rows = []
    more = m[bad].var() / m[~bad].var() - 1
    for j in range(1, len(s)):
        u, w = float(np.corrcoef(m[~bad], r[~bad, j])[0, 1]), float(np.corrcoef(m[bad], r[bad, j])[0, 1])
        rows.append({"pair": s[j].label if len(s[j].label) < 30 else s[j].name, "usual": u, "worst": w, "fair": w / math.sqrt(1 + more * (1 - w * w)) if more > -0.9 else w})
    put(a, "vt_fall", rows, table("pair", {"key": "usual", "fmt": "f2"}, {"key": "worst", "fmt": "f2", "heat": True}, {"key": "fair", "fmt": "f2"}))
    eq = r.mean(1)
    tell(a, (pc(float(np.expm1(m[bad].mean())), 1), f"{s[0].name} on its worst days"), (pc(float(np.expm1(eq[bad].mean())), 1), "All of them held equally"))
    return a


@card("together", "vt_dispersion", {"vt_dispersion": out("Single shares against the index", date=("Day", DATE, "x"), charged=("Charged gap", RATIO, "value"), came=("Gap that came", RATIO, "value"))}, (SPANS, Opt("names", "Shares", 100, 20, 500, 10)))
def dispersion(c: Ctx, o: dict) -> Answer:
    """The volatility of single shares over that of the index, in points: as options charge for the next month, and as it came for the largest shares, each counted by its size. When more is charged than comes, holding single shares' options against the index's loses."""
    a, t = Answer(), cboe.table()
    x = (t["VIXEQ"] - t["VIX"]).dropna()
    p, spy = market_of("share"), subject("^GSPC")
    v = board.past_mean(p.variance("close"), 21)
    k0 = int(np.searchsorted(p.dates, x.index[0]))
    d = np.nan_to_num(board.size())
    single = np.full(len(p.dates), np.nan)
    for i in range(k0, len(p.dates)):
        its = np.argsort(-d[i])[: o["names"]]
        w = d[i, its]
        q = np.sqrt(v[i, its])
        ok = np.isfinite(q)
        single[i] = (q[ok] @ w[ok]) / w[ok].sum()
    idx = pd.Series(np.sqrt(models.mean_of(spy.r**2, 21)), spy.dates).reindex(p.dates).to_numpy()
    came = pd.Series((single - idx) * math.sqrt(252) * 100, p.dates).shift(-21).reindex(x.index)
    k = since(x.index, o["span"])
    put(a, "vt_dispersion", rows_of(x.index[k:], 900, charged=x.to_numpy()[k:], came=came.to_numpy()[k:]), lines(("charged", "Charged"), ("came", "Came"), fmt="f0"))
    g = (x - came).dropna()
    lo, hi = looks.spread_of_mean(g.to_numpy(), 63)
    tell(a, (number(float(x.iloc[-1])), f"Points charged, more than on {looks.rank_now(x.to_numpy()):.0%} of days"), (f"{g.mean():+.1f}", f"Charged over what came, between {lo:+.1f} and {hi:+.1f}"))
    return a


@card("together", "vt_loud", {"vt_loud": out("Which grow loud together", a=("Market", TEXT, "group"), b=("With", TEXT, "x"), cor=("Together", RATIO, "value"))},
      (LIST, Opt("years", "Over", 5, 1, 20, 1, unit="years")), ("list",))
def loud(c: Ctx, o: dict) -> Answer:
    """Correlation of the weekly changes in volatility, not of prices: gold and shares may move apart and still grow loud on the same day."""
    a, s = Answer(), who(o["list"])
    t = pd.concat([pd.Series(np.log(np.maximum(models.mean_of(q.v, 5), 1e-9)), q.dates, name=i) for i, q in enumerate(s)], axis=1, join="inner").dropna().iloc[-252 * o["years"] :: 5].diff().dropna()
    if len(t) < 30:
        raise ValueError("These names share too few weeks")
    x = np.corrcoef(t.to_numpy().T)
    order = _order(x)
    n = [s[i].name.replace("_", "-") for i in order]
    put(a, "vt_loud", [{"a": n[i], "b": n[j], "cor": float(x[order[i], order[j]]) if i != j else None} for i in range(len(n)) for j in range(len(n))], heat("a", "b", "cor", "f2", centered=True))
    y = x - np.eye(len(x))
    i, j = np.unravel_index(int(np.argmax(y)), y.shape)
    tell(a, (number(float(y[i, j]), 2), f"{s[i].name} and {s[j].name}, the closest"), (number(float((x.sum() - len(x)) / (len(x) * (len(x) - 1))), 2), "On average"))
    return a


def _order(x: np.ndarray) -> list[int]:
    """Names put next to those they are most like."""
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform

    if len(x) < 3:
        return list(range(len(x)))
    d = np.sqrt(np.maximum(1 - x, 0))
    np.fill_diagonal(d, 0)
    return leaves_list(linkage(squareform((d + d.T) / 2, checks=False), "average", optimal_ordering=True)).tolist()


@card("together", "vt_leads", {"vt_leads": out("Who leads whom", a=("Who", TEXT, "group"), b=("Moves whom", TEXT, "x"), share=("Share of its surprises", PCT, "value"), sure=("More than chance", RATIO, "value")), "vt_net": out("Gives or takes", name=("Market", TEXT, "group"), gives=("Gives", PCT, "value"), takes=("Takes", PCT, "value"), net=("Gives less takes", PCT, "value"))},
      (LIST, Opt("days", "Days", 1000, 300, 3000, 50), Opt("h", "Days ahead", 10, 2, 60, 1), Opt("draws", "Histories drawn", 200, 50, 1000, 50)), ("list",))
def leads(c: Ctx, o: dict) -> Answer:
    """How much of each market's surprises in volatility over the next days comes from each other one (Diebold and Yilmaz 2012), with the known upward bias taken out by simulation. Outlined ones are above what unlinked markets would show. This describes the past; its rises often come after the event."""
    a, s = Answer(), who(o["list"], 14, 3)
    _, x = links.vol_lines(s, o["days"])
    g = links.spillover(x, 2, o["h"], o["draws"])
    n = [q.name.replace("_", "-") for q in s]
    m, k = g["shares"], len(n)
    put(a, "vt_leads", [{"a": n[j], "b": n[i], "share": float(m[i, j]) if i != j else None, "sure": int(i != j and g["low"][i, j] > g["chance"][i, j])} for j in range(k) for i in range(k)], heat("a", "b", "share", "pct0", outline="sure"))
    off = m - np.diag(np.diag(m))
    rows = sorted(({"name": n[i], "gives": float(off[:, i].sum()), "takes": float(off[i].sum()), "net": float(off[:, i].sum() - off[i].sum())} for i in range(k)), key=lambda r: -r["net"])
    put(a, "vt_net", rows, bars("name", "net", "spct0", flat=True, signed=True))
    tell(a, (pc(g["total"], 0), f"Of all surprises come from elsewhere, between {pc(max(g['total_low'], 0), 0)} and {pc(g['total_high'], 0)}"), (pc(g["raw"], 0), "Before the bias is taken out"), (pc(g["none"], 0), "What unlinked markets show"), key="vt_leads", days=o["days"])
    return a


@card("together", "vt_contest", {"vt_contest": out("Which correlation forecast is best?", way=("Method", TEXT, "group"), risk=("Volatility of the calmest mix", PCT, "value"), over=("Over the best", PCT, "value"), miss=("Miss of each pair", RATIO, "value"), stays=("Cannot be told from the best", TEXT, "group"))},
      (Opt("list", "Names", "AAPL, MSFT, NVDA, AMZN, JPM, BAC, XOM, CVX, JNJ, PFE, KO, PG, WMT, HD, CAT, GE, BA, NEE, T, DIS", kind="text"), Opt("days", "Days learned from", 500, 120, 1500, 10), Opt("every", "Learned again every", 21, 5, 126, 1, unit="days")), ("list",))
def contest(c: Ctx, o: dict) -> Answer:
    """Each method says how names will move together over the next stretch; the mix of least risk by its answer is then held, long and short, and its real volatility is the score, since a wrong correlation makes a calm mix loud. All use our forecast of each name's own volatility, so only correlation differs."""
    a, s = Answer(), who(o["list"], 40, 4)
    d, r = links.together(s)
    z = links.standard(s, d)
    f = np.column_stack([pd.Series(np.sqrt(q.said[21]), q.dates).reindex(d).ffill().to_numpy() for q in s])
    ok = int(np.argmax(np.isfinite(z).all(1) & np.isfinite(f).all(1)))
    r, z, f, d = r[ok:], np.nan_to_num(z[ok:]), f[ok:], d[ok:]
    n, k = o["days"], len(s)
    if len(r) < n + 250:
        raise ValueError("These names share too few days")
    begin = max(n, len(r) - 2520)
    ways = {"past": ("All past days alike", lambda x: np.corrcoef(x.T)), "fade": ("Recent days count more", lambda x: links.fading_correlation(x, 60)), "shrunk": ("Shrunk to one correlation", links.shrunk), "dcc": ("DCC, shrunk", lambda x: links.dcc(x)[0]), "one": ("One common force", links.one_factor), "same": ("No link at all", lambda x: np.eye(k)), "mix": ("Average of shrunk and recent", None)}
    held = {w: [] for w in ways}
    miss = {w: [] for w in ways}
    for t in range(begin, len(r) - 1, o["every"]):
        x = np.clip(z[t - n : t], -8, 8)
        nxt = r[t : t + o["every"]]
        came = np.corrcoef(z[t : t + max(o["every"], 21)].T)
        got = {w: q[1](x) for w, q in ways.items() if q[1]}
        got["mix"] = (got["shrunk"] + got["fade"]) / 2
        up = np.triu_indices(k, 1)
        for w, m in got.items():
            cov = m * np.outer(f[t - 1], f[t - 1]) + 1e-10 * np.eye(k)
            v = np.linalg.solve(cov, np.ones(k))
            held[w].append(nxt @ (v / v.sum()))
            miss[w].append(np.mean((m[up] - came[up]) ** 2))
    x = {w: np.concatenate(v) for w, v in held.items()}
    loss = np.column_stack([v**2 for v in x.values()]) * 1e4
    p = models.confidence_set(loss, 21)
    risk = {w: float(np.sqrt((v**2).mean() * 252)) for w, v in x.items()}
    best = min(risk.values())
    rows = sorted(({"way": ways[w][0], "risk": risk[w], "over": risk[w] / best - 1, "miss": float(np.sqrt(np.mean(miss[w]))), "stays": "Yes" if p[i] >= 0.1 else ""} for i, w in enumerate(x)), key=lambda q: q["risk"])
    put(a, "vt_contest", rows, table("way", {"key": "risk", "fmt": "pct2", "heat": True}, {"key": "over", "fmt": "spct1"}, {"key": "miss", "fmt": "f2"}, "stays"))
    tell(a, (rows[0]["way"], "Least risk on days it had not seen"), (f"{(risk['same'] / best - 1) * 100:.0f}%", "More risk for one who ignores links"), days=len(next(iter(x.values()))), **{"from": str(d[begin].date()), "to": str(d[-1].date())})
    return a


@card("together", "vt_pair", {"vt_pair": out("One pair", date=("Day", DATE, "x"), cor=("Correlation", RATIO, "value"), lo=("From", RATIO, "low"), hi=("To", RATIO, "high"), beta=("Beta", RATIO, "value")), "vt_pair_when": out("When", when=("Days", TEXT, "group"), cor=("Correlation", RATIO, "value"), lo=("From", RATIO, "low"), hi=("To", RATIO, "high"), days=("Days", COUNT, "value"))},
      (Opt("first", "First", "SPY", kind="text"), Opt("second", "Second", "TLT", kind="text"), Opt("days", "Days in each point", 63, 15, 504, 1, unit="days"), SPANS), ("first", "second"))
def pair(c: Ctx, o: dict) -> Answer:
    """How two names move together over time, with a 90% range for so few days, and whether it differs between rises and falls and between night and day."""
    a, x, y = Answer(), subject(o["first"]), subject(o["second"])
    d, r = links.together([x, y])
    u, v, n = pd.Series(r[:, 0]), pd.Series(r[:, 1]), o["days"]
    cor = u.rolling(n).corr(v).to_numpy()
    z, w = np.arctanh(np.clip(cor, -0.999, 0.999)), 1.645 / math.sqrt(n - 3)
    beta = (v.rolling(n).cov(u) / u.rolling(n).var()).to_numpy()
    k = max(since(d, o["span"]), n)
    put(a, "vt_pair", rows_of(d[k:], cor=cor[k:], lo=np.tanh(z - w)[k:], hi=np.tanh(z + w)[k:], beta=beta[k:]), lines(("cor", "Correlation"), ("beta", f"Beta of {y.name} to {x.name}", {"left": True, "dash": True}), fmt="f2", band=("lo", "hi", "9 times in 10"), refs=[ref(0)]))
    rows = []

    def add(said: str, p: np.ndarray, q: np.ndarray) -> None:
        if len(p) > 60:
            m = float(np.corrcoef(p, q)[0, 1])
            e = 1.645 / math.sqrt(len(p) - 3)
            rows.append({"when": said, "cor": m, "lo": math.tanh(math.atanh(m) - e), "hi": math.tanh(math.atanh(m) + e), "days": len(p)})

    r5 = r[-1260:]
    add("All days, 5 years", r5[:, 0], r5[:, 1])
    up = r5[:, 0] > 0
    add(f"{x.name} rises", r5[up, 0], r5[up, 1])
    add(f"{x.name} falls", r5[~up, 0], r5[~up, 1])
    g = pd.concat([pd.Series(x.gap, x.dates), pd.Series(y.gap, y.dates)], axis=1, join="inner").iloc[-1260:].to_numpy()
    if not (x.mixed or y.mixed or "coin" in (x.family, y.family)):
        add("At night", g[:, 0], g[:, 1])
        m = pd.concat([pd.Series(x.r - x.gap, x.dates), pd.Series(y.r - y.gap, y.dates)], axis=1, join="inner").iloc[-1260:].to_numpy()
        add("While open", m[:, 0], m[:, 1])
    put(a, "vt_pair_when", rows, forest("when", "cor", "lo", "hi", "f2", note="days"))
    tell(a, (number(float(cor[-1]), 2), "Correlation now"), (number(float(np.corrcoef(r.T)[0, 1]), 2), f"Since {d[0].year}"), (number(float(beta[-1]), 2), "Beta now"), key="vt_pair", days=len(d))
    return a


@card("together", "vt_odd", {"vt_odd": out("How odd is the day as a whole?", date=("Day", DATE, "x"), odd=("Oddness", RATIO, "value")), "vt_odd_days": out("The oddest", date=("Day", DATE, "x"), odd=("Oddness", RATIO, "value"), first=("First name", PCT, "value"), next_=("First name, next month", PCT, "value"))},
      (LIST, SPANS, Opt("count", "Days listed", 10, 5, 40, 1)), ("list",))
def odd(c: Ctx, o: dict) -> Answer:
    """How far the day's set of moves lies from what is usual for these names together: large moves, or small ones in odd company (Kritzman and Li 2010). 1 is a usual day."""
    a, s = Answer(), who(o["list"], 20, 3)
    d, r = links.together(s)
    x = links.turbulence(r)
    m = pd.Series(x).rolling(10).mean().to_numpy()
    k = max(since(d, o["span"]), 510)
    if len(d) < 760:
        raise ValueError("These names share under three years of days")
    put(a, "vt_odd", rows_of(d[k:], 900, odd=m[k:]), lines(("odd", "Oddness, 10 days"), fmt="f1", refs=[ref(1, "Usual")]))
    top = k + np.argsort(-np.nan_to_num(x[k:]))[: o["count"]]
    fwd = pd.Series(r[:, 0]).rolling(21).sum().shift(-21).to_numpy()
    put(a, "vt_odd_days", [{"date": str(d[i].date()), "odd": float(x[i]), "first": math.expm1(r[i, 0]), "next_": math.expm1(fwd[i]) if np.isfinite(fwd[i]) else None} for i in top], table("date", {"key": "odd", "fmt": "f1", "heat": True}, {"key": "first", "fmt": "spct1", "tone": True, "label": s[0].name}, {"key": "next_", "fmt": "spct1", "tone": True, "label": f"{s[0].name}, next month"}))
    tell(a, (number(float(m[-1]), 1), "Past ten days, 1 is usual"), (pc(looks.rank_now(m), 0), "Of days were less odd"), key="vt_odd")
    return a


@card("together", "vt_one", {"vt_one": out("How much is one force?", date=("Day", DATE, "x"), one=("The first force", PCT, "value"), three=("The first three", PCT, "value"))},
      (choice("of", "Names", "share", ("share", "100 most traded shares"), ("list", "My list")), Opt("list", "Names", MARKETS, kind="text", needs=("of", "list")), Opt("days", "Days in each point", 126, 42, 504, 1, unit="days"), SPANS), ("of", "list"))
def one(c: Ctx, o: dict) -> Answer:
    """The share of all movement that a single common force explains, and the first three together (Kritzman and others 2011). When one force holds everything, spreading money over many names protects less."""
    a = Answer()
    if o["of"] == "share":
        p = market_of("share")
        its = np.argsort(-np.nan_to_num(p.dollars[-60:]).mean(0))[:200]
        r = p.r[:, its]
        its = its[np.isfinite(r[-min(2520, len(r)) :]).mean(0) > 0.98][:100]
        k0 = max(len(p.dates) - 2700, 0) if o["span"] != "0" else 0
        d, r = p.dates[k0:], np.nan_to_num(np.clip(p.r[k0:, its], -0.3, 0.3))
        live = np.abs(r).sum(1) > 0
        d, r = d[live], r[live]
    else:
        d, r = links.together(who(o["list"], 40, 3))
    n = o["days"]
    at = np.arange(n - 1, len(r), 5)
    one_, three = np.empty(len(at)), np.empty(len(at))
    for q, i in enumerate(at):
        x = r[i - n + 1 : i + 1]
        sd = x.std(0)
        x = (x - x.mean(0))[:, sd > 0] / sd[sd > 0]
        e = np.linalg.eigvalsh(x.T @ x if x.shape[1] <= n else x @ x.T)[::-1]
        one_[q], three[q] = e[0] / e.sum(), e[:3].sum() / e.sum()
    e = d[at]
    k = since(e, o["span"])
    put(a, "vt_one", rows_of(e[k:], one=one_[k:], three=three[k:]), lines(("one", "The first force"), ("three", "The first three"), fmt="pct0"))
    tell(a, (pc(one_[-1], 0), "One force explains"), (pc(looks.rank_now(one_), 0), "Of times it was less"))
    return a


@card("together", "vt_calm", {"vt_calm": out("Quiet when mine is loud", name=("Name", TEXT, "group"), said=("What", TEXT, "group"), ret=("Return on my worst days", PCT, "value"), cor=("Correlation on them", RATIO, "value"), vol=("Its own volatility", PCT, "value"), all_=("Return a year, all days", PCT, "value"))},
      (Opt("against", "Against", "SPY", kind="text"), choice("from_", "Look among", "fund", ("fund", "Funds"), ("share", "Shares"), ("world", "Markets")), Opt("worst", "Worst days", 0.05, 0.01, 0.3, 0.01, kind="share"), Opt("years", "Over", 5, 1, 15, 1, unit="years"), Opt("count", "Rows", 15, 5, 60, 5)), ("against", "from_"))
def calm(c: Ctx, o: dict) -> Answer:
    """What held up on the worst days of your portfolio, if one is chosen, or of the name you type. Funds that bet against the market come first and lose the rest of the time: read the last column too."""
    a = Answer()
    if c.portfolio and o["against"] == "SPY":
        from .mine import book

        m = book(c)
    else:
        m = subject(o["against"])
    p = market_of(o["from_"])
    mr = pd.Series(m.r, m.dates).reindex(p.dates).to_numpy()[-252 * o["years"] :]
    r = p.r[-252 * o["years"] :]
    ok = np.isfinite(mr)
    bad = ok & (mr <= np.nanquantile(mr, o["worst"]))
    full = np.isfinite(r[ok]).mean(0) > 0.9
    rows = []
    for j in np.flatnonzero(full):
        x = r[bad, j]
        g = np.isfinite(x)
        if g.sum() < 8 or p.names[j] == m.name:
            continue
        rows.append({"name": p.names[j], "said": p.label(p.names[j]), "ret": float(np.expm1(x[g].mean())), "cor": float(np.corrcoef(x[g], mr[bad][g])[0, 1]), "vol": float(np.nanstd(r[:, j]) * math.sqrt(p.per_year)), "all_": float(np.expm1(np.nanmean(r[:, j]) * p.per_year))})
    rows.sort(key=lambda q: -q["ret"])
    put(a, "vt_calm", rows[: o["count"]], table("name", "said", {"key": "ret", "fmt": "spct1", "tone": True}, {"key": "cor", "fmt": "f2"}, {"key": "vol", "fmt": "pct0"}, {"key": "all_", "fmt": "spct0", "tone": True}, link="name"))
    tell(a, (pc(float(np.expm1(mr[bad].mean())), 1), f"{m.label} on those {int(bad.sum())} days"))
    return a


@card("together", "vt_split", {"vt_split": out("What the movement is made of", date=("Day", DATE, "x"), market=("Market", PCT, "value"), sector=("Sectors", PCT, "value"), own=("Single shares", PCT, "value"))}, (Opt("days", "Days in each point", 63, 21, 252, 1, unit="days"), SPANS))
def split(c: Ctx, o: dict) -> Answer:
    """The movement of an average US share split into what all shares share, what its sector adds, and its own (Campbell and others 2001)."""
    from app.services.factor_lab.core import market as fm

    a, p, n = Answer(), market_of("share"), o["days"]
    of = fm.sector_of()
    lab = np.array([of.get(q, "") for q in p.names])
    r = np.clip(p.r, -0.3, 0.3)
    ok = np.isfinite(r)
    cnt = ok.sum(1)
    m = np.where(cnt > 50, np.nansum(r, 1) / np.maximum(cnt, 1), np.nan)
    sec, own = np.zeros(len(r)), np.zeros(len(r))
    for s in sorted(set(lab) - {""}):
        i = lab == s
        k = ok[:, i].sum(1)
        x = np.nansum(r[:, i], 1) / np.maximum(k, 1)
        sec += k * (x - m) ** 2
        own += np.nansum((r[:, i] - x[:, None]) ** 2, 1)
    tot = ok[:, lab != ""].sum(1)
    q = pd.DataFrame({"market": m**2, "sector": sec / np.maximum(tot, 1), "own": own / np.maximum(tot, 1)}, p.dates)[cnt > 50].rolling(n).mean().dropna()
    x = q.div(q.sum(axis=1), axis=0)
    d = pd.DatetimeIndex(x.index)
    k = since(d, o["span"])
    put(a, "vt_split", rows_of(d[k:], 800, **{z: x[z].to_numpy()[k:] for z in x}), stack(("market", "Market"), ("sector", "Sectors"), ("own", "Single shares")))
    tell(a, (pc(float(x["market"].iloc[-1]), 0), "Is the market"), (pc(looks.rank_now(x["market"].to_numpy()), 0), "Of days it was less"), (pc(float(x["own"].iloc[-1]), 0), "Is single shares"))
    return a


