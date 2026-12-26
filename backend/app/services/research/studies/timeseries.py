"""Time series: does this move or predict that, over time. The studies of one series and of forecasts are here, those of several series in `_together.py`."""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from arch.bootstrap import MCS
from arch.unitroot import DFGLS, PhillipsPerron
from numba import njit
from scipy import stats
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.exponential_smoothing.ets import ETSModel
from statsmodels.tsa.stattools import acf, adfuller, kpss
from threadpoolctl import threadpool_limits

from app.services.shared.french import factor_returns

from ._series import MINE, ONE, PAIR, best_cuts, clark_west, draw, economy, fit_memory, hac, long_run, mine, one, pair, replay, shake, steps, sup_break, t_p, unseen, usual_lags
from .base import NUMERIC, Answer, Cannot, Frame, In, hand, num, p_text, study
from .causal import fig, more

NW = "Newey, W. K., & West, K. D. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. Econometrica, 55(3), 703-708."
WELCH = "Welch, I., & Goyal, A. (2008). A comprehensive look at the empirical performance of equity premium prediction. Review of Financial Studies, 21(4), 1455-1508."
CW = "Clark, T. E., & West, K. D. (2007). Approximately normal tests for equal predictive accuracy in nested models. Journal of Econometrics, 138(1), 291-311."
STAMBAUGH = "Stambaugh, R. F. (1999). Predictive regressions. Journal of Financial Economics, 54(3), 375-421."
READ = "import pandas as pd, numpy as np\nd = pd.read_csv('data.csv', parse_dates=['date']).sort_values('date')\n"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _code(s: dict[str, Any], *cols: str) -> str:
    """The first lines of the code: the reader's own columns, or the names we would use for ours."""
    return READ + "".join(f"{v} = d[{(s[k] if s['source'] == 'mine' else k)!r}].dropna().to_numpy()\n" for v, k in zip("yx", cols, strict=False))


