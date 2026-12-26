"""Every way to forecast side by side, on days none of them had seen."""

from __future__ import annotations

import math
from collections import OrderedDict
from threading import Lock

import numpy as np
import pandas as pd
from numba import prange

from app.services.shared.cores import every_core

from . import files, forecast, models
from .panel import Panel, panel
from .subject import Subject

FLOOR = 1e-6  # a day of a tenth of a percent: below it a feed's rounding decides the score
LAST = 2000  # days on which models are scored, unless asked otherwise
WAYS: dict[str, tuple[str, str]] = {
    "ours": ("Ours", "One regression for all names on day, week, month, year, the market, falls and results due"),
    "trees": ("Trees", "Boosted trees on the same inputs, trained again every year"),
    "net": ("Small net", "Two small layers on the same inputs, trained again every year"),
    "har": ("HAR", "Day, week and month of the name alone, in logs"),
    "har_step": ("HAR, day by day", "The same, rolled forward one day at a time"),
    "sides": ("HAR, falls and rises", "Weeks and months of falls and of rises apart"),
    "night": ("HAR, night and day", "Gaps and the open market apart"),
    "jumps": ("HAR, jumps apart", "Days of more than four usual ones apart"),
    "states": ("HAR, calm and loud", "Another regression when the month is louder than most"),
    "memory": ("Long memory", "Weights of the past that fade like a power"),
    "garch": ("GARCH", "Variance that falls back to its average"),
    "gjr": ("GJR GARCH", "The same, with falls counted more"),
    "egarch": ("EGARCH", "In logs, falls counted more"),
    "parts": ("GARCH, two parts", "A fast part around a slow one"),
    "heavy": ("Range GARCH", "GARCH fed with the day's range in place of its return"),
    "path": ("Path dependent", "Fading averages of past returns and of past volatility"),
    "implied": ("HAR and options", "HAR with the volatility options charge, where there is an index of it"),
    "fading": ("Recent days first", "A day counts half as much every 11 days"),
    "last": ("Last month carried on", "The average of the last 21 days, from the range"),
    "closes": ("Last month, closing prices", "What most sites show"),
    "mix": ("Equal mix", "The average, in logs, of ours, HAR with jumps, long memory and GJR"),
    "learned": ("Learned mix", "Weights from how each did over the last year"),
}
IMPLIED = {"SPY": "VIX", "^GSPC": "VIX", "VOO": "VIX", "IVV": "VIX", "QQQ": "VXN", "^NDX": "VXN", "IWM": "RVX", "^RUT": "RVX", "GLD": "GVZ", "GC=F": "GVZ", "USO": "OVX", "CL=F": "OVX", "EEM": "VXEEM", "TLT": "VXTLT", "AAPL": "VXAPL", "AMZN": "VXAZN", "GOOGL": "VXGOG", "GOOG": "VXGOG", "GS": "VXGS", "IBM": "VXIBM"}


def implied_of(s: Subject) -> tuple[str, pd.Series] | None:
    """A daily line of what options charge for the next month on this name, as volatility a year, and where it is from."""
    if s.name in IMPLIED and files.path("cboe").exists():
        k = IMPLIED[s.name]
        return f"Cboe {k}", files.table("cboe").set_index("date")[k].dropna() / 100
    if s.name == "^NSEI":
        t = files.table("prices")
        return "India VIX", t[t["ticker"] == "^INDIAVIX"].set_index("date")["close"].astype(float) / 100
    if s.name in ("BTC-USD", "ETH-USD") and files.path("crypto_index").exists():
        return "Deribit's index", files.table("crypto_index").set_index("date")[s.name[:3]].dropna() / 100
    if s.family == "india" and files.path("india").exists():
        got = month_of(s.name.removesuffix(".NS") if s.name != "^NSEBANK" else "BANKNIFTY")
        if got is not None:
            return "NSE options", got
    return None


