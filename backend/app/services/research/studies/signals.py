"""Signals: does this predict returns, and is it new. The scores and the ways to build groups are those of the Factors lab."""

from __future__ import annotations

from dataclasses import replace
from itertools import product
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from app.services.factor_lab.core import build as B
from app.services.factor_lab.core import published, record, statements
from app.services.factor_lab.core.scores import BETA
from app.services.factor_lab.pages.shelf import _months

from ._published import abroad as published_abroad
from ._published import agrees, everyone, mixed, one_by_one, place
from ._series import economy, hac, usual_lags
from ._signals import FACTORS, LARGE, SIGNAL, Work, booked, costs, earned, ends, gap, lagged, mean, random_gaps, returns, scored, sides, signal, split, survivors
from .base import Answer, Cannot, Frame, In, hand, num, p_text, study

MODELS = {"The market": 1, "Three factors": 3, "Five factors": 5, "Six factors": 6}
HLZ = "Harvey, C. R., Liu, Y., & Zhu, H. (2016). ... and the cross-section of expected returns. Review of Financial Studies, 29(1), 5-68."
HXZ = "Hou, K., Xue, C., & Zhang, L. (2020). Replicating anomalies. Review of Financial Studies, 33(5), 2019-2133."
NMV = "Novy-Marx, R., & Velikov, M. (2016). A taxonomy of anomalies and their trading costs. Review of Financial Studies, 29(1), 104-147."
FM = "Fama, E. F., & MacBeth, J. D. (1973). Risk, return, and equilibrium: Empirical tests. Journal of Political Economy, 81(3), 607-636."
MP = "McLean, R. D., & Pontiff, J. (2016). Does academic research destroy stock return predictability? Journal of Finance, 71(1), 5-32."
WWW = "Walter, D., Weber, R., & Weiss, P. (2024). Methodological uncertainty in portfolio sorts. Working paper."
BOOK = (
    In("shift", "Trading days after the month's end to form on", "number", 0, lo=0, hi=20, step=1, more=True),
    In("delay", "Trading days to wait before buying", "number", 1, lo=1, hi=60, step=1, more=True),
    In("hold", "Months to hold", "number", 1, lo=1, hi=36, step=1, more=True, help="With more than one, a part of the money is renewed each month"),
)
MISTAKES = ("Weighing all names alike and reporting small, costly names as if they could be traded.", "Leaving out how many signals were tried before this one.", "Using figures before the day they were filed.")
MEAN = [("mean", "A month (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2"), ("p", "p", "p"), ("n", "Months", "n")]
CODE = """import pandas as pd, statsmodels.api as sm
m = pd.read_csv("months.csv")  # the table of months on this page, in percent
hac = lambda d: dict(cov_type="HAC", cov_kwds={"maxlags": int(4 * (len(d) / 100) ** (2 / 9)), "use_correction": True}, use_t=True)
"""


def _pct(v: float) -> str:
    return f"{num(v)}%"


def _way(v: float) -> str:
    return f"{_pct(abs(v))} a month {'more' if v >= 0 else 'less'}"


def _turn(v: float, up: str, down: str) -> str:
    return f"{up if v >= 0 else down} {_pct(abs(v))}"


def _row(what: str, r: dict[str, float], **more: Any) -> dict[str, Any]:
    return {"what": what, **{k: r[k] for k in ("mean", "lo", "hi", "t", "p", "n")}, **more}


def _months_table(a: Answer, w: Work, r: np.ndarray) -> None:
    f = w.known
    a.table("months", "Month by month (%)", [("month", "Month", "text"), ("gap", "Gap", "d4"), *((c.replace("-", ""), c, "d4") for c in f.columns)], [{"month": d.strftime("%Y-%m"), "gap": g * 100, **{c.replace("-", ""): v * 100 for c, v in q.items()}} for d, g, q in zip(w.dates, r, f.to_dict("records"), strict=True) if np.isfinite(g)])


def _grown(a: Answer, w: Work, rows: dict[str, np.ndarray], title: str, muted: tuple[str, ...] = ()) -> None:
    got = {k: np.cumsum(np.nan_to_num(v)) * 100 for k, v in rows.items()}
    a.chart("grown", title, "line", rows=[{"date": d.strftime("%Y-%m-%d")} | {f"s{i}": float(v[j]) for i, v in enumerate(got.values())} for j, d in enumerate(w.dates)], series=[{"key": f"s{i}", "label": k, "muted": k in muted} for i, k in enumerate(got)], ylabel="Months added up (%)")


