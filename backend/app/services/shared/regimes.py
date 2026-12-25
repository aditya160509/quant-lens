"""The market's hidden state each day, from the days before it only.

A model's settings and scaling are fitted on the days before each block, and the days ahead are never used to smooth it.
"""

from __future__ import annotations

import hashlib
import math
from collections import OrderedDict
from copy import deepcopy

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM
from numba import njit
from scipy import stats

_CACHE: OrderedDict = OrderedDict()


def state_names(states):
    return {
        2: ["low_vol", "high_vol"],
        3: ["low_vol", "transition", "high_vol"],
        4: ["low_vol", "transition", "high_vol", "crisis"],
    }[states]


def _emissions(model, values):
    cov = model.covars_
    variance = np.diagonal(cov, axis1=1, axis2=2) if cov.ndim == 3 else cov
    return stats.norm.logpdf(
        values[:, None, :],
        loc=model.means_[None, :, :],
        scale=np.sqrt(variance)[None, :, :],
    ).sum(axis=2)


@njit(cache=True)
def _log_sum(x):
    top = x.max()
    return top + np.log(np.exp(x - top).sum()) if np.isfinite(top) else top


@njit(cache=True)
def _forward(emission, log_transition, log_previous, moved):
    """Each day's chance of every state from that day and the ones before it."""
    days, states = emission.shape
    output = np.empty((days, states))
    now = log_previous.copy()
    for t in range(days):
        if t or moved:
            now = np.array([_log_sum(now + log_transition[:, k]) for k in range(states)])
        now = now + emission[t]
        now = now - _log_sum(now)
        output[t] = np.exp(now)
    return output


def _filter(model, values, initial=None):
    emission = _emissions(model, values)
    log_transition = np.log(np.maximum(model.transmat_, np.finfo(float).tiny))
    log_previous = np.log(
        np.maximum(
            initial if initial is not None else model.startprob_, np.finfo(float).tiny
        )
    )
    return _forward(emission, log_transition, log_previous, initial is not None)


@njit(cache=True)
def _learn(x, start, move, mean, var, most, tol):
    """Baum and Welch's steps for states with a variance for each input, with hmmlearn's usual priors, until a step gains less than `tol`. Returns the four settings and the likelihood before each step."""
    n, m = x.shape
    k = len(start)
    history = []
    e, a, b, scale = np.empty((n, k)), np.empty((n, k)), np.empty((n, k)), np.empty(n)
    for _ in range(most):
        ll = 0.0
        for i in range(n):
            top = -np.inf
            for j in range(k):
                q = 0.0
                for c in range(m):
                    q -= 0.5 * (np.log(2 * np.pi * var[j, c]) + (x[i, c] - mean[j, c]) ** 2 / var[j, c])
                e[i, j] = q
                top = max(top, q)
            for j in range(k):
                e[i, j] = np.exp(e[i, j] - top)
            ll += top
        for i in range(n):
            s = 0.0
            for j in range(k):
                p = start[j]
                if i:
                    p = 0.0
                    for h in range(k):
                        p += a[i - 1, h] * move[h, j]
                a[i, j] = p * e[i, j]
                s += a[i, j]
            scale[i] = s
            ll += np.log(s)
            for j in range(k):
                a[i, j] /= s
        b[n - 1] = 1.0
        pairs = np.zeros((k, k))
        for i in range(n - 2, -1, -1):
            for h in range(k):
                s = 0.0
                for j in range(k):
                    w = move[h, j] * e[i + 1, j] * b[i + 1, j] / scale[i + 1]
                    s += w
                    pairs[h, j] += a[i, h] * w
                b[i, h] = s
        post = a * b
        start = post[0] / post[0].sum()
        for h in range(k):
            move[h] = pairs[h] / pairs[h].sum()
        for j in range(k):
            weight = post[:, j].sum()
            for c in range(m):
                one, two = 0.0, 0.0
                for i in range(n):
                    one += post[i, j] * x[i, c]
                    two += post[i, j] * x[i, c] ** 2
                mean[j, c] = one / weight
                var[j, c] = (0.01 + two - 2 * mean[j, c] * one + mean[j, c] ** 2 * weight) / max(weight, 1e-5)
        history.append(ll)
        if len(history) > 1 and history[-1] - history[-2] < tol:
            break
    return start, move, mean, var, np.array(history)


