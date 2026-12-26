"""Time series studies of several series: moving together for good, response to a shock, who leads whom."""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import adfuller, coint
from threadpoolctl import threadpool_limits

from ._did import whole_path
from ._series import MANY, MINE, PAIR, draw, hac, many, pair, steps, usual_lags
from .base import Answer, Cannot, Frame, In, num, p_text, study
from .causal import fig


def _wander_p(v: np.ndarray) -> float:
    return float(adfuller(v, autolag="AIC")[1])


def _bounds(d: np.ndarray, lag: int, trend: bool) -> float:
    """Pesaran, Shin and Smith (2001): F of the lagged levels in a line for the change of the first series, with a free constant."""
    n, k = d.shape
    dd = np.diff(d, axis=0)
    y = dd[lag:, 0]
    c = np.column_stack([np.ones(len(y)), *([np.arange(len(y))] if trend else []), dd[lag:, 1:], *(dd[lag - j : n - 1 - j] for j in range(1, lag + 1))])
    full = np.column_stack([c, d[lag:-1]])
    e0, e1 = (y - m @ np.linalg.solve(m.T @ m, m.T @ y) for m in (c, full))
    return float((e0 @ e0 - e1 @ e1) / k / (e1 @ e1 / (len(y) - full.shape[1])))


def _traces(d: np.ndarray, lag: int, trend: bool) -> np.ndarray:
    """Johansen's trace statistics, for more than 0, 1, ... ties."""
    dd = np.diff(d, axis=0)
    n = len(dd) - lag
    c = np.column_stack([np.ones(n), *([np.arange(n)] if trend else []), *(dd[lag - j : len(dd) - j] for j in range(1, lag + 1))])
    a, b = (m - c @ np.linalg.solve(c.T @ c, c.T @ m) for m in (dd[lag:], d[lag:-1]))
    root = np.linalg.inv(np.linalg.cholesky(b.T @ b))
    m = root @ (b.T @ a)
    return -n * np.cumsum(np.log(1 - np.linalg.eigvalsh(m @ np.linalg.solve(a.T @ a, m.T))))[::-1]