@study("signal_report", "signals", "Does it pay", "Do shares with a high signal earn more?", "Portfolio sorts, factor alphas and trading costs", (*SIGNAL, *BOOK), mistakes=MISTAKES, words="anomaly factor quintile long short alpha turnover backtest return predictability", needs_data=False)
def signal_report(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Sorts shares into five groups each month and follows them for a month. Four numbers first: all names and large ones, before 2006 and since. Then the five groups with what known factors leave, then what trading costs. It names the first gate at which the signal fails."""
    w, hold = signal(s, int(s["delay"]), int(s["shift"])), int(s["hold"])
    g, share = sides(w)
    held = [booked(w, np.where(g == k, share, 0.0), hold) for k in range(5)]
    r = np.stack([earned(w, h) for h in held], axis=1)
    diff = r[:, -1] - r[:, 0]
    g2, share2 = sides(w, who=w.large)
    big = np.subtract(*(earned(w, booked(w, np.where(g2 == k, share2, 0.0), hold)) for k in (4, 0)))
    old = w.dates.year < 2006
    four = [_row(f"{n}, {when}", mean(np.where(k, v, np.nan))) for n, v in (("All names", diff), (f"The {LARGE} largest", big)) for when, k in (("all years", np.ones(len(old), bool)), ("before 2006", old), ("since 2006", ~old))]
    a.table("four", "The four numbers first: the top fifth less the bottom fifth", [("what", "", "text"), *MEAN], four, f"{w.weights} Groups are made {'on the last day of a month' if not s['shift'] else f'{s["shift"]:.0f} trading days after the end of a month'}, bought at the close {'of the next day' if s['delay'] == 1 else f'{s["delay"]:.0f} trading days later'} and held for {'a month' if hold == 1 else f'{hold} months, a part of the money renewed each month'}. Edges are set by the half of the names that trades most.")
    x = w.known[FACTORS].to_numpy()
    cash = w.known["RF"].to_numpy()
    names = ["Lowest", "Second", "Middle", "Fourth", "Highest"]
    rows = []
    for k in range(6):
        own = diff if k == 5 else r[:, k] - cash
        its = (g == 0) | (g == 4) if k == 5 else g == k
        rows.append({"what": "Highest less lowest" if k == 5 else names[k], "ret": mean(own)["mean"], "t": mean(own)["t"], **{f"a{m}": mean(own, x[:, :m])["mean"] for m in (1, 3, 5, 6)}, "t6": mean(own, x)["t"], "count": float(its.sum(1).mean()), "size": float(np.nanmedian(np.where(its, w.value, np.nan)) / 1e6)})
    a.table("groups", "Five groups: return over cash, and what factors leave", [("what", "Group", "text"), ("ret", "Return a month (%)", "d2"), ("t", "t", "d2"), *((f"a{m}", f"After {n[0].lower() + n[1:]}", "d2") for n, m in MODELS.items()), ("t6", "t after six", "d2"), ("count", "Names", "n"), ("size", "Middle size ($M)", "n")], rows, "The size is the market value where it is known, else the dollars traded a day.")
    cost, turn = costs(w, held[4], held[0])
    net, six = mean(diff - cost), mean(diff, x)
    left = mean(diff - cost, x)
    a.table("costs", "After what trading costs", [("what", "", "text"), *MEAN], [_row("Before costs", mean(diff)), _row("After costs", net), _row("After costs and six factors", left)], f"{turn.mean():.0%} of each side is traded a month. Each name pays its own spread, worked out from its daily highs and lows (Corwin and Schultz), {_pct(float(np.nanmedian(np.where(g >= 0, w.spread, np.nan))) * 200)} for the middle one. Borrowing shares and moving the price are not in it.")
    whole = four[0]
    fine = np.isfinite(r).all(1)
    up, p_up = record.rising(r[fine], draws=1000, block=3)
    gates = [
        ("It pays at all", whole["t"] >= 2, f"t is {num(whole['t'])}"), (f"It pays in the {LARGE} largest companies", four[3]["t"] >= 2, f"t is {num(four[3]['t'])} among them"), ("It has paid since 2006", four[2]["t"] >= 2, f"t is {num(four[2]['t'])} since then"),
        ("Known factors do not explain it", six["t"] >= 2, f"t is {num(six['t'])} after six factors"), ("It pays after costs", net["t"] >= 2, f"t is {num(net['t'])} after costs"), ("Groups rise in order", up and p_up < 0.05, "each group earned more than the one below" + ("" if p_up < 0.05 else ", but that could be chance") if up else "they do not rise step by step"),
        ("It clears the higher bar for tried ideas", whole["t"] >= 3, f"t is {num(whole['t'])}, against 3")]
    out = next((q for q in gates if not q[1]), None)
    a.said = f"The top fifth earned {_way(whole['mean'])} than the bottom fifth, likely between {_pct(whole['lo'])} and {_pct(whole['hi'])}. " + (f"The first gate it fails: \"{out[0][0].lower() + out[0][1:]}\" ({out[2]})." if out else "It passes all seven gates, which few signals do.")
    a.write = f"Value-weighted quintiles sorted on {w.name.lower()} each month ({w.dates[0]:%Y-%m} to {w.dates[-1]:%Y-%m}) earned a high-minus-low return of {_pct(whole['mean'])} per month, t = {num(whole['t'])}; {_pct(four[3]['mean'])}, t = {num(four[3]['t'])}, among the {LARGE} largest firms. The six-factor alpha was {_pct(six['mean'])}, t = {num(six['t'])}, and the return net of trading costs {_pct(net['mean'])}, t = {num(net['t'])} (Newey-West errors)."
    a.chart("groups", "What each group earned over cash", "bars", items=[{"label": q["what"], "value": q["ret"], "lo": m["lo"], "hi": m["hi"]} for q, m in zip(rows, [*(mean(r[:, k] - cash) for k in range(5)), mean(diff)], strict=True)], ylabel="A month (%)", **{"as": "d2"})
    _grown(a, w, {"All names": diff, f"The {LARGE} largest": big, "After costs": diff - cost}, "Top fifth less bottom fifth")
    for name, ok, why in gates:
        a.check(name, ok, f"Here {why}.", "" if ok else "Say so before anything else." if name == out[0] else "")
    a.check("The plain t is fair to a slow signal", None, "On made-up signals that change fast it cried wolf 6 times in 100, on slow ones 7 times, because a slow one holds the same few giants for years.", "See where it falls among made-up signals of the same pace.", "signal_luck")
    survivors(a, w)
    _months_table(a, w, diff)
    a.fact("gap", "Top less bottom, % a month", whole["mean"])
    a.fact("t", "t", whole["t"])
    a.fact("p", "p", whole["p"], "p")
    a.fact("large", f"The {LARGE} largest, % a month", four[3]["mean"])
    a.fact("alpha", "After six factors, % a month", six["mean"])
    a.fact("net", "After costs, % a month", net["mean"])
    a.fact("turn", "Traded a month, each side", float(turn.mean()), "pct")
    a.fact("gate", "First gate failed", out[0] if out else "None", "text")
    a.limits.append("This is not the full published protocol. Its place among published signals is under \"Is this new\".")
    a.code = CODE + "print(sm.OLS(m.gap, [1] * len(m)).fit(**hac(m)).summary())\nk = m.dropna()\nprint(sm.OLS(k.gap, sm.add_constant(k[['MktRF', 'SMB', 'HML', 'RMW', 'CMA', 'Mom']])).fit(**hac(k)).summary())"
    a.sources = [HXZ, NMV, HLZ, "Fama, E. F., & French, K. R. (2018). Choosing factors. Journal of Financial Economics, 128(2), 234-252.", "Corwin, S. A., & Schultz, P. (2012). A simple way to estimate bid-ask spreads from daily high and low prices. Journal of Finance, 67(2), 719-760.", "Patton, A. J., & Timmermann, A. (2010). Monotonicity in asset returns. Journal of Financial Economics, 98(3), 605-625."]


@study("signal_new", "signals", "Is it new", "Is this new, or a known signal under another name?", "Spanning regressions on the closest published factors", SIGNAL, mistakes=("Comparing only with the market. Most signals are cousins of value, momentum or low risk.", "Calling a signal new because its formula is."), words="spanning alpha correlation factor zoo novelty redundant", needs_data=False)
def signal_new(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Finds the six published factors that move most like this one and asks what is left once all six, or the usual factor models, are taken out."""
    w = signal(s)
    if not published.factors("usa"):
        raise Cannot("The published factors are not on this computer. Run scripts/factor_files.py to download them")
    g, share = sides(w)
    try:
        b = B.grouped(w.x, w.m, w.at, B.Recipe(most=0, dollars=0, weight="value", breaks="large"), w.s, w.value)
    except ValueError as e:
        raise Cannot(str(e)) from e
    y = record.monthly(b.side(), b.dates).iloc[1:-1]  # whole calendar months, as the published ones are
    t = _months(published.version(), "usa").reindex(y.index)
    enough = t.columns[t.notna().sum() >= max(36, 0.7 * len(y))]
    t = t[enough]
    if t.shape[1] < 6:
        raise Cannot("Fewer than six published factors cover these months")
    link = t.corrwith(y)
    close = link.abs().sort_values(ascending=False).index[:6]
    rows = []
    for k in close:
        q = published.series(k)
        alone = mean(y.to_numpy(), t[[k]].to_numpy())
        rows.append({"what": q.name, "theme": q.theme, "paper": published.short(q.paper, q.year), "link": float(link[k]), "mean": alone["mean"], "t": alone["t"], "p": alone["p"]})
    a.table("close", "The six closest", [("what", "Published factor", "text"), ("theme", "Kind", "text"), ("paper", "Paper", "text"), ("link", "Moves with it", "d2"), ("mean", "Left after it (% a month)", "d2"), ("t", "t", "d2"), ("p", "p", "p")], rows)
    q5 = [k for k in ("french:Mkt-RF", "q5:R_ME", "q5:R_IA", "q5:R_ROE", "q5:R_EG") if k in t]
    six = [k for k in ("french:Mkt-RF", "french:SMB", "french:HML", "french:RMW", "french:CMA", "french:Mom") if k in t]
    whole = mean(y.to_numpy())
    tests = [_row("Nothing taken out", whole), _row("The market", mean(y.to_numpy(), t[six[:1]].to_numpy())), _row("Five factors and momentum", mean(y.to_numpy(), t[six].to_numpy()))]
    if len(q5) == 5:
        tests.append(_row("The q-factors", mean(y.to_numpy(), t[q5].to_numpy())))
    last = mean(y.to_numpy(), t[list(close)].to_numpy())
    tests.append(_row("The six closest together", last))
    ok = t[list(close)].notna().all(axis=1).to_numpy()
    _, _, e = hac(y.to_numpy()[ok], t[list(close)].to_numpy()[ok], 0)
    told = 1 - e.var() / y.to_numpy()[ok].var()
    near = rows[0]
    a.table("left", "What is left of the gap", [("what", "Taken out", "text"), *MEAN], tests)
    copy = abs(near["link"]) >= 0.7
    many = everyone(y.index)
    many = many[many.columns[many.notna().sum() >= max(36, 0.7 * len(y))]]
    stand = place(y, many, t[six].to_numpy())
    a.table("place", f"Its place among {many.shape[1]} published factors, over the same months", [("what", "", "text"), ("mine", "This one", "d2"), ("low", "1 in 10 is below", "d2"), ("mid", "Middle", "d2"), ("high", "1 in 10 is above", "d2"), ("above", "It beats", "pct")], stand, "Before costs. The published ones hold thousands of names, ours only those on this computer.")
    each = one_by_one(y, many)
    held = [q for q in each if abs(q["t"]) >= 1.96]
    a.table("each", "Against each of them alone: the ten that leave least", [("what", "Published factor", "text"), ("theme", "Kind", "text"), ("link", "Moves with it", "d2"), ("mean", "Left after it (% a month)", "d2"), ("t", "t", "d2")], [{k: q[k] for k in ("what", "theme", "link", "mean", "t")} for q in each[:10]], f"After {len(held)} of {len(each)} something is left that is clear of 0. Were there nothing in it, luck alone would leave about {0.05 * len(each):.0f}, though often none or many at once, since all are judged on the same months.")
    a.chart("each", "t of what is left after each published factor alone", "hist", values=[round(q["t"], 3) for q in each], xlabel="t", normal=False, mark=1.96)
    if mix := mixed(y, many):
        a.table("mix", "Does a mix of all known kinds get better with it?", [("what", "How they are mixed", "text"), ("without", "Sharpe without it", "d2"), ("with", "Sharpe with it", "d2"), ("gain", "Gain", "d2"), ("p", "p", "p")], [{k: q[k] for k in ("what", "without", "with", "gain", "p")} for q in mix], f"{mix[0]['kinds']} kinds of published factors. Weights are set each January from earlier months only, and judged on the {mix[0]['n']} months after. Before costs.")
        good = [q for q in mix if q["gain"] > 0 and q["p"] < 0.05 / len(mix)]
        a.check("A mix of all known kinds gets better with it", bool(good), f"The Sharpe ratio changes by {num(min(q['gain'] for q in mix))} to {num(max(q['gain'] for q in mix))}, on months not used to make the mix.", "" if good else "Someone who already holds the known ones gains nothing clear from it.")
    a.said = f"It moves most like \"{near['what']}\" ({num(near['link'])}), " + ("which makes them nearly the same bet. " if copy else "but is not a copy of it. ") + f"The six closest explain {told:.0%} of its moves. What is left after them is {_pct(last['mean'])} a month, likely between {_pct(last['lo'])} and {_pct(last['hi'])}. " + (("That is more than chance, so something in it is new." if last["mean"] > 0 else "That is below 0 by more than chance: the closest ones do the job better.") if last["p"] < 0.05 else "That could be chance, so nothing shows that it is new.")
    a.write = f"The high-minus-low return on {w.name.lower()} correlated {num(near['link'])} with {near['what']} ({near['paper']}). Regressed on its six closest published factors (R2 = {num(told)}), the alpha was {_pct(last['mean'])} per month, t = {num(last['t'])}, {p_text(last['p'])}, N = {last['n']}; against the five factors and momentum it was {_pct(tests[2]['mean'])}, t = {num(tests[2]['t'])}."
    a.chart("left", "What is left a month", "forest", rows=[{"label": q["what"], "estimate": q["mean"], "lo": q["lo"], "hi": q["hi"]} for q in tests], ref=0, xlabel="A month (%)")
    a.chart("close", "How closely it moves with published factors", "bars", items=[{"label": q["what"], "value": q["link"]} for q in rows], ylabel="Correlation", **{"as": "d2"})
    a.table("months", "Month by month (%)", [("month", "Month", "text"), ("gap", "Gap", "d4"), *((f"x{i + 1}", q["what"], "d4") for i, q in enumerate(rows))], [{"month": d.strftime("%Y-%m"), "gap": float(v) * 100, **{f"x{i + 1}": float(t.at[d, k]) * 100 for i, k in enumerate(close)}} for d, v in y.items()])
    a.check("It is not a copy", not copy, f"The closest is \"{near['what']}\" at {num(near['link'])}.", "" if not copy else "Above 0.7 two factors are nearly the same bet. Say which one you are repeating.")
    a.check("There was something to explain", abs(whole["t"]) >= 2, f"Before anything is taken out t is {num(whole['t'])}.", "" if abs(whole["t"]) >= 2 else "A signal that does not pay needs no explaining.", "" if abs(whole["t"]) >= 2 else "signal_report")
    a.check("The plain t is fair to a slow signal", None, "On made-up signals that change fast, something \"new\" was found 6 times in 100, on slow ones 11 times, because a slow one holds the same few giants for years.", "Ask for a t of 3, or see where it falls among made-up signals of the same pace.", "signal_luck")
    a.check("Same names", None, f"Published factors hold thousands of names, ours {float((g >= 0).sum(1).mean()):.0f}. Part of what is left comes from that.")
    survivors(a, w)
    a.fact("closest", "Closest", near["what"], "text")
    a.fact("link", "Moves with it", near["link"])
    a.fact("alpha", "Left after the six, % a month", last["mean"])
    a.fact("t", "t", last["t"])
    a.fact("p", "p", last["p"], "p")
    a.limits.append("The six were picked from all because they are close, on the same months. Something nobody published yet, or that is not in the files, cannot show up here.")
    a.code = CODE + "k = m.dropna()\nprint(sm.OLS(k.gap, sm.add_constant(k[['x1', 'x2', 'x3', 'x4', 'x5', 'x6']])).fit(**hac(k)).summary())"
    a.sources = ["Barillas, F., & Shanken, J. (2017). Which alpha? Review of Financial Studies, 30(4), 1316-1338.", "Jensen, T. I., Kelly, B., & Pedersen, L. H. (2023). Is there a replication crisis in finance? Journal of Finance, 78(5), 2465-2518.", HXZ, "Hou, K., Mo, H., Xue, C., & Zhang, L. (2021). An augmented q-factor model with expected growth. Review of Finance, 25(1), 1-41."]


@study("signal_size", "signals", "Does it pay", "Does it work in large companies, or only in small ones?", "Double sort on size and signal", SIGNAL, mistakes=("Reporting the average over size groups without the share of the market in each.",), words="size groups microcaps five by five double sort", needs_data=False)
def signal_size(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Splits the names into five groups by size, then into five by the signal inside each, and shows the gap in each size group beside how much of the market it stands for."""
    w = signal(s)
    size = np.where(w.ok & (np.nan_to_num(w.value) > 0), w.value, np.nan)
    place = statements.ranks(size)
    who = np.where(np.isfinite(place), np.minimum(np.nan_to_num(place) * 5, 4), -1).astype(int)
    names = ["Smallest", "Small", "Middle", "Large", "Largest"]
    grid, rows, gaps = np.full((5, 5), np.nan), [], []
    cash = w.known["RF"].to_numpy()
    total = np.nansum(size, axis=1)
    for q in range(5):
        r = returns(w, *sides(w, who=who == q, breaks="all"))
        d = r[:, -1] - r[:, 0]
        gaps.append(d)
        grid[q] = [mean(r[:, k] - cash)["mean"] for k in range(5)]
        rows.append(_row(names[q], mean(d), alpha=mean(d, w.known[FACTORS].to_numpy())["mean"], names=float(((who == q) & np.isfinite(w.x)).sum(1).mean()), share=float(np.mean(np.nansum(np.where(who == q, size, 0), axis=1) / total))))
    ends = mean(gaps[0] - gaps[4])
    small, large = rows[0], rows[4]
    need = stats.norm.ppf(1 - 0.05 / 10)
    good = [r for r in rows if r["t"] > need]
    a.said = f"In the largest fifth of names, {large['share']:.0%} of the market here, the top fifth earned {_way(large['mean'])} than the bottom one (t = {num(large['t'])}). In the smallest, {small['share']:.1%} of the market, it earned {_way(small['mean'])} (t = {num(small['t'])}). " + (f"Allowing for five looks, it is clear in: {', '.join(r['what'].lower() for r in good)}." if good else "Allowing for five looks, it is clear in none of the five.")
    a.write = f"In a five-by-five dependent sort on size and {w.name.lower()}, the value-weighted high-minus-low return was {_pct(large['mean'])} per month (t = {num(large['t'])}) in the largest quintile and {_pct(small['mean'])} (t = {num(small['t'])}) in the smallest; the difference was {_pct(ends['mean'])}, t = {num(ends['t'])}, {p_text(ends['p'])}."
    a.table("sizes", "Top fifth less bottom fifth, inside each size", [("what", "Size", "text"), *MEAN, ("alpha", "After six factors", "d2"), ("names", "Names", "n"), ("share", "Share of the market here", "pct")], [*rows, _row("Smallest less largest", ends, alpha=mean(gaps[0] - gaps[4], w.known[FACTORS].to_numpy())["mean"], names=None, share=None)], w.weights)
    a.chart("grid", "Return over cash a month (%)", "heat", rows=names, cols=["Lowest signal", "Second", "Middle", "Fourth", "Highest signal"], values=grid.tolist(), centered=False, **{"as": "d2"})
    a.chart("sizes", "The gap inside each size", "forest", rows=[{"label": f"{r['what']} ({r['share']:.0%} of the market)", "estimate": r["mean"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel="A month (%)")
    a.check("It works where the money is", large["t"] >= 2, f"t is {num(large['t'])} in the largest fifth.", "" if large["t"] >= 2 else "Do not present it as something a large investor could use.")
    a.check("Small and large do not differ", None if not np.isfinite(ends["p"]) else ends["p"] >= 0.05, f"The gap in the smallest fifth less that in the largest is {_pct(ends['mean'])} a month ({p_text(ends['p'])}).", "" if ends["p"] >= 0.05 else "Lead with the size where it holds, and with its share of the market.")
    a.check("These are not the smallest companies there are", None, "Our list holds companies of the S&P 1500 and the like. What is smallest here is still a middle company in papers on all shares.")
    survivors(a, w)
    a.fact("large", "Gap in the largest, % a month", large["mean"])
    a.fact("t", "t there", large["t"])
    a.fact("small", "Gap in the smallest, % a month", small["mean"])
    a.fact("p", "p that they differ", ends["p"], "p")
    _months_table(a, w, gaps[4])
    a.code = CODE + "print(sm.OLS(m.gap, [1] * len(m)).fit(**hac(m)).summary())  # the largest fifth"
    a.sources = ["Fama, E. F., & French, K. R. (2008). Dissecting anomalies. Journal of Finance, 63(4), 1653-1678.", HXZ]


@study("signal_slopes", "signals", "Does it pay", "Name by name, does more of it go with a higher return?", "Fama-MacBeth regressions, plain and weighted by size", SIGNAL, mistakes=("Weighing 1,000 small names against 50 large ones without saying so.",), words="Fama MacBeth cross-sectional regression slope WLS", needs_data=False)
def signal_slopes(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """One regression across names each month, of the next return on the signal's rank, alone and beside beta, size and the past year's return. Then the average of the monthly slopes. It uses every name, not only the two ends."""
    w = signal(s)
    rank = lambda v: statements.ranks(np.where(w.ok, v, np.nan)) - 0.5  # noqa: E731
    me = rank(w.x)
    others = {"Beta": rank(w.s.window(252, BETA)), "Size": rank(w.value), "Past year's return": rank(w.s.past(252, 21))}
    if s["signal"] in ("mom_12", "low_beta", "small", "little_traded"):  # a signal beside itself says nothing
        others.pop({"mom_12": "Past year's return", "low_beta": "Beta"}.get(s["signal"], "Size"))
    big = statements.ranks(np.where(w.ok, w.value, np.nan)) >= 0.2

    def slopes(cols: list[np.ndarray], weigh: bool, who: np.ndarray) -> np.ndarray:
        out = np.full((len(w.at), len(cols)), np.nan)
        x = np.stack([np.ones_like(me), *cols], axis=2)
        ok = np.isfinite(x).all(2) & np.isfinite(w.made) & who & (np.nan_to_num(w.value) > 0)
        for i in np.flatnonzero(ok.sum(1) >= 30 + len(cols)):
            z, y = x[i][ok[i]], w.made[i][ok[i]]
            v = w.value[i][ok[i]] if weigh else np.ones(len(y))
            zv = z.T * v
            out[i] = np.linalg.lstsq(zv @ z, zv @ y, rcond=None)[0][1:]
        return out

    all_ = np.ones_like(w.ok)
    kinds = [("Alone, all names alike", [me], False, all_), ("Alone, weighted by size", [me], True, all_), ("Alone, without the smallest fifth", [me], False, big), ("Beside the others, all names alike", [me, *others.values()], False, all_), ("Beside the others, weighted by size", [me, *others.values()], True, all_)]
    got = [slopes(c, v, who) for _, c, v, who in kinds]
    rows = [_row(n, mean(q[:, 0]), up=float(np.nanmean(q[:, 0] > 0))) for (n, *_), q in zip(kinds, got, strict=True)]
    plain, heavy = rows[0], rows[1]
    a.said = f"From the lowest signal to the highest, the next month's return {_turn(plain['mean'], 'rises by', 'falls by')} with all names alike (t = {num(plain['t'])}) and {_turn(heavy['mean'], 'rises by', 'falls by')} weighted by size (t = {num(heavy['t'])}). " + ("Both are more than chance." if min(abs(plain["t"]), abs(heavy["t"])) >= 2 and plain["mean"] * heavy["mean"] > 0 else "It is clear only when small names count as much as large ones, so it lives in small names." if abs(plain["t"]) >= 2 else "It is clear only when large names lead." if abs(heavy["t"]) >= 2 else "Neither is clear of chance.")
    a.write = f"In monthly Fama-MacBeth regressions of returns on the cross-sectional rank of {w.name.lower()}, the average slope was {_pct(plain['mean'])} (t = {num(plain['t'])}) under OLS and {_pct(heavy['mean'])} (t = {num(heavy['t'])}) when weighted by market value; with {', '.join(others).lower()} as controls it was {_pct(rows[3]['mean'])} (t = {num(rows[3]['t'])}), over {plain['n']} months (Newey-West errors)."
    a.table("slopes", "What the whole way from lowest to highest adds", [("what", "", "text"), *MEAN, ("up", "Months above 0", "pct")], rows, "The signal is turned into a rank from 0 to 1 each month, so the slope is the gap between the two ends, by a straight line through all names. " + w.weights.replace("Weighted", "Where weighted, it is", 1))
    a.table("beside", "The others beside it, all names alike", [("what", "", "text"), *MEAN], [_row(n, mean(got[3][:, i + 1])) for i, n in enumerate(others)])
    a.chart("slopes", "Lowest to highest, a month", "forest", rows=[{"label": r["what"], "estimate": r["mean"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel="A month (%)")
    _grown(a, w, {"All names alike": got[0][:, 0], "Weighted by size": got[1][:, 0]}, "The slopes added up")
    same = plain["mean"] * heavy["mean"] > 0
    a.check("Small and large names agree", same, "Both slopes have the same sign." if same else "They have opposite signs.", "" if same else "Say for which names it holds.")
    kept = rows[3]["mean"] * plain["mean"] > 0 and abs(rows[3]["mean"]) > 0.5 * abs(plain["mean"])
    a.check("It holds beside beta, size and the past year", kept, f"The slope goes from {_pct(plain['mean'])} to {_pct(rows[3]['mean'])}.", "" if kept else "Much of it was one of these.")
    # the shape: a line, a bend and a twist fitted each month, or a line with steps at the two ends
    line = [mean(q) for q in slopes([me, 6 * me**2 - 0.5, 20 * me**3 - 3 * me], False, all_).T]
    end = [mean(q) for q in slopes([me, (me > 0.4) * 1.0, (me < -0.4) * 1.0], False, all_).T]
    curve = slopes([me, 6 * me**2 - 0.5, 20 * me**3 - 3 * me], False, all_)
    grid = np.linspace(-0.475, 0.475, 20)
    fitted = [mean(curve @ np.array([u, 6 * u**2 - 0.5, 20 * u**3 - 3 * u])) for u in grid]
    inside = np.isfinite(me) & np.isfinite(w.made)
    even = np.where(inside, w.made - np.nansum(np.where(inside, w.made, 0), axis=1, keepdims=True) / np.maximum(inside.sum(1, keepdims=True), 1), np.nan)
    place = np.minimum(np.nan_to_num(me + 0.5) * 20, 19).astype(int)
    dots = [mean(np.where((k := inside & (place == b)).any(1), np.where(k, even, 0).sum(1) / np.maximum(k.sum(1), 1), np.nan))["mean"] for b in range(20)]
    ok = np.isfinite(curve).all(1)
    b, v = curve[ok].mean(0)[1:], np.cov(curve[ok].T)[1:, 1:] / ok.sum()
    bent = float(stats.f.sf(b @ np.linalg.solve(v, b) / 2, 2, int(ok.sum()) - 2))
    steps = min(end[1]["p"], end[2]["p"]) * 2
    shape = "It lives in the ends: the outer tenths step away from the line." if steps < 0.025 else "It is curved." if bent < 0.025 else "It is a straight line, as far as can be told." if abs(plain["t"]) >= 2 else "There is no slope, no bend and no step at the ends that is clear of chance."
    a.table("shape", "The shape", [("what", "", "text"), *MEAN], [_row("Straight line, lowest to highest", line[0]), _row("Bend: the ends against the middle", line[1]), _row("Twist: one half steeper", line[2]), _row("Step up in the highest tenth, beside a line", end[1]), _row("Step in the lowest tenth, beside a line", end[2])], f"{shape} Bend and twist together: {p_text(bent)}. All names alike.")
    a.chart("shape", "Next month's return by place, against the average name", "xy", points=[{"x": (b + 0.5) * 5, "y": q} for b, q in enumerate(dots)], xlabel="Place by the signal, lowest to highest (%)", ylabel="A month (%)", lines=[{"label": "Fitted curve", "points": [{"x": (u + 0.5) * 100, "y": q["mean"]} for u, q in zip(grid, fitted, strict=True)]}], band=[{"x": (u + 0.5) * 100, "lo": q["lo"], "hi": q["hi"]} for u, q in zip(grid, fitted, strict=True)])
    fits = min(steps, bent) >= 0.025  # two ways to miss a line are looked at
    a.check("A straight line fits", fits, shape, "" if fits else "Do not describe it by one slope. Compare with the five groups.", "" if fits else "signal_report")
    survivors(a, w)
    _months_table(a, w, got[0][:, 0])
    a.fact("plain", "Slope, all alike, %", plain["mean"])
    a.fact("t", "t", plain["t"])
    a.fact("heavy", "Slope, by size, %", heavy["mean"])
    a.fact("t_heavy", "t, by size", heavy["t"])
    a.fact("p", "p, all alike", plain["p"], "p")
    a.code = CODE + "print(sm.OLS(m.gap, [1] * len(m)).fit(**hac(m)).summary())  # the monthly slopes, all names alike"
    a.sources = [FM, "Green, J., Hand, J. R. M., & Zhang, X. F. (2017). The characteristics that provide independent information about average U.S. monthly stock returns. Review of Financial Studies, 30(12), 4389-4436."]


@study("signal_decay", "signals", "When does it pay", "How long does the gain last after the signal?", "Event-time returns up to 60 months after formation", SIGNAL, mistakes=("Measuring how fast it fades on overlapping averages. They fade slowly by construction.", "Giving a half-life without a range."), words="decay half-life holding period reversal horizon persistence", needs_data=False)
def signal_decay(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Follows the groups for five years after they were made and looks at each month by itself, so no return is counted twice. If the gain comes back later it was pressure or a mistake. If it stays, it was news."""
    w = signal(s)
    g, share = sides(w)
    most = min(60, len(w.at) - 36)
    if most < 12:
        raise Cannot("The signal covers too few months to follow it for a year. Use more years")
    each = lagged(np.where(g == 4, share, 0.0), np.where(g == 0, share, 0.0), w.made, most)
    single = [mean(each[:, k]) for k in range(most)]
    full = each[most - 1 :]  # months in which groups of every age are held, so every age sees the same months
    run = np.cumsum(full, axis=1)
    path = [mean(run[:, k]) for k in range(most)]
    if not np.isfinite(path[-1]["mean"]):
        raise Cannot("Too few months are left in which groups of every age exist")
    marks = [k for k in (1, 3, 6, 12, 24, 36, 48, 60) if k <= most]
    top = int(np.argmax([q["mean"] for q in path])) + 1
    # when half of the most it ever gained was there, with whole quarters of months drawn again
    rng = np.random.default_rng(1)
    t, block = len(full), 6
    halves = []
    for _ in range(999):
        i = (rng.integers(0, t, -(-t // block))[:, None] + np.arange(block)).ravel()[:t] % t
        c = np.nanmean(run[i], axis=0)
        halves.append(int(np.argmax(c >= c.max() / 2)) + 1 if c.max() > 0 else most)
    line = np.array([q["mean"] for q in path])
    half = int(np.argmax(line >= line.max() / 2)) + 1 if line.max() > 0 else None
    lo, hi = np.quantile(halves, [0.025, 0.975])
    clear = max(q["t"] for q in path[:12]) >= 2
    known = half is not None and clear and hi < most and hi - lo <= 0.5 * most
    year, last = path[min(11, most - 1)], path[-1]
    after = mean(full[:, 12:].sum(1)) if most > 12 else None
    back = after is not None and after["t"] <= -2 and year["mean"] > 0
    a.said = f"A year after forming, the top fifth was {_turn(year['mean'], 'ahead by', 'behind by')} (range {_pct(year['lo'])} to {_pct(year['hi'])}), and after {most} months {_turn(last['mean'], 'ahead by', 'behind by')}. " + (f"Half of the gain was there after {half} month{'s' if half > 1 else ''} (between {lo:.0f} and {hi:.0f})." if known else "How fast it is earned cannot be told: the range is too wide." if clear else "There is no clear gain, so there is nothing to time.") + (" Later it came back, which points to price pressure or a mistake." if back else "")
    a.write = f"In event time, the value-weighted high-minus-low portfolio on {w.name.lower()} earned a cumulative {_pct(year['mean'])} in the first {min(12, most)} months (t = {num(year['t'])}) and {_pct(last['mean'])} over {most} months (t = {num(last['t'])})" + (f"; months 13 to {most} contributed {_pct(after['mean'])} (t = {num(after['t'])})" if after else "") + f". Each formation-age return is a single non-overlapping month, over {t} calendar months."
    a.table("ages", "Months after forming", [("k", "Months after", "n"), ("one", "In that month alone (%)", "d2"), ("t1", "t", "d2"), ("sum", "All until then (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t ", "d2")], [{"k": k, "one": single[k - 1]["mean"], "t1": single[k - 1]["t"], "sum": path[k - 1]["mean"], "lo": path[k - 1]["lo"], "hi": path[k - 1]["hi"], "t": path[k - 1]["t"]} for k in marks], f"Shares of each side are those of the day the groups were made. The sums use the {t} months in which groups of every age exist. {w.weights}")
    a.chart("path", "The gap after forming, added up", "path", series=[{"label": "Top less bottom fifth", "points": [{"x": 0, "y": 0.0, "lo": 0.0, "hi": 0.0}, *({"x": k + 1, "y": q["mean"], "lo": q["lo"], "hi": q["hi"]} for k, q in enumerate(path))]}], xlabel="Months after forming", ylabel="%", ribbon=True)
    a.chart("single", "Each month by itself", "bars", items=[{"label": str(k + 1), "value": single[k]["mean"], "lo": single[k]["lo"], "hi": single[k]["hi"]} for k in range(min(24, most))], ylabel="A month (%)", **{"as": "d2"})
    a.check("The gain does not come back", not back, f"Months 13 to {most} added {_pct(after['mean'])} (t = {num(after['t'])})." if after else "Fewer than 13 months could be followed.", "" if not back else "Hold it for less long, and say that it reverses.")
    a.check("The speed can be told", known, f"Half the gain is there after {lo:.0f} to {hi:.0f} months." if half else "There is no gain.", "" if known else "Do not give a half-life.")
    a.check("The ranges are a little narrow", None, "On made-up signals the gain after a year was called clear 6 times in 100, not 5, because old groups hold the same few giants for long.", "See where the signal falls among made-up ones of the same pace.", "signal_luck")
    a.check("The best month was not picked", None, f"The sum is highest after {top} months. Choosing that as the holding time after seeing this is picking.")
    survivors(a, w)
    a.fact("year", "Gain in a year, %", year["mean"])
    a.fact("t", "t", year["t"])
    a.fact("p", "p", year["p"], "p")
    a.fact("half", "Months to half of it", half if known else None, "n")
    a.fact("after", "Later months together, %", after["mean"] if after else None)
    a.limits.append("Old groups hold only names that still exist, so late months lean more on survivors than early ones.")
    a.code = "# long, short: month by name shares on the day of forming; made: the next month's return\nimport numpy as np\ngap = [[(long[t-k] * made[t]).sum() / long[t-k][has[t]].sum() - (short[t-k] * made[t]).sum() / short[t-k][has[t]].sum() for k in range(60)] for t in range(59, len(made))]\nprint(np.mean(np.cumsum(gap, axis=1), axis=0))"
    a.sources = ["Jegadeesh, N., & Titman, S. (2001). Profitability of momentum strategies: An evaluation of alternative explanations. Journal of Finance, 56(2), 699-720.", "Hendershott, T., Li, S. X., Menkveld, A. J., & Seasholes, M. S. (2022). Asset price dynamics with limited attention. Review of Financial Studies, 35(2), 962-1008."]


@study("signal_when", "signals", "When does it pay", "Did it stop after it was published, and when does it pay?", "Subsamples and market states known in advance", SIGNAL, mistakes=("Saying that it works in one state because t is above 2 there and below 2 elsewhere. The difference has to be tested.", "Naming states after seeing them."), words="post-publication decay subsample decade regime bull bear volatility state dependence", needs_data=False)
def signal_when(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """The gap in the years the paper looked at, after them, and after it was published. By decade. And by the state of the market as it was known on the day the groups were made. Each split comes with a test of the difference."""
    w = signal(s)
    d = gap(w)
    whole, year = mean(d), w.dates.year.to_numpy()
    rows, tests = [], []

    def split(kind: str, parts: list[tuple[str, np.ndarray]]) -> None:
        parts = [(n, k & np.isfinite(d)) for n, k in parts if (k & np.isfinite(d)).sum() >= 24]
        for n, k in parts:
            rows.append(_row(n, mean(np.where(k, d, np.nan)), kind=kind))
        if len(parts) > 1:
            use = np.logical_or.reduce([k for _, k in parts])
            x = np.column_stack([k[use] for _, k in parts[1:]]).astype(float)
            b, v, _ = hac(d[use] * 100, x, usual_lags(int(use.sum())))
            q = x.shape[1]
            p = float(stats.f.sf(b[1:] @ np.linalg.pinv(v[1:, 1:]) @ b[1:] / q, q, int(use.sum()) - q - 1))
            tests.append({"kind": kind, "diff": float(b[-1]), "p": p})

    if w.factor:
        end, out = w.factor.sample[1], w.factor.year
        split("The paper", [(f"Up to {end}, the years it looked at", year <= end), (f"{end + 1} to {out}, before it was out", (year > end) & (year <= out)), (f"After {out}, published", year > out)])
    split("Decade", [(f"{k}s", year // 10 * 10 == k) for k in np.unique(year // 10 * 10)])
    line = np.log1p(np.nan_to_num(np.asarray(w.s.market)))
    total = np.r_[0.0, np.cumsum(line)]
    past = total[w.at + 1] - total[np.maximum(w.at + 1 - 252, 0)]
    split("Market over the past year", [("Had fallen", past < 0), ("Had risen", past >= 0)])
    swing = pd.Series(line).rolling(63).std().to_numpy()[w.at]
    middle = np.array([np.nanmedian(swing[: i + 1]) for i in range(len(swing))])  # the middle of what had been seen by then
    seen = np.isfinite(swing) & (np.arange(len(swing)) >= 12)
    split("Swings over the past quarter", [("Calmer than usual so far", seen & (swing <= middle)), ("Wilder than usual so far", seen & (swing > middle))])
    month = w.dates.month.to_numpy()
    split("Season", [("February to December", month != 1), ("January", month == 1)])
    for kind, yes, no, v in economy(w.m.dates[w.at]):
        split(kind, [(no, v == 0), (yes, v == 1)])
    need = 0.05 / len(tests) if tests else 0.05
    real = [q for q in tests if q["p"] < need]
    after = next((r for r in rows if r["what"].startswith("After ")), None)
    a.said = f"Over all months the gap was {_pct(whole['mean'])} (t = {num(whole['t'])}). " + (f"Since it was published in {w.factor.year} it was {_pct(after['mean'])} (t = {num(after['t'])}). " if after and after["n"] < whole["n"] else f"All of them come after it was published in {w.factor.year}. " if after else "") + (f"It differs by more than chance by: {', '.join(q['kind'].lower() for q in real)}." if real else f"None of the {len(tests)} splits shows a difference that is more than chance, so do not claim that it works better in some times.")
    a.write = (f"The high-minus-low return on {w.name.lower()} was {_pct(after['mean'])} per month (t = {num(after['t'])}) after publication, against {_pct(whole['mean'])} over all months. " if after else f"The high-minus-low return on {w.name.lower()} was {_pct(whole['mean'])} per month. ") + "Tests of equal means: " + "; ".join(f"{q['kind'].lower()} {p_text(q['p'])}" for q in tests) + f" (Newey-West errors, {len(tests)} splits tried)."
    a.table("when", "Top fifth less bottom fifth", [("kind", "Split", "text"), ("what", "", "text"), *MEAN], rows, f"The state is the one known on the day the groups were made, but the figures are today's versions, and a recession is only dated about a year later. {w.weights}")
    a.table("differ", "Do the parts differ?", [("kind", "Split", "text"), ("diff", "Last part less first (%)", "d2"), ("p", "p", "p")], tests, f"With {len(tests)} splits a p below {need:.3f} counts as clear. Even so, on made-up signals at least one split was called clear about 5 times in 100, as it should be.")
    # the same shares, with each day cut at the open: what they made while the market was shut and while it was open
    g, share = sides(w)
    with np.errstate(all="ignore"):
        full = np.log1p(np.asarray(w.m.r, float))
        night = np.full(full.shape, np.nan)
        night[1:] = np.log(np.asarray(w.m.open[1:], float) / np.asarray(w.m.close[:-1], float))
    fine = np.isfinite(full) & (np.abs(night) < 0.7)
    runs = [np.vstack([np.zeros(fine.shape[1]), np.cumsum(np.where(fine, v, 0.0), axis=0)]) for v in (night, full - night)]
    apart = [np.expm1(c[w.end + 1] - c[w.at + 2]) for c in runs]
    apart = [(np.where(g == 4, share, 0) * v).sum(1) - (np.where(g == 0, share, 0) * v).sum(1) for v in apart]
    a.table("night", "While the market was shut, and while it was open", [("what", "", "text"), *MEAN], [_row("Overnight, close to open", mean(apart[0])), _row("In the day, open to close", mean(apart[1])), _row("Overnight less day", mean(apart[0] - apart[1]))], "On made-up signals the difference was called clear 7 times in 100, and 11 times for slow signals, not 5. The two parts do not add up exactly, because each is compounded by itself. A signal paid only overnight must be held at the close and at the open, which costs more than a daily price shows.")
    days = [_row("The last day of the month" if not shift else f"{shift} trading days later", mean(d if not shift else gap(signal(s, 1, shift)))) for shift in (0, 5, 10, 15)]
    a.table("days", "Formed on another day of the month", [("what", "", "text"), *MEAN], days, "The same groups, made anew each month on that day.")
    calendar = pd.Series(d, w.dates)
    if far := published_abroad(s["signal"], calendar):
        a.table("abroad", f"The published version (\"{far['name']}\"), with every US share, and in India", [("what", "", "text"), *MEAN], [_row(q["what"], q) for q in far["rows"]], "From Global Factor Data, which keeps firms that failed, so it does not suffer from our list. Its size in other countries is not in the files on this computer.")
        if far["ours"]:
            word = agrees(far["link"], far["apart"])
            theirs = next(q for q in far["rows"] if "our months" in q["what"])
            a.check("Ours is the published one", word == "Matches" or None, f"{word}. Month by month the two go together at {num(far['link'])}. Over the same months ours made {_pct(far['ours']['mean'])} and theirs {_pct(theirs['mean'])}.", "" if word == "Matches" else "Ours holds fewer names, all of them still around, and weighs by size. Trust the published one for the long past.")
    a.chart("when", "The gap in each part", "forest", rows=[{"label": r["what"], "estimate": r["mean"], "lo": r["lo"], "hi": r["hi"], "note": r["kind"]} for r in rows], ref=0, xlabel="A month (%)")
    _grown(a, w, {w.name: d}, "Top fifth less bottom fifth")
    if w.factor:
        a.charts[-1]["marks"] = [{"date": f"{w.factor.year}-12-31", "label": "Published"}] if w.dates[0].year <= w.factor.year else []
    a.check("It has paid since publication", None if after is None else after["t"] >= 2, "No paper goes with your own formula." if not w.factor else f"All our months are {'before' if w.dates[-1].year <= w.factor.year else 'after'} it was out." if after is None else f"t is {num(after['t'])} since then.", "" if after is None or after["t"] >= 2 else "The published gain is not what a reader could have earned.")
    if w.factor and w.dates[0].year > w.factor.sample[1]:
        a.check("The paper's own years are in our data", False, f"Our prices begin in {w.dates[0].year}, the paper looked at {w.factor.sample[0]} to {w.factor.sample[1]}.", "This cannot show a drop, only what came after.")
    a.check("The states were not picked", None, f"All {len(tests)} splits are plain ones, set before looking. Any other you try counts as one more look.")
    survivors(a, w)
    a.fact("all", "All months, %", whole["mean"])
    a.fact("t", "t", whole["t"])
    a.fact("after", "Since publication, %", after["mean"] if after else None)
    a.fact("p", "Smallest p, all splits allowed for", min(1.0, min(q["p"] for q in tests) * len(tests)) if tests else None, "p")
    _months_table(a, w, d)
    a.code = CODE + "m['later'] = (m.month.str[:4].astype(int) > " + str(w.factor.year if w.factor else 2005) + ").astype(int)\nprint(sm.OLS(m.gap, sm.add_constant(m.later)).fit(**hac(m)).summary())"
    a.sources = [MP, "Cooper, M. J., Gutierrez, R. C., & Hameed, A. (2004). Market states and momentum. Journal of Finance, 59(3), 1345-1365."]


@study("signal_leak", "signals", "Can I trust it", "Does the signal see the future?", "Look-ahead test: change what came later and compute again", SIGNAL, mistakes=("Ranking names by their size of today.", "Filling a hole with the next value.", "Using a year's figures on the last day of that year."), words="look-ahead bias leakage point in time future data", needs_data=False)
def signal_leak(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Picks three dates, scrambles every price and volume after each, and works everything out again: the scores, who counts, the sizes and the groups. Nothing before the date may move. It checks the formula and our own code."""
    w = signal(s)
    rng, rows = np.random.default_rng(1), []
    g, share = sides(w)
    for q in (0.3, 0.6, 0.9):
        k = int(q * len(w.at))
        day = int(w.at[k])
        bent = {}
        shake = np.exp(rng.normal(0, 0.5, w.m.close[day + 1 :].shape)).astype(np.float32)
        for name in ("open", "high", "low", "close", "dollars"):
            v = np.array(getattr(w.m, name))
            v[day + 1 :] *= shake
            bent[name] = np.asfortranarray(v)
        m = replace(w.m, **bent)
        try:
            z = scored(s, m, w.at[: k + 1])
        except ValueError as e:
            raise Cannot(str(e)) from e
        h, part = sides(replace(z, made=w.made[: k + 1]))  # what came after a date is allowed to change, so the old returns only say who had one
        same = lambda u, v: ~np.isclose(np.asarray(u, float), np.asarray(v, float), rtol=1e-6, atol=1e-12, equal_nan=True)  # noqa: E731
        parts = {"scores": same(z.x, w.x[: k + 1]), "names": z.ok != w.ok[: k + 1], "sizes": same(z.value, w.value[: k + 1]), "groups": h != g[: k + 1], "shares": same(part, share[: k + 1])}
        rows.append({"date": w.m.dates[day].strftime("%Y-%m-%d"), "looked": int(np.isfinite(w.x[: k + 1]).sum()), **{n: int(v.sum()) for n, v in parts.items()}})
    bad = sum(r[n] for r in rows for n in ("scores", "names", "sizes", "groups", "shares"))
    looked = sum(r["looked"] for r in rows)
    a.said = "Every price and volume after three dates was scrambled and all of it worked out again. " + (f"Not one of {looked:,} scores, or of the sizes and groups before those dates, moved. " if bad == 0 else f"{sum(r['scores'] for r in rows):,} of {looked:,} scores before those dates moved, and {bad - sum(r['scores'] for r in rows):,} other values with them. ") + ("The signal does not see the future through prices." if bad == 0 else "The signal sees the future, so no result on this page can be trusted.")
    a.write = f"A look-ahead test that replaced all prices and volumes after {', '.join(r['date'] for r in rows)} with noise left {'all' if bad == 0 else 'not all'} {looked:,} earlier signal values, universe memberships and portfolio weights unchanged{'' if bad == 0 else f' ({bad:,} changed)'}."
    a.table("moved", "What moved before the date", [("date", "Scrambled after", "text"), ("looked", "Scores looked at", "n"), ("scores", "Scores moved", "n"), ("names", "Names in or out", "n"), ("sizes", "Sizes moved", "n"), ("groups", "Groups moved", "n"), ("shares", "Shares moved", "n")], rows, "All but the second column should be 0.")
    a.chart("moved", "Scores that moved", "bars", items=[{"label": r["date"], "value": r["scores"]} for r in rows], ylabel="Scores", **{"as": "n"})
    a.check("Nothing moved", bad == 0, "All zeros." if bad == 0 else f"{bad:,} values moved.", "" if bad == 0 else "Look for a value that uses a later day, a full-sample average or today's list.")
    figures = w.factor is not None and w.factor.needs == "statements"
    a.check("Company figures are used only once filed", None, "This signal uses no company figures, apart from sizes." if not figures else "Each figure is used from the day it was filed. That day comes with the file and is not tested here.")
    a.check("Splits do not leak", None, "Shares and prices are both in today's shares, so a later split changes neither a size nor a return.")
    survivors(a, w)
    a.fact("moved", "Values that moved", bad, "n")
    a.fact("looked", "Scores looked at", looked, "n")
    a.limits.append("It cannot see a leak in the list of names itself: which firms are in our file was decided by who lasted.")
    a.code = "# the idea, for any function signal(prices)\nlate = prices.copy()\nlate.iloc[day + 1:] *= np.exp(np.random.default_rng(1).normal(0, .5, late.iloc[day + 1:].shape))\nassert signal(prices).iloc[:day + 1].equals(signal(late).iloc[:day + 1])"
    a.sources = ["Arnott, R., Harvey, C. R., & Markowitz, H. (2019). A backtesting protocol in the era of machine learning. Journal of Financial Data Science, 1(1), 64-74."]


@study("signal_luck", "signals", "Can I trust it", "Would a made-up signal have done as well?", "1,000 random signals with the same memory, sector and size", SIGNAL, mistakes=("Comparing a slow signal with fast random ones. Slow ones wander further by luck.",), words="placebo random signals bootstrap data mining false discovery", needs_data=False)
def signal_luck(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Makes 1,000 signals that mean nothing but are built like the real one: they lean to the same sectors and sizes and change as slowly. Then shows where the real one falls among them."""
    w = signal(s)
    ok = np.isfinite(w.x) & np.isfinite(w.made) & (np.nan_to_num(w.value) > 0)
    place = statements.ranks(np.where(ok, w.x, np.nan))
    size = statements.ranks(np.where(ok, w.value, np.nan))
    lean = np.full_like(place, np.nan)
    kinds = np.unique(w.m.sectors)
    for i in range(len(place)):
        k = np.isfinite(place[i])
        if k.sum() < 50:
            continue
        c = np.column_stack([*(w.m.sectors[k] == q for q in kinds if (w.m.sectors[k] == q).any()), size[i][k] - 0.5, (size[i][k] - 0.5) ** 2]).astype(float)
        lean[i][k] = c @ np.linalg.lstsq(c, place[i][k], rcond=None)[0]
    left = place - lean
    both = np.isfinite(left[1:]) & np.isfinite(left[:-1])
    memory = float(np.clip((left[1:][both] @ left[:-1][both]) / (left[:-1][both] @ left[:-1][both]), 0, 0.999))
    fake = random_gaps(lean, float(np.nanstd(left)), memory, np.nan_to_num(w.value), np.nan_to_num(w.made), 1000, 1)
    d = returns(w, *sides(w, breaks="all"))
    d = d[:, -1] - d[:, 0]

    def score(r: np.ndarray) -> np.ndarray:
        r = r[..., np.isfinite(d)]
        return r.mean(-1) / r.std(-1, ddof=1) * r.shape[-1] ** 0.5

    real, luck = float(score(d)), score(np.nan_to_num(fake))
    money, theirs = float(np.nanmean(d) * 100), np.nanmean(fake, axis=1) * 100
    p = float((1 + (luck >= real).sum()) / 1001)
    two = float((1 + (np.abs(luck) >= abs(real)).sum()) / 1001)
    past = float((np.abs(luck) >= 1.96).mean())
    a.said = f"The real signal's t is {num(real)}. Of 1,000 made-up ones with the same lean and the same pace, {(luck >= real).sum()} did as well or better. " + ("Luck alone would rarely do that." if p < 0.05 else "It went the wrong way by more than luck." if real < 0 and two < 0.05 else "Luck alone does that often enough.") + (f" {past:.0%} of the made-up ones pass the usual bar of 1.96 either way, where 5% should, because the sectors and sizes they lean to paid by themselves." if past > 0.08 else "")
    a.write = f"Against 1,000 placebo signals matched on sector and size exposure and on monthly persistence ({num(memory)}), the t-statistic of the high-minus-low return on {w.name.lower()} ({num(real)}) had a one-sided placebo {p_text(p)} (two-sided {p_text(two)})."
    cut = np.quantile(luck, [0.05, 0.5, 0.95, 0.99])
    a.table("luck", "The real one among 1,000 made-up ones", [("what", "", "text"), ("t", "t", "d2"), ("mean", "A month (%)", "d2")], [{"what": "The real signal", "t": real, "mean": money}, *({"what": n, "t": float(c), "mean": float(np.quantile(theirs, q))} for n, c, q in zip(("Made up, 1 in 20 is below", "Made up, the middle", "Made up, 1 in 20 is above", "Made up, 1 in 100 is above"), cut, (0.05, 0.5, 0.95, 0.99), strict=True))], f"The made-up ones keep {memory:.0%} of their order from month to month, as the real one does. Edges by all names, {w.weights[0].lower() + w.weights[1:]}")
    a.chart("luck", "t of 1,000 made-up signals", "hist", values=np.round(luck, 3).tolist(), xlabel="t", normal=True, mark=real)
    a.check("The real one stands out", p < 0.05, f"{(luck >= real).sum()} of 1,000 did as well.", "" if p < 0.05 else "Do not call it a finding.")
    a.check("The usual t can be trusted here", 0.03 <= past <= 0.08, f"{past:.1%} of the made-up ones pass 1.96.", "" if 0.03 <= past <= 0.08 else "Part of the pay comes from the sectors and sizes the signal leans to. Use its place among the made-up ones, not the t.")
    a.check("You tried only this one", None, "If this was the best of 20 ideas, compare it with the best of 20 made-up ones: a t of about " + num(float(np.mean(np.sort(np.random.default_rng(1).choice(luck, (2000, 20)), axis=1)[:, -1])), 1) + " comes from luck then.")
    survivors(a, w)
    a.fact("t", "t of the real one", real)
    a.fact("p", "p by place", p, "p")
    a.fact("two", "p by place, either way", two, "p")
    a.fact("past", "Made-up ones past 1.96", past, "pct")
    a.fact("memory", "Order kept from month to month", memory)
    _months_table(a, w, d)
    a.code = CODE + "print(m.gap.mean() / m.gap.std() * len(m) ** .5)  # the t that is ranked"
    a.sources = [HLZ, "Chordia, T., Goyal, A., & Saretto, A. (2020). Anomalies and false rejections. Review of Financial Studies, 33(5), 2134-2179.", "Novy-Marx, R. (2014). Predicting anomaly performance with politics, the weather, global warming, sunspots, and the stars. Journal of Financial Economics, 112(2), 137-146."]


@study("signal_versions", "signals", "Can I trust it", "Would other sensible choices say the same?", "All versions of the portfolio sort", tuple(i for i in SIGNAL if i.key != "most"), mistakes=("Showing the version that worked.", "Counting versions that ask another question as a check on this one."), words="specification curve multiverse robustness non-standard errors p-hacking", needs_data=False)
def signal_versions(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Builds the same signal in every sensible way: which names, how the edges are set, how names are weighted, whether the smallest are left out, how long to wait before buying and how long to hold. It shows all results in order and which choice moves them most."""
    w = signal({**s, "most": 3000})
    traded = np.asarray(w.m.traded[w.at])
    by = np.argsort(np.argsort(-np.where(w.ok, traded, -1), axis=1, kind="stable"), axis=1, kind="stable")
    big = statements.ranks(np.where(w.ok, w.value, np.nan)) >= 0.2
    counts = {"500 most traded": by < 500, "1,000 most traded": by < 1000, "All": np.ones_like(w.ok)}
    waits = {"A day": 1, "A week": 5, "A month": 21}
    holds = {"1 month": 1, "3 months": 3, "6 months": 6, "12 months": 12}
    made = {n: B.between(w.m, w.at, d) if d > 1 else w.made for n, d in waits.items()}
    long = {n: np.where(w.at + d < len(w.m.dates) - 1, 1.0, np.nan) for n, d in waits.items()}
    dims = {"names": "Names", "small": "Smallest fifth", "breaks": "Edges set by", "weight": "Weights", "groups": "Groups", "wait": "Wait before buying", "hold": "Hold for"}
    specs = []
    valued = np.nan_to_num(w.value) > 0  # the same names under every kind of weight
    weights = {"By size": np.nan_to_num(w.value), "By dollars traded": np.nan_to_num(traded), "All alike": np.ones_like(traded)}
    for (n, who), (sm, trim), (br, how), k, (wn, weight) in product(counts.items(), (("Kept", None), ("Left out", big)), (("The half that trades most", "large"), ("All names", "all")), (5, 10), weights.items()):
        if weight is weights["By size"]:
            g = split(w, (who if trim is None else who & trim) & valued, how, k)
        up, down = (np.where(g == q, weight, 0.0) for q in (k - 1, 0))
        up, down = (v / np.maximum(v.sum(1, keepdims=True), 1e-300) for v in (up, down))
        for wt in waits:
            each = lagged(up, down, made[wt], 12) * long[wt][:, None]
            for hn, h in holds.items():
                r = np.nanmean(each[:, :h], axis=1) if h > 1 else each[:, 0]
                r = np.where(np.isfinite(each[:, h - 1]), r, np.nan)
                q = mean(r)
                specs.append({"estimate": q["mean"], "lo": q["lo"], "hi": q["hi"], "t": q["t"], "significant": bool(abs(q["t"]) >= 1.96), "choices": {"names": n, "small": sm, "breaks": br, "weight": wn, "groups": "Five" if k == 5 else "Ten", "wait": wt, "hold": hn}})
    specs = [q for q in specs if np.isfinite(q["t"])]
    usual = {"names": "1,000 most traded", "small": "Kept", "breaks": "The half that trades most", "weight": "By size", "groups": "Five", "wait": "A day", "hold": "1 month"}
    specs.sort(key=lambda q: q["estimate"])
    for i, q in enumerate(specs):
        q["id"] = i
    yours = next(q for q in specs if q["choices"] == usual)
    est, t = np.array([q["estimate"] for q in specs]), np.array([q["t"] for q in specs])
    middle, way = float(np.median(est)), np.sign(np.median(est))
    # which choice moves the result most: what each explains of the spread by itself. The grid is full, so the parts do not overlap
    moves = []
    for k, label in dims.items():
        v = pd.Series(est).groupby([q["choices"][k] for q in specs]).mean()
        full = pd.Series([q["choices"][k] for q in specs]).map(v).to_numpy()
        moves.append({"what": label, "share": float(full.var() / est.var()), "apart": float(v.max() - v.min()), "best": v.idxmax(), "worst": v.idxmin()})
    moves.sort(key=lambda q: -q["share"])
    sd, se = float(est.std()), float(np.median([(q["hi"] - q["lo"]) / 3.92 for q in specs]))
    same, clear = float((np.sign(est) == way).mean()), float((t * way >= 1.96).mean())
    a.said = f"Over {len(specs)} sensible versions the gap runs from {_pct(est[0])} to {_pct(est[-1])} a month, with {_pct(middle)} in the middle. {same:.0%} have the same sign and {clear:.0%} are clear of 0. " + ("It does not hang on the choices." if clear > 0.8 else "Some choices make it and others do not, so report all of them." if clear > 0.2 else "Hardly any version makes it clear, so there is no finding to defend.")
    a.write = f"Across {len(specs)} specifications the high-minus-low return on {w.name.lower()} had a median of {_pct(middle)} per month (range {_pct(est[0])} to {_pct(est[-1])}); {same:.0%} shared its sign and {clear:.0%} had |t| of 1.96 or more in that direction, {float((t * way >= 3).mean()):.0%} of 3 or more. The non-standard error was {_pct(sd)}, against a median standard error of {_pct(se)}."
    a.table("versions", "All versions together", [("what", "", "text"), ("v", "Value", "d2")], [{"what": "Middle version, % a month", "v": middle}, {"what": "The usual version, % a month", "v": yours["estimate"]}, {"what": "Its t", "v": yours["t"]}, {"what": "Share with the same sign, %", "v": same * 100}, {"what": "Share clear of 0 (t of 1.96), %", "v": clear * 100}, {"what": "Share past t of 3, %", "v": float((t * way >= 3).mean()) * 100}, {"what": "Spread from choices, % a month", "v": sd}, {"what": "Spread from luck, % a month", "v": se}])
    a.table("moves", "Which choice matters most", [("what", "Choice", "text"), ("share", "Of the differences", "pct"), ("apart", "Best less worst (%)", "d2"), ("best", "Highest with", "text"), ("worst", "Lowest with", "text")], moves)
    v = np.nan_to_num(w.value)
    who_usual = counts["1,000 most traded"] & valued
    place = statements.ranks(np.where(who_usual, w.x, np.nan))
    ways = [(n, *ends(w, split(w, who_usual, how, k), u, k)) for n, how, k, u in (("Fifths by size, edges by the half that trades most", "large", 5, v), ("Fifths by size, edges by all names", "all", 5, v), ("Fifths, all names alike", "all", 5, np.ones_like(v)), ("Tenths by size", "large", 10, v))]
    lean = np.where(np.isfinite(place) & np.isfinite(w.made), place - 0.5, 0.0)
    ways.append(("All names, by how high they rank", *(x / np.maximum(x.sum(1, keepdims=True), 1e-300) for x in (np.maximum(lean, 0), np.maximum(-lean, 0)))))
    rows = []
    for n, up, down in ways:
        d, (cost, turn) = earned(w, up) - earned(w, down), costs(w, up, down)
        before, after = mean(d), mean(d - cost)
        rows.append({"what": n, "mean": before["mean"], "t": before["t"], "net": after["mean"], "tn": after["t"], "turn": float(turn.mean())})
    a.table("five", "The gap built five ways, before and after costs", [("what", "", "text"), ("mean", "Before costs (%)", "d2"), ("t", "t", "d2"), ("net", "After costs (%)", "d2"), ("tn", "t ", "d2"), ("turn", "Traded a month", "pct")], rows, "Among the 1,000 most traded names, bought after a day, held for a month. Each name pays its own spread.")
    _, up, down = ways[0]
    full, year = earned(w, up) - earned(w, down), w.dates.year.to_numpy()
    base, made_ = mean(full), np.nan_to_num(w.made)
    pull = np.sign(base["mean"]) * full
    by_year = pd.Series(pull).groupby(year).sum()
    part = np.sign(base["mean"]) * ((up - down) * (made_ - earned(w, down + up)[:, None] / 2)).sum(0)
    stars = np.argsort(-part)[:10]
    without = [("All of it", full), (f"Without the best month ({w.dates[int(np.nanargmax(pull))]:%Y-%m})", np.where(np.arange(len(full)) == np.nanargmax(pull), np.nan, full)), (f"Without the best year ({by_year.idxmax()})", np.where(year == by_year.idxmax(), np.nan, full))]
    keep = np.ones(len(w.m.names), bool)
    keep[stars] = False
    cut = lambda k: np.subtract(*(earned(w, x) for x in ends(w, split(w, who_usual & k, "large", 5), v)))  # noqa: E731
    without.append(("Without the ten names that helped most", cut(keep)))
    without += [(f"Without {n}", cut(w.m.sectors != i)) for i, n in enumerate(w.m.sector_names)]
    lines = [_row(n, mean(q)) for n, q in without]
    a.table("without", "The usual version without its best parts", [("what", "", "text"), *MEAN], lines, "The ten names: " + ", ".join(w.m.names[j].replace("_", "-") for j in stars) + ". Taking the best part away always lowers a result. The question is whether it is gone.")
    flips = [r["what"] for r in lines[1:] if r["mean"] * base["mean"] <= 0]
    lost = [r["what"] for r in lines[1:] if abs(base["t"]) >= 2 > abs(r["t"])]
    a.check("No month, year, name or sector carries it", not flips and not lost, "The sign and its clearness stay whatever is taken out." if not flips and not lost else f"{'The sign turns' if flips else 'It is no longer clear'} {'; '.join(q[0].lower() + q[1:] for q in (flips or lost)[:4])}.", "" if not flips and not lost else "Say what it hangs on.")
    a.chart("versions", "Every version in order", "specs", specs=[{k: v for k, v in q.items() if k != "t"} | {"yours": q is yours} for q in specs], dimensions=[{"key": k, "label": v} for k, v in dims.items()], ylabel="A month (%)")
    hand("versions", lambda: pd.DataFrame([{k: v for k, v in q.items() if k != "choices"} | q["choices"] for q in specs]))
    a.check("The sign does not depend on choices", same >= 0.95, f"{same:.0%} have the same sign.", "" if same >= 0.95 else "Even the direction is a choice. Do not claim one.")
    a.check("The usual version is not a lucky one", 0.1 <= yours["id"] / len(specs) <= 0.9, f"It ranks {yours['id'] + 1} of {len(specs)}.", "" if 0.1 <= yours["id"] / len(specs) <= 0.9 else "Report the middle one beside it.")
    a.check("Choices matter less than luck", sd < se, f"Choices spread the result by {_pct(sd)}, luck by {_pct(se)}.", "" if sd < se else "Say how the choices were made, and before looking.")
    survivors(a, w)
    a.fact("middle", "Middle version, % a month", middle)
    a.fact("same", "Same sign", same, "pct")
    a.fact("clear", "Clear of 0", clear, "pct")
    a.fact("versions", "Versions", len(specs), "n")
    a.limits.append("Versions share the same months and names, so many clear ones are not many proofs.")
    a.code = "import pandas as pd\nv = pd.read_csv('versions.csv')  # the points of the chart\nprint(v.estimate.median(), (v.estimate > 0).mean(), v.groupby('weight').estimate.mean())"
    a.sources = [WWW, "Simonsohn, U., Simmons, J. P., & Nelson, L. D. (2020). Specification curve analysis. Nature Human Behaviour, 4(11), 1208-1214.", "Menkveld, A. J., et al. (2024). Nonstandard errors. Journal of Finance, 79(3), 2339-2390."]


@study("signal_coverage", "signals", "Can I trust it", "For how many shares do I have it, and how fast does it change?", "Coverage, dispersion and persistence", SIGNAL, mistakes=("Not saying that half the names had no value in the early years.", "Missing a break in the data that shows as a jump in the spread."), words="coverage missing data autocorrelation persistence dispersion", needs_data=False)
def signal_coverage(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Counts month by month how many names, and how much of the market, have a value. Shows how wide the values spread through time, and how much of today's order is left after some months."""
    w = signal(s)
    hand("signal", lambda: pd.DataFrame(w.x, index=w.dates, columns=w.m.names).dropna(axis=1, how="all").rename_axis("month").reset_index())
    have = np.isfinite(w.x)
    count, all_ = have.sum(1), w.ok.sum(1)
    v = np.where(w.ok, np.nan_to_num(w.value), 0.0)
    value = (v * have).sum(1) / np.maximum(v.sum(1), 1e-300)
    low, mid, high = np.nanquantile(np.where(count[:, None] > 0, w.x, 0), [0.05, 0.5, 0.95], axis=1)
    place = statements.ranks(w.x)
    kept = []
    for k in (1, 3, 6, 12, 36, 60):
        if len(place) - k < 12:
            continue
        c = []
        for u, z in zip(place[:-k], place[k:], strict=True):
            ok = np.isfinite(u) & np.isfinite(z)
            if ok.sum() >= 30:
                c.append(np.corrcoef(u[ok], z[ok])[0, 1])
        if c:
            kept.append({"k": k, "left": float(np.mean(c)), "lo": float(np.quantile(c, 0.1)), "hi": float(np.quantile(c, 0.9))})
    wide = high - low
    ratio = np.log(np.maximum(wide[12:], 1e-300) / np.maximum(np.array([np.median(wide[i : i + 12]) for i in range(len(wide) - 12)]), 1e-300))
    odd = np.flatnonzero(np.abs(ratio - np.median(ratio)) > 6 * 1.4826 * np.median(np.abs(ratio - np.median(ratio)))) + 12
    share = count / np.maximum(all_, 1)
    first, last = kept[0], kept[-1]
    a.said = f"On average {count.mean():,.0f} of {all_.mean():,.0f} names a month have a value ({share.mean():.0%}), and they hold {value.mean():.0%} of the market here. The worst month has {share.min():.0%}. {first['left']:.0%} of the order is still there a month later" + (f" and {max(last['left'], 0):.0%} after {last['k']} months." if last is not first else ".")
    a.write = f"{w.name} was available for {count.mean():,.0f} firms per month on average ({share.mean():.0%} of the sample, {value.mean():.0%} of its market value), {w.dates[0]:%Y-%m} to {w.dates[-1]:%Y-%m}. Its cross-sectional rank autocorrelation was {num(first['left'])} at one month" + (f" and {num(last['left'])} at {last['k']} months." if last is not first else ".")
    years = w.dates.year.to_numpy()
    a.table("years", "By year", [("y", "Year", "text"), ("n", "Names with a value", "n"), ("share", "Of all names", "pct"), ("value", "Of the market here", "pct"), ("low", "5% are below", "d3"), ("mid", "Middle", "d3"), ("high", "5% are above", "d3")], [{"y": str(y), "n": float(count[years == y].mean()), "share": float(share[years == y].mean()), "value": float(value[years == y].mean()), "low": float(np.mean(low[years == y])), "mid": float(np.mean(mid[years == y])), "high": float(np.mean(high[years == y]))} for y in np.unique(years)], w.weights.replace("Weighted", "Market shares are", 1))
    a.table("kept", "How much of the order is left", [("k", "Months later", "n"), ("left", "Order left", "pct"), ("lo", "Low (1 in 10 months)", "pct"), ("hi", "High", "pct")], kept)
    day = [d.strftime("%Y-%m-%d") for d in w.dates]
    a.chart("covered", "Share with a value", "line", rows=[{"date": d, "n": float(p), "v": float(q)} for d, p, q in zip(day, share * 100, value * 100, strict=True)], series=[{"key": "n", "label": "Of the names"}, {"key": "v", "label": "Of the market value"}], ylabel="%")
    a.chart("spread", "How the values spread", "line", rows=[{"date": d, "m": float(p), "lo": float(q), "hi": float(r)} for d, p, q, r in zip(day, mid, low, high, strict=True)], series=[{"key": "m", "label": "Middle name"}], ylabel=w.name, band={"lo": "lo", "hi": "hi"}, marks=[{"date": day[i], "label": "Jump"} for i in odd[:5]])
    a.chart("kept", "Order left after some months", "bars", items=[{"label": f"{q['k']} months" if q["k"] > 1 else "1 month", "value": q["left"], "lo": q["lo"], "hi": q["hi"]} for q in kept], ylabel="Rank correlation", **{"as": "d2"})
    a.check("Most names have a value", share.min() >= 0.7, f"The share runs from {share.min():.0%} to {share.max():.0%}.", "" if share.min() >= 0.7 else "Say which years are thin, and start later or show both.")
    a.check("The spread of values does not jump", len(odd) == 0, "No month stands far from the year before it." if len(odd) == 0 else f"It jumps in {', '.join(w.dates[i].strftime('%Y-%m') for i in odd[:5])}.", "" if len(odd) == 0 else "Look for a change in the data or its meaning. Ranks are safer than raw values.")
    a.check("Slow enough to trade", first["left"] >= 0.5, f"{first['left']:.0%} of the order is left after a month.", "" if first["left"] >= 0.5 else "Most of it changes each month, so costs decide.", "" if first["left"] >= 0.5 else "signal_report")
    survivors(a, w)
    a.fact("names", "Names a month", float(count.mean()), "n")
    a.fact("share", "Share of names", float(share.mean()), "pct")
    a.fact("value", "Share of the market here", float(value.mean()), "pct")
    a.fact("kept", "Order left after a month", first["left"])
    a.code = "import pandas as pd\nx = pd.read_csv('signal.csv', index_col=0)  # month by name\nr = x.rank(axis=1)\nprint(x.notna().sum(axis=1).mean(), r.corrwith(r.shift(1), axis=1).mean())"
    a.sources = [HXZ, WWW]


from . import _beyond  # noqa: E402, F401  the studies of several signals, of factor models, of money and of the published ones register themselves here
