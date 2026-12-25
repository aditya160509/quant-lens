"""Calm, normal or stressed: two ways to name the state of a market from its past alone, and how late each was."""

from __future__ import annotations

from collections import OrderedDict
from threading import Lock

import numpy as np
import pandas as pd
from numba import njit

from app.services.shared.regimes import filtered_regimes

from .models import fading
from .subject import Subject

NAMES = ("Calm", "Normal", "Stressed")


@njit(cache=True)
def _centres(x, s, k):
    c = np.zeros((k, x.shape[1]))
    n = np.zeros(k)
    for i in range(len(x)):
        c[s[i]] += x[i]
        n[s[i]] += 1
    for j in range(k):
        c[j] = c[j] / n[j] if n[j] else x[(j * 7919) % len(x)]
    return c


@njit(cache=True)
def _walk(x, c, cost, v0):
    """The cheapest path of states: how far each day is from a state's centre, plus `cost` for each change. Returns the value of ending each day in each state, and where it came from."""
    n, k = len(x), len(c)
    v = np.empty((n, k))
    came = np.zeros((n, k), np.int64)
    last = v0.copy()
    for i in range(n):
        best = np.argmin(last)
        for j in range(k):
            d = 0.0
            for m in range(x.shape[1]):
                d += (x[i, m] - c[j, m]) ** 2 / 2
            stay, move = last[j], last[best] + cost
            came[i, j] = j if stay <= move else best
            v[i, j] = d + min(stay, move)
        last = v[i] - v[i].min()
        v[i] = last
    return v, came


@njit(cache=True)
def _back(v, came):
    s = np.empty(len(v), np.int64)
    s[-1] = np.argmin(v[-1])
    for i in range(len(v) - 1, 0, -1):
        s[i - 1] = came[i, s[i]]
    return s


@njit(cache=True)
def fit(x, k, cost, seed):
    """Bemporad and others' jump model: centres and path in turn until neither moves, from several starts."""
    best, keep = np.inf, np.zeros((k, x.shape[1]))
    np.random.seed(seed)
    order = np.argsort(x[:, 0])
    for t in range(8):
        cut = np.sort(np.random.random(k - 1)) if t else np.arange(1, k) / k
        s = np.zeros(len(x), np.int64)
        for j in range(k - 1):
            s[order[int(cut[j] * len(x)) :]] = j + 1
        was = s.copy()
        for _ in range(30):
            c = _centres(x, s, k)
            v, came = _walk(x, c, cost, np.zeros(k))
            s = _back(v, came)
            if (s == was).all():
                break
            was = s.copy()
        loss = 0.0
        for i in range(len(x)):
            for m in range(x.shape[1]):
                loss += (x[i, m] - c[s[i], m]) ** 2 / 2
            if i and s[i] != s[i - 1]:
                loss += cost
        if loss < best:
            best = loss
            keep = c.copy()
    return keep[np.argsort(keep[:, 0])]


def inputs(s: Subject) -> pd.DataFrame:
    """Volatility fast and slow, and how far falls outweigh rises: what the state is read from."""
    r = s.r
    down = np.sqrt(fading(np.where(r < 0, r * r, 0), 20) / np.maximum(fading(r * r, 20), 1e-12))
    return pd.DataFrame({"fast": np.log(fading(s.v, 8)), "slow": np.log(fading(s.v, 40)), "falls": down}, s.dates).iloc[60:]


_KEPT: OrderedDict[tuple, pd.DataFrame] = OrderedDict()
_LOCK = Lock()


def read(s: Subject, way: str = "jump", cost: float = 20, states: int = 3) -> pd.DataFrame:
    """The state of each day as it would have been called on that evening: `state` (0 is the calmest) and `sure`. Learned again every year from all days before."""
    key = (s.name, s.dates[-1], len(s.dates), way, cost, states)
    with _LOCK:
        if key in _KEPT:
            _KEPT.move_to_end(key)
            return _KEPT[key]
    x = inputs(s)
    if len(x) < 900:
        raise ValueError(f"{s.label} has fewer than four years of days, too few to learn its states")
    if way == "hmm":
        p = filtered_regimes(x[["fast", "falls"]], states=states, min_train=756, refit_interval=252, restarts=1)["probabilities"]
        q = p[[c for c in p.columns if c not in ("training_observed_through", "hmm_converged")]].to_numpy()
        out = pd.DataFrame({"state": q.argmax(1), "sure": q.max(1)}, p.index)
    else:
        z, n = x.to_numpy(), len(x)
        state, sure = np.zeros(n, np.int64), np.zeros(n)
        begin = 756
        for t in range(begin, n, 252):
            a = z[:t]
            m, sd = a.mean(0), a.std(0)
            c = fit((a - m) / sd, states, cost, 5)
            end = min(t + 252, n)
            begin_ = max(0, t - 504)  # enough days before for the start not to matter
            v, _ = _walk((z[begin_:end] - m) / sd, c, cost, np.zeros(states))
            v = v[t - begin_ :]
            state[t:end] = v.argmin(1)
            two = np.sort(v, 1)
            sure[t:end] = np.clip((two[:, 1] - two[:, 0]) / cost, 0, 1)
        out = pd.DataFrame({"state": state[begin:], "sure": sure[begin:]}, x.index[begin:])
    with _LOCK:
        _KEPT[key] = out
        while len(_KEPT) > 24:
            _KEPT.popitem(last=False)
    return out


def after(s: Subject, way: str = "jump", cost: float = 20, states: int = 3) -> pd.Series:
    """The states as they look once everything is known. Only for judging how late the live ones were."""
    x = inputs(s).to_numpy()
    z = (x - x.mean(0)) / x.std(0)
    c = fit(z, states, cost, 5)
    return pd.Series(_back(*_walk(z, c, cost, np.zeros(states))), inputs(s).index)


def lateness(live: pd.Series, truth: pd.Series, stressed: int) -> tuple[list[dict], float]:
    """For each stretch of stress as seen afterwards: when it began, when the live state said so, and how long it lasted."""
    from .looks import spells

    j = pd.concat([live.rename("a"), truth.rename("b")], axis=1, join="inner").dropna()
    rows = []
    for a, b in spells((j["b"] == stressed).to_numpy(), 10):
        if b - a < 10:
            continue
        hit = np.flatnonzero(j["a"].to_numpy()[max(a - 5, 0) : b + 1] == stressed)
        rows.append({"from": str(j.index[a].date()), "to": str(j.index[b].date()), "days": b - a + 1, "late": int(max(hit[0] - min(a, 5), 0)) if len(hit) else None})
    known = [r["late"] for r in rows if r["late"] is not None]
    return rows, float(np.median(known)) if known else float("nan")