@study("ts_together", "timeseries", "Several series", "Do these move together for good?", "Cointegration: Engle-Granger, Johansen, bounds test and error correction", (*MANY, In("trend", "They drift apart steadily", "flag", False, more=True, help="Then a straight drift between them is allowed")), needs_data=False, mistakes=("Taking a high correlation of two rising lines as a bond. Any two rising lines have one.", "Testing series that do not wander. Then an ordinary regression does.", "Trying hundreds of pairs and keeping the ones that pass."), words="cointegration pairs trading VECM ARDL error correction long-run relationship spread half-life")
def ts_together(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Asks whether series that each wander are tied to each other, so that the gap between them closes again. If so it shows which one does the closing and how fast. The first series is the one explained by the others."""
    z = many(f, s, "price", 60, 5)
    names, d = list(z.d.columns), z.d.to_numpy(float)
    n, k = d.shape
    if np.linalg.matrix_rank(d - d.mean(0)) < k:
        raise Cannot("One of the series can be worked out from the others exactly")
    y, x = d[:, 0], d[:, 1:]
    with warnings.catch_warnings(), threadpool_limits(1):  # many small problems: one thread each is far faster
        warnings.simplefilter("ignore")
        level = [_wander_p(v) for v in d.T]
        change = [_wander_p(np.diff(v)) for v in d.T]
        eg = coint(y, x, trend="ct" if s["trend"] else "c", autolag="AIC")
        lag = max(1, VAR(d).select_order(min(12, n // (6 * k))).bic - 1)
        # both statistics against series of the same length that wander freely: the printed tables assume a steady drift, or count one series too many, and cry wolf 11 to 12 times in 100
        jo = _traces(d, lag, s["trend"])
        stat = _bounds(d, lag, s["trend"])
        rng = np.random.default_rng(1)
        walks = np.cumsum(rng.normal(size=(499, n, k)), axis=1)
        free = [np.array([_traces(w[:, r:], lag, s["trend"])[0] for w in walks]) for r in range(k)]
        alone = np.array([_bounds(w, lag, s["trend"]) for w in walks])
    jp = [float((1 + (v >= q).sum()) / 500) for v, q in zip(free, jo, strict=True)]
    rank = next((r for r, q in enumerate(jp) if q >= 0.05), k)
    p_b = float((1 + (alone >= stat).sum()) / 500)
    c = np.column_stack([np.ones(n), x] + ([np.arange(n)] if s["trend"] else []))
    b = np.linalg.lstsq(c, y, rcond=None)[0]
    gap = y - c @ b
    # dynamic least squares: the same line with leads and lags of the changes, whose errors can be read (Stock and Watson 1993)
    q = max(1, int(n ** (1 / 3)) // 2)
    dx = np.diff(x, axis=0)
    rows = np.arange(q, n - 1 - q)
    more = np.column_stack([dx[rows + j] for j in range(-q, q + 1)])
    db, dv, _ = hac(y[rows + 1], np.column_stack([c[rows + 1, 1:], more]), usual_lags(n) + q)
    half = 1.96 * np.diag(dv) ** 0.5
    speed = []
    for i in range(k):
        past = np.column_stack([np.diff(d, axis=0)[lag - 1 - j : n - 2 - j] for j in range(lag)])
        eb, ev, _ = hac(np.diff(d[:, i])[lag:], np.column_stack([gap[lag : n - 1], past]), 0)
        speed.append({"name": names[i], "a": eb[1], "t": eb[1] / ev[1, 1] ** 0.5, "p": float(2 * stats.norm.sf(abs(eb[1] / ev[1, 1] ** 0.5)))})
    keep = float(np.corrcoef(gap[1:], gap[:-1])[0, 1])
    life = np.log(0.5) / np.log(keep) if 0 < keep < 1 else np.nan
    p_eg = float(eg[1])
    tied, full = p_eg < 0.05, rank > 0
    yes = int(tied) + int(full) + int(p_b < 0.05)
    verdict = "tied" if yes == 3 else "loose" if yes == 0 else "mixed"
    closer = [r for r in speed if r["p"] < 0.05 and (r["a"] < 0) == (r["name"] == names[0])]
    a.said = {"tied": f"{names[0]} and {', '.join(names[1:])} move together for good, by all three tests. Half of a gap between them is gone after {steps(max(1, round(life)), z.every)}" + (f", and it is {' and '.join(r['name'] for r in closer)} that closes it." if closer else "."),
              "loose": f"Nothing shows that {names[0]} and {', '.join(names[1:])} move together for good. None of the three tests says so, however alike the lines look.",
              "mixed": f"The tests do not agree: {yes} of 3 say that {names[0]} and {', '.join(names[1:])} move together for good. Treat it as not shown."}[verdict]
    a.write = f"The Engle-Granger test {'rejected' if tied else 'did not reject'} no cointegration, t = {num(float(eg[0]))}, {p_text(p_eg)}. Johansen's trace test at the 5% level indicated {rank} cointegrating relation{'s' if rank != 1 else ''} among {k} series ({lag} lag{'s' if lag > 1 else ''} in differences)" + f"; the bounds test gave F = {num(stat)}, {p_text(p_b)} (p-values of both simulated, N = {n})."
    a.table("tests", "Are they tied?", [("test", "Test", "text"), ("stat", "Value", "d2"), ("p", "p", "p"), ("bar", "5% bar", "d2"), ("says", "It says", "text")], [
        {"test": "Engle-Granger", "stat": eg[0], "p": p_eg, "bar": eg[2][1], "says": "Tied" if tied else "Not shown"},
        *({"test": f"Johansen trace, more than {r} tie{'s' if r != 1 else ''}?", "stat": jo[r], "p": jp[r], "bar": np.quantile(free[r], 0.95), "says": "Yes" if r < rank else "Not shown"} for r in range(k)),
        {"test": "Bounds test", "stat": stat, "p": p_b, "bar": np.quantile(alone, 0.95), "says": "Tied" if p_b < 0.05 else "Not shown"}], "p for Johansen and the bounds test comes from 499 sets of series of this length that wander freely, so it cannot be below .002.")
    a.table("line", f"What goes with one more of each, in {names[0]}", [("name", "", "text"), ("b", "Slope", "d3"), ("dols", "Slope with its range", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3")], [{"name": m, "b": b[i + 1], "dols": db[i + 1], "lo": db[i + 1] - half[i + 1], "hi": db[i + 1] + half[i + 1]} for i, m in enumerate(names[1:])], "The range means something only if they are tied. It comes from dynamic least squares.")
    a.table("speed", "Who closes the gap", [("name", "Series", "text"), ("a", f"Share of the gap it moves in a {z.every}", "d3"), ("t", "t", "d2"), ("p", "p", "p")], speed, f"For {names[0]} a number below 0 closes the gap, for the others usually one above 0.")
    draw(a, "gap", f"The gap: {names[0]} less what the others say", z, {"Gap": gap}, names[0])
    draw(a, "series", "The series, each from 0 and in its own spread", z, {m: (v - v[0]) / v.std() for m, v in zip(names, d.T, strict=True)}, "Spreads")
    still = [m for m, p in zip(names, level, strict=True) if p < 0.05]
    a.check("Each series wanders on its own", not still, "They do, as far as can be told." if not still else f"{', '.join(still)} returns to an average by itself.", "" if not still else "Then being tied means little. The bounds test allows for a mix, the other two do not.", "" if not still else "ts_kind")
    twice = [m for m, p in zip(names, change, strict=True) if p > 0.05]
    a.check("Their changes do not wander", not twice, "They do not." if not twice else f"The changes of {', '.join(twice)} may.", "" if not twice else "Work with their changes.")
    m = n // 2
    old, new = (np.linalg.lstsq(c[p], y[p], rcond=None)[0][1] for p in (slice(0, m), slice(m, n)))
    steady = np.sign(old) == np.sign(new) and 0.5 < abs(new / old) < 2
    a.check("The tie is the same in both halves", steady, f"The slope on {names[1]} is {fig(float(old))} in the first half and {fig(float(new))} in the second.", "" if steady else "The tie changed. Look for a break.", "" if steady else "ts_breaks")
    a.fact("p", "p, Engle-Granger", p_eg, "p")
    a.fact("rank", "Ties by Johansen", rank, "n")
    a.fact("life", f"{z.every.capitalize()}s until half the gap is gone", float(life), "d1")
    a.fact("slope", f"Slope on {names[1]}", float(b[1]), "d3")
    a.limits = ["A tie in the past can end. Many do as soon as they are traded on.", "Being tied does not say which one causes the other."] + (["Prices are in logs, with dividends."] if s["source"] == "ours" else [])
    cols = s["cols"] if s["source"] == "mine" else names
    a.code = f"""import pandas as pd
from statsmodels.tsa.stattools import coint
from statsmodels.tsa.vector_ar.vecm import coint_johansen
d = pd.read_csv("data.csv")[{cols!r}].dropna().to_numpy(float)
print(coint(d[:, 0], d[:, 1:], trend="{'ct' if s['trend'] else 'c'}", autolag="AIC"))
print(coint_johansen(d, {int(s['trend'])}, {lag}).lr1)"""
    a.sources = ["Engle, R. F., & Granger, C. W. J. (1987). Co-integration and error correction: Representation, estimation, and testing. Econometrica, 55(2), 251-276.", "Johansen, S. (1991). Estimation and hypothesis testing of cointegration vectors in Gaussian vector autoregressive models. Econometrica, 59(6), 1551-1580.", "Pesaran, M. H., Shin, Y., & Smith, R. J. (2001). Bounds testing approaches to the analysis of level relationships. Journal of Applied Econometrics, 16(3), 289-326."]


@study("ts_shock", "timeseries", "Several series", "What does Y do in the months after a jump in X?", "Impulse responses: local projections and a vector autoregression", (*PAIR, In("far", "How many rows ahead", "number", 12, lo=2, hi=60, step=1), In("also", "Holding constant", "columns", optional=True, when=MINE, more=True), In("order", "Can X move Y at once", "choice", "yes", (("yes", "Yes, X comes first"), ("no", "No, Y answers from the next row on"))), In("sum", "Add the answers up", "flag", False, help="For changes or returns: shows the effect on the level")), needs_data=False, mistakes=("Calling any jump in X a shock. Part of it was expected or caused by Y.", "Reading each point on its own when the question is about the whole path."), words="impulse response function IRF Jorda local projection VAR monetary policy shock")
def ts_shock(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Follows Y for some rows after X jumps by more than its own past and that of Y would suggest. It does so in two ways, one regression for each distance and one model run forward, with bands that hold for the whole path."""
    z, ny, nx, y, x = pair(f, s, 80)
    also = []
    for c in s.get("also") or []:
        v = pd.Series(f.number(c).to_numpy(), index=pd.Index(pd.to_datetime(f.df[s["date"]], errors="coerce") if z.every != "row" else pd.to_numeric(f.df[s["date"]], errors="coerce")))
        v = v[~v.index.duplicated()].reindex(z.d.index)
        if v.isna().any():
            raise Cannot(f"{f.label(c)} has no value on some of the dates")
        also.append(v.to_numpy(float))
    n, far = len(y), int(s["far"])
    per = min(12, max(1, n // 25))
    both = np.column_stack([y, x, *also])
    if np.linalg.matrix_rank(both - both.mean(0)) < both.shape[1]:
        raise Cannot("Two of the series say the same thing")
    if n < 4 * far + 40:
        raise Cannot(f"{n} rows are too few to look {steps(far, z.every)} ahead. Look less far")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        p = max(1, int(VAR(both).select_order(per).aic))
    p1 = p + 1  # one lag more than needed keeps the errors right even when the series wander (Montiel Olea and Plagborg-Moller 2021)
    T = n - p1
    past = np.column_stack([np.ones(T)] + [both[p1 - j : n - j] for j in range(1, p1 + 1)])
    if s["order"] == "no":
        past = np.column_stack([past, y[p1:]])
    now = x[p1:]
    jump = now - past @ np.linalg.lstsq(past, now, rcond=None)[0]
    size = float(np.sqrt((jump @ jump) / (T - past.shape[1])))
    est, psi = [], np.zeros((far + 1, T))
    for h in range(far + 1):
        m = T - h
        t = np.arange(p1, p1 + m)
        target = np.sum([y[t + j] for j in range(h + 1)], axis=0) if s["sum"] else y[t + h]
        w = past[:m]
        q = now[:m] - w @ np.linalg.lstsq(w, now[:m], rcond=None)[0]
        b = (q @ target) / (q @ q)
        left = target - w @ np.linalg.lstsq(w, target, rcond=None)[0] - b * q
        est.append(b * size)
        pull = np.einsum("ij,jk,ik->i", w, np.linalg.pinv(w.T @ w), w) + q**2 / (q @ q)
        psi[h, :m] = q * left / (1 - pull) / (q @ q) * size  # HC3
    est = np.array(est)
    se = np.sqrt((psi**2).sum(1))
    dead = se < 1e-10 * (np.abs(y).max() + 1)  # with "no", the answer on the day itself is 0 by assumption
    live = np.flatnonzero(~dead)
    wide = whole_path(psi[live]) * stats.t.ppf(0.975, T - far - past.shape[1]) / 1.96
    lo, hi = est - wide * se, est + wide * se
    # the model run forward, with the order said by the reader
    order = [1, 0, *range(2, both.shape[1])] if s["order"] == "yes" else [0, 1, *range(2, both.shape[1])]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = VAR(both[:, order]).fit(p)
        ir = fit.irf(far)
        path = (ir.orth_cum_effects if s["sum"] else ir.orth_irfs)[:, order.index(0), order.index(1)]
    top = int(live[np.argmax(np.abs(est[live]))])
    out = np.flatnonzero(((lo > 0) | (hi < 0)) & ~dead)
    p_all = float(np.mean(_largest(psi[live]) >= np.max(np.abs(est[live] / se[live]))))
    if len(out):
        a.said = f"After a usual jump in {nx} ({fig(size)}), {ny} {'has added' if s['sum'] else 'is'} {fig(est[top])} {'by then' if s['sum'] else 'away from where it would have been'}, at its furthest after {steps(top, z.every)}, likely between {fig(lo[top])} and {fig(hi[top])}. The answer is clear at {len(out)} of {len(live)} distances, with a band that holds for all of them at once."
    else:
        a.said = f"After a usual jump in {nx} ({fig(size)}), {ny} does nothing that stands out from chance in the next {steps(far, z.every)}. The largest answer is {fig(est[top])} after {steps(top, z.every)}, but the band for the whole path holds 0 everywhere."
    a.write = f"Responses of {ny} to a one-standard-deviation innovation in {nx} were estimated by lag-augmented local projections ({p1} lags, heteroskedasticity-robust errors). The peak{' cumulative' if s['sum'] else ''} response was {fig(est[top])} at horizon {top}, 95% simultaneous band [{fig(lo[top])}, {fig(hi[top])}]; joint sup-t {p_text(max(p_all, 1 / 5000))}, N = {T}."
    a.table("path", f"{ny} after a usual jump in {nx}", [("h", f"{z.every.capitalize()}s after", "n"), ("est", "Answer", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("se", "Error", "d3"), ("var", "By the one model", "d3")], [{"h": h, "est": est[h], "lo": lo[h], "hi": hi[h], "se": se[h], "var": path[h]} for h in range(far + 1)], f"The band is {num(wide)} errors wide on each side, so that it holds for the whole path. A band for one distance alone would use 1.96.")
    a.chart("path", f"{ny} after a usual jump in {nx}", "path", series=[{"label": "One regression a distance", "points": [{"x": h, "y": est[h], "lo": lo[h], "hi": hi[h]} for h in range(far + 1)]}, {"label": "One model run forward", "points": [{"x": h, "y": path[h], "lo": None, "hi": None} for h in range(far + 1)]}], xlabel=f"{z.every.capitalize()}s after", ylabel=ny, event={"x": 0, "label": "Jump"}, ribbon=True)
    draw(a, "jumps", f"The jumps in {nx}", z, {"Jump": jump}, nx, p1)
    near = np.abs(path - est)[live].max() < wide * np.median(se[live])
    a.check("The two ways agree", near, "They stay within each other's doubt." if near else "They part by more than their doubt.", "" if near else "The model run forward leans on its few lags. Believe the regressions further out.")
    stable = bool(np.abs(fit.roots).min() > 1.02)
    a.check("The series settle again", stable, "The model comes back to rest after a jump." if stable else "The model hardly comes back to rest. The series may wander.", "" if stable else "Use changes and add the answers up.")
    a.check("The jump is not caused by Y", None, f"Here a jump is what the past of both does not explain{', and what ' + ny + ' does on the same date does not explain either' if s['order'] == 'no' else ''}. If something else moves both at once, this is not the effect of {nx}.", "Try the other order, and see whether the answer holds." if s["order"] == "yes" else "")
    a.fact("peak", "Largest answer", float(est[top]), "d3")
    a.fact("when", "After how many rows", top, "n")
    a.fact("size", f"A usual jump in {nx}", size, "d3")
    a.fact("p", "p, whole path", p_all, "p")
    a.limits = ["What counts as a shock is an assumption about who moves first, not something the data show.", "It is an average over good and bad times, and over jumps up and down."]
    a.code = f"""import pandas as pd, numpy as np, statsmodels.api as sm
d = pd.read_csv("data.csv").sort_values("{s['date'] if s['source'] == 'mine' else 'date'}")
y, x, p, h = d["{s['y'] if s['source'] == 'mine' else 'name'}"], d["{s['x'] if s['source'] == 'mine' else 'driver'}"], {p1}, {top}
X = pd.DataFrame({{"x": x, **{{f"y{{j}}": y.shift(j) for j in range(1, p + 1)}}, **{{f"x{{j}}": x.shift(j) for j in range(1, p + 1)}}{', "y0": y' if s['order'] == 'no' else ''}}})
Y = {'sum(y.shift(-j) for j in range(h + 1))' if s['sum'] else 'y.shift(-h)'}
print(sm.OLS(Y, sm.add_constant(X), missing="drop").fit(cov_type="HC3").params["x"] * {size:.8g})"""
    a.sources = ["Jorda, O. (2005). Estimation and inference of impulse responses by local projections. American Economic Review, 95(1), 161-182.", "Montiel Olea, J. L., & Plagborg-Moller, M. (2021). Local projection inference is simpler and more robust than you think. Econometrica, 89(4), 1789-1823.", "Sims, C. A. (1980). Macroeconomics and reality. Econometrica, 48(1), 1-48.", "Montiel Olea, J. L., & Plagborg-Moller, M. (2019). Simultaneous confidence bands: Theory, implementation, and an application to SVARs. Journal of Applied Econometrics, 34(1), 1-17."]


def _largest(psi: np.ndarray) -> np.ndarray:
    """The largest t over a whole path when nothing happens."""
    sd = np.sqrt((psi**2).sum(1))
    r = (psi / sd[:, None]) @ (psi / sd[:, None]).T
    return np.abs(np.random.default_rng(1).multivariate_normal(np.zeros(len(r)), r, 5000, method="eigh")).max(1)


@study("ts_lead", "timeseries", "Several series", "Which series moves first?", "Granger causality for every pair, corrected for their number", (*MANY, In("lags", "Rows of the past to use", "number", 0, lo=0, hi=24, step=1, more=True, help="0 lets the data choose")), needs_data=False, mistakes=("Reading \"Granger causes\" as causes. A weather forecast comes before the rain.", "Testing thirty pairs and reporting the two that worked.", "Comparing markets that close at different hours on the same date."), words="Granger causality lead lag spillover VAR predictive causality")
def ts_lead(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """For every pair, asks whether the past of one says something about the next value of the other that its own past does not. With many pairs some will do so by luck, so the p-values are corrected for how many were tried."""
    z = many(f, s, "ret", 60, 12)
    names, d = list(z.d.columns), z.d.to_numpy(float)
    n, k = d.shape
    most = int(s["lags"]) or min(12, max(1, n // (10 * k)))
    if n < 3 * 2 * most + 30:
        raise Cannot(f"{n} rows are too few for {most} rows of the past")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wander = [m for m, v in zip(names, d.T, strict=True) if _wander_p(v) > 0.05]
        p = most if s["lags"] else max(1, int(VAR(d).select_order(most).bic))  # one choice for all, made on the whole set: choosing pair by pair finds leaders by luck
    rows = []
    for j in range(k):  # j is led, i leads
        for i in range(k):
            if i == j:
                continue
            y = d[most:, j]
            own, other = (np.column_stack([d[most - q : n - q, c] for q in range(1, p + 1)]) for c in (j, i))
            x = np.column_stack([np.ones(len(y)), own, other])
            inv = np.linalg.pinv(x.T @ x)
            b = inv @ (x.T @ y)
            e = y - x @ b
            hat = np.einsum("ij,jk,ik->i", x, inv, x)
            V = inv @ (x.T * (e / (1 - hat)) ** 2) @ x @ inv  # HC3: wild and calm spells do not fool it
            w = float(b[1 + p :] @ np.linalg.pinv(V[1 + p :, 1 + p :]) @ b[1 + p :]) / p
            short = x[:, : 1 + p]
            e0 = y - short @ np.linalg.lstsq(short, y, rcond=None)[0]
            rows.append({"lead": names[i], "led": names[j], "lags": p, "f": w, "p": float(stats.f.sf(w, p, len(y) - 2 * p - 1)), "sum": float(b[1 + p :].sum()), "gain": 1 - float(e @ e) / float(e0 @ e0)})
    order = np.argsort([r["p"] for r in rows])
    holm = 0.0
    for q, i in enumerate(order):
        holm = max(holm, min(1.0, rows[i]["p"] * (len(rows) - q)))
        rows[i]["fixed"] = holm
    rows.sort(key=lambda r: r["p"])
    clear = [r for r in rows if r["fixed"] < 0.05]
    raw = sum(r["p"] < 0.05 for r in rows)
    top = rows[0]
    a.said = (f"{len(clear)} of {len(rows)} directions hold after allowing for the number tried. The clearest: {top['lead']} moves before {top['led']}, and its past cuts what cannot be foreseen in {top['led']} by {top['gain']:.1%}." if clear else f"No series clearly moves before another. {raw} of {len(rows)} directions pass on their own, and about {0.05 * len(rows):.1f} would by luck.")
    a.write = f"Granger tests with heteroskedasticity-robust (HC3) errors were run for {len(rows)} ordered pairs. After Holm's correction {len(clear)} remained significant at the 5% level; the strongest was {top['lead']} to {top['led']}, F({top['lags']}, {n - most - 2 * top['lags'] - 1}) = {num(top['f'])}, corrected {p_text(top['fixed'])}."
    a.table("pairs", "Who moves before whom", [("lead", "This one", "text"), ("led", "Before this one", "text"), ("lags", f"{z.every.capitalize()}s used", "n"), ("f", "F", "d2"), ("p", "p alone", "p"), ("fixed", "p for all tried", "p"), ("sum", "Direction (sum of slopes)", "d3"), ("gain", "Less surprise", "pct")], rows, f"{len(rows)} directions were tried. Holm's correction keeps the chance of even one false find at 5%.")
    at = {m: i for i, m in enumerate(names)}
    grid = np.full((k, k), np.nan)
    for r in rows:
        grid[at[r["lead"]], at[r["led"]]] = r["fixed"]
    a.chart("pairs", "p for all tried: the row moves before the column", "heat", rows=names, cols=names, values=grid.tolist(), centered=False, **{"as": "d2"})
    a.check("The series do not wander", not wander, "None does." if not wander else f"{', '.join(wander)} may wander.", "" if not wander else "Use changes. With wandering series this test finds leaders that are not there.", "" if not wander else "ts_kind")
    back = [r for r in clear if any(q["lead"] == r["led"] and q["led"] == r["lead"] for q in clear)]
    a.check("The lead goes one way", not back, "Where one leads, the other does not lead back." if not back else "Some lead each other, so neither is first.", "" if not back else "Something else may move both.")
    a.check("Same clock", None, "Prices taken at different hours on one date make the market that closes first look like the leader.", "Use weekly values if the hours differ.")
    a.fact("clear", "Directions that hold", len(clear), "n")
    a.fact("tried", "Directions tried", len(rows), "n")
    a.fact("p", "Smallest p, for all tried", top["fixed"], "p")
    a.fact("p_raw", "Smallest p, alone", top["p"], "p")
    a.limits = ["Moving first is not causing. Both may follow a third, one faster.", "Only straight-line links with the last few rows are looked at."]
    first, second = top["lead"], top["led"]
    a.code = f"""import pandas as pd, numpy as np, statsmodels.api as sm
d = pd.read_csv("data.csv")  # the series, one column each; here {second} led by {first}
y, z, p, skip = d[{second!r}], d[{first!r}], {top['lags']}, {most}
X = pd.DataFrame({{**{{f"own{{j}}": y.shift(j) for j in range(1, p + 1)}}, **{{f"other{{j}}": z.shift(j) for j in range(1, p + 1)}}}})
m = sm.OLS(y[skip:], sm.add_constant(X[skip:])).fit(cov_type="HC3", use_t=True)
print(m.f_test(np.eye(2 * p + 1)[p + 1:]))"""
    a.sources = ["Granger, C. W. J. (1969). Investigating causal relations by econometric models and cross-spectral methods. Econometrica, 37(3), 424-438.", "Holm, S. (1979). A simple sequentially rejective multiple test procedure. Scandinavian Journal of Statistics, 6(2), 65-70.", "Toda, H. Y., & Yamamoto, T. (1995). Statistical inference in vector autoregressions with possibly integrated processes. Journal of Econometrics, 66(1-2), 225-250."]
