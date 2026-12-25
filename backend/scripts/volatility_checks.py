"""Checks the Volatility lab against things it did not make: known answers, other libraries, an exchange's own index, a real fund.

    .venv/bin/python scripts/volatility_checks.py            # everything, about a minute
    .venv/bin/python scripts/volatility_checks.py surface    # those with this word in the name

Each prints what it found and whether that is inside its bound. The last ones need the downloaded files."""

from __future__ import annotations

import math
import sys
import time
import warnings
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
warnings.filterwarnings("ignore")

from app.services.vol_lab.core import (
    board,
    cboe,
    chains,
    forecast,
    implied,
    links,
    looks,
    models,
    sizing,
)
from app.services.vol_lab.core.panel import Panel, _day_variance, panel
from app.services.vol_lab.core.subject import subject

CHECKS: list[tuple[str, Callable[[], tuple[bool, str]]]] = []
GARCH = {"garch": 0, "gjr": 1}


def check(fn):
    CHECKS.append((fn.__name__, fn))
    return fn


@check
def measures_find_a_known_volatility():
    """Prices made with 32% a year, 2,000 steps a day, a fifth of the variance at night."""
    rng = np.random.default_rng(1)
    day = 0.32**2 / 252
    n, steps = 1500, 2000
    x = np.cumsum(rng.normal(0, math.sqrt(0.8 * day / steps), (n, steps)), 1)
    night = rng.normal(0, math.sqrt(0.2 * day), n)
    o = np.cumsum(night + np.r_[0, x[:-1, -1]])
    bars = [np.asfortranarray(np.exp(v)[:, None]) for v in (o, o + np.maximum(x.max(1), 0), o + np.minimum(x.min(1), 0), o + x[:, -1])]
    got = {k: math.sqrt(np.nanmean(_day_variance(*bars, i)) * 252) for i, k in enumerate(("closes", "Parkinson", "Garman and Klass", "Rogers and Satchell"))}
    return all(abs(v / 0.32 - 1) < 0.04 for v in got.values()), ", ".join(f"{k} {v:.1%}" for k, v in got.items())


@check
def garch_equals_the_arch_library():
    from arch import arch_model

    r, v = _garch(5000)
    worst = 0.0
    for way in GARCH.values():
        _, p = models.garch(way, r, v, np.array([1]))
        q = arch_model(r * 100, mean="Zero", vol="GARCH", p=1, o=way, q=1).fit(disp="off").params
        theirs = [q["alpha[1]"], q["beta[1]"], *([q["gamma[1]"]] if way else [])]
        worst = max(worst, *(abs(a - b) for a, b in zip(p[: len(theirs)], theirs, strict=True)))
    return worst < 0.02, f"largest difference in a parameter {worst:.4f}"


