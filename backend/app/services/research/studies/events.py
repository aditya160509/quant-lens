"""Events: what happened to prices around a date, against what was normal for the firm."""

from __future__ import annotations

from typing import Any

import bottleneck as bn
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from app.services.shared.french import factor_returns
from app.services.shared.prices import normalize_symbol

from ._events import GAP, MODEL_WORDS, MODELS, PATH, Moves, Prices, all_tests, by_date, due, lead, moves, prices, read_events, reports, widen
from .base import Answer, Cannot, Frame, In, hand, num, p_text, study

LIST = (In("ticker", "Ticker", takes=("text", "id", "group")), In("date", "Date it became public", takes=("date", "text")))
WINDOW = (In("before", "Days before", "number", 1, lo=0, hi=20, step=1), In("after", "Days after", "number", 1, lo=0, hi=60, step=1))
MODEL = In("model", "What is normal", "choice", "market", MODELS, more=True)
QUIET = In("quiet", "Quiet days to learn from", "number", 250, more=True, lo=60, hi=750, step=10)
LATE = In("late", "News came after the market closed", "flag", False, more=True, help="Then the next trading day is day 0. A time of four in the afternoon or later in the date column does the same.")
MACKINLAY = "MacKinlay, A. C. (1997). Event studies in economics and finance. Journal of Economic Literature, 35(1), 13-39."
KP = "Kolari, J. W., & Pynnonen, S. (2010). Event study testing with cross-sectional correlation of abnormal returns. Review of Financial Studies, 23(11), 3996-4025."
BMP = "Boehmer, E., Musumeci, J., & Poulsen, A. B. (1991). Event-study methodology under conditions of event-induced variance. Journal of Financial Economics, 30(2), 253-272."
SURVIVORS = "Our price file holds mostly firms that still trade today. Events that ended in failure are missing, so averages look better than they were."
MISTAKES = ("Using the date in the file, not the day the market first knew.", "Counting many firms hit on one day as many proofs.", "Choosing the window after looking at the path.")
CODE = """import pandas as pd, numpy as np
from scipy import stats
e = pd.read_csv("events.csv")  # the table of single events on this page
x, z = e["move"], e["scaled"]
"""


def _pct(v: float) -> str:
    return f"{num(v * 100)}%"


def _day(v: Any) -> str:
    return pd.Timestamp(v).strftime("%Y-%m-%d")


def _window(s: dict[str, Any]) -> tuple[int, int]:
    return -int(s["before"]), int(s["after"])


def _span(a: int, b: int) -> str:
    return "on the day" if a == b == 0 else f"over the {b - a + 1} days from {a} to {b}" if a else f"over the {b + 1} days from the date on"


def _load(f: Frame, s: dict[str, Any], path: int = PATH, *also: str) -> tuple[Prices, Moves, int, int]:
    a, b = _window(s)
    p = prices()
    return p, moves(p, read_events(f, s["ticker"], s["date"], *also), min(a, -path), max(b, path), s["model"], int(s["quiet"]), bool(s["late"])), a, b


def _path(m: Moves, name: str = "Average") -> dict[str, Any]:
    """The average total move since the first day of the path, with the range that allows for shared days."""
    total, n = np.cumsum(m.ar, axis=1), len(m.ev)
    days = np.arange(m.lo, m.hi + 1)
    wide = np.array([widen(m, m.lo, d) for d in days])
    half = stats.t.ppf(0.975, n - 1) * total.std(0, ddof=1) / np.sqrt(n) * wide * 100
    mean = total.mean(0) * 100
    return {"label": name, "points": [{"x": int(d), "y": y, "lo": y - h, "hi": y + h} for d, y, h in zip(days, mean, half, strict=True)]}


def _closes(p: Prices, names: list[str]) -> None:
    """Prices of these firms and the market, for the code to read."""
    cols = [p.at[n] for n in dict.fromkeys([*names, "SPY"]) if n in p.at]
    hand("prices", lambda: pd.DataFrame(p.more["Close"][:, cols], index=p.days, columns=[p.names[c] for c in cols]).dropna(how="all").rename_axis("date").reset_index())


def _single(a: Answer, m: Moves, lo: int, hi: int) -> None:
    car, scar = m.car(lo, hi), m.scar(lo, hi)
    order = np.argsort(-car)
    ev = m.ev
    a.table("events", "Every single event", [("ticker", "Ticker", "text"), ("date", "Day 0", "text"), ("move", "Move beyond normal (%)", "d2"), ("raw", "Move in all (%)", "d2"), ("scaled", "In usual swings", "d2")],
            [{"ticker": ev["ticker"][i], "date": _day(ev["date"][i]), "move": car[i] * 100, "raw": (np.prod(1 + m.raw[i, m.part(lo, hi)]) - 1) * 100, "scaled": scar[i]} for i in order], "Sorted from the best to the worst. A usual swing is what a quiet spell of the same length does.")


def _dropped(a: Answer, m: Moves) -> None:
    if len(m.left_out):
        a.table("left_out", "Events that could not be used", [("ticker", "Ticker", "text"), ("date", "Date", "text"), ("why", "Why", "text")],
                [{"ticker": r.ticker, "date": _day(r.asked), "why": r.why} for r in m.left_out.head(200).itertuples()])


def _checks(a: Answer, m: Moves, lo: int, hi: int) -> None:
    n, d = len(m.ev), m.dates
    a.check("Enough separate dates", d >= 10, f"{n} events fall on {d} separate date{'s' if d > 1 else ''}.", "" if d >= 10 else "Firms hit on the same day are not separate proofs. Read the result as one of few cases, not many.")
    if len(m.left_out):
        gone = len(m.left_out) / (n + len(m.left_out))
        a.check("Most events could be used", gone < 0.2, f"{len(m.left_out)} of {n + len(m.left_out)} events were left out. The table says why.", "" if gone < 0.2 else "What is left may not stand for all of them.")
    gap = m.ev.sort_values(["i", "p"]).groupby("i")["p"].diff()
    close = int((gap <= hi - lo).sum())
    if close:
        a.check("Events of one firm do not run into each other", False, f"{close} events come so soon after another event of the same firm that their days overlap.", "See the result without them.", "event_confound")


@study("event_one", "events", "One event", "What happened to this firm's price around this date?", "Single-firm event study",
       (In("names", "Firm", "names"), In("day", "Date it became public", "date"), *WINDOW, MODEL, QUIET, LATE), needs_data=False,
       mistakes=("Reading the whole move as the effect of the news. The market moved that day too.", "Testing one firm with a method made for many.", MISTAKES[0]), words="abnormal return CAR single firm announcement")
