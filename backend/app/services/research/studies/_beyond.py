"""Signals, past one signal by itself: factor models against its groups, two signals against each other, how much money it holds, and what became of the published ones."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import nnls

from app.services.factor_lab.core import library, published, statements

from ._published import after_papers, better, ours_and_theirs, sharpe
from ._signals import FACTORS, LARGE, SIGNAL, Work, costs, earned, mean, returns, sides, signal, survivors, trades
from .base import Answer, Cannot, Frame, In, hand, num, p_text, study
from .signals import HXZ, MEAN, MP, NMV, _pct, _row

GRS = "Gibbons, M. R., Ross, S. A., & Shanken, J. (1989). A test of the efficiency of a given portfolio. Econometrica, 57(5), 1121-1152."
OTHERS = tuple((k, f.name) for k, f in library.ALL.items())


def grs(r: np.ndarray, x: np.ndarray) -> tuple[float, float, np.ndarray, np.ndarray]:
    """Gibbons, Ross and Shanken (1989): are all the alphas 0 together? The value, its p, the alphas and their t."""
    t, n = r.shape
    k = x.shape[1]
    c = np.column_stack([np.ones(t), x])
    b = np.linalg.lstsq(c, r, rcond=None)[0]
    e = r - c @ b
    s = e.T @ e / t
    m = x.mean(0)
    odds = m @ np.linalg.solve(np.atleast_2d(np.cov(x.T, bias=True)), m)
    f = (t - n - k) / n * float(b[0] @ np.linalg.solve(s, b[0])) / (1 + odds)
    se = np.sqrt(np.diag(s) * t / (t - k - 1) * np.linalg.inv(c.T @ c)[0, 0])
    return f, float(stats.f.sf(f, n, t - n - k)), b[0], b[0] / se


def two_pass(r: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """What each beta is paid: betas over time, then average returns on betas, with Shanken's (1992) allowance for betas being estimates. A constant comes first."""
    t = len(r)
    c = np.column_stack([np.ones(t), x])
    b = np.linalg.lstsq(c, r, rcond=None)[0]
    s = np.cov((r - c @ b).T, bias=True) * t / (t - c.shape[1])
    z = np.column_stack([np.ones(r.shape[1]), b[1:].T])
    a = np.linalg.solve(z.T @ z, z.T)
    pay, cov = a @ r.mean(0), np.atleast_2d(np.cov(x.T))
    v = a @ s @ a.T * (1 + pay[1:] @ np.linalg.solve(cov, pay[1:])) / t
    v[1:, 1:] += cov / t
    left = r.mean(0) - z @ pay
    return pay, pay / np.sqrt(np.diag(v)), float(1 - left.var() / r.mean(0).var())