def month_of(name: str, days: int = 30) -> pd.Series | None:
    """What options charge for 30 days from each day on, at the forward, between the two maturities around it."""
    t = files.table("india")
    t = t[(t["name"] == name) & (t["years"] > 4 / 365)]
    if t["date"].nunique() < 60:
        return None
    y = days / 365
    t = t.assign(w=t["atm"] ** 2 * t["years"]).sort_values(["date", "years"])
    lo = t[t["years"] <= y].groupby("date").last()
    hi = t[t["years"] > y].groupby("date").first()
    j = lo[["years", "w"]].join(hi[["years", "w"]], how="outer", rsuffix="2")
    both = j["w"] + (j["w2"] - j["w"]) * (y - j["years"]) / (j["years2"] - j["years"])
    one = np.where(j["w"].isna(), j["w2"] / j["years2"], j["w"] / j["years"]) * y
    return pd.Series(np.sqrt(both.fillna(pd.Series(one, j.index)).clip(lower=1e-6) / y), j.index)


def _step(s: Subject, h: int) -> np.ndarray:
    """HAR for one day ahead, its answer fed back in h times. The averages move with it."""
    v, n = s.v, len(s.v)
    x = models.har_inputs(v, s.r, s.gap, "har")
    q = np.log(models.outcome(v, 1))
    out = np.full(n, np.nan)
    good = np.isfinite(x).all(1) & np.isfinite(q)
    for i in range(models.LEAST, n, models.REFIT):
        its = np.flatnonzero(good[:i])
        b = np.linalg.lstsq(x[its], q[its], rcond=None)[0]
        up = float(np.mean(np.minimum(np.exp(q[its] - x[its] @ b), 20)))
        end = min(i + models.REFIT, n)
        w = np.lib.stride_tricks.sliding_window_view(v, 21)[i - 20 : end - 20].copy()
        total = np.zeros(end - i)
        for _ in range(h):
            f = up * np.exp(b[0] + b[1] * np.log(np.maximum(w[:, -1], 1e-9)) + b[2] * np.log(w[:, -5:].mean(1)) + b[3] * np.log(w.mean(1)))
            total += f
            w = np.column_stack([w[:, 1:], f])
        out[i:end] = total / h
    return out


def _states(s: Subject, y: np.ndarray, h: int) -> np.ndarray:
    x = models.har_inputs(s.v, s.r, s.gap, "har")
    m = models.mean_of(s.v, 21)
    usual = pd.Series(m).rolling(1000, min_periods=250).quantile(0.7).to_numpy()
    on = (m > usual)[:, None]
    return models.regress(np.column_stack([x, on * x[:, :1], on * x[:, 1:3]]), y, h)


_MADE: OrderedDict[tuple, dict[str, np.ndarray]] = OrderedDict()
_LOCK = Lock()


def ways(s: Subject, h: int) -> dict[str, np.ndarray]:
    """Every model's forecast for a name, by model. Each uses only what was known on its day."""
    key = (s.family, s.name, s.dates[-1], len(s.dates), h)
    with _LOCK:
        if key in _MADE:
            _MADE.move_to_end(key)
            return _MADE[key]
    if len(s.v) < models.LEAST + 260:
        raise ValueError(f"{s.label} has under four years of days. The models need three to learn and one to be judged on")
    v, r, y = s.v, s.r, s.outcome(h)
    f: dict[str, np.ndarray] = {"ours": s.said[h]}
    for k, way in (("garch", 0), ("gjr", 1), ("heavy", 2), ("parts", 3), ("egarch", 4)):
        f[k] = models.garch(way, r, v, np.array([h]))[0][0]
    f |= {k: models.regress(models.har_inputs(v, r, s.gap, k), y, h) for k in ("har", "sides", *(() if s.mixed else ("night",)), "jumps")}
    f |= {"har_step": _step(s, h), "states": _states(s, y, h), "memory": models.memory(v, h), "path": models.path(r, v, y, h), "fading": models.fading(v, 11)}
    if (iv := implied_of(s)) is not None:
        x = np.log(iv[1].reindex(s.dates).ffill(limit=3).to_numpy() ** 2 / s.per_year)
        if np.isfinite(x).sum() > models.LEAST + 260:
            f["implied"] = models.regress(np.column_stack([models.har_inputs(v, r, s.gap, "har"), x]), y, h)
    f = {k: x if k == "ours" else models.level(x, y, h) for k, x in f.items()}
    for k in GROWN:
        if (t := grown_of(k, s, h)) is not None:
            f[k] = t
    parts = np.array([np.log(f[k]) for k in ("ours", "jumps", "memory", "gjr")])
    f["mix"] = np.exp(parts.mean(0))
    f["learned"] = _learned({k: x for k, x in f.items() if k not in ("mix", *GROWN, "implied")}, y, h)
    f["last"], f["closes"] = models.mean_of(v, 21), models.mean_of(r * r, 21)
    f = {k: f[k] for k in WAYS if k in f}
    with _LOCK:
        _MADE[key] = f
        while len(_MADE) > 48:
            _MADE.popitem(last=False)
    return f