def rooted(v: np.ndarray, trend: str = "c") -> dict[str, float]:
    """The four usual tests of whether shocks to a series die out."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        gls, pp = DFGLS(v, trend=trend), PhillipsPerron(v, trend=trend)
        a, k = adfuller(v, regression=trend, autolag="AIC"), kpss(v, regression=trend, nlags="auto")
        return {"adf": a[0], "adf_p": float(a[1]), "gls": gls.stat, "gls_p": float(gls.pvalue), "pp": pp.stat, "pp_p": float(pp.pvalue), "kpss": k[0], "kpss_p": float(k[1])}


@study("ts_kind", "timeseries", "One series", "What kind of series is this?", "Unit root tests, memory, seasons and tails", (*ONE, In("trend", "It climbs or falls steadily", "flag", False, help="Then the tests ask whether it returns to its line, not to its average")), needs_data=False, mistakes=("Running a regression on prices or other wandering series. Two such lines look related by accident.", "Reading a large p in ADF as proof of a unit root. It is only no proof against one."), words="stationarity ADF KPSS Phillips-Perron DF-GLS unit root autocorrelation seasonality kurtosis ARCH")
def ts_kind(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Says whether a series returns to its average or wanders, how long a shock lasts, whether it has seasons and how wild its tails are. Look here before anything else on this page."""
    z, name, v = one(f, s)
    n, trend = len(v), "ct" if s["trend"] else "c"
    r = rooted(v, trend)
    against = sum(r[k] < 0.05 for k in ("adf_p", "gls_p", "pp_p"))
    holds = r["kpss_p"] >= 0.05
    kind = "returns" if against >= 2 and holds else "wanders" if against <= 1 and not holds else "unclear"
    base = v - np.polyval(np.polyfit(np.arange(n), v, 1), np.arange(n)) if s["trend"] else v - v.mean()
    calm = base if kind != "wanders" else np.diff(v)
    own = float(np.corrcoef(base[1:], base[:-1])[0, 1])
    half = np.log(0.5) / np.log(own) if 0 < own < 1 else None
    back = "its line" if s["trend"] else "its average"
    a.said = {"returns": f"{name} returns to {back}. Half of a shock is gone after {steps(max(0.1, round(half, 1)), z.every)}." if half and half >= 1 else f"{name} returns to {back}, and a shock is mostly gone by the next {z.every}.",
              "wanders": f"{name} wanders: shocks do not die out, so it has no level it returns to. Use its changes, not its level.",
              "unclear": f"The tests do not agree on whether {name} returns to {back}. {against} of 3 say it does, and KPSS {'does not object' if holds else 'objects'}. Treat it as slow, and check that your result also holds in changes."}[kind]
    a.write = f"The augmented Dickey-Fuller test {'rejected' if r['adf_p'] < 0.05 else 'did not reject'} a unit root in {name}, ADF = {num(r['adf'])}, {p_text(r['adf_p'])}; the KPSS test {'did not reject' if holds else 'rejected'} stationarity, KPSS = {num(r['kpss'], 3)}, {'p > .10' if r['kpss_p'] >= 0.1 else 'p < .01' if r['kpss_p'] <= 0.01 else p_text(r['kpss_p'])} (N = {n})."
    a.table("tests", "Does it return, or does it wander?", [("test", "Test", "text"), ("asks", "It starts from", "text"), ("stat", "Value", "d2"), ("p", "p", "p"), ("says", "It says", "text")], [
        *({"test": t, "asks": "It wanders", "stat": r[k], "p": r[f"{k}_p"], "says": "Returns" if r[f"{k}_p"] < 0.05 else "No proof that it returns"} for t, k in (("ADF", "adf"), ("DF-GLS", "gls"), ("Phillips-Perron", "pp"))),
        {"test": "KPSS", "asks": "It returns", "stat": r["kpss"], "p": r["kpss_p"], "says": "No proof that it wanders" if holds else "Wanders"}], "KPSS starts from the opposite idea, so a small p there means it wanders. Its p is only known between .01 and .10.")
    # seasons, with the memory taken out by the series' own past
    idx = z.d.index[len(v) - len(calm):]
    season = {"day": getattr(idx, "dayofweek", None), "month": getattr(idx, "month", None), "quarter": getattr(idx, "quarter", None)}.get(z.every)
    seasonal = None
    if season is not None and pd.Series(season).nunique() > 1 and pd.Series(season).value_counts().min() >= 3:
        d = pd.get_dummies(pd.Series(np.asarray(season)), drop_first=True).to_numpy(float)
        q, k = len(fit_memory(calm)), d.shape[1]
        past = np.column_stack([calm[q - j : len(calm) - j] for j in range(1, q + 1)]) if q else np.empty((len(calm), 0))
        seasonal = float(sm.OLS(calm[q:], sm.add_constant(np.column_stack([d[q:], past]))).fit(cov_type="HC3", use_t=True).f_test(np.eye(1 + k + q)[1 : k + 1]).pvalue)
        words = {"day": DAYS, "month": MONTHS, "quarter": ("First quarter", "Second quarter", "Third quarter", "Fourth quarter")}[z.every]
        g = pd.Series(calm).groupby(np.asarray(season))
        a.table("seasons", "Average by " + {"day": "weekday", "month": "month", "quarter": "quarter"}[z.every], [("s", "", "text"), ("mean", "Average", "d3"), ("n", "Rows", "n")], [{"s": words[int(q) - (z.every != "day")], "mean": m, "n": c} for (q, m), c in zip(g.mean().items(), g.size(), strict=True)], "Measured from its overall average." if kind != "wanders" else "Of its changes, measured from their average.")
    lags = min(24, n // 4)
    rho = acf(calm, nlags=lags, fft=True)[1:]
    white = np.array([1.96 / np.sqrt(n) * np.sqrt(1 + ((calm[j:] ** 2 - (calm**2).mean()) @ (calm[:-j] ** 2 - (calm**2).mean())) / n / (calm**2).mean() ** 2) if j else 0 for j in range(1, lags + 1)])  # allows for wild and calm spells
    draw(a, "series", name, z, {name: v}, name)
    a.chart("memory", "How alike it is to its own past" + (" (changes)" if kind == "wanders" else ""), "path", series=[{"label": "Link with itself", "points": [{"x": j + 1, "y": q, "lo": q - w, "hi": q + w} for j, (q, w) in enumerate(zip(rho, white, strict=True))]}], xlabel=f"{z.every.capitalize()}s earlier", ylabel="Correlation", ribbon=False)
    a.chart("spread", "How its values are spread" + (" (changes)" if kind == "wanders" else ""), "hist", values=np.round(calm[:: max(1, n // 5000)], 6).tolist(), xlabel=name, normal=True)
    kurt = float(stats.kurtosis(calm, fisher=False))
    far = int((np.abs(calm - calm.mean()) > 4 * calm.std()).sum())
    arch = sm.OLS(calm[1:] ** 2, sm.add_constant(calm[:-1] ** 2)).fit(cov_type="HC3")
    waves = float(arch.pvalues[1]) < 0.05 and arch.params[1] > 0
    a.table("about", "At a glance", [("what", "", "text"), ("v", "Value", "d3")], [{"what": "Rows", "v": n}, {"what": "Average", "v": v.mean()}, {"what": "Spread (SD)", "v": v.std(ddof=1)}, {"what": f"Link with the {z.every} before", "v": own}, {"what": "Skew", "v": float(stats.skew(calm))}, {"what": "Weight of the tails (3 is a bell curve)", "v": kurt}, {"what": "Values beyond four spreads", "v": far}])
    a.check("Safe to use as it is in a regression", None if kind == "unclear" else kind == "returns", {"returns": "It returns, so ordinary errors with memory work.", "wanders": "It wanders. A regression on its level can find links that are not there.", "unclear": "Not settled."}[kind], "" if kind == "returns" else "Use its changes, or test whether it moves together with the other series for good.", "" if kind == "returns" else "ts_together")
    a.check("No seasons", None if seasonal is None else seasonal >= 0.05, "Could not be tested with these dates." if seasonal is None else f"Averages {'do not differ' if seasonal >= 0.05 else 'differ'} by {z.every if z.every != 'day' else 'weekday'} more than chance allows ({p_text(seasonal)}).", "" if seasonal is None or seasonal >= 0.05 else "Compare with the same time last year, or take the seasons out.")
    a.check("Tails", None, f"The weight of the tails is {num(kurt, 1)}, against 3 for a bell curve, and {far} values lie beyond four spreads, where a bell curve would have {n * 6.3e-5:.1f}. For returns this is normal.")
    a.check("Calm and wild spells", None, "They come in waves, as in most returns. Use error bars that allow for it." if waves else "No clear waves.")
    if not s["trend"] and abs(np.corrcoef(np.arange(n), v)[0, 1]) > 0.8:
        a.check("It does not climb or fall steadily", None, "It follows a straight line closely.", "Switch on \"It climbs or falls steadily\" and see whether it returns to that line.", "ts_kind", trend=True)
    gaps = int((pd.Series(z.d.index).diff().dt.days > {"day": 10, "week": 14, "month": 45, "quarter": 135, "year": 500}[z.every]).sum()) if z.every != "row" else 0
    if gaps:
        a.check("No holes in the dates", False, f"There are {gaps} holes in the dates.", "Tests of memory count rows, so a hole is read as no time at all.")
    a.fact("adf_p", "p, ADF", r["adf_p"], "p")
    a.fact("kpss_p", "p, KPSS", r["kpss_p"], "p")
    a.fact("memory", f"Link with the {z.every} before", own)
    a.fact("kind", "Kind", kind, "text")
    a.limits = ["These tests are weak for short series: a slow series and a wandering one look the same for decades.", "One break in the level can make a series that returns look as if it wanders."]
    a.code = _code(s, "y" if s["source"] == "mine" else "name") + f"from statsmodels.tsa.stattools import adfuller, kpss\nprint(adfuller(y, regression={trend!r}, autolag='AIC')[:2], kpss(y, regression={trend!r}, nlags='auto')[:2])"
    a.sources = ["Dickey, D. A., & Fuller, W. A. (1979). Distribution of the estimators for autoregressive time series with a unit root. Journal of the American Statistical Association, 74(366), 427-431.", "Kwiatkowski, D., Phillips, P. C. B., Schmidt, P., & Shin, Y. (1992). Testing the null hypothesis of stationarity against the alternative of a unit root. Journal of Econometrics, 54(1-3), 159-178.", "Elliott, G., Rothenberg, T. J., & Stock, J. H. (1996). Efficient tests for an autoregressive unit root. Econometrica, 64(4), 813-836.", "Phillips, P. C. B., & Perron, P. (1988). Testing for a unit root in time series regression. Biometrika, 75(2), 335-346."]


RETURN = In("worth", "Y is a return in percent, over cash", "flag", False, when=MINE, help="Then what the forecast is worth to an investor is worked out too")
FIRST = In("first", "Learn from this share before the first forecast", "number", 0.4, lo=0.2, hi=0.8, step=0.05, more=True)


def _slow(a: Answer, x: np.ndarray, u: np.ndarray, name: str) -> None:
    """The known trap: a slow X whose shocks go with those of Y."""
    b, _, e = hac(x[1:], x[:-1], 0)
    link = float(np.corrcoef(e[-len(u):], u[-len(e):])[0, 1])
    trap = b[1] > 0.9 and abs(link) > 0.3
    a.check("X is not a slow predictor tied to Y", not trap, f"{name} keeps {b[1]:.0%} of its level from one row to the next, and its surprises go with those of Y at {num(link)}.", "" if not trap else "Then the slope is bent and p is too small. Use the tests made for slow predictors.", "" if not trap else "ts_slow")


def _cash(z: Any) -> np.ndarray:
    """The return on cash over the same months, in percent. The last known one stands in for months not published yet."""
    rf = np.log1p(factor_returns()["RF"].dropna())
    return (np.expm1(rf.resample("ME").sum()) * 100).reindex(z.d.index).ffill().bfill().to_numpy()


CARE, FEE, MOST = 3, 0.1, 1.5  # how much the investor minds swings, cost of each trade in percent, the largest share held


def _worth(a: Answer, z: Any, y: np.ndarray, cash: np.ndarray, big: np.ndarray, small: np.ndarray, start: int) -> None:
    """What the forecasts are worth to somebody who puts between nothing and one and a half times their money in Y, less when it swings more (Campbell and Thompson 2008)."""
    late = (y - cash)[start:]
    wild = pd.Series(y).rolling(60, min_periods=20).var().to_numpy()[start - 1 : -1] / 100  # known before each date
    held, rows, paths = {}, [], {}
    for name, f in (("With the forecast", big - cash[start:]), ("With the plain average", small - cash[start:]), ("Always all in", None)):
        w = np.ones(len(late)) if f is None else np.clip(f / (CARE * wild), 0, MOST)
        r = w * late - FEE * np.abs(np.diff(w, prepend=w[0]))
        worth = r - CARE / 2 * (r - r.mean()) ** 2 / 100
        held[name], paths[name] = worth, np.cumsum(r)
        rows.append({"what": name, "mean": r.mean() * z.year, "sd": r.std(ddof=1) * z.year**0.5, "sharpe": r.mean() / r.std(ddof=1) * z.year**0.5 if r.std() > 0 else None, "worth": worth.mean() * z.year, "held": float(w.mean())})
    b, v, _ = hac(held["With the forecast"] - held["With the plain average"], np.empty((len(late), 0)), usual_lags(len(late)))
    gain, p = float(b[0] * z.year), t_p(b[0] / v[0, 0] ** 0.5, len(late) - 1) if v[0, 0] > 0 else 1.0
    a.table("worth", "What it is worth to an investor", [("what", "", "text"), ("mean", "Return a year over cash (%)", "d2"), ("sd", "Swing a year (%)", "d2"), ("sharpe", "Sharpe", "d2"), ("worth", "Worth a year (%)", "d2"), ("held", "Held on average", "pct")], rows, f"On the {len(late)} unseen dates. \"Worth\" is the sure return that would please the investor as much. The share held lies between 0 and {MOST:.0%}, and each trade costs {FEE}% of what is moved. The forecast is worth {num(gain)}% a year against the plain average ({p_text(p)}).")
    draw(a, "worth", "Return over cash, added up", z, paths, "%", start)
    a.check("It is worth something after costs", gain > 0 and p < 0.05, f"{num(gain)}% a year against the plain average ({p_text(p)}).", "" if gain > 0 and p < 0.05 else "A small R2 can be worth money, but here it is not shown to be.")
    a.fact("worth", "Worth a year against the plain average, %", gain)


@study("ts_predict", "timeseries", "Prediction", "Does X predict Y one step ahead?", "Predictive regression, in and out of sample", (*PAIR, RETURN, FIRST), needs_data=False, mistakes=("Using X from the same date as Y. That is a link, not a forecast.", "Reporting only the fit on all the data. Most predictors of the market fail on unseen years.", "Using figures before they were published."), words="return predictability out-of-sample R2 Goyal Welch Campbell Thompson equity premium forecast")
def ts_predict(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Relates Y to the value of X one row earlier, first on all the data, then the way a person would have had to do it: each forecast uses only the past, and has to beat the plain average of the past."""
    z, ny, nx, y0, x0 = pair(f, s)
    y, x = y0[1:], x0[:-1]
    n = len(y)
    first = max(20, int(n * s["first"]))
    if n - first < 20:
        raise Cannot(f"Only {n - first} rows are left to forecast. Use a longer series or learn from a smaller share")
    L = usual_lags(n)
    b, V, e = hac(y, x, L)
    se = V[1, 1] ** 0.5
    p = t_p(b[1] / se, n - 2)
    half = stats.t.ppf(0.975, n - 2) * se
    r2 = 1 - (e @ e) / ((y - y.mean()) ** 2).sum()
    big, small = unseen(y, x, first)
    late = y[first:]
    gain = (late - small) ** 2 - (late - big) ** 2
    out = 1 - ((late - big) ** 2).sum() / ((late - small) ** 2).sum()
    cw = clark_west(late, small, big, L)
    score = np.cumsum(gain)
    step = b[1] * x.std(ddof=1)
    if p < 0.05 and out > 0 and cw < 0.05:
        end = "Both say it predicts."
    elif p < 0.05:
        end = "So the link on all the data did not turn into a useful forecast." if out <= 0 else "The gain on unseen dates could be chance."
    else:
        end = "Neither gives reason to believe that it predicts." if out <= 0 or cw >= 0.05 else "The gain comes from unseen dates only, so be careful."
    a.said = f"On all the data, a usual step up in {nx} goes with {more(step)} of {ny} one {z.every} later ({p_text(p)}). On {len(late)} unseen dates its forecasts were {abs(out):.1%} {'better' if out > 0 else 'worse'} than the plain average of the past. {end}"
    a.write = f"In a predictive regression of {ny} on lagged {nx}, b = {fig(b[1])}, 95% CI [{fig(b[1] - half)}, {fig(b[1] + half)}], Newey-West t({n - 2}) = {num(b[1] / se)}, {p_text(p)}, R2 = {num(r2 * 100)}%. Out of sample, from {z.when(first + 1)}, R2 relative to the historical mean was {num(out * 100)}%, Clark-West {p_text(cw)} (one-sided)."
    a.table("answer", f"Does {nx} predict {ny}?", [("where", "", "text"), ("v", "Value", "d3"), ("p", "p", "p")], [{"where": "Slope, all the data", "v": b[1], "p": p}, {"where": "One usual step of X gives", "v": step, "p": p}, {"where": "R2, all the data (%)", "v": r2 * 100, "p": None}, {"where": "R2, unseen dates against the plain average (%)", "v": out * 100, "p": cw}, {"where": "Slope, first half", "v": hac(y[: n // 2], x[: n // 2], L)[0][1], "p": None}, {"where": "Slope, second half", "v": hac(y[n // 2 :], x[n // 2 :], L)[0][1], "p": None}], f"Newey-West errors with {L} lags. The p for unseen dates is Clark and West's, one-sided.")
    draw(a, "score", "Running score against the plain average", z, {"Gain so far": score}, "Up is better than the average", first + 1)
    draw(a, "forecast", "Forecasts, each from the past only", z, {f"With {nx}": big, "Plain average": small}, ny, first + 1)
    if s["source"] == "ours" or s["worth"]:
        _worth(a, z, y0, np.zeros(len(y0)) if s["source"] == "mine" else _cash(z), big, small, first + 1)
    a.check("It beats the plain average on unseen dates", out > 0 and cw < 0.05, f"R2 on unseen dates is {num(out * 100)}%, {p_text(cw)}.", "" if out > 0 and cw < 0.05 else "Do not call it a predictor. Say that it fits the past only, or not even that.")
    third = np.array_split(gain, 3)
    steady = all(q.sum() > 0 for q in third) or out <= 0
    a.check("The gain does not come from one spell", steady, "It gains in " + ", ".join(w for w, q in zip(("the first", "the middle", "the last"), third, strict=True) if q.sum() > 0) + " third of the unseen dates." if any(q.sum() > 0 for q in third) else "There is no third of the dates in which it gains.", "" if steady else "Look at the running score. A single crisis often makes the whole gain.")
    _slow(a, x0, e, nx)
    a.fact("b", "Slope", b[1], "d3")
    a.fact("p", "p, all the data", p, "p")
    a.fact("r2", "R2, all the data, %", r2 * 100)
    a.fact("oos", "R2, unseen dates, %", out * 100)
    a.fact("cw", "p, unseen dates", cw, "p")
    a.limits = ["Predicting is not causing.", "If you chose X out of many, some would predict this well by luck. Say how many you tried."] + (["The figures are today's versions. Some were revised after they came out."] if s["source"] == "ours" and s["driver"] in ("inflation", "jobless") else [])
    a.code = _code(s, *(("y", "x") if s["source"] == "mine" else ("name", "driver"))) + f"""import statsmodels.api as sm
y, x = y[1:], x[:-1]
print(sm.OLS(y, sm.add_constant(x)).fit(cov_type="HAC", cov_kwds={{"maxlags": {L}, "use_correction": True}}, use_t=True).summary())
f = {first}; big = [np.polyval(np.polyfit(x[:t], y[:t], 1), x[t]) for t in range(f, len(y))]
small = [y[:t].mean() for t in range(f, len(y))]
print(1 - ((y[f:] - big)**2).sum() / ((y[f:] - small)**2).sum())"""
    a.sources = [WELCH, CW, "Campbell, J. Y., & Thompson, S. B. (2008). Predicting excess stock returns out of sample: Can anything beat the historical average? Review of Financial Studies, 21(4), 1509-1531.", NW]


@study("ts_long", "timeseries", "Prediction", "Does X predict Y over longer horizons?", "Long-horizon regression with Hodrick errors", PAIR, needs_data=False, mistakes=("Reading a high R2 at five years as strong proof. Overlapping sums make it high by themselves.", "Counting 600 overlapping five-year periods. There are ten."), words="long horizon overlapping returns Hodrick 1B Newey-West dividend yield")
def ts_long(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Relates X to the sum of Y over the next few rows, for several lengths, with errors that know the sums overlap. It also says how many separate periods there really are."""
    z, ny, nx, y0, x0 = pair(f, s, 80)
    n = len(y0) - 1
    y, x = y0[1:], x0[:-1]
    marks = {"day": (1, 5, 21, 63, 126, 252), "week": (1, 4, 13, 26, 52, 104), "month": (1, 3, 6, 12, 24, 36, 60), "quarter": (1, 2, 4, 8, 12, 20)}.get(z.every, (1, 2, 3, 5, 10))
    horizons = [h for h in marks if n / h >= 5]
    e0 = y - y.mean()
    rows = []
    sums, sx = np.r_[0, np.cumsum(y)], np.r_[0, np.cumsum(x)]
    for h in horizons:
        total = sums[h:] - sums[:-h]
        xs = x[: n - h + 1]
        b, V, e = hac(total, xs, max(h - 1, usual_lags(n)))
        r2 = 1 - (e @ e) / ((total - total.mean()) ** 2).sum()
        nw = b[1] / V[1, 1] ** 0.5
        # Hodrick (1992), 1B: the next single step against the sum of X over the past h, which has no overlap
        back = sx[h:] - sx[:-h]
        w = np.column_stack([np.full(n - h + 1, h), back]) * e0[h - 1 :, None]
        c = np.column_stack([np.ones(len(xs)), xs])
        inv = np.linalg.inv(c.T @ c)
        se = float((inv @ (w.T @ w) @ inv)[1, 1]) ** 0.5
        t = b[1] / se
        rows.append({"h": h, "b": b[1], "step": b[1] * x.std(ddof=1), "lo": (b[1] - 1.96 * se) * x.std(ddof=1), "hi": (b[1] + 1.96 * se) * x.std(ddof=1), "t": t, "p": float(2 * stats.norm.sf(abs(t))), "nw": nw, "r2": r2 * 100, "apart": n / h})
    best = min(rows, key=lambda r: r["p"])
    last, need = rows[-1], 0.05 / len(rows)
    a.said = (f"The clearest horizon is {steps(best['h'], z.every)}: a usual step up in {nx} goes with {more(best['step'])} of {ny} by then, a change likely between {fig(best['lo'])} and {fig(best['hi'])}. " + ("That holds even after allowing for the horizons tried." if best["p"] < need else "After allowing for the horizons tried, that could be chance.")) + f" At {steps(last['h'], z.every)} there are only {last['apart']:.0f} separate periods in the data, whatever the number of rows."
    a.write = f"Over {best['h']}-{z.every} horizons the slope on {nx} was {fig(best['b'])}, Hodrick (1992) t = {num(best['t'])}, {p_text(best['p'])}, R2 = {num(best['r2'], 1)}%, with {best['apart']:.0f} non-overlapping periods ({len(rows)} horizons examined)."
    a.table("horizons", f"{ny} over longer horizons", [("h", f"{z.every.capitalize()}s ahead", "n"), ("b", "Slope", "d3"), ("step", "One usual step gives", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("t", "t (Hodrick)", "d2"), ("p", "p", "p"), ("nw", "t (Newey-West)", "d2"), ("r2", "R2 (%)", "d1"), ("apart", "Separate periods", "d1")], rows, f"Lead with Hodrick's t. Newey-West's is too large when horizons are long. With {len(rows)} horizons tried, a p below {need:.3f} counts as clear.")
    a.chart("horizons", f"What one usual step of {nx} gives", "path", series=[{"label": ny, "points": [{"x": r["h"], "y": r["step"], "lo": r["lo"], "hi": r["hi"]} for r in rows]}], xlabel=f"{z.every.capitalize()}s ahead", ylabel=ny, ribbon=True)
    a.chart("apart", "Separate periods in the data", "bars", items=[{"label": steps(r["h"], z.every), "value": r["apart"]} for r in rows], ylabel="Periods", **{"as": "n"})
    a.check("Enough separate periods", last["apart"] >= 20, f"At the longest horizon there are {last['apart']:.0f}.", "" if last["apart"] >= 20 else "Do not lean on the long horizons, however high their R2.")
    puffed = [r for r in rows if abs(r["nw"]) > 1.96 > abs(r["t"])]
    a.check("The two kinds of errors agree", not puffed, "They do." if not puffed else f"At {', '.join(steps(r['h'], z.every) for r in puffed)} only Newey-West calls it clear.", "" if not puffed else "Believe Hodrick's.")
    _slow(a, x0, e0, nx)
    a.fact("h", "Clearest horizon", best["h"], "n")
    a.fact("p", "p there, all horizons allowed for", min(1.0, best["p"] * len(rows)), "p")
    a.fact("apart", "Separate periods at the longest", last["apart"], "d1")
    a.limits = ["R2 grows with the horizon even when nothing predicts anything.", "Long horizons use the same few events again and again."]
    a.code = _code(s, *(("y", "x") if s["source"] == "mine" else ("name", "driver"))) + f"""y, x, h = y[1:], x[:-1], {best['h']}
Y = np.convolve(y, np.ones(h), "valid"); X = np.column_stack([np.ones(len(Y)), x[:len(Y)]])
b = np.linalg.lstsq(X, Y, rcond=None)[0]
w = np.column_stack([np.full(len(Y), h), np.convolve(x, np.ones(h), "valid")]) * (y - y.mean())[h - 1:, None]
V = np.linalg.inv(X.T @ X) @ (w.T @ w) @ np.linalg.inv(X.T @ X)
print(b[1], b[1] / V[1, 1]**.5)  # Hodrick"""
    a.sources = ["Hodrick, R. J. (1992). Dividend yields and expected stock returns: Alternative procedures for inference and measurement. Review of Financial Studies, 5(3), 357-386.", "Boudoukh, J., Richardson, M., & Whitelaw, R. F. (2008). The myth of long-horizon predictability. Review of Financial Studies, 21(4), 1577-1605.", NW]


@study("ts_slow", "timeseries", "Prediction", "X changes slowly. Is its forecast real?", "Stambaugh correction and the IVX test", PAIR, needs_data=False, mistakes=("Trusting an ordinary t for a slow predictor such as the dividend yield. It says yes too often.", "Correcting the slope and keeping the old p."), words="persistent predictor bias Kostakis Magdalinos Stamatogiannis IVX dividend yield near unit root")
def ts_slow(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """When X hardly changes from one row to the next and its surprises go with those of Y, the ordinary slope is bent and its p too small. This takes out the known bend and gives a test that holds however slow X is."""
    z, ny, nx, y0, x0 = pair(f, s)
    y, x, nxt = y0[1:], x0[:-1], x0[1:]
    n = len(y)
    b, V, e = hac(y, x, 0)
    ols_t = b[1] / V[1, 1] ** 0.5
    ar, _, u = hac(nxt, x, 0)
    rho = float(ar[1])
    link = float(np.corrcoef(e, u)[0, 1])
    # Stambaugh (1999), with the slope of X on itself corrected first (Amihud and Hurvich 2004)
    fixed = min(rho + (1 + 3 * rho) / n + 3 * (1 + 3 * rho) / n**2, 0.9999)
    w = nxt - fixed * x
    c = np.column_stack([np.ones(n), x, w])
    aug = np.linalg.lstsq(c, y, rcond=None)[0]
    left = y - c @ aug
    var = float((left @ left) / (n - 3) * np.linalg.inv(c.T @ c)[1, 1])
    ss = ((x - x.mean()) ** 2).sum()
    seb = (var + aug[2] ** 2 * (1 + 3 / n + 9 / n**2) ** 2 * float(u @ u / (n - 2) / ss)) ** 0.5
    # IVX (Kostakis, Magdalinos and Stamatogiannis 2015): X is replaced by a milder version made of its own changes
    mild = 1 - 1 / n**0.95
    tool = np.zeros(n)  # value known before each y
    for t in range(1, n):
        tool[t] = mild * tool[t - 1] + x[t] - x[t - 1]
    K = int(n ** (1 / 3))
    cut = lambda p, q: sum((1 - h / (K + 1)) * (p[h:] @ q[:-h]) / n for h in range(1, K + 1))  # noqa: E731
    see, suu, seu = e @ e / n, u @ u / n, e @ u / n
    ouu, oeu = suu + 2 * cut(u, u), seu + cut(u, e)
    yd, xd = y - y.mean(), x - x.mean()
    cross = xd @ tool
    ivx = float(yd @ tool / cross)
    spread = float((tool @ tool) * see - n * tool.mean() ** 2 * (see - oeu**2 / ouu))
    se = abs(spread**0.5 / cross) if spread > 0 else np.nan
    wald = (ivx / se) ** 2
    p = float(stats.chi2.sf(wald, 1))
    p_ols = t_p(ols_t, n - 2)
    slow = rho > 0.9
    bend = float(b[1] - aug[1])
    a.said = f"{nx} keeps {rho:.1%} of its level from one {z.every} to the next, and its surprises go with those of {ny} at {num(link)}. The ordinary slope is {fig(b[1])}, and {fig(aug[1])} once the known bend is out. The test that holds for slow predictors gives {p_text(p)}, the ordinary one {p_text(p_ols)}. " + ("The forecast stands." if p < 0.05 else "So the ordinary test was too sure." if p_ols < 0.05 else "There is no reason to believe that it predicts.")
    a.write = f"{nx} was persistent (AR(1) = {num(rho, 3)}) with innovations correlated {num(link)} with those of {ny}. The bias-corrected slope was {fig(aug[1])} (OLS: {fig(b[1])}), and the IVX-Wald test gave W(1) = {num(wald)}, {p_text(p)} (Kostakis et al., 2015), N = {n}."
    q = stats.norm.ppf(0.975)
    rows = [{"way": "Test for slow predictors (IVX)", "b": ivx, "lo": ivx - q * se, "hi": ivx + q * se, "t": ivx / se, "p": p}, {"way": "Slope with the bend taken out", "b": aug[1], "lo": aug[1] - q * seb, "hi": aug[1] + q * seb, "t": aug[1] / seb, "p": float(2 * stats.norm.sf(abs(aug[1] / seb)))}, {"way": "Ordinary regression", "b": b[1], "lo": b[1] - q * V[1, 1] ** 0.5, "hi": b[1] + q * V[1, 1] ** 0.5, "t": ols_t, "p": p_ols}]
    a.table("slopes", f"{ny} on {nx}, one {z.every} earlier", [("way", "", "text"), ("b", "Slope", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("t", "t", "d2"), ("p", "p", "p")], rows)
    a.chart("slopes", "The slope, three ways", "forest", rows=[{"label": r["way"], "estimate": r["b"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=ny)
    draw(a, "x", nx, z, {nx: x0}, nx)
    a.check("X is slow enough to matter", None, f"It keeps {rho:.1%} of its level." + (" That is slow." if slow else " That is not slow, so the ordinary test is fine too."))
    a.check("The bend is small", abs(bend) < 0.25 * abs(b[1]), f"It is {fig(bend)}, against a slope of {fig(b[1])}.", "" if abs(bend) < 0.25 * abs(b[1]) else "Report the corrected slope.")
    same = (p < 0.05) == (p_ols < 0.05)
    a.check("Both tests say the same", same, "They do." if same else "They do not.", "" if same else "Believe the one made for slow predictors.")
    a.fact("b", "Slope, corrected", aug[1], "d3")
    a.fact("p", "p, IVX", p, "p")
    a.fact("rho", "Kept from row to row", rho, "d3")
    a.fact("link", "Link of the surprises", link)
    a.limits = ["It tests one step ahead on all the data. See also whether it beats the plain average on unseen dates.", "The corrected slope assumes that X follows only its last value."]
    a.code = _code(s, *(("y", "x") if s["source"] == "mine" else ("name", "driver"))) + """import statsmodels.api as sm
y, x, nxt = y[1:], x[:-1], x[1:]; n = len(y)
r = np.polyfit(x, nxt, 1)[0]; r += (1 + 3 * r) / n + 3 * (1 + 3 * r) / n**2
print(sm.OLS(y, sm.add_constant(np.column_stack([x, nxt - r * x]))).fit().params[1])  # corrected slope"""
    a.sources = [STAMBAUGH, "Amihud, Y., & Hurvich, C. M. (2004). Predictive regressions: A reduced-bias estimation method. Journal of Financial and Quantitative Analysis, 39(4), 813-841.", "Kostakis, A., Magdalinos, T., & Stamatogiannis, M. P. (2015). Robust econometric inference for stock return predictability. Review of Financial Studies, 28(5), 1506-1553."]


def _gaps(u: np.ndarray, d: np.ndarray, x: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """With the calendar of states moved by 0, 1, 2, ... rows: the average (or slope) in one state less the other, and the log of how much wilder it is. All moves at once, by Fourier transform."""
    turn = np.conj(np.fft.rfft(d))
    n, m = d.sum(), len(d)

    def both(v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The average of v in each state."""
        a = np.fft.irfft(np.fft.rfft(v) * turn, m)
        return a / n, (v.sum() - a) / (m - n)

    (ma, mb), (qa, qb) = both(u), both(u**2)
    wild = 0.5 * np.log(np.maximum(qa - ma**2, 1e-300) / np.maximum(qb - mb**2, 1e-300))
    if x is None:
        return ma - mb, wild
    x = x - x.mean()
    (xa, xb), (sa, sb), (ca, cb) = both(x), both(x**2), both(u * x)
    return (ca - ma * xa) / (sa - xa**2) - (cb - mb * xb) / (sb - xb**2), wild


@study("ts_states", "timeseries", "One series", "Is it different in good and bad times?", "Means and slopes by state of the economy", (*ONE, In("x", "Or its link with", takes=NUMERIC, optional=True, when=MINE, help="Empty: its average")), needs_data=False, mistakes=("Saying it works in recessions because t is above 2 there. The difference between the two states has to be tested.", "Naming the states after looking.", "Using the recession dates as if they were known at the time. They come about a year later."), words="recession expansion regime interest rates inflation VIX state dependent conditional business cycle")
def ts_states(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Splits a series by five states of the economy, each as it was known one step before, and tests whether its average, its swing, or its link with another series differs between them. The splits are fixed beforehand and corrected for how many there are."""
    if s.get("x"):
        z, name, other, y, x = pair(f, s)
    else:
        z, name, y = one(f, s, 60)
        x, other = None, ""
    if z.every in ("row", "year"):
        raise Cannot("States of the economy change within years, so this needs dated values by quarter or more often")
    states = economy(pd.DatetimeIndex(z.d.index))
    rows, tests, luck = [], [], []
    slide = np.random.default_rng(1).uniform(0, 1, 1999)  # one set for all splits, so that they are allowed for together
    for kind, yes, no, on in states:
        on = np.r_[np.nan, on[:-1]]  # as it stood one step before
        ok = np.isfinite(on)
        if min((on[ok] == 1).sum(), (on[ok] == 0).sum()) < 20:
            continue
        u, d, w_ = y[ok], on[ok], None if x is None else x[ok]
        m = len(u)
        gap, wild = _gaps(u - u.mean(), d, w_)
        at = (slide * (m - 1)).astype(int) + 1
        gaps_, wilds = gap[at], wild[at]
        sd, ws = float(np.nanstd(gaps_)), float(np.nanstd(wilds))
        luck.append((np.abs(gaps_) / sd, np.abs(wilds) / ws))
        reach = float(np.nanquantile(np.abs(gaps_), 0.95))
        tests.append({"kind": kind, "diff": float(gap[0]), "lo": float(gap[0]) - reach, "hi": float(gap[0]) + reach, "z": abs(float(gap[0])) / sd, "p": float((1 + (np.abs(gaps_) >= abs(gap[0])).sum()) / 2000), "wild": float(np.exp(wild[0])), "zw": abs(float(wild[0])) / ws, "pw": float((1 + (np.abs(wilds) >= abs(wild[0])).sum()) / 2000)})
        long = max(usual_lags(m), int(1.3 * m**0.5))
        for label, k in ((yes, d == 1), (no, d == 0)):
            q, w, _ = hac(u[k], np.empty((k.sum(), 0)) if x is None else w_[k], long)
            c = 0 if x is None else 1
            h = stats.t.ppf(0.975, k.sum() - c - 1) * w[c, c] ** 0.5
            rows.append({"kind": kind, "what": label, "v": q[c], "lo": q[c] - h, "hi": q[c] + h, "sd": float(u[k].std(ddof=1)), "n": int(k.sum())})
    if not tests:
        raise Cannot("In none of the states are there 20 dates of each kind. Use a longer series")
    most, mostw = (np.nanmax([q[i] for q in luck], axis=0) for i in (0, 1))
    for q in tests:
        q["all"], q["allw"] = float((1 + (most >= q["z"]).sum()) / 2000), float((1 + (mostw >= q["zw"]).sum()) / 2000)
    clear = [q for q in tests if q["all"] < 0.05]
    top = min(tests, key=lambda q: q["p"])
    pair_ = [r for r in rows if r["kind"] == top["kind"]]
    what = f"The average of {name}" if x is None else f"The slope of {name} on {other}"
    first = top["kind"][0].lower() + top["kind"][1:]
    a.said = (f"{what} differs by {first}: {fig(pair_[0]['v'])} ({pair_[0]['what'].lower()}) against {fig(pair_[1]['v'])} ({pair_[1]['what'].lower()}), by more than chance after counting all {len(tests)} splits." if clear else f"{what} does not clearly differ in any of the {len(tests)} splits. The largest gap is by {first}: {fig(pair_[0]['v'])} ({pair_[0]['what'].lower()}) against {fig(pair_[1]['v'])} ({pair_[1]['what'].lower()}), which could be chance.") + (" Its swings do change: " + ", ".join(f"{num(q['wild'], 1)} times as wide by {q['kind'][0].lower() + q['kind'][1:]}" for q in tests if q["pw"] < 0.05 / len(tests)) + "." if any(q["pw"] < 0.05 / len(tests) for q in tests) else "")
    a.write = f"{what} was compared across {len(tests)} states of the economy known one period earlier (circular-shift test, 1,999 shifts, largest gap over all splits). " + ("The clearest difference was by " if clear else "No difference was significant; the largest was by ") + f"{first}, {fig(top['diff'])}, 95% CI [{fig(top['lo'])}, {fig(top['hi'])}], corrected {p_text(top['all'])}."
    a.table("states", "In each state", [("kind", "Split", "text"), ("what", "State", "text"), ("v", "Average" if x is None else "Slope", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("sd", "Swing", "d3"), ("n", "Dates", "n")], rows, "The state is the one a person could see one step earlier, but the figures are today's versions, and a recession is only dated about a year later.")
    a.table("differ", "Do the two states differ?", [("kind", "Split", "text"), ("diff", "Difference", "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3"), ("p", "p alone", "p"), ("all", "p for all splits", "p"), ("wild", "Swing, times the other", "d2"), ("allw", "p of the swing, all splits", "p")], tests, "The p-values slide the calendar of states along the series and ask how often a misplaced one does as well. That keeps the long spells of both.")
    a.chart("states", what, "forest", rows=[{"label": f"{r['kind']}: {r['what'].lower()}", "estimate": r["v"], "lo": r["lo"], "hi": r["hi"]} for r in rows], ref=0, xlabel=name)
    a.check("A difference holds after counting all splits", bool(clear), "; ".join(f"{q['kind']} ({p_text(q['all'])})" for q in clear) + "." if clear else "None does.", "" if clear else "Do not write that it works in one state and not in the other.")
    few = min(r["n"] for r in rows)
    a.check("Enough dates in each state", few >= 40, f"The smallest has {few}.", "" if few >= 40 else "Few dates in a state often mean one or two spells, such as one recession. Say which.")
    a.fact("diff", "Largest difference", float(top["diff"]), "d3")
    a.fact("kind", "By", top["kind"], "text")
    a.fact("p", "p for all splits", float(top["all"]), "p")
    a.limits = ["A state is not a cause. Much else is different in a recession.", "The dates in one state come in a few long spells, so they are worth fewer than they look."]
    on = np.r_[np.nan, next(v for k, _, _, v in states if k == top["kind"])[:-1]]
    hand("states", lambda: pd.DataFrame({"y": y, "state": on} | ({"x": x} if x is not None else {})).dropna())
    a.code = f"""import pandas as pd, numpy as np
d = pd.read_csv("states.csv")  # the split by {first}, as it stood one step before
def gap(state):
    a, b = d[state == 1], d[state == 0]
    return {'a.y.mean() - b.y.mean()' if x is None else 'np.polyfit(a.x, a.y, 1)[0] - np.polyfit(b.x, b.y, 1)[0]'}
real = gap(d.state.to_numpy())
moved = [gap(np.roll(d.state.to_numpy(), s)) for s in range(1, len(d))]
print(real, np.mean(np.abs(moved) >= abs(real)))  # p of this split alone"""
    a.sources = [NW, "Holm, S. (1979). A simple sequentially rejective multiple test procedure. Scandinavian Journal of Statistics, 6(2), 65-70.", "Cochrane, J. H. (2017). Macro-finance. Review of Finance, 21(3), 945-985."]


@study("ts_breaks", "timeseries", "One series", "Did something change, and when?", "Structural breaks (Bai and Perron) with bootstrap tests", (*ONE, In("driver", "Breaks in its link with", takes=NUMERIC, optional=True, when=MINE, help="Empty: breaks in its average"), In("most", "At most this many breaks", "number", 3, lo=1, hi=5, step=1, more=True), In("least", "Shortest spell, as a share of the data", "number", 0.15, lo=0.05, hi=0.3, step=0.05, more=True)), needs_data=False, mistakes=("Choosing the date by eye and then testing it. That test is far too easy to pass.", "Using errors without memory. Slow series then break everywhere.", "Testing prices. A wandering series always looks broken."), words="Bai Perron Andrews sup F Chow regime change structural change")
def ts_breaks(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Looks for dates at which the average, or a link with another series, changed, without being told where. Each further break has to beat what series with the same memory and no break would show, and each date comes with a range."""
    if s.get("driver"):
        z, name, other, v, x1 = pair(f, {**s, "x": s["driver"]})
        x, what = np.column_stack([np.ones(len(v)), x1]), f"the link of {name} with {other}"
    else:
        z, name, v = one(f, s, 60)
        x, what = np.ones((len(v), 1)), f"the average of {name}"
    n, k = x.shape
    if n > 3000:
        raise Cannot(f"{n:,} rows are too many to search. Use weekly or monthly values, 3,000 rows at most")
    least = max(int(s["least"] * n), k + 8)
    most = min(int(s["most"]), n // least - 1)
    if most < 1:
        raise Cannot("The spells would be too short to tell apart. Use a longer series")
    cost, back = best_cuts(v, x, least, most)
    rng = np.random.default_rng(1)

    def cuts(m: int) -> list[int]:
        out, e = [], n
        for j in range(m, 0, -1):
            e = int(back[j, e])
            out.append(e)
        return out[::-1]

    def one_more(m: int) -> tuple[float, float]:
        """Is there another break inside the spells that `m` breaks leave? Against series with the same memory and wild spells and no break."""
        edge = [0, *cuts(m), n]
        left = np.concatenate([v[i:j] - x[i:j] @ np.linalg.lstsq(x[i:j], v[i:j], rcond=None)[0] for i, j in zip(edge, edge[1:], strict=False)])
        phi = fit_memory(left)
        q = len(phi)
        inno = left[q:] - (np.column_stack([left[q - j : n - j] for j in range(1, q + 1)]) @ phi if q else 0)
        lags = max(usual_lags(n), 1)
        real, fake = 0.0, np.zeros(399)
        for i, j in zip(edge, edge[1:], strict=False):
            if j - i < 2 * least:
                continue
            size = j - i
            real = max(real, sup_break(v[i:j], x[i:j], least, lags)[0])
            here = np.r_[inno[rng.integers(0, len(inno), q)], inno][i:j]  # kept in place with random signs, so calm and wild spells stay where they were
            shocks = np.hstack([rng.choice(here, (399, size // 5 + 10)), here * rng.choice([-1.0, 1.0], (399, size))])
            sims = np.ascontiguousarray(replay(shocks, phi)[:, -size:])
            fake = np.maximum(fake, shake(left[i:j], x[i:j], least, lags, sims))
        return real, float((1 + (fake >= real).sum()) / 400)

    tests, found = [], 0
    for m in range(most):
        stat, p = one_more(m)
        tests.append({"step": "Any break at all?" if m == 0 else f"{m + 1} instead of {m}?", "stat": stat, "p": p})
        if p >= 0.05:
            break
        found = m + 1
    at = cuts(found)
    edge = [0, *at, n]
    spells, fits, dates = [], np.empty(n), []
    for i, j in zip(edge, edge[1:], strict=False):
        b, V, _ = hac(v[i:j], x[i:j, 1:], usual_lags(j - i))
        fits[i:j] = x[i:j] @ b
        half = stats.t.ppf(0.975, j - i - k) * np.diag(V) ** 0.5
        spells.append({"from": z.when(i), "to": z.when(j - 1), "n": j - i, "b": b[-1], "lo": b[-1] - half[-1], "hi": b[-1] + half[-1], "all": b})
    e = v - fits
    for q, c in enumerate(at):
        d = spells[q + 1]["all"] - spells[q]["all"]
        moved = (x[edge[q] : edge[q + 2]] @ d) ** 2
        noise = long_run((x[edge[q] : edge[q + 2]] @ d) * e[edge[q] : edge[q + 2]], usual_lags(n)) / max(moved.mean(), 1e-300)
        width = int(np.ceil(11.0 * noise / max(moved.mean(), 1e-300)))  # Bai (1997), 95%
        dates.append({"date": z.when(c), "lo": z.when(max(c - width - 1, 0)), "hi": z.when(min(c + width + 1, n - 1)), "change": float(d[-1])})
    p = tests[0]["p"]
    if found:
        a.said = f"{what[0].upper() + what[1:]} changed {'once' if found == 1 else f'{found} times'}: " + "; ".join(f"around {q['date']} (between {q['lo']} and {q['hi']}), by {fig(q['change'])}" for q in dates) + ". A series with the same memory and no break would rarely look like this."
    else:
        a.said = f"No break in {what} can be shown. A series with the same memory and no break looks like this {p:.0%} of the time. A small change could still be there."
    a.write = f"Sequential tests for structural breaks (Bai & Perron, 1998; statistics scaled by the long-run variance, p-values from 399 sieve bootstrap draws) {'indicated ' + str(found) + ' break' + ('s' if found > 1 else '') + ' in' if found else 'found no break in'} {what}, sup-F = {num(tests[0]['stat'])}, {p_text(p)}" + (": " + "; ".join(f"{q['date']}, 95% CI [{q['lo']}, {q['hi']}]" for q in dates) if found else "") + "."
    word = "Slope" if k == 2 else "Average"
    a.table("spells", "The spells", [("from", "From", "text"), ("to", "To", "text"), ("n", "Rows", "n"), ("b", word, "d3"), ("lo", "Low", "d3"), ("hi", "High", "d3")], [{q: r[q] for q in ("from", "to", "n", "b", "lo", "hi")} for r in spells], "Ranges allow for memory. They are a little too narrow, because the dates were chosen from the same data.")
    if dates:
        a.table("dates", "The dates", [("date", "First date of the new spell", "text"), ("lo", "Earliest", "text"), ("hi", "Latest", "text"), ("change", "Change", "d3")], dates)
    a.table("tests", "How many breaks", [("step", "", "text"), ("stat", "Value", "d2"), ("p", "p", "p")], tests, "p can never be below 1 in 400, because that is how many series were made.")
    draw(a, "series", name, z, {name: v, "Level by spell" if k == 1 else "Fit by spell": fits}, name, marks=[(c, "Break") for c in at])
    slow = float(np.corrcoef(e[1:], e[:-1])[0, 1])
    a.check("The series does not wander", slow < 0.9, f"Around its spells it keeps {max(slow, 0):.0%} of its level from row to row.", "" if slow < 0.9 else "A wandering series always seems to break. Test its changes.", "" if slow < 0.9 else "ts_kind")
    a.check("Spells are long enough", min(r["n"] for r in spells) >= 30, f"The shortest has {min(r['n'] for r in spells)} rows.", "" if min(r["n"] for r in spells) >= 30 else "Short spells give rough averages.")
    if found == most and most < 5:
        a.check("No more breaks were cut off", None, f"It stopped at {most}, the most you allowed.", "Allow more and see.")
    a.fact("breaks", "Breaks", found, "n")
    a.fact("p", "p of any break", p, "p")
    for i, q in enumerate(dates):
        a.fact(f"date{i + 1}", f"Break {i + 1}", q["date"], "text")
    a.limits = ["A date near a change is not its cause.", f"Breaks in the first or last {s['least']:.0%} of the data cannot be found.", "Slow change over years shows up here as one or two sudden breaks."]
    a.code = _code(s, "y" if s["source"] == "mine" else "name") + f"""n, h = len(y), {least}
miss = [((y[:t] - y[:t].mean())**2).sum() + ((y[t:] - y[t:].mean())**2).sum() for t in range(h, n - h + 1)]
print(d['date'].iloc[h + int(np.argmin(miss))])  # the first break in the average"""
    a.sources = ["Bai, J., & Perron, P. (1998). Estimating and testing linear models with multiple structural changes. Econometrica, 66(1), 47-78.", "Bai, J., & Perron, P. (2003). Computation and analysis of multiple structural change models. Journal of Applied Econometrics, 18(1), 1-22.", "Andrews, D. W. K. (1993). Tests for parameter instability and structural change with unknown change point. Econometrica, 61(4), 821-856.", "Bai, J. (1997). Estimation of a change point in multiple regression models. Review of Economics and Statistics, 79(4), 551-563."]


LOSS = (("square", "Squared misses"), ("size", "Size of the misses"))


@study("ts_compare", "timeseries", "Forecasts", "Which forecast is better, or can they not be told apart?", "Diebold-Mariano, Clark-West, Giacomini-White and the model confidence set", (In("actual", "What happened", takes=NUMERIC), In("cols", "Forecasts of it", "columns", takes=NUMERIC), In("date", "Date", takes=("date", "number", "scale", "text")), In("base", "Compare each with", takes=NUMERIC, optional=True, help="Empty: the first forecast"), In("ahead", "Made how many rows ahead", "number", 1, lo=1, hi=60, step=1, more=True), In("loss", "Judge by", "choice", "square", LOSS, more=True)), mistakes=("Calling the lowest average miss the winner without a test.", "Using Diebold-Mariano when one model holds the other inside it. Clark-West is made for that.", "Comparing forecasts made with data from after the date."), words="DM test forecast accuracy MCS nested models conditional predictive ability")
def ts_compare(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Compares forecasts by how far they missed, and says which differences are more than luck. Give the forecasts as they were made at the time, one column each."""
    cols = list(s["cols"])
    base = s["base"] or cols[0]
    cols = [base] + [c for c in cols if c != base]
    if len(cols) < 2:
        raise Cannot("Choose two forecasts or more")
    if len(cols) > 20:
        raise Cannot("Compare 20 forecasts at most")
    z = mine(f, [s["actual"], *cols], s["date"])
    z.d = z.d.dropna()
    n, h = len(z.d), int(s["ahead"])
    if n < max(30, 5 * h):
        raise Cannot(f"There are {n} dates with a value in every column. {max(30, 5 * h)} or more are needed")
    y, F = z.d.iloc[:, 0].to_numpy(float), z.d.iloc[:, 1:].to_numpy(float)
    if (F[:, 1:] == F[:, [0]]).all(0).any():
        raise Cannot("Two of the forecasts are the same")
    names = list(z.d.columns[1:])
    F, names = np.column_stack([F, F.mean(1)]), [*names, "Plain average of them"]
    e = y[:, None] - F
    loss = e**2 if s["loss"] == "square" else np.abs(e)
    mean = loss.mean(0)
    rows = []
    for j, name in enumerate(names):
        r = {"name": name, "loss": mean[j] ** 0.5 if s["loss"] == "square" else mean[j], "gain": 1 - mean[j] / mean[0], "bias": e[:, j].mean(), "dm": None, "p": None, "cw": None, "gw": None}
        if j:
            d = loss[:, 0] - loss[:, j]
            u = d - d.mean()
            v = (u @ u + 2 * sum(u[q:] @ u[:-q] for q in range(1, h))) / n  # misses of forecasts h ahead overlap for h - 1 rows
            v = v if v > 0 else long_run(u, h - 1)
            fix = ((n + 1 - 2 * h + h * (h - 1) / n) / n) ** 0.5  # Harvey, Leybourne and Newbold (1997)
            r["dm"] = float(d.mean() / (v / n) ** 0.5 * fix)
            r["p"] = t_p(r["dm"], n - 1)
            r["cw"] = clark_west(y, F[:, 0], F[:, j], h - 1 + usual_lags(n) * (h > 1))
            # Giacomini and White (2006): could the last difference have told which would be better next?
            w = np.column_stack([d[h:], d[h:] * d[:-h]])
            S = w.T @ w / len(w) if h == 1 else _spread(w, 2 * h - 2)
            r["gw"] = float(stats.chi2.sf(len(w) * w.mean(0) @ np.linalg.pinv(S) @ w.mean(0), 2))
        rows.append(r)
    mcs = MCS(pd.DataFrame(loss, columns=range(len(names))), size=0.1, reps=1000, block_size=max(int(n ** (1 / 3)), h), seed=1)
    mcs.compute()
    pv = mcs.pvalues["Pvalue"]
    for j, r in enumerate(rows):
        r["set"] = float(pv.loc[j])
        r["in"] = "yes" if r["set"] > 0.1 else "no"
    best = min(rows, key=lambda r: r["loss"])
    stay = [r["name"] for r in rows if r["in"] == "yes"]
    a.said = f"\"{best['name']}\" missed by the least, {fig(best['loss'])} on average. " + (f"But {len(stay)} of the {len(rows)} cannot be told apart from the best: {', '.join(stay)}." if len(stay) > 1 else "It is better than all the others by more than luck.") + (f" Against \"{names[0]}\" its gain is {best['gain']:.1%} ({p_text(best['p'])})." if best["p"] is not None else "")
    a.write = f"Over {n} forecasts, {best['name']} had the lowest {'root mean squared' if s['loss'] == 'square' else 'mean absolute'} error ({fig(best['loss'])})" + (f"; the Diebold-Mariano test against {names[0]} gave t({n - 1}) = {num(best['dm'])}, {p_text(best['p'])}" if best["p"] is not None else "") + f". The 90% model confidence set contained {len(stay)} of {len(rows)} forecasts."
    a.table("forecasts", "The forecasts, best first", [("name", "Forecast", "text"), ("loss", "Typical miss" if s["loss"] == "square" else "Average miss", "d3"), ("gain", f"Gain on {names[0]}", "pct"), ("bias", "Too low by", "d3"), ("dm", "DM t", "d2"), ("p", "p", "p"), ("cw", "p, if it holds the other inside it", "p"), ("gw", "p, better at some times", "p"), ("in", "Among the best", "text")], sorted(rows, key=lambda r: r["loss"]), f"Each is compared with {names[0]}. The third p is one-sided (Clark and West), for a model that contains the first. \"Among the best\" is the 90% set of Hansen, Lunde and Nason.")
    a.chart("loss", "How far each missed", "bars", items=[{"label": r["name"], "value": r["loss"]} for r in sorted(rows, key=lambda r: r["loss"])], ylabel="Miss", **{"as": "d2"})
    draw(a, "score", f"Running gain on {names[0]}", z, {names[j]: np.cumsum(loss[:, 0] - loss[:, j]) for j in range(1, min(len(names), 7))}, "Up is better")
    bad = []
    for j, r in enumerate(rows):
        b, V, _ = hac(e[:, j], np.empty((n, 0)), h - 1 + usual_lags(n))
        if t_p(b[0] / V[0, 0] ** 0.5, n - 1) < 0.05 / len(rows):
            bad.append(r["name"])
    a.check("No forecast is always too high or too low", not bad, "None leans to one side." if not bad else f"These lean to one side: {', '.join(bad)}.", "" if not bad else "Taking the average miss off would make them better at once.")
    avg = rows[-1]
    a.check("One model beats the plain average of all", avg["loss"] > best["loss"], f"The plain average of the forecasts misses by {fig(avg['loss'])}, the best single one by {fig(min(r['loss'] for r in rows[:-1]))}.", "" if avg["loss"] > best["loss"] else "Use the average. It is hard to beat.")
    a.check("Enough forecasts", n >= 100, f"There are {n}.", "" if n >= 100 else "With few forecasts large differences can be luck, and small ones cannot be seen.")
    a.fact("best", "Best", best["name"], "text")
    a.fact("loss", "Its typical miss", best["loss"], "d3")
    a.fact("p", f"p against {names[0]}", best["p"], "p")
    a.fact("set", "Among the best", len(stay), "n")
    if len(cols) == 2:
        a.fact("pair", "p of the two forecasts", rows[1]["p"], "p")
    a.limits = ["The past decided which was better. Times can change.", "It assumes that each forecast was made without knowing what came after."]
    a.code = f"""import pandas as pd, numpy as np
from scipy import stats
d = pd.read_csv("data.csv")[{[s['actual'], *cols]!r}].dropna().to_numpy()
e = d[:, [0]] - d[:, 1:]
x = {'e**2' if s['loss'] == 'square' else 'np.abs(e)'}; x = x[:, 0] - x[:, 1]; n = len(x)
t = x.mean() / (x.var() / n)**.5 * ((n - 1) / n)**.5  # Diebold-Mariano, one row ahead
print(t, 2 * stats.t.sf(abs(t), n - 1))"""
    a.sources = ["Diebold, F. X., & Mariano, R. S. (1995). Comparing predictive accuracy. Journal of Business & Economic Statistics, 13(3), 253-263.", "Harvey, D., Leybourne, S., & Newbold, P. (1997). Testing the equality of prediction mean squared errors. International Journal of Forecasting, 13(2), 281-291.", CW, "Giacomini, R., & White, H. (2006). Tests of conditional predictive ability. Econometrica, 74(6), 1545-1578.", "Hansen, P. R., Lunde, A., & Nason, J. M. (2011). The model confidence set. Econometrica, 79(2), 453-497."]


def _spread(w: np.ndarray, lags: int) -> np.ndarray:
    s = w.T @ w
    for j in range(1, lags + 1):
        c = w[j:].T @ w[:-j]
        s = s + (1 - j / (lags + 1)) * (c + c.T)
    return s / len(w)


@njit(cache=True)
def _ratios(r: np.ndarray, spans: np.ndarray) -> np.ndarray:
    """For each row of returns and each span, how large the t of the variance ratio is, robust to wild spells (Lo and MacKinlay 1988)."""
    rows, n = r.shape
    out = np.empty((rows, len(spans)))
    for i in range(rows):
        e = r[i] - r[i].mean()
        s = e * e
        total = s.sum()
        for j in range(len(spans)):
            k = spans[j]
            ratio, var = 0.0, 0.0
            for q in range(1, k):
                w = 2 * (k - q) / k
                ratio += w * (e[q:] * e[:-q]).sum() / total
                var += w * w * (s[q:] * s[:-q]).sum() / total**2
            out[i, j] = ratio / np.sqrt(var)
    return out


@njit(cache=True)
def _hurst(r: np.ndarray, sizes: np.ndarray) -> np.ndarray:
    """The slope of how far a running total strays against the length of the stretch, straight drifts taken out (Peng and others 1994)."""
    out = np.empty(len(r))
    lx = np.log(sizes.astype(np.float64))
    for i in range(len(r)):
        y = np.cumsum(r[i] - r[i].mean())
        ly = np.empty(len(sizes))
        for j in range(len(sizes)):
            m = sizes[j]
            t = np.arange(m) - (m - 1) / 2
            tt, total, count = (t * t).sum(), 0.0, 0
            for b in range(0, len(y) - m + 1, m):
                p = y[b : b + m]
                c = p - p.mean()
                total += (c * c).sum() - (c * t).sum() ** 2 / tt
                count += m
            ly[j] = 0.5 * np.log(total / count)
        out[i] = ((lx - lx.mean()) * (ly - ly.mean())).sum() / ((lx - lx.mean()) ** 2).sum()
    return out


@study("ts_random", "timeseries", "One series", "Is it random, or does the past say something about the next step?", "Variance ratio with wild bootstrap, runs test and Hurst exponent", (*ONE, In("level", "The column holds prices or levels", "flag", False, when=MINE, help="Then changes in logs are tested")), needs_data=False, mistakes=("Reading a Hurst number above 0.5 as proof of trends. Pure noise gives 0.45 to 0.60 all the time.", "Testing many shares and reporting the one that is not random."), words="random walk efficient market hypothesis Lo MacKinlay variance ratio runs Hurst DFA autocorrelation")
def ts_random(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Asks whether steps follow each other by more than chance. If they do not, longer moves are as wide as the single steps add up to. It allows for calm and wild spells, which are not the same as being predictable."""
    level = s["level"] if s["source"] == "mine" else s["take"] == "price"
    z, name, v = one(f, s, 100)
    if level:
        if s["source"] == "mine" and (v <= 0).any():
            raise Cannot(f"{name} has values of 0 or below, so changes in logs cannot be taken. If it already holds returns, switch the setting off")
        v = np.diff(np.log(v) if s["source"] == "mine" else v) * 100
        z.d = z.d.iloc[1:]
    n = len(v)
    spans = np.array([k for k in (2, 4, 8, 16) if k <= n // 6])
    rng = np.random.default_rng(1)
    t = _ratios(v[None, :], spans)[0]
    e = v - v.mean()
    flips = rng.choice([-1.0, 1.0], (999, n))
    fake = np.abs(_ratios(np.ascontiguousarray(e * flips), spans))
    p = float((1 + (fake.max(1) >= np.abs(t).max()).sum()) / 1000)
    ratio = [1 + sum(2 * (k - q) / k * (e[q:] @ e[:-q]) / (e @ e) for q in range(1, k)) for k in spans]
    up = v[v != np.median(v)] > np.median(v)
    n1, n2, runs = int(up.sum()), int((~up).sum()), int(1 + (up[1:] != up[:-1]).sum())
    mu = 2 * n1 * n2 / (n1 + n2) + 1
    zr = (runs - mu) / ((mu - 1) * (mu - 2) / (n1 + n2 - 1)) ** 0.5
    pr = float(2 * stats.norm.sf(abs(zr)))
    sizes = np.unique(np.geomspace(10, n // 4, 12).astype(int))
    hurst = float(_hurst(v[None, :], sizes)[0])
    noise = _hurst(np.ascontiguousarray(e[np.argsort(rng.random((499, n)), axis=1)]), sizes)
    band = np.quantile(noise, [0.025, 0.975])
    ph = float(min(1, 2 * min((1 + (noise <= hurst).sum()), (1 + (noise >= hurst).sum())) / 500))
    first = float((e[1:] @ e[:-1]) / (e @ e))
    way = "moves tend to go on" if ratio[int(np.argmax(np.abs(t)))] > 1 else "moves tend to turn back"
    a.said = f"{name} {'is not random' if p < 0.05 else 'looks random'}: " + (f"{way} by more than chance ({p_text(p)})." if p < 0.05 else f"nothing in its past steps says more about the next than chance would ({p_text(p)}).") + f" One step up is followed by {abs(first):.1%} of itself {'in the same' if first > 0 else 'in the other'} direction. The Hurst number is {num(hurst)}, and the same steps in random order give {num(band[0])} to {num(band[1])}."
    a.write = f"The variance ratios at {', '.join(map(str, spans))} periods were {', '.join(num(q) for q in ratio)}; the joint wild-bootstrap test {'rejected' if p < 0.05 else 'did not reject'} a random walk, max |z| = {num(float(np.abs(t).max()))}, {p_text(p)}, N = {n}."
    each = (1 + (fake >= np.abs(t)).sum(0)) / 1000
    a.table("ratios", "How wide longer moves are against single steps", [("k", f"{z.every.capitalize()}s", "n"), ("vr", "Ratio (1 is random)", "d3"), ("t", "z", "d2"), ("p", "p", "p")], [{"k": int(k), "vr": q, "t": u, "p": float(w)} for k, q, u, w in zip(spans, ratio, t, each, strict=True)], f"Above 1 moves go on, below 1 they turn back. All spans together: {p_text(p)}, which is the one to report.")
    a.table("others", "Two other looks", [("test", "", "text"), ("v", "Value", "d3"), ("p", "p", "p"), ("says", "What it says", "text")], [{"test": "Runs above and below the middle", "v": runs, "p": pr, "says": f"{mu:.0f} would be expected"}, {"test": "Hurst number", "v": hurst, "p": ph, "says": f"Steps in random order give {num(band[0])} to {num(band[1])}"}])
    a.chart("ratios", "Longer moves against single steps", "path", series=[{"label": name, "points": [{"x": int(k), "y": q, "lo": q - w, "hi": q + w} for k, q, w in zip(spans, ratio, [abs((q - 1) / u) * float(np.quantile(fake[:, i], 0.95)) if u else 0.0 for i, (q, u) in enumerate(zip(ratio, t, strict=True))], strict=True)]}], xlabel=f"{z.every.capitalize()}s", ylabel="Ratio", ribbon=False)
    a.chart("hurst", "Hurst number of the same steps in random order", "hist", values=np.round(noise, 4).tolist(), xlabel="Hurst number", normal=False, mark=hurst)
    a.check("The Hurst number is outside what noise gives", None, f"It is {num(hurst)}. Noise of this length gives {num(band[0])} to {num(band[1])}. " + ("It is inside." if band[0] <= hurst <= band[1] else "It is outside, but waves of calm and wild days alone can do that."), "Never report it without this range.")
    a.check("Worth something after costs", None, "Not tested. A link this small is often less than the cost of trading on it.")
    if z.every == "day":
        a.check("Daily steps are not stale prices", None, "Shares that trade rarely, and indexes made of them, seem to go on for a day because some prices are old.")
    a.fact("p", "p, all spans", p, "p")
    a.fact("vr", f"Ratio at {spans[-1]}", ratio[-1], "d3")
    a.fact("hurst", "Hurst number", hurst)
    a.fact("runs_p", "p, runs", pr, "p")
    a.limits = ["Random here means that past steps do not help in a straight line. More complicated patterns can hide.", "Not random is not the same as profitable."]
    a.code = _code(s, "y" if s["source"] == "mine" else "name") + ("y = np.diff(np.log(y))\n" if level else "") + f"""e = y - y.mean()
for k in {spans.tolist()}:
    print(k, 1 + sum(2 * (k - q) / k * (e[q:] @ e[:-q]) / (e @ e) for q in range(1, k)))"""
    a.sources = ["Lo, A. W., & MacKinlay, A. C. (1988). Stock market prices do not follow random walks: Evidence from a simple specification test. Review of Financial Studies, 1(1), 41-66.", "Kim, J. H. (2006). Wild bootstrapping variance ratio tests. Economics Letters, 92(1), 38-43.", "Lo, A. W. (1991). Long-term memory in stock market prices. Econometrica, 59(5), 1279-1313.", "Peng, C.-K., Buldyrev, S. V., Havlin, S., Simons, M., Stanley, H. E., & Goldberger, A. L. (1994). Mosaic organization of DNA nucleotides. Physical Review E, 49(2), 1685-1689."]


@study("ts_parts", "timeseries", "One series", "What is trend and what is cycle?", "Trend and cycle by Hamilton and by Hodrick-Prescott", (*ONE, In("span", "How far a cycle reaches, in years", "number", 2, lo=0.5, hi=10, step=0.5, more=True, help="Hamilton uses 2 for business cycles and 5 for debt")), needs_data=False, mistakes=("Using the Hodrick-Prescott cycle to predict. It has seen the future.", "Finding cycles in the filter's output. It makes cycles out of noise."), words="Hamilton filter HP filter detrending business cycle output gap")
def ts_parts(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Splits a series into a slow part and what is left. Hamilton's way asks what could not have been foreseen two years earlier. The Hodrick-Prescott line is shown beside it, with the warning that it uses the future and makes cycles of its own."""
    z, name, v = one(f, s)
    n, per = len(v), max(z.year, 1)
    if per == 252:
        raise Cannot("Trend and cycle are about months and years. Use monthly or quarterly values")
    h, lags = max(1, round(s["span"] * per)), min(max(per, 1), 12)
    if n < h + lags + 3 * lags + 10:
        raise Cannot(f"{n} rows are too few to look {steps(h, z.every)} back. Use a longer series or a shorter reach")
    x = np.column_stack([v[lags - 1 - j : n - h - j] for j in range(lags)])
    y = v[h + lags - 1 :]
    c = np.column_stack([np.ones(len(y)), x])
    b = np.linalg.lstsq(c, y, rcond=None)[0]
    cyc = y - c @ b
    simple = v[h:] - v[:-h]
    smooth = 6.25 * per**4  # Ravn and Uhlig (2002): 1,600 for quarters, 129,600 for months
    hp, line = sm.tsa.filters.hpfilter(v, smooth)
    at = n - len(cyc)
    live = np.full(n, np.nan)  # the cycle as it would have been drawn on each day
    for t in np.unique(np.linspace(max(at, 3 * per), n - 1, min(200, n - at)).astype(int)):
        live[t] = sm.tsa.filters.hpfilter(v[: t + 1], smooth)[0][-1]
    ok = np.isfinite(live)
    redrawn = float(np.corrcoef(live[ok], hp[ok])[0, 1])
    now, sd = float(cyc[-1]), float(cyc.std(ddof=1))
    both = float(np.corrcoef(cyc, hp[at:])[0, 1])
    a.said = f"In the last {z.every} {name} was {fig(abs(now))} {'above' if now > 0 else 'below'} what could be foreseen {steps(h, z.every)} earlier, which is {num(abs(now) / sd, 1)} times its usual swing. The Hodrick-Prescott line says {fig(abs(float(hp[-1])))} {'above' if hp[-1] > 0 else 'below'}, but its last point is always redrawn: its cycle as seen at the time goes with the final one at only {num(redrawn)}."
    a.write = f"The cyclical component of {name} was extracted with the regression filter of Hamilton (2018), h = {h}, p = {lags}; its standard deviation was {fig(sd)}. It correlated {num(both)} with the cycle from the Hodrick-Prescott filter (lambda = {smooth:,.0f})."
    a.table("parts", "The two ways", [("way", "", "text"), ("sd", "Usual swing", "d3"), ("now", "Last value", "d3"), ("keep", f"Kept from {z.every} to {z.every}", "d2")], [{"way": "Hamilton", "sd": sd, "now": now, "keep": float(np.corrcoef(cyc[1:], cyc[:-1])[0, 1])}, {"way": f"Change over {steps(h, z.every)}", "sd": float(simple.std(ddof=1)), "now": float(simple[-1] - simple.mean()), "keep": float(np.corrcoef(simple[1:], simple[:-1])[0, 1])}, {"way": "Hodrick-Prescott", "sd": float(hp.std(ddof=1)), "now": float(hp[-1]), "keep": float(np.corrcoef(hp[1:], hp[:-1])[0, 1])}])
    draw(a, "trend", name, z, {name: v[at:], "Foreseen (Hamilton)": y - cyc, "Hodrick-Prescott line": line[at:]}, name, at)
    draw(a, "cycle", "The cycle", z, {"Hamilton": cyc, "Hodrick-Prescott": hp[at:]}, name, at, muted=("Hodrick-Prescott",))
    walk = np.cumsum(np.random.default_rng(1).normal(size=(200, n)), axis=1)
    fake = np.array([np.corrcoef(q[1:], q[:-1])[0, 1] for q in (sm.tsa.filters.hpfilter(w, smooth)[0] for w in walk[:50])])
    a.check("The Hodrick-Prescott cycle is more than its own making", None, f"Its cycle keeps {num(float(np.corrcoef(hp[1:], hp[:-1])[0, 1]))} of itself from row to row. Fed with a pure random walk, the same filter gives {num(float(fake.mean()))}.", "A smooth wave from this filter is no proof of a cycle.")
    a.check("Its last point can be trusted", redrawn > 0.9, f"Seen at the time and seen today, its cycles go together at {num(redrawn)}.", "" if redrawn > 0.9 else "Do not use it to judge where things stand now, or as a predictor.")
    a.check("The two ways tell the same story", both > 0.5, f"They go together at {num(both)}.", "" if both > 0.5 else "Say which one you use and why.")
    a.fact("now", "Last value of the cycle", now, "d3")
    a.fact("sd", "Usual swing", sd, "d3")
    a.fact("redrawn", "Hodrick-Prescott, then against now", redrawn)
    a.limits = ["Trend and cycle are ideas, not things in the data. Each way draws them differently.", f"Hamilton's cycle starts {steps(at, z.every)} into the data."]
    a.code = _code(s, "y" if s["source"] == "mine" else "name") + f"h, p, n = {h}, {lags}, len(y)\nX = np.column_stack([np.ones(n - h - p + 1)] + [y[p - 1 - j : n - h - j] for j in range(p)])\nY = y[h + p - 1:]\nprint((Y - X @ np.linalg.lstsq(X, Y, rcond=None)[0])[-1])"
    a.sources = ["Hamilton, J. D. (2018). Why you should never use the Hodrick-Prescott filter. Review of Economics and Statistics, 100(5), 831-843.", "Hodrick, R. J., & Prescott, E. C. (1997). Postwar U.S. business cycles: An empirical investigation. Journal of Money, Credit and Banking, 29(1), 1-16.", "Ravn, M. O., & Uhlig, H. (2002). On adjusting the Hodrick-Prescott filter for the frequency of observations. Review of Economics and Statistics, 84(2), 371-376."]


@study("ts_forecast", "timeseries", "Forecasts", "What comes next, and how sure is that?", "ARIMA and exponential smoothing against naive forecasts", (*ONE, In("ahead", "How many rows ahead", "number", 12, lo=1, hi=60, step=1)), needs_data=False, mistakes=("Showing a forecast without its range.", "Trusting a model that never had to beat \"the same as last time\".", "Expecting to forecast share prices this way."), words="ARIMA ETS forecasting Holt-Winters prediction interval naive seasonal AIC")
def ts_forecast(f: Frame, s: dict[str, Any], a: Answer) -> None:
    """Picks an ARIMA and a smoothing model by information criterion, makes them forecast the last part of the data without seeing it, beside "same as last time" and "same as last year", and uses the one that missed least. The ranges come from how far it really missed."""
    z, name, v = one(f, s, 40)
    v, shift = v[-800:], max(0, len(v) - 800)
    n, h, m = len(v), int(s["ahead"]), z.season
    m = m if 1 < m <= 12 and n >= 6 * m else 1
    test = max(h + 8, min(n // 4, 60 + h))
    if n - test < max(30, 3 * m):
        raise Cannot(f"{n} values are too few to hold back {test} and learn from the rest. Ask for fewer rows ahead")
    cut = n - test
    train = v[:cut]
    diffs = 0 if kpss_ok(train) else 1
    turn = 1 if m > 1 and _seasonal(np.diff(train) if diffs else train, m) else 0
    with warnings.catch_warnings(), threadpool_limits(1):  # many small fits: one thread each is far faster
        warnings.simplefilter("ignore")
        best_a, best_e = None, None
        orders = [(1, 0), (0, 1), (1, 1)] if turn else [(0, 0), (1, 0), (0, 1), (1, 1), (2, 1)]
        for p, q in orders:
            try:
                r = ARIMA(train, order=(p, diffs, q), seasonal_order=(0, 1, 1, m) if turn else (0, 0, 0, 0), trend="c" if diffs + turn == 0 else "t" if diffs + turn == 1 and not turn else "n").fit(method_kwargs={"maxiter": 30})
            except (ValueError, np.linalg.LinAlgError):
                continue
            if best_a is None or r.aicc < best_a.aicc:
                best_a = r
        for trend, damped in ((None, False), ("add", False), ("add", True)):
            try:
                r = ETSModel(pd.Series(train), error="add", trend=trend, damped_trend=damped, seasonal="add" if turn else None, seasonal_periods=m if turn else None, initialization_method="heuristic" if n >= 2 * m + 10 and len(train) >= 10 else "estimated").fit(disp=False, maxiter=200)
            except (ValueError, np.linalg.LinAlgError):
                continue
            if best_e is None or r.aicc < best_e.aicc:
                best_e = r
    origins = np.arange(cut, n - h + 1)
    paths: dict[str, np.ndarray] = {"Same as last time": np.repeat(v[origins - 1][:, None], h, 1), "Average so far": np.repeat((np.cumsum(v)[origins - 1] / origins)[:, None], h, 1)}
    if m > 1:
        paths["Same as last year" if m == z.year else "Same as last week"] = v[origins[:, None] - m + np.arange(h) % m]
    order = ""
    if best_a is not None:
        with threadpool_limits(1):
            full = best_a.apply(v)  # the numbers learned before the cut, moved along the data, never learned again
            states = [full.get_prediction(start=int(o), end=int(o) + h - 1, dynamic=0).predicted_mean for o in origins]
        o = best_a.model.order
        order = f"ARIMA({o[0]},{o[1]},{o[2]})" + (f"(0,1,1){m}" if turn else "")
        paths[order] = np.array(states)
    if best_e is not None:
        label = "Smoothing" + (", with a trend" if best_e.model.trend else "") + (", with seasons" if best_e.model.seasonal else "")
        paths[label] = _smooth(v, best_e, origins, h, m if turn else 1)
    truth = v[origins[:, None] + np.arange(h)]
    miss = {k: truth - q for k, q in paths.items()}
    size = {k: float((q**2).mean() ** 0.5) for k, q in miss.items()}
    lead = min(size, key=size.get)
    plain = [k for k in size if k.startswith(("Same", "Average"))]
    naive = min(plain, key=size.get)
    rows = []
    for k in sorted(size, key=size.get):
        d = (miss[naive] ** 2).mean(1) - (miss[k] ** 2).mean(1)
        p = None
        if k != naive and d.std() > 0:
            b, V, _ = hac(d, np.empty((len(d), 0)), min(h - 1 + usual_lags(len(d)), len(d) // 2))
            p = t_p(b[0] / V[0, 0] ** 0.5, max(len(d) // h, 2) - 1)
        rows.append({"way": k, "one": float((miss[k][:, 0] ** 2).mean() ** 0.5), "all": size[k], "gain": 1 - size[k] / size[naive], "p": p})
    # the range for each step ahead comes from the misses on unseen dates, the middle one for more certainty, never narrower further out
    wide = {q: np.maximum.accumulate(np.array([np.sort(np.abs(miss[lead][:, j]))[min(len(origins) - 1, int(np.ceil(q * (len(origins) + 1))) - 1)] for j in range(h)])) for q in (0.8, 0.95)}
    half = len(origins) // 2
    held = np.maximum.accumulate(np.array([np.sort(np.abs(miss[lead][:half, j]))[min(half - 1, int(np.ceil(0.8 * (half + 1))) - 1)] for j in range(h)]))
    kept = float((np.abs(miss[lead][half:]) <= held).mean())
    if lead == order:
        ahead = best_a.apply(v).forecast(h)
    elif lead.startswith("Smoothing"):
        ahead = _smooth(v, best_e, np.array([n]), h, m if turn else 1)[0]
    else:
        ahead = np.repeat(v[-1] if lead == "Same as last time" else v.mean(), h) if not lead.startswith(("Same as last y", "Same as last w")) else v[n - m + np.arange(h) % m]
    last = z.d.index[-1]
    if z.every == "row":
        future = [f"{float(last) + (j + 1) * float(np.median(np.diff(z.d.index.to_numpy(float)))):g}" for j in range(h)]
    else:
        end = bool(getattr(last, "is_month_end", False))
        step = {"day": pd.offsets.BDay(), "week": pd.DateOffset(weeks=1), "month": pd.offsets.MonthEnd() if end else pd.DateOffset(months=1), "quarter": pd.offsets.QuarterEnd() if end else pd.DateOffset(months=3), "year": pd.DateOffset(years=1)}[z.every]
        future = [(last + (j + 1) * step).strftime("%Y-%m-%d") for j in range(h)]
    good = lead not in plain
    sure = next((r["p"] for r in rows if r["way"] == lead), None)
    a.said = f"The best guess for {name} {steps(h, z.every)} ahead is {fig(float(ahead[-1]))}, and four times in five it should fall between {fig(float(ahead[-1] - wide[0.8][-1]))} and {fig(float(ahead[-1] + wide[0.8][-1]))}. On unseen dates " + (f"{lead} missed {next(r['gain'] for r in rows if r['way'] == lead):.0%} less than \"{naive.lower()}\"" + (", more than luck." if sure is not None and sure < 0.05 else ", which could be luck.") if good else f"no model beat \"{naive.lower()}\", so that is the forecast.")
    a.write = f"Forecasts of {name} were made with {lead if good else 'the ' + naive.lower() + ' rule'}, which had the lowest root mean squared error ({fig(size[lead])}) over {len(origins)} rolling origins held back from estimation. The {h}-step forecast is {fig(float(ahead[-1]))}, 80% interval [{fig(float(ahead[-1] - wide[0.8][-1]))}, {fig(float(ahead[-1] + wide[0.8][-1]))}], from the empirical distribution of held-back errors."
    a.table("ahead", "What comes next", [("date", "Date", "text"), ("v", "Best guess", "d2"), ("lo", "Low (80%)", "d2"), ("hi", "High (80%)", "d2"), ("lo95", "Low (95%)", "d2"), ("hi95", "High (95%)", "d2")], [{"date": d, "v": float(q), "lo": float(q - e8), "hi": float(q + e8), "lo95": float(q - e9), "hi95": float(q + e9)} for d, q, e8, e9 in zip(future, ahead, wide[0.8], wide[0.95], strict=True)], "Ranges are how far this way of forecasting really missed on dates it had not seen.")
    a.table("ways", "Tried on unseen dates", [("way", "Forecast", "text"), ("one", "Miss, one row ahead", "d3"), ("all", f"Miss, all {h} rows", "d3"), ("gain", "Better than the best simple rule", "pct"), ("p", "p", "p")], rows, f"{len(origins)} starting points in the last {test} rows. The models learned only from what came before.")
    show = min(n, 5 * h + 40)
    if z.every == "row":
        a.chart("ahead", name, "xy", points=[], xlabel="Time", ylabel=name, lines=[{"label": name, "points": [{"x": float(z.d.index[shift + i]), "y": float(v[i])} for i in range(n - show, n)]}, {"label": "Forecast", "points": [{"x": float(d), "y": float(q)} for d, q in zip(future, ahead, strict=True)], "dash": True}], band=[{"x": float(d), "lo": float(q - e), "hi": float(q + e)} for d, q, e in zip(future, ahead, wide[0.8], strict=True)])
    else:
        a.chart("ahead", name, "line", rows=[{"date": z.when(shift + i), "s0": float(v[i])} for i in range(n - show, n)] + [{"date": d, "s1": float(q), "lo": float(q - e), "hi": float(q + e)} for d, q, e in zip(future, ahead, wide[0.8], strict=True)], series=[{"key": "s0", "label": name}, {"key": "s1", "label": "Forecast", "dash": True}], ylabel=name, band={"lo": "lo", "hi": "hi"})
    a.chart("ways", "How far each missed on unseen dates", "bars", items=[{"label": r["way"], "value": r["all"]} for r in rows], ylabel="Miss", **{"as": "d2"})
    a.check("A model beats the simple rules", good and sure is not None and sure < 0.05 or (None if good else False), f"The best is {lead}." + (f" Its lead could be luck ({p_text(sure)})." if good and not (sure is not None and sure < 0.05) else ""), "" if good else "Use the simple rule. That is a finding, not a failure.")
    a.check("The ranges keep their promise", 0.65 <= kept <= 0.95, f"Ranges of 80% set on the first half of the unseen dates held {kept:.0%} of the second half.", "" if 0.65 <= kept <= 0.95 else "The series has become " + ("wilder" if kept < 0.65 else "calmer") + ". Do not trust the width of the ranges.")
    a.check("Enough unseen dates", len(origins) >= 20, f"{len(origins)} starting points, which overlap.", "" if len(origins) >= 20 else "The misses rest on few cases, so the ranges are rough, and the 95% range is just the largest miss seen.")
    a.fact("next", f"Best guess, {steps(h, z.every)} ahead", float(ahead[-1]), "d3")
    a.fact("way", "Forecast by", lead, "text")
    a.fact("miss", "Typical miss", size[lead], "d3")
    a.fact("kept", "80% ranges held", kept, "pct")
    a.limits = ["It carries the past forward. It knows nothing about what has not happened before.", "The best of several ways looks a little better on these dates than it will be."]
    a.code = _code(s, "y" if s["source"] == "mine" else "name") + (f"from statsmodels.tsa.arima.model import ARIMA\nfit = ARIMA(y[:{cut}], order={best_a.model.order}, seasonal_order={best_a.model.seasonal_order}, trend={best_a.model.trend!r}).fit()\nprint(fit.apply(y).forecast({h}))" if lead == order else f"# {lead}, {h} rows ahead\nprint(y[-1])" if lead == "Same as last time" else f"print(y.mean())  # {lead}" if lead == "Average so far" else f"print(y[-{m}:])  # {lead}" if not lead.startswith("Smoothing") else f"from statsmodels.tsa.exponential_smoothing.ets import ETSModel\nfit = ETSModel(y, trend={best_e.model.trend!r}, damped_trend={best_e.model.damped_trend}, seasonal={best_e.model.seasonal!r}, seasonal_periods={m if turn else None}).fit()\nprint(fit.forecast({h}))  # learned from all rows, so a little different")
    a.sources = ["Hyndman, R. J., & Athanasopoulos, G. (2021). Forecasting: Principles and practice (3rd ed.). OTexts.", "Box, G. E. P., & Jenkins, G. M. (1970). Time series analysis: Forecasting and control. Holden-Day.", "Makridakis, S., Spiliotis, E., & Assimakopoulos, V. (2020). The M4 competition: 100,000 time series and 61 forecasting methods. International Journal of Forecasting, 36(1), 54-74."]


def kpss_ok(v: np.ndarray) -> bool:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return bool(kpss(v, regression="c", nlags="auto")[1] >= 0.05)


def _seasonal(v: np.ndarray, m: int) -> bool:
    """Do places in the season differ by more than chance?"""
    v = v[len(v) % m :].reshape(-1, m)
    v = v - v.mean(1, keepdims=True)
    return bool(stats.friedmanchisquare(*v.T).pvalue < 0.01) if m > 2 and len(v) > 2 else False


def _smooth(v: np.ndarray, r: Any, origins: np.ndarray, h: int, m: int) -> np.ndarray:
    """Forecasts of a fitted smoothing model from many starting points in one pass, its numbers kept as learned."""
    q = r.params if isinstance(r.params, dict) else dict(zip(r.model.param_names, np.asarray(r.params), strict=False))
    al, be, ga, ph = (float(q.get(k, d)) for k, d in (("smoothing_level", 0), ("smoothing_trend", 0), ("smoothing_seasonal", 0), ("damping_trend", 1)))
    level = float(r.initial_level)
    slope = float(r.initial_trend) if r.model.trend else 0.0
    turn = list(np.asarray(r.initial_seasonal, float)) if m > 1 else [0.0]  # oldest first
    out, want = np.empty((len(origins), h)), {int(o): i for i, o in enumerate(origins)}
    grow = np.cumsum(ph ** np.arange(1, h + 1)) if r.model.trend else np.zeros(h)
    for t in range(len(v) + 1):
        if t in want:
            out[want[t]] = level + slope * grow + np.array([turn[j % m] for j in range(h)])
        if t < len(v):
            e = v[t] - (level + ph * slope + turn[0])
            level, slope = level + ph * slope + al * e, ph * slope + be * e if r.model.trend else 0.0
            turn = [*turn[1:], turn[0] + ga * e] if m > 1 else turn
    return out


from . import _together  # noqa: E402, F401  the studies of several series register themselves here