def _fit(model, values):
    """hmmlearn's `fit` from hmmlearn's own starting point, with the steps compiled."""
    model._init(values, None)
    model._check()
    start, move, mean, var, history = _learn(values, model.startprob_.copy(), model.transmat_.copy(), model.means_.copy(), np.array(model._covars_), model.n_iter, model.tol)
    model.startprob_, model.transmat_, model.means_, model._covars_ = start, move, mean, var
    return history


def _fit_hmm(values, states, restarts, date):
    candidates, diagnostics = [], []
    for restart in range(restarts):
        model = GaussianHMM(
            n_components=states,
            covariance_type="diag",
            n_iter=250,
            tol=1e-4,
            min_covar=1e-5,
            random_state=31 + states * 17 + restart * 37,
        )
        try:
            history = _fit(model, values)
            ll = float(model.score(values))
            if not np.isfinite(ll):
                raise ValueError("Nonfinite HMM likelihood")
            converged = bool(
                len(history) > 1 and abs(history[-1] - history[-2]) < model.tol
            )
            parameters = (
                (states - 1) + states * (states - 1) + 2 * states * values.shape[1]
            )
            bic = -2 * ll + parameters * math.log(len(values))
            diagnostics.append(
                {
                    "date": date,
                    "states": states,
                    "restart": restart + 1,
                    "log_likelihood": ll,
                    "bic": bic,
                    "converged": converged,
                    "iterations": len(history),
                }
            )
            candidates.append((ll, model, bic, converged))
        except (ValueError, np.linalg.LinAlgError, FloatingPointError) as exc:
            diagnostics.append(
                {
                    "date": date,
                    "states": states,
                    "restart": restart + 1,
                    "converged": False,
                    "error": str(exc),
                }
            )
    if not candidates:
        raise ValueError(f"HMM failed for all {restarts} restarts at {date}")
    return max(candidates, key=lambda item: item[0]), diagnostics


def filtered_regimes(
    features,
    states=4,
    min_train=252,
    refit_interval=126,
    restarts=3,
    select_k=False,
    training_window=None,
):
    if (
        states not in (2, 3, 4)
        or min_train < 120
        or refit_interval < 1
        or not 1 <= restarts <= 20
    ):
        raise ValueError("Invalid regime controls")
    if training_window is not None and training_window < min_train:
        raise ValueError("training_window must be at least min_train")
    features = features.replace([np.inf, -np.inf], np.nan).dropna()
    if len(features) <= min_train:
        raise ValueError(
            f"Regime filtering requires more than {min_train} complete training observations"
        )
    key = hashlib.sha256(
        pd.util.hash_pandas_object(features, index=True).values.tobytes()
        + repr(
            (
                states,
                min_train,
                refit_interval,
                restarts,
                select_k,
                training_window,
            )
        ).encode()
    ).hexdigest()
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return deepcopy(_CACHE[key])
    blocks, diagnostics = [], []
    selected = states
    for t in range(min_train, len(features), refit_interval):
        train = features.iloc[max(0, t - training_window) if training_window else 0 : t]
        center, scale = train.mean(), train.std(ddof=0)
        if (scale <= 1e-12).any():
            raise ValueError("Regime predictors have zero training variance")
        values = ((train - center) / scale).to_numpy(dtype=float)
        candidates = range(2, 5) if select_k and t == min_train else [selected]
        fits = []
        for k in candidates:
            fitted, rows = _fit_hmm(values, k, restarts, train.index[-1])
            fits.append((k, fitted))
            diagnostics.extend(rows)
        selected, fitted = min(fits, key=lambda item: item[1][2])
        _, model, _, converged = fitted
        posterior = _filter(model, values)[-1]
        future = features.iloc[t : min(t + refit_interval, len(features))]
        future_values = ((future - center) / scale).to_numpy(dtype=float)
        probabilities = _filter(model, future_values, posterior)
        order = np.argsort(model.means_[:, 0])
        block = pd.DataFrame(
            probabilities[:, order], index=future.index, columns=state_names(selected)
        )
        block["training_observed_through"] = train.index[-1]
        block["hmm_converged"] = converged
        blocks.append(block)
    probabilities = pd.concat(blocks)
    result = {
        "probabilities": probabilities,
        "hmm_diagnostics": diagnostics,
        "selected_states": selected,
        "source_fingerprint": key,
    }
    _CACHE[key] = deepcopy(result)
    while len(_CACHE) > 8:
        _CACHE.popitem(last=False)
    return result