def _learned(f: dict[str, np.ndarray], y: np.ndarray, h: int) -> np.ndarray:
    """Models weighted by how they scored over the last 250 days whose outcome was known: a better score counts far more."""
    x = np.array(list(f.values()))
    loss = pd.DataFrame(forecast.qlike(x, np.maximum(y, FLOOR)).T)
    past = loss.rolling(250, min_periods=60).mean().shift(h).to_numpy()
    w = np.exp(-25 * (past - np.nanmin(np.where(np.isfinite(past), past, np.inf), 1, keepdims=True)))
    w = np.where(np.isfinite(w), w, 0)
    w = np.where(w.sum(1, keepdims=True) > 0, w, 1.0)
    good = np.isfinite(x.T)
    return np.exp((np.where(good, np.log(np.maximum(x.T, 1e-12)), 0) * w).sum(1) / np.where((w * good).sum(1) > 0, (w * good).sum(1), np.nan))


LOSSES = {"qlike": "QLIKE", "logs": "Squared error in logs", "worth": "Cost to a portfolio held to a set risk"}


def loss(f, y, how: str = "qlike"):
    """How bad a forecast was. `worth` is Bollerslev, Hood, Huss and Pedersen's: the share of wealth a year that a reader with a Sharpe ratio of 0.4 who sizes by the forecast gives up."""
    y = np.maximum(y, FLOOR)
    if how == "logs":
        return np.log(y / f) ** 2 / 4  # of volatility, not variance
    if how == "worth":
        q = np.sqrt(y / f)
        return 0.04 * (1 - q) ** 2
    return forecast.qlike(f, y)


def scored(f: dict[str, np.ndarray], y: np.ndarray, last: int = LAST, how: str = "qlike") -> tuple[list[str], np.ndarray, np.ndarray]:
    """Each model's loss by day, on the days all of them have a forecast for."""
    keep = {k: x for k, x in f.items() if np.isfinite(x[-min(last, len(x)) :]).mean() > 0.5}
    x = np.array(list(keep.values()))
    ok = np.isfinite(x).all(0) & np.isfinite(y)
    ok[: max(len(y) - last, 0)] = False
    its = np.flatnonzero(ok)
    return list(keep), loss(x[:, its], y[its], how).T, its


# --- all names of a market at once --------------------------------------------


@every_core
def past_mean(v, n):
    """The average over each name's last n trading days."""
    t, m = v.shape
    out = np.full((m, t), np.nan, np.float32).T
    for j in prange(m):
        ring = np.zeros(n)
        s, k = 0.0, 0
        for i in range(t):
            a = v[i, j]
            if a >= 0:
                s += a - ring[k % n]
                ring[k % n] = a
                k += 1
                if k >= n:
                    out[i, j] = max(s / n, 1e-9)
    return out