def _garch(n: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    a, b, g, base = 0.03, 0.9, 0.1, 1.5e-4
    x, r, s = base, np.empty(n), np.empty(n)
    for i in range(n):
        s[i] = x
        r[i] = math.sqrt(x) * rng.standard_normal()
        x = base * (1 - a - b - g / 2) + a * r[i] ** 2 + b * x + (g * r[i] ** 2 if r[i] < 0 else 0)
    return r, s * np.exp(rng.normal(-0.125, 0.5, n))


@check
def har_equals_statsmodels():
    import statsmodels.api as sm

    r, v = _garch(2000)
    x, y = models.har_inputs(v, r, np.zeros(len(v)), "har"), models.outcome(v, 5)
    i = models.LEAST + models.REFIT * 5
    ok = np.isfinite(x).all(1) & np.isfinite(y)
    ok[i - 4 :] = False
    theirs = float(np.exp(sm.OLS(np.log(y[ok]), x[ok]).fit().predict(x[i : i + 1])[0]))
    ours = float(models.regress(x, y, 5)[i])
    return abs(ours / theirs - 1) < 1e-4, f"{ours:.8f} against {theirs:.8f}"


@check
def states_equal_hmmlearn():
    from hmmlearn.hmm import GaussianHMM

    from app.services.shared import regimes
    from app.services.vol_lab.core import states

    x = states.inputs(subject("SPY"))[["fast", "falls"]]
    v = ((x - x.mean()) / x.std(ddof=0)).to_numpy(float)
    a, b = (GaussianHMM(n_components=3, n_iter=250, tol=1e-4, min_covar=1e-5, random_state=82) for _ in range(2))
    a.fit(v)
    regimes._fit(b, v)
    off = float(max(np.abs(a.means_ - b.means_).max(), np.abs(a.transmat_ - b.transmat_).max(), np.abs(a.covars_ - b.covars_).max()))
    return off < 1e-8, f"largest difference in a setting {off:.0e}"


@check
def surface_prices_and_back():
    rng = np.random.default_rng(1)
    k, t, s = rng.uniform(-0.8, 0.8, 50_000), rng.uniform(0.01, 2, 50_000), rng.uniform(0.05, 2, 50_000)
    p = np.array([implied.black(a, b * b * c, a > 0) for a, b, c in zip(k, s, t, strict=True)])
    ok = p > 1e-7
    off = float(np.abs(implied.implied(p, k, t, k > 0) - s)[ok].max())
    return off < 1e-8, f"largest miss {off:.1e} over {int(ok.sum()):,} options"


@check
def surface_has_no_arbitrage():
    """On a dense grid of every smile kept for the last day; the chances add up to one and average the forward."""
    bad, total, off, mean = 0, 0, 0.0, 0.0
    for key in [x["key"] for x in chains.listing() if not x["key"].startswith("mine:")][:60]:
        try:
            got = chains.fits(key)
        except ValueError:
            continue
        for s in got:
            total += 1
            bad += not s.clean
            w = s.atm * math.sqrt(s.years)
            g = np.linspace(-14 * w, 10 * w, 6001)
            d = implied.density(s.p, g)
            off, mean = max(off, abs(np.trapezoid(d, g) - 1)), max(mean, abs(np.trapezoid(d * np.exp(g), g) - 1))
    return bad == 0 and off < 0.01 and mean < 0.01, f"{bad} of {total} smiles can be arbitraged; chances add up to one within {off:.4f}, forward within {mean:.4f}"


@check
def our_index_equals_india_vix():
    j = pd.concat([chains.history("NIFTY")["free"], cboe.index("INDIAVIX") / 100], axis=1, join="inner").dropna()
    gap, cor = float((j.iloc[:, 0] - j.iloc[:, 1]).abs().median() * 100), float(j.corr().iloc[0, 1])
    return gap < 1 and cor > 0.98, f"{gap:.2f} points apart on a usual day, correlation {cor:.3f}, {len(j):,} days"


@check
def futures_rebuild_a_real_fund():
    s, f = subject("VXX"), cboe.steady()
    j = pd.concat([pd.Series(np.expm1(s.r), s.dates).iloc[1:], f["held"]], axis=1, join="inner").dropna()
    a, b = ((1 + j).prod() ** (252 / len(j)) - 1).tolist()
    return abs(a - b) < 0.03, f"VXX {a:.1%} a year, rebuilt {b:.1%}, over {len(j):,} days"


def _cut(p: Panel, t: int) -> Panel:
    return replace(p, dates=p.dates[:t], open=p.open[:t], high=p.high[:t], low=p.low[:t], close=p.close[:t], dollars=p.dollars[:t])


@check
def nothing_looks_ahead():
    """Every forecast, rank and barometer reading made again from prices that end 300 days earlier."""
    p = panel("coin")
    t = len(p.dates) - 300
    full, short = forecast.make(p), forecast.make(_cut(p, t))
    off = max(float(np.nanmax(np.abs(full.said[h][:t] / short.said[h] - 1))) for h in forecast.HORIZONS)
    x = np.random.default_rng(2).normal(size=3000).cumsum()
    same = np.allclose(looks.place(x, 756, 252)[:2500], looks.place(x[:2500], 756, 252), equal_nan=True)
    r, v = _garch(3000)
    whole, part = (models.garch(1, r[:n], v[:n], np.array([5]))[0][0] for n in (3000, 2700))
    g = float(np.nanmax(np.abs(whole[:2700] / part - 1)))
    return off < 1e-3 and same and g < 1e-6, f"forecasts differ by at most {off:.1e}, GARCH by {g:.1e}, ranks {'the same' if same else 'differ'}"


@check
def ranges_hold_what_they_say():
    got = []
    for seed in range(6):
        r, v = _garch(5000, seed)
        y = models.outcome(v, 5)
        f = models.level(models.regress(models.har_inputs(v, r, np.zeros(len(v)), "har"), y, 5), y, 5)
        b, ok = models.bands(f, y, 5), np.isfinite(f) & np.isfinite(y)
        ok[:1200] = False
        got.append(((y >= b[:, 0]) & (y <= b[:, 4]))[ok].mean())
    m = float(np.mean(got))
    return abs(m - 0.9) < 0.015, f"a 90% range held {m:.1%} of the time on made-up markets"


@check
def equal_methods_are_not_ranked():
    """Five methods that are equally good: how often one is thrown out of the set at 10%."""
    rng = np.random.default_rng(3)
    out = np.mean([(models.confidence_set(rng.gamma(1, 1, (600, 5)), 10, 300, s) < 0.1).any() for s in range(200)])
    return out < 0.16, f"one was thrown out {out:.0%} of the time, 10% is right"


@check
def spillovers_only_where_there_are_some():
    rng = np.random.default_rng(0)
    x = np.zeros((1500, 4))
    for i in range(1, 1500):
        x[i] = 0.5 * x[i - 1] + rng.standard_normal(4)
    y = x.copy()
    for i in range(1, 1500):
        y[i, 1] = 0.5 * y[i - 1, 1] + 0.6 * y[i - 1, 0] + rng.standard_normal()
    a, b = links.spillover(x), links.spillover(y)
    off = ~np.eye(4, dtype=bool)
    false = int((a["low"] > a["chance"])[off].sum())
    return false <= 1 and b["low"][1, 0] > b["chance"][1, 0], f"{false} of 12 found where none was; the planted one was {'found' if b['low'][1, 0] > b['chance'][1, 0] else 'missed'}"


@check
def a_day_later_is_not_better():
    """The steady-risk rule read a further day late. A rule that peeks loses much of its result by this."""
    s = subject("SPY")
    v = np.sqrt(s.said[5] * 252)
    k = int(np.argmax(np.isfinite(v)))
    r, zero = np.expm1(s.r[k:]), np.zeros(len(s.r) - k)
    w = sizing.exposures(v[k:], 0.12, 1.5, 0.1, 5)
    sharpe = lambda z: sizing.figures(sizing.ran(z, r, zero, 3e-4)[0][1:], zero[1:])["sharpe"]
    a, b = sharpe(w), sharpe(np.r_[w[0], w[:-1]])
    return abs(a - b) < 0.06, f"Sharpe {a:.3f}, a day later {b:.3f}"


@check
def studio_makes_the_same_line():
    """The steady-risk rule as the code sent to Studio, run by Studio's own engine, against ours."""
    from app.services.studio_v3.core import backtest
    from app.services.studio_v3.core.spec import Settings, Strategy
    from app.services.vol_lab import send
    from app.services.vol_lab.pages import Ctx
    from app.services.vol_lab.pages.size import setup

    code = send.CODE.format(name="SPY", ticker="SPY", target=0.12, most=1.0, band=0.1, every=5)
    st = Settings(symbols=["SPY", "V:WEEK_SPY"], start="2005-01-03", holdout=0, fill="next_close")
    prep = backtest.prepare(st)
    a = pd.Series(backtest.simulate(Strategy(name="x", code=code), prep, st).equity, prep.panel.dates).pct_change()
    _, d, r, cash, v = setup(Ctx("size", {"name": "SPY", "most": 1.0, "since": 2005}))
    b = pd.Series(sizing.ran(sizing.exposures(v["ours"], 0.12, 1.0, 0.1, 5), r, cash * 0, 3e-4)[0], d)
    j = pd.concat([a, b], axis=1, join="inner").dropna()["2006":]
    y = ((1 + j).prod() ** (252 / len(j)) - 1).tolist()
    cor = float(j.corr().iloc[0, 1])
    return cor > 0.99 and abs(y[0] - y[1]) < 0.005, f"Studio {y[0]:.1%} a year, ours {y[1]:.1%}, correlation {cor:.3f} over {len(j):,} days"


@check
def days_match_their_five_minutes():
    """The variance of a day from its open, high, low and close against the sum of its squared 5 minute moves and the night, over the last 60 days."""
    from app.services.vol_lab.core import files

    t, p = files.table("bars_5m"), panel("share")
    out, low = [], []
    for n, g in t.groupby("ticker", observed=True):
        if n not in p.at:
            continue
        x = np.log(g.set_index("at")["close"].astype(float)).sort_index()
        days = pd.DatetimeIndex(x.index.date)
        full = x.groupby(days).transform("size") > 60
        x, days = x[full], days[full]
        first, last = x.groupby(days).first(), x.groupby(days).last()
        rv = (x.groupby(days).diff() ** 2).groupby(days).sum() + (first - last.shift(1)) ** 2
        ours = pd.Series(p.v[:, p.at[n]], p.dates)
        j = pd.concat([rv, ours], axis=1, join="inner").dropna()
        j = j[(j > 0).all(axis=1)]
        if len(j) > 30:
            out.append(np.corrcoef(np.log(j.to_numpy().T))[0, 1])
            low.append(math.sqrt(j.iloc[:, 1].mean() / j.iloc[:, 0].mean()))
    cor, bias = float(np.median(out)), float(np.median(low))
    return cor > 0.7 and abs(bias - 1) < 0.1, f"correlation of the logs {cor:.2f}, volatility {bias - 1:+.1%} apart, {len(out)} names"


@check
def limits_are_passed_as_often_as_said():
    s = subject("^GSPC")
    f = np.sqrt(s.said[1])
    z = np.r_[np.nan, -s.r[1:] / f[:-1]]
    begin = int(np.argmax(np.isfinite(z))) + 500
    hit, last = [], math.nan
    for i in range(begin, len(z)):
        if (i - begin) % 63 == 0:
            x = z[max(0, i - 2000) : i]
            last = sizing.tail(x[np.isfinite(x)], 0.01)[0]
        hit.append(z[i] > last)
    m = float(np.mean(hit))
    return 0.007 < m < 0.014, f"a 1 in 100 limit was passed on {m:.2%} of {len(hit):,} days"


@check
def the_forecast_beats_the_usual_figure():
    out, good = [], True
    for h in (5, 21):
        _, _, f, y = board.everyone("share", h)
        ok = np.isfinite(y) & (f["ours"] > 0) & (f["closes"] > 0)
        a, b = (float(forecast.qlike(f[k][ok], y[ok]).mean()) for k in ("ours", "closes"))
        good &= a < 0.7 * b
        out.append(f"{h} days {a:.3f} against {b:.3f}")
    return good, ", ".join(out)


if __name__ == "__main__":
    failed = 0
    for name, fn in CHECKS:
        if sys.argv[1:] and not any(w in name for w in sys.argv[1:]):
            continue
        began = time.perf_counter()
        try:
            ok, said = fn()
        except Exception as e:  # noqa: BLE001  a check that cannot run is a failed one
            ok, said = False, f"{type(e).__name__}: {e}"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name.replace('_', ' ')}: {said} ({time.perf_counter() - began:.1f} s)", flush=True)
    sys.exit(bool(failed))