@study("signal_model", "signals", "Is it new", "Do the known factor models explain these groups?", "GRS test and two-pass cross-sectional regression", SIGNAL, needs_data=False, mistakes=("Calling a rejected GRS test a win for the signal. Our list of names alone can make it reject.", "Reading a high cross-sectional R2 from a few portfolios as proof of a model."), words="CAPM Fama-French test Gibbons Ross Shanken asset pricing model joint alpha two-pass risk premium")
def signal_model(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Tests whether the CAPM and the three, five and six factor models leave nothing over in the five groups, all together. It first shows what the whole list of names earned that no model explains, because that part belongs to the names and not to the signal."""
    w = signal(s)
    g, share = sides(w)
    x, cash = w.known[FACTORS].to_numpy(), w.known["RF"].to_numpy()
    r = returns(w, g, share) - cash[:, None]
    v = np.where(np.isfinite(w.made) & (g >= 0), np.nan_to_num(w.value), 0.0)
    whole = (v * np.nan_to_num(w.made)).sum(1) / np.maximum(v.sum(1), 1e-300) - cash
    ok = np.isfinite(r).all(1) & np.isfinite(x).all(1)
    if ok.sum() < 60:
        raise Cannot(f"Only {int(ok.sum())} months have all five groups and the factors, and 60 are needed")
    r, x, whole = r[ok], x[ok], whole[ok]
    models = (("CAPM", 1), ("Three factors", 3), ("Five factors", 5), ("Five factors and momentum", 6))
    rows, alphas = [], []
    for name, k in models:
        own = mean(whole, x[:, :k])
        fa, pa, al, ta = grs(r, x[:, :k])
        fs, ps, _, _ = grs(np.diff(r, axis=1), x[:, :k])  # from each group to the next: what all share drops out
        rows.append({"model": name, "list": own["mean"], "tl": own["t"], "f": fa, "p": pa, "size": float(np.abs(al).mean() * 100), "fs": fs, "ps": ps, "gap": float((al[-1] - al[0]) * 100)})
        alphas.append((name, al * 100, ta))
    six = rows[-1]
    sectors = np.where(w.ok & (np.nan_to_num(w.value) > 0), w.value, np.nan)
    size = np.where(np.isfinite(p := statements.ranks(sectors)), np.minimum(np.nan_to_num(p) * 5, 4), -1).astype(int)
    grid = np.column_stack([returns(w, *sides(w, who=size == q, breaks="all")) for q in range(5)]) - cash[:, None]
    fine = np.isfinite(grid).all(1) & np.isfinite(w.known[FACTORS].to_numpy()).all(1)
    premia = None
    if fine.sum() >= 60:
        fac = np.column_stack([w.known[FACTORS[:3]].to_numpy()[fine], (grid[fine][:, 4::5] - grid[fine][:, 0::5]).mean(1)])
        premia = two_pass(grid[fine], fac)
    a.said = f"With no signal at all, these names earned {_pct(six['list'])} a month that six factors do not explain (t = {num(six['tl'])}). That part belongs to the list. " + (f"Between the groups, the six factors leave something by more than chance ({p_text(six['ps'])}), so the signal carries information they miss." if six["ps"] < 0.05 else f"Between the groups, the six factors leave nothing that is clear of chance ({p_text(six['ps'])}), so they explain the signal well enough.")
    a.write = f"The GRS test on five value-weighted groups sorted on {w.name.lower()} gave F(5, {len(r) - 11}) = {num(six['f'])}, {p_text(six['p'])}, under the five factors and momentum, with a mean absolute alpha of {_pct(six['size'])} per month. The value-weighted portfolio of all sample firms had an alpha of {_pct(six['list'])} (t = {num(six['tl'])}); tested on differences between adjacent groups, the statistic was F(4, {len(r) - 10}) = {num(six['fs'])}, {p_text(six['ps'])} (N = {len(r)} months)."
    a.table("models", "What each model leaves", [("model", "Model", "text"), ("list", "Whole list, left a month (%)", "d2"), ("tl", "t", "d2"), ("fs", "Between groups: F", "d2"), ("ps", "p", "p"), ("f", "All five groups: F", "d2"), ("p", "p ", "p"), ("size", "Average size left (%)", "d2"), ("gap", "Highest less lowest (%)", "d2")], rows, "The first two columns are the names with no signal. \"Between groups\" is the signal alone: what all groups share drops out. \"All five groups\" is the usual GRS test, which mixes the two. Returns are over cash.")
    a.table("alphas", "What is left in each group (% a month)", [("model", "Model", "text"), *((f"a{i}", n, "d2") for i, n in enumerate(("Lowest", "Second", "Middle", "Fourth", "Highest")))], [{"model": n, **{f"a{i}": float(q) for i, q in enumerate(al)}} for n, al, _ in alphas])
    if premia:
        pay, t, r2 = premia
        a.table("premia", "What each beta was paid", [("what", "", "text"), ("pay", "A month (%)", "d2"), ("t", "t", "d2")], [{"what": n, "pay": float(p * 100), "t": float(q)} for n, p, q in zip(("Return with all betas at 0", "Market", "Size", "Value", "This signal"), pay, t, strict=True)], f"Twenty-five groups by size and signal, over {int(fine.sum())} months, with Shanken's correction. The betas explain {max(r2, 0):.0%} of the differences in average return. In a sound model the first row is near 0 and the market is paid about what it earned, {_pct(float(w.known['Mkt-RF'].to_numpy()[fine].mean() * 100))} a month.")
        a.check("The first row of the second test is near 0", abs(t[0]) < 1.96, f"With all betas at 0 a group still earned {_pct(float(pay[0] * 100))} a month (t = {num(float(t[0]))}).", "" if abs(t[0]) < 1.96 else "Something all groups share is not in the model. With our list, survival is the first suspect.")
    a.chart("alphas", "What six factors leave in each group", "bars", items=[{"label": n, "value": q["mean"], "lo": q["lo"], "hi": q["hi"]} for n, q in zip(("Lowest", "Second", "Middle", "Fourth", "Highest", "Whole list"), [*(mean(r[:, i], x) for i in range(5)), mean(whole, x)], strict=True)], ylabel="A month (%)", **{"as": "d2"})
    a.check("The list of names is not what fails the model", abs(six["tl"]) < 2, f"The names alone leave {_pct(six['list'])} a month (t = {num(six['tl'])}).", "" if abs(six["tl"]) < 2 else "Lead with the test between groups. On our names the usual one rejects even for made-up signals, every time in 227 tries.")
    e = r - np.column_stack([np.ones(len(r)), x]) @ np.linalg.lstsq(np.column_stack([np.ones(len(r)), x]), r, rcond=None)[0]
    tails = float(stats.kurtosis(e, fisher=False).mean())
    a.check("The test's assumptions", None, f"GRS assumes what is left is a bell curve with no memory. Here the weight of its tails is {num(tails, 1)}, against 3. With {len(r)} months that matters little.")
    survivors(a, w)
    a.fact("p", "p, between groups, six factors", six["ps"], "p")
    a.fact("f", "F, between groups", six["fs"])
    a.fact("grs", "p, all groups (GRS)", six["p"], "p")
    a.fact("list", "Whole list, left a month, %", six["list"])
    hand("groups", lambda: pd.DataFrame(np.column_stack([r, x]) * 100, columns=["g1", "g2", "g3", "g4", "g5", "MktRF", "SMB", "HML", "RMW", "CMA", "Mom"]))
    a.code = """import pandas as pd, numpy as np
from scipy import stats
d = pd.read_csv("groups.csv")  # five groups over cash and six factors, by month
r, x = d[["g1", "g2", "g3", "g4", "g5"]].to_numpy(), d[["MktRF", "SMB", "HML", "RMW", "CMA", "Mom"]].to_numpy()
def grs(r, x):
    t, n, k = len(r), r.shape[1], x.shape[1]
    c = np.column_stack([np.ones(t), x]); b = np.linalg.lstsq(c, r, rcond=None)[0]; e = r - c @ b; m = x.mean(0)
    f = (t - n - k) / n * (b[0] @ np.linalg.solve(e.T @ e / t, b[0])) / (1 + m @ np.linalg.solve(np.cov(x.T, bias=True), m))
    return f, stats.f.sf(f, n, t - n - k)
print("all groups", grs(r, x), "between groups", grs(np.diff(r, axis=1), x))"""
    a.sources = [GRS, "Shanken, J. (1992). On the estimation of beta-pricing models. Review of Financial Studies, 5(1), 1-33.", "Lewellen, J., Nagel, S., & Shanken, J. (2010). A skeptical appraisal of asset pricing tests. Journal of Financial Economics, 96(2), 175-194.", "Fama, E. F., & French, K. R. (2015). A five-factor asset pricing model. Journal of Financial Economics, 116(1), 1-22."]


def _line_up(a: Work, b: Work) -> tuple[np.ndarray, np.ndarray]:
    """The rows of two signals that stand for the same day."""
    _, i, j = np.intersect1d(a.at, b.at, return_indices=True)
    return i, j


def _best(r: np.ndarray) -> np.ndarray:
    w = np.linalg.solve(np.cov(r.T) + 1e-12 * np.eye(r.shape[1]), r.mean(0))
    return w / np.abs(w).sum()


@study("signal_two", "signals", "Is it new", "I have two signals. Which one carries the other?", "Joint Fama-MacBeth slopes, double sorts and the best mix", (*SIGNAL, In("second", "Second signal", "choice", "low_vol", (*OTHERS, ("own", "My own formula"))), In("formula2", "Second formula", "text", "1 - close / delay(close, 21)", when=("second", ("own",)))), needs_data=False, mistakes=("Adding a second signal because it helped on the same months. Judge the mix on months it has not seen.",), words="double sort bivariate sort subsumes horse race combine signals")
def signal_two(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Puts two signals in one regression, sorts by each inside groups of the other, and mixes them. It shows whether one is only the other in disguise, or whether both add something."""
    if s["signal"] == s["second"] and (s["signal"] != "own" or s["formula"] == s["formula2"]):
        raise Cannot("Choose two different signals")
    w1, w2 = signal(s), signal({**s, "signal": s["second"], "formula": s["formula2"]})
    i, j = _line_up(w1, w2)
    if len(i) < 60:
        raise Cannot(f"Only {len(i)} months have both signals, and 60 are needed")
    n1, n2 = (w1.name, w2.name) if w1.name != w2.name else ("First formula", "Second formula")
    both = np.isfinite(w1.x[i]) & np.isfinite(w2.x[j]) & (np.nan_to_num(w1.value[i]) > 0) & np.isfinite(w1.made[i])
    r1, r2 = (statements.ranks(np.where(both, x, np.nan)) - 0.5 for x in (w1.x[i], w2.x[j]))
    made, size = np.nan_to_num(w1.made[i]), np.where(both, np.nan_to_num(w1.value[i]), 0.0)
    if both.sum(1).min() < 45:
        raise Cannot("In some months fewer than 45 names have both signals. Use more names or later years")
    link = np.array([np.corrcoef(u[k], v[k])[0, 1] for u, v, k in zip(r1, r2, both, strict=True)])

    def slopes(cols: list[np.ndarray]) -> np.ndarray:
        out = np.empty((len(i), len(cols)))
        for q in range(len(i)):
            k = both[q]
            c = np.column_stack([np.ones(k.sum()), *(x[q][k] for x in cols)])
            out[q] = np.linalg.lstsq(c, made[q][k], rcond=None)[0][1:]
        return out

    alone1, alone2, joint = slopes([r1])[:, 0], slopes([r2])[:, 0], slopes([r1, r2])

    def inside(x: np.ndarray, z: np.ndarray) -> np.ndarray:
        """The gap of x inside thirds of z, by size, averaged over the thirds."""
        parts = []
        for q in range(3):
            who = both & (np.minimum(np.floor((np.nan_to_num(z) + 0.5) * 3), 2) == q)
            p = statements.ranks(np.where(who, x, np.nan))
            up, down = (np.where(k, size, 0.0) for k in (p >= 2 / 3, p < 1 / 3))
            parts.append((up * made).sum(1) / np.maximum(up.sum(1), 1e-300) - (down * made).sum(1) / np.maximum(down.sum(1), 1e-300))
        return np.mean(parts, axis=0)

    in1, in2 = inside(r1, r2), inside(r2, r1)
    g1, g2 = inside(r1, np.zeros_like(r1)), inside(r2, np.zeros_like(r2))
    rows = []
    for n, al, jo, pl, so in ((n1, alone1, joint[:, 0], g1, in1), (n2, alone2, joint[:, 1], g2, in2)):
        m = [mean(q) for q in (al, jo, pl, so)]
        rows.append({"what": n, "s": m[0]["mean"], "ts": m[0]["t"], "j": m[1]["mean"], "tj": m[1]["t"], "g": m[2]["mean"], "tg": m[2]["t"], "i": m[3]["mean"], "ti": m[3]["t"]})
    stay = [abs(q["tj"]) >= 1.96 and abs(q["ti"]) >= 1.96 for q in rows]
    before = [abs(q["ts"]) >= 1.96 or abs(q["tg"]) >= 1.96 for q in rows]
    half = len(i) // 2
    pay = np.column_stack([g1, g2])
    w = _best(pay[:half])
    late = pay[half:]
    mixes = [(n1, late[:, 0]), (n2, late[:, 1]), ("Half of each", late.mean(1)), (f"The mix that was best before ({w[0]:.0%} and {w[1]:.0%})", late @ w)]
    good = max((0, 1), key=lambda q: abs(sharpe(pay[:half, q])))
    p_mix = better(late @ w, late[:, good] * np.sign(pay[:half, good].mean()))
    if stay[0] and stay[1]:
        end = "Each stays clear beside the other, so both carry something of their own."
    elif stay[0] or stay[1]:
        k, o = (n1, n2) if stay[0] else (n2, n1)
        end = f"\"{k}\" stays clear beside the other and \"{o}\" does not" + (f", though it was by itself, so \"{k}\" carries what both know." if before[stay[0] * 1] else ". It was not clear by itself either.")
    else:
        end = "Neither stays clear beside the other" + (", though one was by itself, so they share what they know." if any(before) else ", and neither was clear by itself.")
    a.said = f"The two agree at {num(float(link.mean()))} from name to name. {end}"
    a.write = f"In joint Fama-MacBeth regressions on cross-sectional ranks, the slope on {n1.lower()} was {_pct(rows[0]['j'])} (t = {num(rows[0]['tj'])}) and on {n2.lower()} {_pct(rows[1]['j'])} (t = {num(rows[1]['tj'])}), over {len(i)} months. Within terciles of the other signal the value-weighted high-minus-low returns were {_pct(rows[0]['i'])} (t = {num(rows[0]['ti'])}) and {_pct(rows[1]['i'])} (t = {num(rows[1]['ti'])})."
    a.table("two", "Each alone, and beside the other", [("what", "Signal", "text"), ("s", "Slope alone (%)", "d2"), ("ts", "t", "d2"), ("j", "Slope beside the other (%)", "d2"), ("tj", "t ", "d2"), ("g", "Top less bottom third (%)", "d2"), ("tg", " t", "d2"), ("i", "Inside thirds of the other (%)", "d2"), ("ti", " t ", "d2")], rows, "Slopes weigh all names alike and run from the lowest to the highest. Thirds are weighted by size. A signal stands by itself when both the slope and the gap inside the other's thirds stay clear.")
    a.table("mix", "On the later half of the months, which the mix had not seen", [("what", "", "text"), *MEAN, ("sharpe", "Sharpe, a year", "d2")], [_row(n, mean(q), sharpe=sharpe(q)) for n, q in mixes], f"The mix was set on {w1.dates[i[0]]:%Y-%m} to {w1.dates[i[half - 1]]:%Y-%m}. Against the better single one of those months its Sharpe ratio differs by {p_text(p_mix)}.")
    a.chart("two", "The gap alone and inside the other", "forest", rows=[{"label": n, "estimate": q["mean"], "lo": q["lo"], "hi": q["hi"]} for n, q in ((n1, mean(g1)), (f"{n1}, inside thirds of the other", mean(in1)), (n2, mean(g2)), (f"{n2}, inside thirds of the other", mean(in2)))], ref=0, xlabel="A month (%)")
    a.check("They are two signals, not one", abs(link.mean()) < 0.7, f"From name to name they agree at {num(float(link.mean()))}.", "" if abs(link.mean()) < 0.7 else "They rank names almost the same way, so a regression cannot tell them apart well.")
    a.check("At least one pays by itself", any(before), "One does." if any(before) else "Neither is clear of 0 by itself.", "" if any(before) else "There is nothing to share out between them.")
    a.check("The mix beats the better single one", mixes[3][1].mean() > 0 and p_mix < 0.05 and sharpe(late @ w) > sharpe(late[:, good] * np.sign(pay[:half, good].mean())), f"On unseen months its Sharpe ratio is {num(sharpe(late @ w))}, against {num(sharpe(late[:, good] * np.sign(pay[:half, good].mean())))}.", "Half of each is a safer choice than weights learned from the past.")
    survivors(a, w1)
    for k, q, n in ((1, rows[0], n1), (2, rows[1], n2)):
        a.fact(f"t{k}", f"t beside the other, {n}", q["tj"])
        a.fact(f"in{k}", f"Inside the other's thirds, {n}, %", q["i"])
    a.fact("link", "Agree from name to name", float(link.mean()))
    a.fact("p", f"p beside the other, {n1}", mean(joint[:, 0])["p"], "p")
    hand("panel", lambda: pd.DataFrame({"month": np.repeat(np.arange(len(i)), both.sum(1)), "made": made[both] * 100, "first": r1[both], "second": r2[both]}))
    a.code = """import pandas as pd, numpy as np, statsmodels.api as sm
d = pd.read_csv("panel.csv")  # one row a name and month: the next return in percent and both signals as places from -0.5 to 0.5
b = pd.DataFrame([np.linalg.lstsq(np.column_stack([np.ones(len(g)), g["first"], g["second"]]), g["made"], rcond=None)[0][1:] for _, g in d.groupby("month")], columns=["first", "second"])
for k in b:
    print(k, sm.OLS(b[k], np.ones(len(b))).fit(cov_type="HAC", cov_kwds={"maxlags": int(4 * (len(b) / 100) ** (2 / 9)), "use_correction": True}, use_t=True).summary().tables[1])"""
    a.sources = ["Fama, E. F., & French, K. R. (2008). Dissecting anomalies. Journal of Finance, 63(4), 1653-1678.", "Asness, C. S., Moskowitz, T. J., & Pedersen, L. H. (2013). Value and momentum everywhere. Journal of Finance, 68(3), 929-985.", "Ledoit, O., & Wolf, M. (2008). Robust performance hypothesis testing with the Sharpe ratio. Journal of Empirical Finance, 15(5), 850-859."]


SIZES = (1e6, 1e7, 5e7, 1e8, 2.5e8, 5e8, 1e9, 2.5e9, 5e9, 1e10)
KNOWN = ("small", "book", "op_profit", "slow_assets", "mom_12", "low_beta")


def _money(v: float) -> str:
    return f"${v / 1e9:g} billion" if v >= 1e9 else f"${v / 1e6:g} million"


def _net(w: Work, up: np.ndarray, down: np.ndarray, dollars: float, push: float) -> tuple[np.ndarray, float]:
    """Costs of holding so many dollars on each side: half the spread, and a push of the price that grows with the square root of the order against a day's trading. Also the part of a side's trades above a tenth of a day."""
    day, wild = np.maximum(np.nan_to_num(w.m.traded[w.at]), 1e4), w.wild
    cost, over, total = 0.0, 0.0, 0.0
    for side in (up, down):
        t = trades(w, side)
        part = t * dollars / day
        cost = cost + (t * (np.nan_to_num(w.spread) + push * wild * np.sqrt(part))).sum(1)
        over, total = over + float(t[part > 0.1].sum()), total + float(t.sum())
    return cost, over / max(total, 1e-300)


@study("signal_money", "signals", "Does it pay", "How much money could it hold, and what is left after costs?", "Capacity, generalised net alpha and short-sale limits", (*SIGNAL, In("push", "How hard an order pushes the price", "number", 1, lo=0, hi=3, step=0.1, more=True, help="1 means that buying a day's whole trading moves the price by a day's usual swing")), needs_data=False, mistakes=("Quoting a backtest with no word on how much money it could carry.", "Counting the short side as free. Names worth selling short are often dear to borrow."), words="capacity scalability transaction costs price impact market impact short interest borrow net alpha")
def signal_money(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Charges each trade its spread and a push of the price that grows with the order, for one million to ten billion dollars a side. Then asks what the signal adds, after costs, for somebody who already trades the known factors at their own costs, and how it does without the names that many have sold short."""
    w = signal(s)
    g, share = sides(w)
    up, down = np.where(g == 4, share, 0.0), np.where(g == 0, share, 0.0)
    gross = earned(w, up) - earned(w, down)
    sign = 1.0 if np.nanmean(gross) >= 0 else -1.0
    rows = []
    for d in SIZES:
        cost, over = _net(w, up, down, d, float(s["push"]))
        q = mean(sign * gross - cost)
        rows.append({"size": _money(d), "dollars": d, "cost": float(np.nanmean(cost) * 100), **{k: q[k] for k in ("mean", "lo", "hi", "t")}, "over": over})
    best = mean(sign * gross)["mean"]
    line = np.array([r["mean"] for r in rows])
    room = None
    if line[0] > 0:
        k = int(np.argmax(line <= 0)) if (line <= 0).any() else None
        room = float(np.exp(np.interp(0, [-line[k - 1], -line[k]], np.log([SIZES[k - 1], SIZES[k]])))) if k else np.inf
    half = None
    if line[0] > best / 2 > 0:
        k = int(np.argmax(line <= best / 2)) if (line <= best / 2).any() else None
        half = float(np.exp(np.interp(-best / 2, [-line[k - 1], -line[k]], np.log([SIZES[k - 1], SIZES[k]])))) if k else np.inf
    # by size of company, at a hundred million dollars a side
    parts = []
    for name, who in ((f"The {LARGE} largest", w.large), ("The others", w.ok & ~w.large)):
        h, sh = sides(w, who=who)
        u, v = np.where(h == 4, sh, 0.0), np.where(h == 0, sh, 0.0)
        cost, over = _net(w, u, v, 1e8, float(s["push"]))
        r = sign * (earned(w, u) - earned(w, v))
        parts.append(_row(name, mean(r - cost), before=mean(r)["mean"], over=over))
    # what it adds to somebody who trades the known factors, everything after its own cost
    book, names = {}, []
    for k in KNOWN:
        if k == s["signal"]:
            continue
        try:
            z = signal({**s, "signal": k})
        except Cannot:
            continue
        h, sh = sides(z)
        u, v = np.where(h == 4, sh, 0.0), np.where(h == 0, sh, 0.0)
        book[k] = pd.DataFrame({"r": earned(z, u) - earned(z, v), "c": costs(z, u, v)[0]}, z.dates)
        names.append(library.ALL[k].name)
    mine = pd.DataFrame({"r": gross, "c": costs(w, up, down)[0]}, w.dates)
    t = pd.concat({**book, "own": mine}, axis=1).dropna()
    market = pd.Series(w.known["Mkt-RF"].to_numpy(), w.dates).reindex(t.index)
    t, market = t[market.notna()], market.dropna()
    adds = None
    if book and len(t) >= 60:
        ways = lambda ks: np.column_stack([market, *(sg * t[k, "r"] - t[k, "c"] for k in ks for sg in (1, -1))])  # noqa: E731  each can be held either way round, and pays both ways
        old, new = ways(book), ways([*book, "own"])
        w0, w1 = (nnls(m, np.ones(len(m)))[0] for m in (old, new))  # the mix with the best Sharpe ratio, nothing below 0
        own = float(w1[-2:].sum())
        if own > 1e-9:
            adds = mean(new @ w1 / own, (old @ w0)[:, None]) | {"side": "as it is" if w1[-2] > w1[-1] else "turned round"}
    # without names that are dear to borrow: many sold short is the free sign of it
    dear = _dear(w)
    fresh = dear is not None and dear.any(1).sum() >= 12
    borrow = []
    if fresh:
        when = dear.any(1)
        for name, who in (("All names", w.ok), ("Without the fifth most sold short", w.ok & ~dear)):
            h, sh = sides(w, who=who)
            r = np.where(when, earned(w, np.where(h == 4, sh, 0.0)) - earned(w, np.where(h == 0, sh, 0.0)), np.nan)
            q = mean(r) if when.sum() >= 24 else {"mean": float(np.nanmean(r) * 100), "lo": np.nan, "hi": np.nan, "t": np.nan, "p": np.nan, "n": int(when.sum())}
            borrow.append(_row(name, q))
    small = rows[0]
    turned = "" if sign > 0 else " It is held turned round here, since the bottom fifth earned more."
    if room is None:
        a.said = f"Even with one million dollars a side it earns {_pct(small['mean'])} a month after costs, so there is no amount it could hold.{turned}"
    else:
        a.said = f"Before costs it earns {_pct(best)} a month. " + ("Even ten billion dollars a side leave something" if np.isinf(room) else f"Costs eat all of it at about {_money(round(room / 10 ** np.floor(np.log10(room))) * 10 ** np.floor(np.log10(room)))} a side") + (f", and {'more than ten billion' if np.isinf(half) else 'about ' + _money(round(half / 10 ** np.floor(np.log10(half))) * 10 ** np.floor(np.log10(half)))} eats half." if half else ".") + f" With one million a side t is {num(small['t'])}." + turned
    a.write = f"Net of effective spreads and square-root price impact, the high-minus-low return on {w.name.lower()} was {_pct(small['mean'])} per month (t = {num(small['t'])}) at $1 million per side and {_pct(rows[6]['mean'])} (t = {num(rows[6]['t'])}) at $1 billion" + (f". Its generalised net alpha (Novy-Marx & Velikov, 2016) relative to the market and {len(names)} known signals was {_pct(adds['mean'])}, t = {num(adds['t'])}." if adds else ". It entered no optimal net-of-cost portfolio with the known signals with a positive weight." if book else ".")
    a.table("sizes", "What is left by the money held on each side", [("size", "Each side", "text"), ("cost", "Costs a month (%)", "d2"), ("mean", "Left a month (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2"), ("over", "Trades above a tenth of a day", "pct")], rows, f"Each trade pays half the spread of its name, and pushes the price by {num(float(s['push']), 1)} times a day's usual swing times the root of its share of a day's trading. Real costs can be lower for patient traders. {w.weights}")
    a.table("parts", "With $100 million a side, by size of company", [("what", "", "text"), ("before", "Before costs (%)", "d2"), ("mean", "Left a month (%)", "d2"), ("t", "t", "d2"), ("over", "Trades above a tenth of a day", "pct")], parts)
    if book:
        a.table("adds", "What it adds after costs to the known ones", [("what", "", "text"), *MEAN], [_row("Left beside the best mix of the known ones", adds)] if adds else [_row("The best mix gives it nothing", {k: None for k in ("mean", "lo", "hi", "t", "p")} | {"n": len(t)})], "The known ones: the market, " + ", ".join(n[0].lower() + n[1:] for n in names) + ". All are built on the same names and pay their own spreads, and the best mix is worked out after those costs, with and without this signal." + (f" It enters {adds['side']}." if adds else ""))
        a.check("It adds something after costs to the known ones", bool(adds and adds["t"] >= 1.96), f"{_pct(adds['mean'])} a month is left (t = {num(adds['t'])})." if adds else "The best mix after costs leaves it out.", "" if adds and adds["t"] >= 1.96 else "Someone who holds the known ones gains nothing clear by trading it too.")
    if fresh:
        a.table("borrow", f"Without names dear to borrow, {w.dates[np.argmax(dear.any(1))]:%Y-%m} on", [("what", "", "text"), *MEAN], borrow, f"Dear to borrow is read from how many shares are sold short: the fifth with the highest share of the company sold short, as published by then. The file begins in late 2023, so there are {borrow[0]['n']} months, enough for a first look only.")
        gone = borrow[0]["mean"] * borrow[1]["mean"] <= 0 or abs(borrow[1]["mean"]) < 0.5 * abs(borrow[0]["mean"])
        a.check("It does not live in names dear to borrow", None, f"Without them the gap goes from {_pct(borrow[0]['mean'])} to {_pct(borrow[1]['mean'])} a month." + (" Much of it goes with them." if gone else ""), "Say that borrowing costs are not in these numbers.")
    else:
        a.check("It does not live in names dear to borrow", None, "The file of short sales does not cover these months, so this could not be looked at.")
    a.chart("sizes", "What is left by the money held", "path", series=[{"label": "After costs", "points": [{"x": round(float(np.log10(r["dollars"])), 2), "y": r["mean"], "lo": r["lo"], "hi": r["hi"]} for r in rows]}], xlabel="Dollars a side, as a power of ten (6 is a million, 9 a billion)", ylabel="Left a month (%)", ribbon=True)
    a.check("It pays with a little money", small["t"] >= 2, f"With one million dollars a side t is {num(small['t'])}.", "" if small["t"] >= 2 else "How much it can hold does not matter then.", "" if small["t"] >= 2 else "signal_report")
    a.check("The costs are a guess", None, "Spreads come from daily highs and lows, and the push is a rule of thumb. Try 0.5 and 2 and see whether the answer changes.")
    survivors(a, w)
    a.fact("net", "Left with $1 million, % a month", small["mean"])
    a.fact("t", "t", small["t"])
    a.fact("room", "Dollars a side at which nothing is left", room if room and np.isfinite(room) else None, "n")
    a.fact("adds", "Added to the known ones, % a month", adds["mean"] if adds else None)
    a.fact("t_adds", "t of that", adds["t"] if adds else None)
    low = _net(w, up, down, SIZES[0], float(s["push"]))[0]
    hand("net", lambda: pd.DataFrame({"month": w.dates.strftime("%Y-%m"), "gap": sign * gross * 100, "cost": low * 100}).dropna())
    a.code = """import pandas as pd, statsmodels.api as sm
m = pd.read_csv("net.csv")  # the gap and its costs with one million dollars a side, in percent
print(sm.OLS(m.gap - m.cost, [1] * len(m)).fit(cov_type="HAC", cov_kwds={"maxlags": int(4 * (len(m) / 100) ** (2 / 9)), "use_correction": True}, use_t=True).summary())"""
    a.sources = [NMV, "Frazzini, A., Israel, R., & Moskowitz, T. J. (2018). Trading costs. Working paper.", "Bouchaud, J.-P., Bonart, J., Donier, J., & Gould, M. (2018). Trades, quotes and prices. Cambridge University Press.", "Muravyev, D., Pearson, N. D., & Pollet, J. M. (2025). Anomalies and their short-sale costs. Journal of Finance."]


def _dear(w: Work) -> np.ndarray | None:
    """The fifth of the names with the largest part of the company sold short, by what was published before each date."""
    from app.services.factor_lab.core.market import FILES

    path = FILES / "shorts.parquet"
    if not path.exists():
        return None
    t = pd.read_parquet(path, columns=["ticker", "known", "shares_short", "days_to_cover"])
    t = t[t["ticker"].isin(w.m.at)]
    wide = t.pivot_table(index="known", columns="ticker", values="shares_short", aggfunc="last").reindex(columns=list(w.m.names)).sort_index()
    days = w.m.dates[w.at]
    k = np.searchsorted(wide.index.to_numpy(), days.to_numpy(), side="right") - 1
    fresh = (k >= 0) & ((days - wide.index[np.maximum(k, 0)]).days <= 45)
    out = np.zeros(w.ok.shape, bool)
    if not fresh.any():
        return out
    short = wide.to_numpy()[np.maximum(k, 0)]
    try:
        count = statements.Statements(w.m, w.at)("shares")
    except ValueError:
        count = np.asarray(w.m.traded[w.at]) / np.asarray(w.m.close[w.at])  # without share counts, against what is traded in a day
    place = statements.ranks(np.where(w.ok & fresh[:, None], short / count, np.nan))
    return np.nan_to_num(place) >= 0.8


@study("signal_shelf", "signals", "Is it new", "What became of published signals after their papers came out?", "Post-publication returns of the published factors", (In("kind", "Kind", "choice", "all", (("all", "All kinds"), *((k.lower(), k) for k in ("Momentum", "Value", "Size", "Low risk", "Quality", "Profitability", "Profit growth", "Investment", "Accruals", "Reversal", "Seasonality", "Leverage", "Debt issuance")))), In("find", "Name or paper holds", "text", optional=True)), needs_data=False, mistakes=("Expecting a printed return after the paper is out.", "Testing a published signal on the years its own paper used and calling it a second look."), words="replication McLean Pontiff anomaly decay factor zoo published predictors list papers")
def signal_shelf(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Lists the published signals on this computer with their paper, the years it used, what they earned then and what they have earned since. It gives the average drop, by kind and by how strong they looked, which is what to expect of a new one."""
    if published.table("jkp_usa") is None:
        raise Cannot("The published factors are not on this computer. Run scripts/factor_files.py to download them")
    t = after_papers()
    if s["kind"] != "all":
        t = t[t["theme"].str.lower() == s["kind"]]
    if s["find"]:
        word = s["find"].strip().lower()
        t = t[t["what"].str.lower().str.contains(word, regex=False) | t["paper"].str.lower().str.contains(word, regex=False)]
    if t.empty:
        raise Cannot("No published signal fits. Leave the search empty to see all")
    full = t.dropna(subset=["then", "since"])
    if full.empty:
        raise Cannot("None of these has both its paper's years and years after it in the file")
    r = published.table("jkp_usa")[full["key"].tolist()]
    year = r.index.year.to_numpy()[:, None]
    late = year > full["year"].to_numpy()
    gap_ = (year > full["last"].to_numpy()) & ~late
    use = (year >= full["first"].to_numpy()) & r.notna().to_numpy()
    y = np.where(use, r.to_numpy(), np.nan) * 100
    # each factor against its own average in the paper's years, months as groups because all move together (McLean and Pontiff 2016)
    d1, d2 = np.where(use, gap_, np.nan).astype(float), np.where(use, late, np.nan).astype(float)
    y_, a_, b_ = (v - np.nanmean(v, axis=0) for v in (y, d1, d2))
    keep = use.ravel()
    z, q = np.column_stack([a_.ravel()[keep], b_.ravel()[keep]]), y_.ravel()[keep]
    live = z.std(0) > 0
    z = z[:, live]
    inv = np.linalg.inv(z.T @ z)
    beta = inv @ (z.T @ q)
    month = np.broadcast_to(np.arange(len(r))[:, None], use.shape).ravel()[keep]
    pull = np.stack([np.bincount(month, c * (q - z @ beta), len(r)) for c in z.T], axis=1)
    g = len(np.unique(month))
    se = np.sqrt(np.diag(inv @ (pull.T @ pull) @ inv) * g / (g - 1))
    drop, t_drop = float(beta[-1]), float(beta[-1] / se[-1])
    p = float(2 * stats.t.sf(abs(t_drop), g - 1))
    then, since = float(full["then"].mean()), float(full["since"].mean())
    share = -drop / then if then > 0 else None
    alive = int((full["t2"] >= 1.96).sum())
    a.said = f"{'The' if len(full) > 1 else 'This'} {f'{len(full)} published signals' if len(full) > 1 else 'published signal'} earned {_pct(then)} a month in {'their papers' if len(full) > 1 else 'its paper'}'{'' if len(full) > 1 else 's'} years and {_pct(since)} since publication. " + (f"The drop is {_pct(abs(drop))} a month" + (f", {share:.0%} of what they earned then" if share and 0 < share < 1.5 else "") + (", by more than chance." if p < 0.05 else ", which could be chance.") if drop < 0 else "They did not drop.") + f" {alive} of {len(full)} have a t above 1.96 since."
    a.write = f"Across {len(full)} published predictors (Global Factor Data), average monthly returns fell from {_pct(then)} in the original samples to {_pct(since)} after publication. In a regression with predictor fixed effects and standard errors clustered by month the post-publication change was {_pct(drop)}, t({g - 1}) = {num(t_drop)}, {p_text(p)}."
    rows = full.sort_values("t", ascending=False)
    a.table("shelf", "Published signals, the strongest in their papers first", [("what", "Signal", "text"), ("theme", "Kind", "text"), ("paper", "Paper", "text"), ("years", "Its years", "text"), ("then", "Then (% a month)", "d2"), ("t", "t then", "d2"), ("since", "Since publication (%)", "d2"), ("t2", "t since", "d2")], [{**{k: getattr(q, k) for k in ("what", "theme", "paper", "then", "t", "since", "t2")}, "years": f"{q.first}-{q.last}"} for q in rows.itertuples()], "Then and since are both worked out from the same series, not copied from the papers. The t printed in each paper is not in the files on this computer.")
    if s["kind"] == "all" and len(full) > 30:
        kinds = full.groupby("theme").agg(n=("key", "size"), then=("then", "mean"), since=("since", "mean")).sort_values("since", ascending=False).reset_index()
        a.table("kinds", "By kind", [("theme", "Kind", "text"), ("n", "Signals", "n"), ("then", "Then (%)", "d2"), ("since", "Since (%)", "d2")], kinds.to_dict("records"))
        cut = pd.cut(full["t"], [-np.inf, 2, 3, np.inf], labels=["Below 2", "2 to 3", "Above 3"])
        strong = full.groupby(cut, observed=True).agg(n=("key", "size"), then=("then", "mean"), since=("since", "mean")).reset_index()
        a.table("strong", "By how strong it looked in its paper's years", [("t", "t then", "text"), ("n", "Signals", "n"), ("then", "Then (%)", "d2"), ("since", "Since (%)", "d2")], [{**q, "t": str(q["t"])} for q in strong.to_dict("records")], "What a new signal should expect is the last column of its row, not the one before.")
        mates = ours_and_theirs()
        a.table("ours", "The ones we build ourselves, against the published version over the same months", [("what", "Signal", "text"), ("paper", "Paper", "text"), ("link", "Move together", "d2"), ("ours", "Ours (% a month)", "d2"), ("t", "t", "d2"), ("theirs", "Theirs (%)", "d2"), ("t2", "t ", "d2"), ("verdict", "Verdict", "text")], [{k: q[k] for k in ("what", "paper", "link", "ours", "t", "theirs", "t2", "verdict")} for q in mates], "Partly is a link of 0.5 to 0.8. Where a signal moves alike but pays differently, the names are the reason: ours hold about 1,500 names that still trade, all alike, so signals that avoid failing firms look worse here than they are. Theirs hold every US share.")
    a.chart("shelf", "Then and since", "xy", points=[{"x": q.then, "y": q.since, "label": q.what, "group": q.theme} for q in full.itertuples()], xlabel="In its paper's years (% a month)", ylabel="Since publication (% a month)", lines=[{"label": "No change", "points": [{"x": float(v), "y": float(v)} for v in (min(full["then"].min(), 0), full["then"].max())], "dash": True}])
    a.check("The drop is more than chance", p < 0.05, f"{p_text(p)}, with all signals of a month counted as one.")
    a.check("These are all that were published", False, f"The file holds {len(published.details())} factors that could be rebuilt from public data. Failed ideas never made it into a paper.", "So even the first column is the best of many tries.")
    a.fact("then", "In the papers' years, % a month", then)
    a.fact("since", "Since publication, % a month", since)
    a.fact("drop", "Change, % a month", drop)
    a.fact("p", "p of the change", p, "p")
    a.fact("n", "Signals", len(full), "n")
    a.limits = ["Before costs. Costs have fallen over the years, and so has much of what they hid.", "A drop can come from the paper being luck, from people trading on it, or from cheaper trading. This cannot tell which."]
    hand("shelf_months", lambda: pd.DataFrame({"month": month, "signal": np.broadcast_to(np.arange(use.shape[1]), use.shape).ravel()[keep], "r": y.ravel()[keep], "between": d1.ravel()[keep], "after": d2.ravel()[keep]}))
    a.code = """import pandas as pd, pyfixest as pf
d = pd.read_csv("shelf_months.csv")  # one row a signal and month, in percent
print(pf.feols("r ~ between + after | signal", d, vcov={"CRV1": "month"}).tidy())"""
    a.sources = [MP, HXZ, "Jensen, T. I., Kelly, B., & Pedersen, L. H. (2023). Is there a replication crisis in finance? Journal of Finance, 78(5), 2465-2518.", "Chen, A. Y., & Zimmermann, T. (2022). Open source cross-sectional asset pricing. Critical Finance Review, 11(2), 207-264."]