@every_core
def reaches(f, y, h, shares, start, step):
    """The followed quantiles of every name's misses, as `models.reach` does for one."""
    t, n = f.shape
    out = np.full((len(shares), t, n), np.nan, np.float32)
    for j in prange(n):
        days = np.flatnonzero(f[:, j] > 0)
        q = start.copy()
        for a in range(len(days)):
            i = days[a]
            if a >= h:
                g = days[a - h]
                if y[g, j] > 0:
                    e = np.log(y[g, j] / f[g, j])
                    for k in range(len(shares)):
                        q[k] += step * (shares[k] - (1.0 if e <= out[k, g, j] else 0.0))
            for k in range(len(shares)):
                out[k, i, j] = q[k]
    return out


_ALL: dict[tuple, dict[str, np.ndarray]] = {}


def everyone(family: str, h: int, last: int = LAST) -> tuple[Panel, slice, dict[str, np.ndarray], np.ndarray]:
    """The forecasts that exist for all names of a market, over its last days, and what came."""
    fc = forecast.forecasts(family)
    p = fc.panel
    key = (family, h, last, p.dates[-1], len(p.names))
    rows = slice(max(len(p.dates) - last, 0), len(p.dates))
    if key not in _ALL:
        got = {"ours": fc.said[h][rows], "last": past_mean(p.v, 21)[rows], "closes": past_mean(p.variance("close"), 21)[rows]}
        for k in GROWN:
            if (t := grown(k, family, h)) is not None:
                got[k] = t[rows]
        y = forecast.ahead(p.v, h)[0][rows]
        while len(_ALL) > 5:
            _ALL.pop(next(iter(_ALL)))
        _ALL[key] = {**got, "came": np.maximum(y, FLOOR)}
    got = dict(_ALL[key])
    y = got.pop("came")
    return p, rows, got, y


def held(family: str, h: int, last: int = LAST) -> tuple[Panel, slice, np.ndarray, np.ndarray]:
    """For all names: whether each outcome fell in the 9 in 10 range and in the half range, as shares that are 0, 1 or missing."""
    fc = forecast.forecasts(family)
    p, f = fc.panel, fc.said[h]
    key = ("held", family, h, p.dates[-1], len(p.names))
    if key not in _ALL:
        y = forecast.ahead(p.v, h)[0]
        q = reaches(f, y, h, models.SHARES, *models.begins(h))
        with np.errstate(invalid="ignore", divide="ignore"):
            e = np.log(y / f)
        ok = np.isfinite(e)
        _ALL[key] = {"wide": np.where(ok, (e >= q[0]) & (e <= q[4]), np.nan).astype(np.float32), "half": np.where(ok, (e >= q[1]) & (e <= q[3]), np.nan).astype(np.float32)}
    rows = slice(max(len(p.dates) - last, 0), len(p.dates))
    return p, rows, _ALL[key]["wide"][rows], _ALL[key]["half"][rows]


_SIZE: dict[tuple, np.ndarray] = {}


def size() -> np.ndarray:
    """The market value of each US share on each day, from the shares each company last reported, or dollars traded over a quarter where company figures are not on this computer."""
    from app.services.factor_lab.core import statements

    p = panel("share")
    key = (p.dates[-1], len(p.names))
    if key not in _SIZE:
        out = past_mean(p.dollars, 63)
        if statements.source():
            t = statements.table()[["ticker", "known", "shares"]].dropna()
            shares = np.full(p.close.shape, np.nan, np.float32)
            for n, g in t.sort_values("known").groupby("ticker"):
                if n in p.at:
                    at = np.searchsorted(g["known"].to_numpy(), p.dates.to_numpy(), side="right") - 1
                    shares[:, p.at[n]] = np.where(at >= 0, g["shares"].to_numpy()[np.maximum(at, 0)], np.nan)
            cap = shares * p.close
            if np.isfinite(cap[-1]).sum() > 300:
                out = cap
        _SIZE.clear()
        _SIZE[key] = out
    return _SIZE[key]


# --- trees and a small net: trained by the download script, read here ---------

REACH = (1, 5, 21)