def event_one(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Takes out what was normal for the firm and judges the rest twice: against the firm's own quiet days, and against similar firms on the same days. It fits when there is one firm and one date."""
    names = s["names"]
    if len(names) != 1:
        raise Cannot("Give one firm. For several firms or dates use the average over many events")
    lo, hi = _window(s)
    p, name = prices(), normalize_symbol(names[0])
    one = pd.DataFrame({"ticker": [name], "asked": [pd.Timestamp(s["day"])]})
    _closes(p, [name])
    after = len(p.days) - 1 - int(p.day0(one["asked"], bool(s["late"]))[0])  # news of last week has no 20 days after it yet
    m = moves(p, one, min(lo, -PATH), max(hi, min(PATH, after)), s["model"], int(s["quiet"]), bool(s["late"]))
    car, scar = m.car(lo, hi)[0], m.scar(lo, hi)[0]
    r = m.resid[0][np.isfinite(m.resid[0])]
    spells = np.lib.stride_tricks.sliding_window_view(r, hi - lo + 1).sum(1)
    larger = int((np.abs(spells) >= abs(car)).sum())
    own = (1 + larger) / (1 + len(spells))
    sector = p.sector[m.ev["i"][0]]
    peers = [n for n, k in zip(p.names, p.sector, strict=True) if k == sector and n != name] if sector else []
    same = None
    if len(peers) >= 10:
        try:
            q = moves(p, pd.DataFrame({"ticker": peers, "asked": m.ev["date"][0]}), lo, hi, s["model"], int(s["quiet"]))
            others = q.scar(lo, hi)
            wilder = int((np.abs(others) >= abs(scar)).sum())
            same = (1 + wilder) / (1 + len(others)) if len(others) >= 10 else None
        except Cannot:
            same = None
    day0, raw = _day(m.ev["date"][0]), float(np.prod(1 + m.raw[0, m.part(lo, hi)]) - 1)
    worst = max(own, same or 0)
    unusual = "That is unusual by both yardsticks." if same is not None and worst < 0.05 else "That is unusual for the firm, but not beside similar firms on the same days." if own < 0.05 and same is not None else "That is unusual for the firm." if own < 0.05 else "Spells like this happen to the firm without any news, so the date alone does not explain it."
    a.said = f"{name} moved {_pct(car)} {_span(lo, hi)} beyond what {MODEL_WORDS[s['model']]}. Of its {len(spells)} quiet spells of that length {larger or 'none'} {'was' if larger == 1 else 'were'} at least as large" + (f", and {wilder or 'none'} of {len(others)} firms in its sector had as unusual a move on the same days" if same is not None else "") + f". {unusual}"
    a.write = f"The cumulative abnormal return of {name} from day {lo} to day {hi} around {day0} was {_pct(car)}, {p_text(own)} against {len(spells)} spells in the estimation window" + (f" and {p_text(same)} against {len(others)} firms of the same sector on the same days." if same is not None else ".")
    a.table("result", "The move and how unusual it was", [("what", "", "text"), ("value", "Value", "d2")], [
        {"what": "Move in all (%)", "value": raw * 100}, {"what": "Move that is normal (%)", "value": (m.raw[0, m.part(lo, hi)].sum() - car) * 100}, {"what": "Move beyond normal (%)", "value": car * 100},
        {"what": "The same in usual swings of the firm", "value": scar}, {"what": "p against its own quiet days", "value": own}, {"what": "p against similar firms, same days", "value": same}], f"Day 0 is {day0}. Daily moves beyond normal are added up, so they need not sum to the compounded move.")
    total = np.cumsum(m.ar[0]) * 100
    band = 1.96 * np.array([m.car_sd(m.lo, d)[0] for d in range(m.lo, m.hi + 1)]) * 100
    a.chart("path", f"{name}: total move beyond normal", "path", series=[{"label": name, "points": [{"x": int(d), "y": y, "lo": y - h, "hi": y + h} for d, y, h in zip(range(m.lo, m.hi + 1), total, band, strict=True)]}], xlabel="Trading days from the date", ylabel="%", event={"x": 0, "label": day0}, ribbon=True)
    a.chart("quiet", "Its own quiet spells of the same length", "hist", values=(spells * 100).round(3).tolist(), xlabel="Move beyond normal (%)", normal=False, mark=car * 100)
    if same is not None:
        a.table("peers", "Similar firms on the same days", [("ticker", "Ticker", "text"), ("move", "Move beyond normal (%)", "d2"), ("scaled", "In usual swings", "d2")], [{"ticker": q.ev["ticker"][i], "move": q.car(lo, hi)[i] * 100, "scaled": others[i]} for i in np.argsort(-np.abs(others))[:25]], f"{sector}. The 25 largest.")
    else:
        a.check("Similar firms to compare with", None, "We hold too few firms of the same sector with prices on those days, so only the firm's own past is the yardstick.")
    before = float(r.std(ddof=1)), float(m.ar[0, : -lo + m.lo].std(ddof=1)) if m.lo < lo else np.nan
    a.check("The firm was calm just before", None if np.isnan(before[1]) else before[1] < 1.5 * before[0], "Not looked at." if np.isnan(before[1]) else f"In the days before the window its daily moves were {before[1] / before[0]:.1f} times as wide as on quiet days.", "" if not before[1] >= 1.5 * before[0] else "The firm was already in a stormy time, so a large move is less surprising than the numbers say.")
    a.fact("car", "Move beyond normal, %", car * 100)
    a.fact("p_own", "p against its own quiet days", own, "p")
    a.fact("p_same", "p against similar firms", same, "p")
    a.limits = ["One event cannot show what such news does in general.", "Anything else that became public in the same days is in this number too."]
    a.code = f"""import pandas as pd, numpy as np, statsmodels.api as sm
r = pd.read_csv("prices.csv", index_col=0, parse_dates=True)[["{name}", "SPY"]].pct_change()  # adjusted closes
i = r.index.searchsorted("{day0}")
est, win = r.iloc[i{m.lo - GAP - int(s['quiet'])}:i{m.lo - GAP}], r.iloc[i{lo or ''}:i+{hi + 1}]
fit = sm.OLS(est["{name}"], sm.add_constant(est["SPY"])).fit()
car = (win["{name}"] - fit.predict(sm.add_constant(win["SPY"]))).sum()
quiet = fit.resid.rolling({hi - lo + 1}).sum().dropna()
print(car, (1 + (quiet.abs() >= abs(car)).sum()) / (1 + len(quiet)))""" if s["model"] == "market" else ""
    a.sources = [MACKINLAY, "Gelbach, J. B., Helland, E., & Klick, J. (2013). Valid inference in single-firm, single-event studies. American Law and Economics Review, 15(2), 495-541."]


@study("event_average", "events", "Many events", "What happens on average around events like these?", "Event study, average abnormal return", (*LIST, *WINDOW, MODEL, QUIET, LATE), mistakes=MISTAKES, words="CAR CAAR AAR cumulative abnormal return announcement effect")
def event_average(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Takes out what was normal for each firm and averages what is left, day by day and in total. It fits a list of firms and dates of the same kind of news."""
    _, m, lo, hi = _load(f, s)
    r = lead(m, lo, hi)
    n, d = r["n"], m.dates
    up = float((m.car(lo, hi) > 0).mean())
    a.said = f"Prices moved {_pct(r['mean'])} on average {_span(lo, hi)} beyond what {MODEL_WORDS[s['model']]}, likely between {_pct(r['lo'])} and {_pct(r['hi'])}. {up:.0%} of the {n} events were rises. " + ("Chance alone would rarely give this." if r["p"] < 0.05 else "This could be chance, so it is not evidence of a move.")
    a.write = f"The average cumulative abnormal return over days {lo} to {hi} was {_pct(r['mean'])}, 95% CI [{_pct(r['lo'])}, {_pct(r['hi'])}], adjusted BMP t({n - 1}) = {num(r['t'])}, {p_text(r['p'])}, for {n} events on {d} dates."
    spans = list(dict.fromkeys([(lo, hi), (0, 0), (-1, 1), (-5, 5), (-20, -2), (2, 20)]))
    rows = []
    for x, y in spans:
        k = lead(m, x, y)
        rows.append({"days": f"{x} to {y}", "mean": k["mean"] * 100, "lo": k["lo"] * 100, "hi": k["hi"] * 100, "median": float(np.median(m.car(x, y))) * 100, "up": float((m.car(x, y) > 0).mean()), "t": k["t"], "p": k["p"]})
    a.table("windows", "Average move beyond normal", [("days", "Days", "text"), ("mean", "Average (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("median", "Middle (%)", "d2"), ("up", "Rises", "pct"), ("t", "t", "d2"), ("p", "p", "p")], rows, f"{n} events on {d} dates. The range is for the plain average. t and p weigh each event by its own usual swing and allow for shared days, so the two can differ a little.")
    a.table("days", "Day by day", [("day", "Day", "n"), ("ar", "Average that day (%)", "d2"), ("total", "Total so far (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2")], [{"day": q["x"], "ar": m.ar[:, i].mean() * 100, "total": q["y"], "lo": q["lo"], "hi": q["hi"]} for i, q in enumerate(_path(m)["points"])])
    _single(a, m, lo, hi)
    order = np.argsort(-m.car(lo, hi))
    order = order[np.unique(np.linspace(0, n - 1, min(n, 200)).astype(int))]  # all of them, or 200 spread evenly from the best to the worst
    paths = np.round(np.cumsum(m.ar, axis=1) * 100, 2)
    a.more["each"] = [{"ticker": m.ev["ticker"][i], "date": _day(m.ev["date"][i]), "move": round(float(m.car(lo, hi)[i]) * 100, 2), "points": [[int(k), float(v)] for k, v in zip(range(m.lo, m.hi + 1), paths[i], strict=True)]} for i in order]
    _dropped(a, m)
    a.chart("path", "Average total move beyond normal", "path", series=[_path(m)], xlabel="Trading days from the date", ylabel="%", event={"x": 0, "label": "The date"}, ribbon=True)
    a.chart("spread", "Every event", "hist", values=(m.car(lo, hi) * 100).round(3).tolist(), xlabel="Move beyond normal (%)", normal=False, mark=r["mean"] * 100)
    _checks(a, m, lo, hi)
    car = m.car(lo, hi)
    top = np.sort(np.abs(car))[::-1][: max(1, n // 20)].sum() / np.abs(car).sum()
    without = float(np.delete(car, np.argmax(np.abs(car))).mean())
    a.check("No single event makes the result", np.sign(without) == np.sign(r["mean"]) and abs(without) > 0.5 * abs(r["mean"]), f"Without the largest event the average is {_pct(without)}. The largest 5% of events make up {top:.0%} of all movement.", "" if abs(without) > 0.5 * abs(r["mean"]) else "Report the middle event beside the average.")
    pre = lead(m, m.lo, -2)
    a.check("Quiet before the date", pre["p"] >= 0.05, f"From day {m.lo} to -2 prices moved {_pct(pre['mean'])}, {p_text(pre['p'])}.", "" if pre["p"] >= 0.05 else "The news may have leaked, or firms may have been chosen for how they had moved.", "event_leak")
    a.fact("car", "Average move beyond normal, %", r["mean"] * 100)
    a.fact("lo", "Low end, %", r["lo"] * 100)
    a.fact("hi", "High end, %", r["hi"] * 100)
    a.fact("t", "t", r["t"])
    a.fact("p", "p", r["p"], "p")
    a.fact("n", "Events", n, "n")
    a.fact("dates", "Separate dates", d, "n")
    a.limits = ["It shows what prices did, not what the news was worth: part of it may have been expected.", SURVIVORS]
    a.code = CODE + f"""wide = {r['wide']:.6f}  # shared days: sqrt((1 + (n - 1) r) / (1 - r)), r the average link between events on the same days
half = stats.t.ppf(.975, len(x) - 1) * x.std() / len(x)**.5 * wide
print(x.mean(), x.mean() - half, x.mean() + half)
print(z.mean() / (z.std() / len(z)**.5) / wide)  # adjusted BMP t"""
    a.sources = [MACKINLAY, BMP, KP]


@study("event_tests", "events", "Many events", "Do the different tests agree that something happened?", "Event study tests side by side", (*LIST, *WINDOW, MODEL, QUIET, LATE), mistakes=("Running all tests and reporting the one that worked.", MISTAKES[1]), words="Patell BMP Kolari-Pynnonen Corrado Cowan sign rank wild bootstrap significance")
def event_tests(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Nine tests of the same thing, with which to trust for this list and why. They differ in what they allow for: wilder days around news, one odd event, and firms that share days."""
    _, m, lo, hi = _load(f, s)
    r, rows = lead(m, lo, hi), all_tests(m, lo, hi)
    good = [x for x in rows if x["trust"] == "yes" and x["p"] is not None]
    yes = sum(x["p"] < 0.05 for x in good)
    n, d = r["n"], m.dates
    link = (r["wide"] ** 2 - 1) / (n - 1 + r["wide"] ** 2)
    alone = n / (1 + (n - 1) * link)
    a.said = f"{yes} of the {len(good)} tests that fit this list say something happened. The average move was {_pct(r['mean'])} {_span(lo, hi)}. The {n} events fall on {d} date{'s' if d > 1 else ''} and are worth about {alone:.0f} separate ones. " + ("They agree, so the finding does not hang on the test." if yes in (0, len(good)) else "They disagree, so treat it as uncertain.")
    k = next(x for x in rows if x["test"].startswith("Kolari"))
    a.write = f"The average abnormal return over days {lo} to {hi} was {_pct(r['mean'])} (N = {n} events, {d} dates), adjusted BMP t = {num(k['stat'])}, {p_text(k['p'])}; generalised rank t = {num(rows[4]['stat'])}, {p_text(rows[4]['p'])}."
    a.table("tests", "The tests side by side", [("test", "Test", "text"), ("stat", "Value", "d2"), ("p", "p", "p"), ("trust", "Trust it here", "text"), ("why", "Why", "text")], rows)
    _single(a, m, lo, hi)
    _dropped(a, m)
    a.chart("p", "Chance of this under each test if nothing happened", "bars", items=[{"label": x["test"], "value": x["p"]} for x in rows if x["p"] is not None], ylabel="p", **{"as": "d2"})
    _checks(a, m, lo, hi)
    a.fact("agree", "Fitting tests under .05", yes, "n")
    a.fact("fit", "Tests that fit", len(good), "n")
    a.fact("dates", "Separate dates", d, "n")
    a.fact("alone", "Events it is worth", alone, "d1")
    a.fact("p", "p, adjusted BMP", k["p"], "p")
    a.limits = ["Agreement of tests does not make the cause right. They all use the same dates and the same idea of normal.", SURVIVORS]
    a.code = CODE + f"""n = len(x)
print("t", stats.ttest_1samp(x, 0))
print("BMP", stats.ttest_1samp(z, 0))
print("Kolari-Pynnonen", stats.ttest_1samp(z, 0).statistic / {r['wide']:.6f})
print("sign", stats.binomtest(int((x > 0).sum()), n).pvalue)"""
    a.sources = [BMP, KP, "Patell, J. M. (1976). Corporate forecasts of earnings per share and stock price behavior. Journal of Accounting Research, 14(2), 246-276.", "Corrado, C. J. (1989). A nonparametric test for abnormal security-price performance in event studies. Journal of Financial Economics, 23(2), 385-395.", "Cowan, A. R. (1992). Nonparametric event study tests. Review of Quantitative Finance and Accounting, 2(4), 343-358.", "Kolari, J. W., & Pynnonen, S. (2011). Nonparametric rank tests for event studies. Journal of Empirical Finance, 18(5), 953-971.", "Cameron, A. C., Gelbach, J. B., & Miller, D. L. (2008). Bootstrap-based improvements for inference with clustered errors. Review of Economics and Statistics, 90(3), 414-427."]


@study("event_models", "events", "Many events", "Does the answer depend on what I call normal?", "Choice of the normal return model", (*LIST, *WINDOW, QUIET, LATE), mistakes=("Taking the model that gives the largest effect. Take the one that fits quiet days best.",), words="market model Fama-French factor model matched firm benchmark")
def event_models(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Runs eight ideas of a normal return. Each learns on the first four fifths of the quiet days and is scored on the last fifth, which it has not seen. The best one there is the one to use."""
    lo, hi = _window(s)
    p, ev, quiet = prices(), read_events(f, s["ticker"], s["date"]), int(s["quiet"])
    held = quiet // 5
    back = ev.assign(asked=p.days[np.clip(p.day0(ev["asked"], bool(s["late"])) + min(lo, -PATH) - GAP, 0, len(p.days) - 1)])  # the last fifth of the quiet days, treated as if it were the event
    seen, why = {}, {}
    for model, label in MODELS:
        try:
            seen[model] = (label, moves(p, ev, lo, hi, model, quiet, bool(s["late"])), moves(p, back, -held, -1, model, quiet - held))
        except Cannot as e:
            why[label] = str(e)
    if not seen:
        raise Cannot(next(iter(why.values())))
    both = set.intersection(*(set(zip(m.ev["i"], m.ev["p"], strict=True)) for _, m, _ in seen.values()))
    if len(both) < 2:
        raise Cannot("Fewer than two events can be judged by every model, so the models cannot be compared")
    rows, picture = [], []
    for model, (label, m, h) in seen.items():
        m = m.take(np.array([k in both for k in zip(m.ev["i"], m.ev["p"], strict=True)]))
        r = lead(m, lo, hi)
        rows.append({"id": model, "model": label, "miss": float(np.sqrt((h.ar**2).mean())) * 100, "mean": r["mean"] * 100, "lo": r["lo"] * 100, "hi": r["hi"] * 100, "t": r["t"], "p": r["p"]})
        picture.append({"label": label, "estimate": r["mean"] * 100, "lo": r["lo"] * 100, "hi": r["hi"] * 100})
    rows.sort(key=lambda r: r["miss"])
    best, low, high = rows[0], min(r["mean"] for r in rows), max(r["mean"] for r in rows)
    same = low * high > 0
    a.said = f"On days they had not seen, \"{best['model'].lower()}\" missed the firms' returns by the least, {num(best['miss'])} points a day. By that yardstick the average move was {num(best['mean'])}% ({p_text(best['p'])}). Over all {len(rows)} ideas of normal it runs from {num(low)}% to {num(high)}%" + (", always the same direction." if same else ", so even the direction hangs on this choice.")
    a.write = f"Abnormal returns were measured with {len(rows)} models; the average over days {lo} to {hi} ranged from {num(low)}% to {num(high)}%. The model with the smallest error on held-back estimation days gave {num(best['mean'])}%, 95% CI [{num(best['lo'])}%, {num(best['hi'])}%], {p_text(best['p'])}, N = {len(both)}."
    a.table("models", "Ideas of normal, the best fit first", [("model", "Normal is", "text"), ("miss", "Miss on unseen quiet days (points)", "d3"), ("mean", "Average move (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2"), ("p", "p", "p")], rows, f"The same {len(both)} events in every row.")
    a.chart("models", "Average move under each idea of normal", "forest", rows=picture, ref=0, xlabel="Move beyond normal (%)")
    a.check("The direction does not depend on the model", same, "Every model gives the same direction." if same else "Models give different directions.", "" if same else "Say so, and lead with the best fit on quiet days.")
    for label, w in why.items():
        a.check(label, None, f"Could not be run. {w}")
    a.fact("best", "Best fit", best["model"], "text")
    a.fact("low", "Lowest, %", low)
    a.fact("high", "Highest, %", high)
    a.limits = ["The best fit on quiet days is the best guess of normal, not proof that the event days would have been normal.", "The ten similar firms are chosen by how they moved on quiet days in the same sector."]
    a.code = "# For one event, on daily returns r with factor columns\nimport statsmodels.api as sm\nfor cols in ([], ['MKT'], ['MKT', 'SMB', 'HML'], ['MKT', 'SMB', 'HML', 'RMW', 'CMA', 'Mom']):\n    train, test = est.iloc[:-len(est) // 5], est.iloc[-len(est) // 5:]\n    fit = sm.OLS(train['firm'], sm.add_constant(train[cols])).fit()\n    print(cols, ((test['firm'] - fit.predict(sm.add_constant(test[cols]))) ** 2).mean() ** .5)"
    a.sources = [MACKINLAY, "Fama, E. F., & French, K. R. (2015). A five-factor asset pricing model. Journal of Financial Economics, 116(1), 1-22.", "Brown, S. J., & Warner, J. B. (1985). Using daily stock returns: The case of event studies. Journal of Financial Economics, 14(1), 3-31."]


@study("event_leak", "events", "Many events", "Did prices move before the news came out?", "Run-up before the event", (*LIST, In("back", "Trading days to look back", "number", 20, lo=5, hi=60, step=1), MODEL, QUIET, LATE), mistakes=("Calling every early move a leak. Firms are often chosen, or choose their moment, because of how they had moved.",), words="leakage insider run-up pre-announcement drift")
def event_leak(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Adds up what was not normal before the date and shows how much of the whole move had come by then."""
    back = int(s["back"])
    _, m, *_ = _load(f, {**s, "before": back, "after": 1}, back)
    pre, day = lead(m, -back, -2), lead(m, -1, 1)
    all_ = pre["mean"] + day["mean"]
    share = pre["mean"] / all_ if pre["mean"] * day["mean"] > 0 else None
    a.said = f"In the {back - 1} days before the news, prices had already moved {_pct(pre['mean'])} beyond normal, likely between {_pct(pre['lo'])} and {_pct(pre['hi'])}, against {_pct(day['mean'])} around the news itself. " + (("That early move is more than chance." + (f" It is {share:.0%} of the whole." if share else " It went the other way than the news.")) if pre["p"] < 0.05 else "The early move could be chance, so there is no sign of a leak.")
    a.write = f"The average cumulative abnormal return from day {-back} to day -2 was {_pct(pre['mean'])}, 95% CI [{_pct(pre['lo'])}, {_pct(pre['hi'])}], adjusted BMP t({pre['n'] - 1}) = {num(pre['t'])}, {p_text(pre['p'])}, N = {pre['n']}, against {_pct(day['mean'])} over days -1 to 1."
    rows = []
    for x, y in [(-back, -2), *((-k, -2) for k in (10, 5, 3) if k < back), (-1, -1), (0, 0), (1, 1)]:
        k = lead(m, x, y)
        rows.append({"days": f"{x} to {y}" if x != y else str(x), "mean": k["mean"] * 100, "lo": k["lo"] * 100, "hi": k["hi"] * 100, "t": k["t"], "p": k["p"]})
    a.table("before", "Moves before the news", [("days", "Days", "text"), ("mean", "Average (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2"), ("p", "p", "p")], rows)
    _single(a, m, -back, -2)
    _dropped(a, m)
    a.chart("path", "Average total move beyond normal", "path", series=[_path(m)], xlabel="Trading days from the date", ylabel="%", event={"x": 0, "label": "The date"}, ribbon=True)
    _checks(a, m, -back, 1)
    a.fact("early", "Early move, %", pre["mean"] * 100)
    a.fact("p", "p of the early move", pre["p"], "p")
    a.fact("share", "Share that came early", share, "pct")
    a.limits = ["An early move does not say who knew. A forecast, a rumour, or a wrong date in the list looks the same.", SURVIVORS]
    a.code = CODE + f"""wide = {pre['wide']:.6f}  # events that share days
t = stats.ttest_1samp(z, 0).statistic / wide
print(x.mean(), t, 2 * stats.t.sf(abs(t), len(z) - 1))  # days before the news"""
    a.sources = ["Keown, A. J., & Pinkerton, J. M. (1981). Merger announcements and insider trading activity. Journal of Finance, 36(4), 855-869.", KP]


def _design(f: Frame, cols: list[str], rows: pd.Series) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    """Columns of the reader as numbers, groups as yes or no columns against the first group. Also which columns came from which."""
    out, parts = {}, {}
    for c in cols:
        if f.kind(c) in ("group", "text", "id"):
            g = f.groups(c).loc[rows]
            seen = list(pd.unique(g.dropna()))
            if len(seen) > 20:
                raise Cannot(f"{f.label(c)} has {len(seen)} groups, too many to compare. Join some of them")
            seen = sorted(map(str, seen))
            parts[c] = [f"{f.label(c)}: {k} (against {seen[0]})" for k in seen[1:]]
            for k, name in zip(seen[1:], parts[c], strict=True):
                out[name] = np.where(g.isna(), np.nan, g.astype(str) == k).astype(float)
        else:
            parts[c] = [f.label(c)]
            out[f.label(c)] = f.number(c).loc[rows].to_numpy()
    return pd.DataFrame(out), parts


def _explain(y: np.ndarray, x: pd.DataFrame, p: np.ndarray) -> tuple[Any, str]:
    """A line with the error bars that fit: by date when events share dates and there are enough dates, else for unequal spread (HC3)."""
    k = len(np.unique(p))
    if k < len(y) and k >= 20:
        return sm.OLS(y, sm.add_constant(x)).fit(cov_type="cluster", cov_kwds={"groups": np.unique(p, return_inverse=True)[1]}, use_t=True), "by date"
    return sm.OLS(y, sm.add_constant(x)).fit(cov_type="HC3", use_t=True), "for unequal spread"


@study("event_why", "events", "Many events", "Why did some move more than others?", "Cross-sectional regression of abnormal returns", (*LIST, In("why", "What might explain it", "columns"), *WINDOW, MODEL, QUIET, LATE), mistakes=("Explaining the move by something known only after it.", "Plain error bars when many firms share one date."), words="cross-section determinants CAR regression firm characteristics")
def event_why(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Explains the size of each move by columns of the reader's data, such as size or the surprise in the news. It fits when each event has its own values of them."""
    cols = s["why"]
    _, m, lo, hi = _load(f, s)
    x, _ = _design(f, cols, m.ev["row"])
    keep = x.notna().all(axis=1).to_numpy()
    x, y, p = x[keep], m.car(lo, hi)[keep] * 100, m.ev["p"].to_numpy()[keep]
    flat = [c for c in x if x[c].nunique() < 2]
    if flat:
        raise Cannot(f"All events have the same value in {', '.join(flat)}, so it cannot explain a difference")
    if len(y) < x.shape[1] + 10:
        raise Cannot(f"{len(y)} events are too few for {x.shape[1]} explanations. Use fewer columns or more events")
    hand("columns", lambda: f.df.loc[m.ev["row"][keep], cols].reset_index(drop=True).assign(move=y, day=p))
    if np.linalg.matrix_rank(sm.add_constant(x)) < x.shape[1] + 1:
        raise Cannot("Two of the columns say the same thing, so they cannot be told apart. Leave one out")
    fit, bars = _explain(y, x, p)
    ci = fit.conf_int()
    rows = [{"what": "Move when all are 0" if c == "const" else c, "b": fit.params[c], "lo": ci.loc[c, 0], "hi": ci.loc[c, 1], "beta": None if c == "const" else fit.params[c] * x[c].std(), "t": fit.tvalues[c], "p": fit.pvalues[c]} for c in fit.params.index]
    slopes = [r for r in rows if r["beta"] is not None]
    top = min(slopes, key=lambda r: r["p"])
    share = float(fit.rsquared_adj)
    level = 0.05 / len(slopes)
    a.said = (f"\"{top['what']}\" goes with the move most clearly: one point more of it goes with {num(abs(top['b']))} points {'more' if top['b'] >= 0 else 'less'}, a change likely between {num(top['lo'])} and {num(top['hi'])}." if top["p"] < level else f"None of the {len(slopes)} explanations is clear once we allow for having tried {len(slopes)}." if len(slopes) > 1 else f"\"{top['what']}\" does not clearly go with the size of the move ({p_text(top['p'])}).") + f" Together they explain {max(share, 0):.0%} of the differences between {len(y)} events."
    a.write = f"Cumulative abnormal returns over days {lo} to {hi} were regressed on {len(slopes)} variable{'s' if len(slopes) > 1 else ''} with standard errors robust {'to clustering by date' if bars == 'by date' else 'to heteroskedasticity (HC3)'}, N = {len(y)}, adjusted R2 = {num(share, 3)}. The clearest was {top['what']}, b = {num(top['b'], 3)}, 95% CI [{num(top['lo'], 3)}, {num(top['hi'], 3)}], {p_text(top['p'])}."
    a.table("model", "What goes with a larger move", [("what", "", "text"), ("b", "b (points)", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("beta", "One usual step gives (points)", "d2"), ("t", "t", "d2"), ("p", "p", "p")], rows, f"Error bars {bars}. The move is in percent. A usual step is one standard deviation of the column.")
    a.chart("why", "What goes with a larger move", "forest", rows=[{"label": r["what"], "estimate": r["beta"], "lo": r["lo"] * x[r["what"]].std(), "hi": r["hi"] * x[r["what"]].std()} for r in slopes], ref=0, xlabel="Points for one usual step of the column")
    if len(slopes) == 1 and x.iloc[:, 0].nunique() > 2:
        c = x.columns[0]
        g = np.linspace(x[c].min(), x[c].max(), 2)
        a.chart("dots", "Each event", "xy", points=[{"x": float(u), "y": float(v)} for u, v in zip(x[c], y, strict=True)], xlabel=c, ylabel="Move beyond normal (%)", lines=[{"label": "Best line", "points": [{"x": float(u), "y": float(fit.params["const"] + fit.params[c] * u)} for u in g]}])
    _checks(a, m, lo, hi)
    infl = fit.get_influence().cooks_distance[0] if hasattr(fit, "get_influence") else np.zeros(1)
    worst = int(np.argmax(infl))
    a.check("No single event makes the line", infl[worst] < 1, f"The event with the most pull is {m.ev['ticker'][keep].iloc[worst]} on {_day(m.ev['date'][keep].iloc[worst])}.", "" if infl[worst] < 1 else "Run it again without that event and report both.")
    a.fact("b", f"Slope of {top['what']}", top["b"], "d3")
    a.fact("p", "p of it, all columns allowed for", min(1.0, top["p"] * len(slopes)), "p")
    a.fact("r2", "Share explained", share, "pct")
    a.limits = ["What goes with a larger move need not be its cause.", SURVIVORS]
    a.code = f"""import pandas as pd, statsmodels.formula.api as smf
d = pd.read_csv("columns.csv")  # move, day and your columns
print(smf.ols("move ~ {' + '.join(f'Q({c!r})' for c in cols)}", d).fit({'cov_type="cluster", cov_kwds={"groups": d["day"].astype("category").cat.codes}, use_t=True' if bars == 'by date' else 'cov_type="HC3", use_t=True'}).summary())"""
    a.sources = [MACKINLAY, "Petersen, M. A. (2009). Estimating standard errors in finance panel data sets. Review of Financial Studies, 22(1), 435-480.", "Long, J. S., & Ervin, L. H. (2000). Using heteroscedasticity consistent standard errors in the linear regression model. American Statistician, 54(3), 217-224."]


@study("event_split", "events", "Many events", "Is the move different between groups of events?", "Event study by subgroup", (*LIST, In("by", "Split by", "choice", "column", (("column", "A column of my data"), ("repeat", "First event of a firm and later ones"), ("decade", "Decade"))), In("group", "Group column", takes=("group", "yesno", "scale", "text"), when=("by", ("column",)), optional=True), *WINDOW, MODEL, QUIET, LATE), mistakes=("Saying two groups differ because one is significant and the other is not. The difference itself has to be tested.", "Splitting many ways and reporting the one that worked."), words="subsample heterogeneity interaction")
def event_split(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """The average move in each group of events, and a test of whether the groups differ from each other."""
    by, col = s["by"], s.get("group")
    if by == "column" and not col:
        raise Cannot("Choose the column that holds the groups")
    _, m, lo, hi = _load(f, s)
    if by == "column":
        g = f.groups(col).loc[m.ev["row"]].astype("string").to_numpy(dtype=object, na_value=None)
    elif by == "repeat":
        g = np.where(m.ev.groupby("i")["p"].rank() == 1, "First", "Later")
    else:
        g = np.array([f"{y // 10 * 10}s" for y in m.ev["date"].dt.year], dtype=object)
    sizes = pd.Series(g).value_counts()
    names = sorted(sizes[sizes >= 5].index)
    if len(names) < 2:
        raise Cannot("Fewer than two groups have five events or more, so there is nothing to compare")
    if len(names) > 12:
        raise Cannot(f"{len(names)} groups are too many to compare. Join some of them")
    rows, series, scaled, group, day = [], [], [], [], []
    for k in names:
        q = m.take(np.array([v == k for v in g]))
        r = lead(q, lo, hi)
        rows.append({"group": k, "n": r["n"], "dates": q.dates, "mean": r["mean"] * 100, "lo": r["lo"] * 100, "hi": r["hi"] * 100, "t": r["t"], "p": r["p"]})
        series.append(_path(q, k))
        scaled.append(q.car(lo, hi) * 100)
        group += [k] * r["n"]
        day.append(q.ev["p"].to_numpy())
    y, x = np.concatenate(scaled), pd.get_dummies(pd.Series(group), drop_first=True).astype(float)
    fit, bars = _explain(y, x, np.concatenate(day))
    hand("groups", lambda: pd.DataFrame({"move": y, "group": group, "day": np.concatenate(day)}))
    joint = fit.f_test(np.eye(len(names))[1:])
    p = float(joint.pvalue)
    big, small = max(rows, key=lambda r: r["mean"]), min(rows, key=lambda r: r["mean"])
    a.said = f"The average move runs from {num(small['mean'])}% in \"{small['group']}\" to {num(big['mean'])}% in \"{big['group']}\". " + ("The groups differ by more than chance." if p < 0.05 else "A gap that size could be chance, so the groups cannot be told apart.") + f" ({p_text(p)})"
    a.write = f"Average cumulative abnormal returns over days {lo} to {hi} {'differed' if p < 0.05 else 'did not differ significantly'} between {len(names)} groups, F({len(names) - 1}, {joint.df_denom:.0f}) = {num(float(joint.fvalue))}, {p_text(p)}: " + "; ".join(f"{r['group']} {num(r['mean'])}% (n = {r['n']})" for r in rows) + "."
    a.table("groups", "Average move by group", [("group", "Group", "text"), ("n", "Events", "n"), ("dates", "Dates", "n"), ("mean", "Average (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2"), ("p", "p", "p")], rows, f"The last two columns ask whether the group moved at all. Whether groups differ is one test for all of them: {p_text(p)}, error bars {bars}.")
    a.chart("groups", "Average move by group", "forest", rows=[{"label": f"{r['group']} ({r['n']})", "estimate": r["mean"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel="Move beyond normal (%)")
    a.chart("path", "Average total move beyond normal", "path", series=series[:6], xlabel="Trading days from the date", ylabel="%", event={"x": 0, "label": "The date"}, ribbon=len(series) <= 3)
    small_ = sizes[sizes < 5]
    if len(small_):
        a.check("Groups large enough", None, f"Left out for having fewer than five events: {', '.join(map(str, small_.index))}.")
    _checks(a, m, lo, hi)
    a.fact("p", "p that groups differ", p, "p")
    for r in rows:
        a.fact(f"mean_{r['group']}", f"Average in {r['group']}, %", r["mean"])
    a.limits = ["Groups may differ in other ways too, and those may be the reason.", SURVIVORS]
    a.code = "import pandas as pd, statsmodels.formula.api as smf\nd = pd.read_csv('groups.csv')  # move, group, day\nfit = smf.ols('move ~ C(group)', d).fit(cov_type='HC3', use_t=True)  # or by day when events share days\nprint(fit.summary())"
    a.sources = [MACKINLAY, "Gelman, A., & Stern, H. (2006). The difference between significant and not significant is not itself statistically significant. American Statistician, 60(4), 328-331."]


def _twins(p: Prices, m: pd.DataFrame, days: int) -> np.ndarray:
    """Ten firms for each event of its own sector, closest in the past year's return, swings and money traded, that have a price all the way and no event of their own in it."""
    close, dollars = p.more["Close"], p.more["Close"] * p.more["Volume"]
    out = np.full((len(m), 10), -1)
    own = m.groupby("i")["p"].apply(np.array).to_dict()
    cache: dict[int, np.ndarray] = {}
    for e, (i, d) in enumerate(zip(m["i"], m["p"], strict=True)):
        if d not in cache:
            with np.errstate(all="ignore"):
                past = p.ret[d - 251 : d]
                traits = np.stack([close[d - 1] / close[d - 252] - 1, past.std(0), np.log(dollars[d - 251 : d].mean(0))])
            cache[d] = np.argsort(np.argsort(np.where(np.isfinite(traits), traits, np.inf), axis=1), axis=1) / np.isfinite(traits).sum(1, keepdims=True) + np.where(np.isfinite(traits).all(0), 0, np.nan)
        t = cache[d]
        fine = np.isfinite(t[0]) & np.isfinite(close[d - 1 : d + days]).all(0)
        fine[i] = False
        if p.sector[i]:
            fine &= p.sector == p.sector[i]
        gap = np.where(fine, ((t - t[:, [i]]) ** 2).sum(0), np.inf)
        picked = [j for j in np.argsort(gap)[:60] if np.isfinite(gap[j]) and not (j in own and (np.abs(own[j] - d) < days).any())][:10]
        if len(picked) == 10:
            out[e] = picked
    return out


def _skew_t(x: np.ndarray, mean: float | np.ndarray = 0.0) -> np.ndarray:
    n = x.shape[-1]
    sd = x.std(-1, ddof=1)
    c = x - x.mean(-1, keepdims=True)
    g = (c**3).sum(-1) / (n * sd**3)
    k = (x.mean(-1) - mean) / sd
    return np.sqrt(n) * (k + g * k**2 / 3 + g / (6 * n))


@study("event_long", "events", "Many events", "Did the firms do better or worse in the years after?", "Long-run event study: buy and hold, and calendar time", (*LIST, In("years", "Years after", "choice", "3", (("1", "One"), ("2", "Two"), ("3", "Three"), ("5", "Five"))), LATE), mistakes=("Adding up daily moves over years. Small errors pile up.", "Testing buy and hold returns with a plain t. A few firms grow many times over and bend it.", "Counting overlapping years of the same firm as separate."), words="BHAR long-run performance calendar time portfolio Lyon Barber Tsai")
def event_long(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Two ways to look at one to five years. Buy and hold: each firm against ten similar firms, tested by asking what would have come out had the news hit one of those instead. Calendar time: every month, all firms with a recent event against their similar firms. When the two disagree the page says so."""
    days = 252 * int(s["years"])
    p = prices("Volume")
    ev = read_events(f, s["ticker"], s["date"])
    ev["p"], ev["i"] = p.day0(ev["asked"], bool(s["late"])) + 1, ev["ticker"].map(p.at)  # bought at the close of day 0, so the first jump is not in it
    ev["why"] = np.where(ev["i"].isna(), "Not in our price file", np.where(ev["p"] < 253, "Less than a year of prices before the date", np.where(ev["p"] + days > len(p.days), "The years after have not passed yet", "")))
    gone = [ev[ev["why"] != ""]]
    ev = ev[ev["why"] == ""].astype({"i": int}).drop_duplicates(["i", "p"]).reset_index(drop=True)
    if len(ev) < 20:
        raise Cannot(f"{len(ev)} events have {s['years']} years of prices after them, and this needs 20 or more. Shorten the time or add events")
    whole = np.isfinite(p.more["Close"][ev["p"].to_numpy()[:, None] + np.arange(-1, days), ev["i"].to_numpy()[:, None]]).all(1)
    twins = _twins(p, ev, days)
    fine = whole & (twins[:, 0] >= 0)
    gone.append(ev[~fine].assign(why=np.where(whole[~fine], "Fewer than ten similar firms without an event of their own", "Prices stop before the years are over")))
    ev, twins = ev[fine].reset_index(drop=True), twins[fine]
    if len(ev) < 20:
        raise Cannot(f"Only {len(ev)} events have full prices and ten similar firms, and this needs 20 or more")
    close, i, d = p.more["Close"], ev["i"].to_numpy(), ev["p"].to_numpy()
    grow = lambda who, k: close[d[:, None] + k - 1, who] / close[d[:, None] - 1, who]  # noqa: E731
    steps = np.unique(np.linspace(21, days, min(days // 21, 36)).astype(int))
    mine = np.stack([grow(i[:, None], k)[:, 0] for k in steps], axis=1)
    theirs = np.stack([grow(twins, k).mean(1) for k in steps], axis=1)
    gap = (mine - theirs)
    x, n = gap[:, -1], len(ev)
    rng = np.random.default_rng(1)
    # what the average would have been had the news hit one of the similar firms instead, each time against the other ten: skewed in the same way, so nothing has to be assumed (Lyon, Barber and Tsai 1999)
    all_ = np.column_stack([mine[:, -1], close[d[:, None] + days - 1, twins] / close[d[:, None] - 1, twins]])
    against = all_ - (all_.sum(1, keepdims=True) - all_) / 10
    fake = np.stack([against[np.arange(n), rng.integers(0, 11, n)].mean() for _ in range(4000)])
    p_hold = float((1 + (np.abs(fake - fake.mean()) >= abs(x.mean() - fake.mean())).sum()) / 4001)
    lo, hi = x.mean() - np.quantile(fake, [0.975, 0.025]) + fake.mean()
    part = max(10, n // 4)
    t = float(_skew_t(x))
    draws = _skew_t(x[rng.integers(0, n, (2000, part))], x.mean())
    p_skew = float(min(1, 2 * min((1 + (draws <= t).sum()), (1 + (draws >= t).sum())) / 2001))
    crit = np.quantile(draws, [0.025, 0.975]) * x.std(ddof=1) / np.sqrt(n)
    # calendar time, month by month
    month = p.days.year * 12 + p.days.month
    first = np.flatnonzero(np.r_[True, month[1:] != month[:-1]])
    ends = np.r_[first[1:] - 1, len(p.days) - 1]
    with np.errstate(invalid="ignore"):
        monthly = close[ends[1:]] / close[ends[:-1]] - 1
    held = (ends[:-1, None] >= d - 1) & (ends[1:, None] <= d - 1 + days)
    count = held.sum(1)
    use = count >= min(5, max(1, n // 20))
    diff = np.where(held, np.nan_to_num(monthly[:, i] - monthly[:, twins].mean(2)), 0).sum(1)[use] / count[use]
    when = p.days[ends[1:]][use]
    try:
        fac = factor_returns()[["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom"]]
        fac = np.expm1(np.log1p(fac).groupby([fac.index.year, fac.index.month]).sum(min_count=15)).reindex(pd.MultiIndex.from_arrays([when.year, when.month]))
        ok = fac.notna().all(axis=1).to_numpy()
    except FileNotFoundError:
        fac, ok = pd.DataFrame(index=range(len(diff))), np.ones(len(diff), bool)
    if ok.sum() < 24:
        raise Cannot("Fewer than 24 months have enough firms, so calendar time cannot be done. Use a longer list of dates")
    xs = sm.add_constant(fac.to_numpy()[ok], has_constant="add")
    cal = sm.WLS(diff[ok], xs, weights=count[use][ok]).fit(cov_type="HC3", use_t=True)
    al, (cl, ch), p_cal = cal.params[0], cal.conf_int()[0], cal.pvalues[0]
    agree = np.sign(al) == np.sign(x.mean()) and (p_hold < 0.05) == (p_cal < 0.05)
    a.said = f"Over {s['years']} year{'s' if s['years'] != '1' else ''} the firms ended {_pct(x.mean())} {'ahead of' if x.mean() > 0 else 'behind'} similar firms, likely between {_pct(lo)} and {_pct(hi)}. Month by month the gap was {_pct(al)}. " + ("The two ways agree: " + ("the gap is more than chance." if p_hold < 0.05 else "the gap could be chance.") if agree else "The two ways do not agree, so do not claim a long-run effect from either alone.")
    a.write = f"The mean {12 * int(s['years'])}-month buy-and-hold abnormal return was {_pct(x.mean())}, 95% CI [{_pct(lo)}, {_pct(hi)}], {p_text(p_hold)} by random swaps with matched firms (skewness-adjusted t = {num(t)}, bootstrapped {p_text(p_skew)}), N = {n}. The calendar-time alpha was {_pct(al)} a month, 95% CI [{_pct(cl)}, {_pct(ch)}], {p_text(p_cal)}, over {int(ok.sum())} months."
    a.table("ways", "Two ways to look at the years after", [("way", "", "text"), ("est", "Gap (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2"), ("p", "p", "p"), ("n", "Counted", "text")], [
        {"way": f"Buy and hold for {s['years']} years, against ten similar firms", "est": x.mean() * 100, "lo": lo * 100, "hi": hi * 100, "t": None, "p": p_hold, "n": f"{n} events"},
        {"way": "The same, by the skewness-adjusted bootstrap", "est": x.mean() * 100, "lo": (x.mean() - crit[1]) * 100, "hi": (x.mean() - crit[0]) * 100, "t": t, "p": p_skew, "n": f"{n} events"},
        {"way": "Calendar time, a month", "est": al * 100, "lo": cl * 100, "hi": ch * 100, "t": cal.tvalues[0], "p": p_cal, "n": f"{int(ok.sum())} months"}], "Similar firms: same sector, closest in last year's return, swings and money traded. The first p asks how often the average would be as far out had the news hit one of the similar firms instead. On random dates it cried wolf 6 to 8 times in 100, the bootstrap 10 to 12, calendar time 2 to 5, so claim an effect only when the first and the last agree. Calendar time also takes out six factors. The first day's move is not in either.")
    a.table("events", "Every single event", [("ticker", "Ticker", "text"), ("date", "Day 0", "text"), ("mine", "Firm (%)", "d1"), ("theirs", "Similar firms (%)", "d1"), ("move", "Gap (%)", "d1")], [{"ticker": ev["ticker"][e], "date": _day(p.days[d[e] - 1]), "mine": (mine[e, -1] - 1) * 100, "theirs": (theirs[e, -1] - 1) * 100, "move": x[e] * 100} for e in np.argsort(-x)])
    lost = pd.concat(gone)
    if len(lost):
        a.table("left_out", "Events that could not be used", [("ticker", "Ticker", "text"), ("date", "Date", "text"), ("why", "Why", "text")], [{"ticker": r.ticker, "date": _day(r.asked), "why": r.why} for r in lost.head(200).itertuples()])
    band = 1.96 * gap.std(0, ddof=1) / np.sqrt(n)
    a.chart("path", "Gap to similar firms, buy and hold", "path", series=[{"label": "Average gap", "points": [{"x": 0, "y": 0.0, "lo": 0.0, "hi": 0.0}] + [{"x": round(k / 21), "y": g * 100, "lo": (g - b) * 100, "hi": (g + b) * 100} for k, g, b in zip(steps, gap.mean(0), band, strict=True)]}], xlabel="Months after", ylabel="%", event={"x": 0, "label": "The date"}, ribbon=True)
    a.chart("spread", "Every event", "hist", values=(x * 100).round(2).tolist(), xlabel="Gap to similar firms (%)", normal=False, mark=x.mean() * 100)
    a.check("The two ways agree", agree, "Both say the same." if agree else f"Buy and hold gives {p_text(p_hold)}, calendar time {p_text(p_cal)}.", "" if agree else "Report both. Buy and hold leans on a few big winners and on overlapping years.")
    over = int((ev.sort_values(["i", "p"]).groupby("i")["p"].diff() < days).sum())
    a.check("Years do not overlap within a firm", over == 0, f"{over} events start before the firm's last one is over.", "" if over == 0 else "Buy and hold counts those years twice. Lean on calendar time, or keep the first event of each firm.")
    middle = float(np.median(x))
    a.check("The middle firm says the same", np.sign(middle) == np.sign(x.mean()), f"The middle event ended {_pct(middle)} against its similar firms.", "" if np.sign(middle) == np.sign(x.mean()) else "A few big winners or losers make the average. Report the middle one too.")
    a.fact("bhar", "Buy and hold gap, %", x.mean() * 100)
    a.fact("p", "p, buy and hold", p_hold, "p")
    a.fact("alpha", "Calendar time gap a month, %", al * 100)
    a.fact("p_cal", "p, calendar time", p_cal, "p")
    a.fact("n", "Events", n, "n")
    a.limits = [SURVIVORS + " Over years this matters most.", "Whatever else sets these firms apart from similar ones is in the gap too."]
    a.code = """import pandas as pd, numpy as np
x = pd.read_csv("events.csv")["move"].to_numpy() / 100  # the table of single events
def t(x, m=0):
    n, sd = x.shape[-1], x.std(-1, ddof=1)
    g = ((x - x.mean(-1, keepdims=True))**3).sum(-1) / (n * sd**3); k = (x.mean(-1) - m) / sd
    return n**.5 * (k + g * k**2 / 3 + g / (6 * n))
b = t(x[np.random.default_rng(1).integers(0, len(x), (2000, max(10, len(x) // 4)))], x.mean())
print(x.mean(), t(x), 2 * min((b <= t(x)).mean(), (b >= t(x)).mean()))  # the second row"""
    a.sources = ["Lyon, J. D., Barber, B. M., & Tsai, C.-L. (1999). Improved methods for tests of long-run abnormal stock returns. Journal of Finance, 54(1), 165-201.", "Fama, E. F. (1998). Market efficiency, long-term returns, and behavioral finance. Journal of Financial Economics, 49(3), 283-306.", "Mitchell, M. L., & Stafford, E. (2000). Managerial decisions and long-term stock price performance. Journal of Business, 73(3), 287-329."]


@study("event_volume", "events", "Many events", "Did trading and price swings change around the date?", "Abnormal volume and volatility", (*LIST, *WINDOW, QUIET, LATE), mistakes=("Comparing raw volume between firms. A large firm always trades more.",), words="trading volume turnover volatility range liquidity attention")
def event_volume(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Compares the number of shares traded, the day's high to low and the size of moves with the firm's own quiet days and with the middle firm on the same day. It fits when news may matter without a clear direction."""
    lo, hi = _window(s)
    p = prices("High", "Low", "Volume")
    quiet = int(s["quiet"])
    m = moves(p, read_events(f, s["ticker"], s["date"]), min(lo, -10), max(hi, 10), "market", quiet, bool(s["late"]))
    if len(m.ev) < 2:
        raise Cannot("Only one event can be used, and an average needs two or more")
    with np.errstate(all="ignore"):
        panels = {"volume": ("Shares traded", np.log(np.where(p.more["Volume"] > 0, p.more["Volume"], np.nan))), "range": ("High to low in the day", np.log(np.where(p.more["High"] > p.more["Low"], np.log(p.more["High"] / p.more["Low"]), np.nan)))}
    rows_ = m.ev["p"].to_numpy()[:, None] + np.r_[np.arange(min(m.lo, -PATH) - GAP - quiet, min(m.lo, -PATH) - GAP), np.arange(m.lo, m.hi + 1)]
    at, when = m.ev["i"].to_numpy()[:, None], m.ev["p"].to_numpy()
    days = np.arange(m.lo, m.hi + 1)
    rows, series = [], []

    def add(label: str, x: np.ndarray) -> None:  # x is in logs, event by day, the usual level taken out
        inside = np.nanmean(x[:, m.part(lo, hi)], axis=1)
        ok = np.isfinite(inside)
        if ok.sum() < 2:
            raise Cannot(f"{label}: too few events have values around the date")
        r = by_date(inside[ok], when[ok])
        rows.append({"what": label, "times": np.exp(r["mean"]), "lo": np.exp(r["lo"]), "hi": np.exp(r["hi"]), "up": float((inside[ok] > 0).mean()), "t": r["t"], "p": r["p"], "df": r["df"], "n": int(ok.sum())})
        each = [by_date(v[np.isfinite(v)], when[np.isfinite(v)]) if np.isfinite(v).sum() > 1 else None for v in x.T]
        series.append({"label": label, "points": [{"x": int(d), "y": np.exp(q["mean"]), "lo": np.exp(q["lo"]), "hi": np.exp(q["hi"])} for d, q in zip(days, each, strict=True) if q]})

    for label, x in panels.values():
        x = x - bn.nanmedian(x, axis=1)[:, None]
        got = x[rows_, at]
        add(label, got[:, quiet:] - np.nanmean(got[:, :quiet], axis=1, keepdims=True))
    with np.errstate(divide="ignore"):
        size = np.log(np.maximum(np.abs(m.ar), 1e-5))
        usual = np.nanmean(np.log(np.maximum(np.abs(m.resid), 1e-5)), axis=1, keepdims=True)
    add("Size of the move beyond normal", size - usual)
    v, g = rows[0], rows[1]
    word = lambda r: f"{num(r['times'])} times the usual" + (" (more than chance)" if r["p"] < 0.05 else " (could be chance)")  # noqa: E731
    a.said = f"{_span(lo, hi).capitalize()}, shares traded were {word(v)} and the day's high to low was {word(g)}, set against the firm's quiet days and the middle firm on the same days."
    a.write = f"Trading volume over days {lo} to {hi} was {num(v['times'])} times its expected level, 95% CI [{num(v['lo'])}, {num(v['hi'])}], t({v['df']}) = {num(v['t'])}, {p_text(v['p'])}; the daily range was {num(g['times'])} times, 95% CI [{num(g['lo'])}, {num(g['hi'])}], {p_text(g['p'])}, N = {v['n']}."
    a.table("volume", "Trading and swings against the usual", [("what", "", "text"), ("times", "Times the usual", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("up", "Above usual", "pct"), ("t", "t", "d2"), ("p", "p", "p"), ("n", "Events", "n")], rows, "1.00 is a usual day. Averages of logs, so one extreme day counts for less.")
    a.chart("path", "Day by day against the usual", "path", series=series, xlabel="Trading days from the date", ylabel="Times the usual", event={"x": 0, "label": "The date"}, ribbon=False)
    _dropped(a, m)
    _checks(a, m, lo, hi)
    if m.dates < 5:
        a.check("Error bars fit", False, "Events fall on fewer than five dates, so the error bars treat firms as separate. They are too narrow if the whole market was busy with the same news.")
    a.fact("volume", "Shares traded, times the usual", v["times"])
    a.fact("p", "p, shares traded", v["p"], "p")
    a.fact("range", "High to low, times the usual", g["times"])
    a.limits = ["Trading runs in waves: a busy spell that began before the date also shows here.", SURVIVORS]
    a.code = "# v: log volume, day by firm. For each event\nx = v - v.median(axis=1).values[:, None]\nabnormal = x.iloc[day0 - before : day0 + after + 1][firm].mean() - x.iloc[day0 - 270 : day0 - 20][firm].mean()\n# then a t-test of the mean over events, clustered by date"
    a.sources = ["Beaver, W. H. (1968). The information content of annual earnings announcements. Journal of Accounting Research, 6, 67-92.", "Campbell, C. J., & Wasley, C. E. (1996). Measuring abnormal daily trading volume for samples of NYSE/ASE and NASDAQ securities. Review of Quantitative Finance and Accounting, 6(3), 309-326."]


@study("event_confound", "events", "Many events", "Was other news in the way?", "Confounding events", (*LIST, *WINDOW, In("near", "Trading days that count as near", "number", 5, lo=1, hi=30, step=1), MODEL, QUIET, LATE), mistakes=("Dropping events with other news only when they go against the result.",), words="confounding overlapping announcements contamination clean sample")
def event_confound(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Flags events with something else close by: another event of the same firm on the list, the firm's results, or a rate decision. Then shows the average with and without them."""
    _, m, lo, hi = _load(f, s)
    near, ev = int(s["near"]), m.ev
    p = prices()
    flags: dict[str, np.ndarray] = {}
    full = np.concatenate([ev["p"].to_numpy(), p.day0(m.left_out["asked"], bool(s["late"]))]), np.concatenate([ev["ticker"].to_numpy(), m.left_out["ticker"].to_numpy()])
    flags["Another event of the firm on your list"] = np.array([((full[1] == t) & (np.abs(full[0] - d) <= near)).sum() > 1 for t, d in zip(ev["ticker"], ev["p"], strict=True)])
    rep = reports()
    rep = rep[rep["ticker"].isin(ev["ticker"])]
    if len(rep):
        when = {t: np.sort(p.day0(g)) for t, g in rep.groupby("ticker")["asked"]}
        away = np.array([np.abs(when[t] - d).min() if t in when else 10**6 for t, d in zip(ev["ticker"], ev["p"], strict=True)])
        if (away == 0).mean() > 0.5:
            a.check("Company results", None, "Most of your dates are the days of company results, so results are not counted as other news.")
        else:
            flags["The firm's own results"] = away <= near
    try:
        fed = p.day0(due("fed")["date"])
        away = np.abs(ev["p"].to_numpy()[:, None] - fed).min(1)
        if (away == 0).mean() <= 0.5:
            flags["A rate decision inside the window"] = np.array([((fed >= d + lo) & (fed <= d + hi)).any() for d in ev["p"]])
    except Cannot:
        pass
    any_ = np.logical_or.reduce(list(flags.values()))
    clean = m.take(~any_) if (~any_).sum() >= 2 else None
    whole = lead(m, lo, hi)
    rows = [{"what": "All events", "n": whole["n"], "mean": whole["mean"] * 100, "lo": whole["lo"] * 100, "hi": whole["hi"] * 100, "p": whole["p"]}]
    if clean is None:
        raise Cannot(f"Other news is close to {int(any_.sum())} of {len(ev)} events, so no clean ones are left. Count fewer days as near")
    k = lead(clean, lo, hi)
    rows.append({"what": "Without those that had other news close by", "n": k["n"], "mean": k["mean"] * 100, "lo": k["lo"] * 100, "hi": k["hi"] * 100, "p": k["p"]})
    if any_.sum() >= 2:
        o = lead(m.take(any_), lo, hi)
        rows.append({"what": "Only those that had other news close by", "n": o["n"], "mean": o["mean"] * 100, "lo": o["lo"] * 100, "hi": o["hi"] * 100, "p": o["p"]})
    same = np.sign(k["mean"]) == np.sign(whole["mean"]) and (k["p"] < 0.05) == (whole["p"] < 0.05)
    a.said = f"{int(any_.sum())} of {len(ev)} events had other news close by. Without them the average move is {_pct(k['mean'])} instead of {_pct(whole['mean'])}, likely between {_pct(k['lo'])} and {_pct(k['hi'])}. " + ("The finding stays the same." if same else "The finding changes, so the other news matters.")
    a.write = f"After leaving out {int(any_.sum())} events with other news within {near} trading days, the average cumulative abnormal return over days {lo} to {hi} was {_pct(k['mean'])}, 95% CI [{_pct(k['lo'])}, {_pct(k['hi'])}], {p_text(k['p'])}, N = {k['n']}, against {_pct(whole['mean'])}, {p_text(whole['p'])}, for all {whole['n']}."
    hand("events", lambda: pd.DataFrame({"ticker": ev["ticker"].to_numpy(), "date": ev["date"].to_numpy(), "move": m.car(lo, hi) * 100, "scaled": m.scar(lo, hi), "other_news": any_}))
    a.table("clean", "With and without other news", [("what", "", "text"), ("n", "Events", "n"), ("mean", "Average (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("p", "p", "p")], rows)
    a.table("kinds", "What else was going on", [("what", "", "text"), ("n", "Events", "n")], [{"what": w, "n": int(v.sum())} for w, v in flags.items()], "One event can have more than one.")
    hit = np.flatnonzero(any_)
    a.table("events", "Events with other news close by", [("ticker", "Ticker", "text"), ("date", "Day 0", "text"), ("move", "Move beyond normal (%)", "d2"), ("why", "What else", "text")], [{"ticker": ev["ticker"][e], "date": _day(ev["date"][e]), "move": m.car(lo, hi)[e] * 100, "why": ". ".join(w for w, v in flags.items() if v[e])} for e in hit[:500]])
    a.chart("clean", "Average move beyond normal", "forest", rows=[{"label": f"{r['what']} ({r['n']})", "estimate": r["mean"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel="%")
    a.check("The finding holds without them", same, "Direction and verdict are the same." if same else "Direction or verdict changes.", "" if same else "Lead with the clean events and say how many were left out.")
    a.fact("near", "Events with other news", int(any_.sum()), "n")
    a.fact("clean", "Average without them, %", k["mean"] * 100)
    a.fact("p", "p without them", k["p"], "p")
    a.limits = ["We only know the dates on your list, company results and rate decisions. Deals, lawsuits and changes of the boss are not in our files, so a clean event may still have had other news.", SURVIVORS]
    a.code = CODE + "print(x[~e['other_news']].mean(), x.mean())"
    a.sources = [MACKINLAY, "McWilliams, A., & Siegel, D. (1997). Event studies in management research: Theoretical and empirical issues. Academy of Management Journal, 40(3), 626-657."]


KINDS = (("up", "Large rises"), ("down", "Large falls"), ("earnings", "Company results"), ("fed", "US rate decisions"), ("inflation", "US inflation figures"), ("jobs", "US jobs figures"), ("output", "US output figures"))


@study("event_find", "events", "Find events", "Which events can I study without a list of my own?", "Event list from prices and public dates", (In("names", "Firms", "names"), In("kind", "What to look for", "choice", "earnings", KINDS), In("big", "How large, in usual swings", "number", 4, lo=2, hi=15, step=0.5, when=("kind", ("up", "down"))), In("since", "From", "date", "2010-01-01", more=True), In("until", "To", "date", None, optional=True, more=True)), needs_data=False, mistakes=("Picking large moves and then reporting that prices moved. They were picked for it. Only what came after says anything.",), words="earnings announcement FOMC CPI payrolls large price move reversal drift")
def event_find(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Makes a list of dates for chosen firms: days of large moves, company results, rate decisions, or inflation, jobs and output figures. It also shows what prices did in the ten days after."""
    names = [normalize_symbol(n) for n in s["names"]]
    p, kind = prices(), s["kind"]
    unknown = [n for n in names if n not in p.at]
    names = [n for n in names if n in p.at]
    if not names:
        raise Cannot(f"Not in our price file: {', '.join(unknown[:10])}")
    _closes(p, names)
    word = dict(KINDS)[kind]
    word = word if word.startswith("US") else word.lower()
    since, until = pd.Timestamp(s["since"] or "2000-01-01"), pd.Timestamp(s["until"] or p.days[-1])
    if kind in ("up", "down"):
        out = []
        for n in names:
            r = pd.Series(p.ret[:, p.at[n]] - p.market)
            z = (r / r.rolling(250, min_periods=120).std().shift(1)).to_numpy()
            hit = np.flatnonzero(z >= float(s["big"]) if kind == "up" else z <= -float(s["big"]))
            hit = hit[np.r_[True, np.diff(hit) > 10]] if len(hit) else hit  # a stormy spell counts once
            out.append(pd.DataFrame({"ticker": n, "asked": p.days[hit], "size": r.to_numpy()[hit] * 100}))
        ev = pd.concat(out)
    elif kind == "earnings":
        rep = reports()
        if rep.empty:
            raise Cannot("The dates of company results are not on this computer")
        ev = rep[rep["ticker"].isin(names)].copy()
    else:
        d = due(kind)
        ev = pd.concat([pd.DataFrame({"ticker": n, "asked": d["date"].to_numpy()}) for n in names])
    ev = ev[(ev["asked"] >= since) & (ev["asked"] < until + pd.Timedelta(days=1))].reset_index(drop=True)
    if ev.empty:
        raise Cannot(f"No {word} found for these firms in these years." + (" Ask for smaller moves" if kind in ("up", "down") else ""))
    total = len(ev)
    ev = ev.sort_values("asked").tail(2000).reset_index(drop=True)
    model = "market" if kind in ("up", "down", "earnings") else "mean"  # a figure that moves the whole market must not be taken out with the market
    got = p.days[np.minimum(p.day0(ev["asked"]), len(p.days) - 1)]
    a.table("found", "The list", [("ticker", "Ticker", "text"), ("date", "Day 0", "text"), *([("size", "Move against the market (%)", "d2")] if "size" in ev else [])], [{"ticker": t, "date": _day(d), **({"size": z} if "size" in ev else {})} for t, d, z in zip(ev["ticker"], got, ev.get("size", ev["ticker"]), strict=True)][::-1], "Newest first. Day 0 is the first day on which the market could answer: news from four in the afternoon on counts for the next day.")
    a.more["events"] = [{"ticker": t, "date": _day(d)} for t, d in zip(ev["ticker"], got, strict=True)]
    a.said = f"{total:,} {word} found for {len(names)} firm{'s' if len(names) > 1 else ''}, on {got.nunique()} separate dates." + (f" The newest {len(ev):,} are kept." if total > len(ev) else "")
    a.write = f"The sample holds {len(ev):,} {word} of {len(names)} firm{'s' if len(names) > 1 else ''} on {got.nunique()} dates between {_day(got.min())} and {_day(got.max())}."
    try:
        m = moves(p, ev, -10, 10, model)
        r = lead(m, 1, 10)
        a.said += f" In the ten days after, prices moved {_pct(r['mean'])} {'against the market' if model == 'market' else 'beyond their average day'}, likely between {_pct(r['lo'])} and {_pct(r['hi'])}, which {'is more than chance' if r['p'] < 0.05 else 'could be chance'}."
        rows = [{"days": f"{x} to {y}" if x != y else str(x), "mean": k["mean"] * 100, "lo": k["lo"] * 100, "hi": k["hi"] * 100, "p": k["p"] if y != 0 or kind not in ("up", "down") else None} for x, y in ((-10, -1), (0, 0), (1, 10)) for k in [lead(m, x, y)]]
        a.table("after", "What prices did around them", [("days", "Days", "text"), ("mean", "Average (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("p", "p", "p")], rows, "Day 0 has no test: these days were picked because of their move." if kind in ("up", "down") else "")
        a.chart("path", "Average total move", "path", series=[_path(m)], xlabel="Trading days from the date", ylabel="%", event={"x": 0, "label": "The date"}, ribbon=True)
        if kind not in ("up", "down"):  # a figure can matter without a direction: is the day itself wilder than others?
            log = lambda v: np.log(np.maximum(np.abs(v), 1e-5))  # noqa: E731
            q = by_date(log(m.ar[:, m.part(0, 0)][:, 0]) - np.nanmean(log(m.resid), axis=1), m.ev["p"].to_numpy())
            a.table("wild", "How large the move of the day is, whichever way", [("what", "", "text"), ("v", "Value", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("p", "p", "p")], [{"what": "Times a usual day's move", "v": np.exp(q["mean"]), "lo": np.exp(q["lo"]), "hi": np.exp(q["hi"]), "p": q["p"]}], "1.00 is a usual day. Dates count once, however many firms are looked at." + (" What had been expected is not in the files on this computer, so the surprise in each figure is not known." if kind != "earnings" else ""))
            a.fact("wild", "Size of the day's move, times a usual day", float(np.exp(q["mean"])))
        a.fact("after", "Ten days after, %", r["mean"] * 100)
        a.fact("p", "p of the ten days after", r["p"], "p")
    except Cannot as e:
        a.check("What came after", None, f"Could not be worked out. {e}")
    a.check("Every firm was found", not unknown, "All are in our price file." if not unknown else f"Not in our price file: {', '.join(unknown[:20])}.")
    if kind == "earnings":
        a.check("Dates of results", None, "Dates are when the firm filed its results with the SEC. A press release can come some hours before.")
    a.fact("n", "Events", len(ev), "n")
    a.fact("dates", "Separate dates", int(got.nunique()), "n")
    a.limits = ["A list made from prices finds moves, not reasons.", SURVIVORS]
    a.code = f"import pandas as pd\nr = pd.read_csv('prices.csv', index_col=0, parse_dates=True).pct_change()\nx = r['{ev['ticker'].iloc[0]}'] - r['SPY']  # one firm at a time\nz = x / x.rolling(250, min_periods=120).std().shift(1)\nprint(z[z.abs() > {float(s['big'] or 4):g}])"
    a.sources = [MACKINLAY, "Savor, P. G. (2012). Stock returns after major price shocks: The impact of information. Journal of Financial Economics, 106(3), 635-659."]