def _grown_file(what: str, family: str, h: int):
    return files.KEPT / f"{what}-{family}-{h}.npz"


def grown(what: str, family: str, h: int) -> np.ndarray | None:
    path = _grown_file(what, family, h)
    if not path.exists():
        return None
    p = panel(family)
    z = np.load(path, allow_pickle=False)
    f, dates, names = z["f"], z["dates"], z["names"]
    if len(names) != len(p.names) or (names != np.array(p.names)).any():
        return None
    out = np.full((len(p.dates), len(p.names)), np.nan, np.float32)
    at = np.searchsorted(p.dates.to_numpy(), dates)
    ok = at < len(p.dates)
    out[at[ok]] = f[ok]
    return out


def grown_of(what: str, s: Subject, h: int) -> np.ndarray | None:
    if s.mixed or h not in REACH or (t := grown(what, s.family, h)) is None:
        return None
    x = t[s.rows, s.col].astype(float)
    return x if np.isfinite(x).sum() > 500 else None


def _boost(z, y, seed):
    import lightgbm as lgb

    return lgb.LGBMRegressor(n_estimators=250, num_leaves=63, learning_rate=0.05, min_child_samples=500, colsample_bytree=0.8, subsample=0.7, subsample_freq=1, n_jobs=4, verbose=-1, random_state=seed).fit(z, y).predict


def _net(z, y, seed):
    """Two small layers, three times over from other starting points, and their average."""
    from sklearn.neural_network import MLPRegressor

    mean, sd = z.mean(0), z.std(0) + 1e-6
    q = np.clip((z - mean) / sd, -8, 8)
    all_ = [MLPRegressor(hidden_layer_sizes=(32, 16), batch_size=1024, learning_rate_init=2e-3, alpha=1e-4, max_iter=6, random_state=seed + k).fit(q, y) for k in range(3)]
    return lambda x: np.mean([m.predict(np.clip((x - mean) / sd, -8, 8)) for m in all_], 0)


GROWN = {"trees": (_boost, 1_000_000), "net": (_net, 300_000)}


def grow(what: str = "trees", family: str = "share", first_year: int = 2016) -> str:
    """Trains the trees or the net: each year on days drawn from all years before it, then says that year."""
    from threadpoolctl import threadpool_limits

    from . import dates

    fit, days = GROWN[what]
    p = panel(family)
    hit, want, _ = dates.reports(family)
    x, adds, _ = forecast._features(p.v, p.r, hit)
    forecast._market(x)
    rng = np.random.default_rng(5)
    begin = int(np.searchsorted(p.dates, pd.Timestamp(first_year, 1, 1)))
    for h in REACH:
        y = forecast.ahead(p.v, h)[0]
        due = forecast.due_in(want, y, h).astype(np.float32)
        z = np.concatenate([x[..., 1:], (due * adds)[..., None]], -1)
        level = x[..., 4]
        out = np.full(y.shape, np.nan, np.float32)
        for year in range(first_year, p.dates[-1].year + 1):
            a, b = np.searchsorted(p.dates, [pd.Timestamp(year, 1, 1), pd.Timestamp(year + 1, 1, 1)])
            i, j = np.nonzero((x[: a - h, :, 0] == 1) & (y[: a - h] > 0))
            pick = rng.choice(len(i), min(len(i), days), replace=False)
            i, j = i[pick], j[pick]
            with threadpool_limits(4 if what == "trees" else 1):
                say = fit(z[i, j], np.maximum(np.log(y[i, j]) - level[i, j], math.log(0.02)), 1)
                i, j = np.nonzero(x[a:b, :, 0] == 1)
                out[a + i, j] = np.exp(say(z[a + i, j]) + level[a + i, j])
        out *= forecast.level_up(out, y, h)[:, None].astype(np.float32)
        files.KEPT.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(_grown_file(what, family, h), f=out[begin:], dates=p.dates[begin:].to_numpy(), names=np.array(p.names))
    return f"{what} for {len(p.names)} names from {first_year}"
