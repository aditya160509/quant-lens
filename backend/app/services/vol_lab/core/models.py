"""The other ways to forecast one name's variance, each fitted only on the days before, all judged on the same days against the same outcome.

Every model gives the average variance of a day over the next h trading days. Each is then raised or lowered by what its own past misses say, so none wins or loses by its level alone."""

from __future__ import annotations

import math

import numpy as np
from numba import njit, prange

from app.services.shared.cores import every_core

REFIT, LEAST = 63, 750  # days between fits, days before the first one


@njit(cache=True)
def mean_of(v, n):
    out = np.full(len(v), np.nan)
    s = 0.0
    for i in range(len(v)):
        s += v[i] - (v[i - n] if i >= n else 0.0)
        if i >= n - 1:
            out[i] = max(s / n, 1e-9)
    return out


@njit(cache=True)
def fading(v, half):
    """Average in which a day counts half as much every `half` days."""
    out = np.empty(len(v))
    a = 1 - 0.5 ** (1 / half)
    s = v[: min(50, len(v))].mean()
    for i in range(len(v)):
        s += a * (v[i] - s)
        out[i] = s
    return out


@njit(cache=True)
def outcome(v, h):
    out = np.full(len(v), np.nan)
    c = np.cumsum(v)
    for i in range(len(v) - h):
        out[i] = max((c[i + h] - c[i]) / h, 1e-9)
    return out


@njit(cache=True)
def level(f, y, h, days=750):
    """Each forecast times the average of outcome over forecast of the past `days` whose outcome was known."""
    out = np.full(len(f), np.nan)
    s, n = 0.0, 0
    for i in range(len(f)):
        g = i - h
        if g >= 0 and f[g] > 0 and y[g] > 0:
            s += min(y[g] / f[g], 20.0)
            n += 1
        q = g - days
        if q >= 0 and f[q] > 0 and y[q] > 0:
            s -= min(y[q] / f[q], 20.0)
            n -= 1
        if f[i] > 0:
            out[i] = f[i] * (s / n if n >= 60 else 1.0)
    return out


# --- regressions on the past of the name alone -------------------------------


def regress(x: np.ndarray, y: np.ndarray, h: int, logs: bool = True) -> np.ndarray:
    """Least squares on all days whose outcome was known, solved again every quarter."""
    n = len(y)
    out = np.full(n, np.nan)
    good = np.isfinite(x).all(1) & np.isfinite(y)
    q = np.log(y) if logs else y
    for i in range(LEAST, n, REFIT):
        its = np.flatnonzero(good[: i - h + 1])
        if len(its) < 250:
            continue
        a = x[its]
        b = np.linalg.solve(a.T @ a + 1e-8 * len(its) * np.eye(x.shape[1]), a.T @ q[its])
        f = x[i : i + REFIT] @ b
        out[i : i + REFIT] = np.exp(np.clip(f, -20, 3)) if logs else np.maximum(f, 0.05 * float(np.mean(y[its])))
    return out


def _log(v: np.ndarray) -> np.ndarray:
    return np.log(np.maximum(v, np.maximum(0.02 * np.nan_to_num(mean_of(v, 21)), 1e-9)))


def har_inputs(v: np.ndarray, r: np.ndarray, gap: np.ndarray, kind: str) -> np.ndarray:
    one = np.ones(len(v))
    logs = [_log(v), np.log(mean_of(v, 5)), np.log(mean_of(v, 21))]
    if kind == "har":
        return np.column_stack([one, *logs])
    if kind == "sides":
        down, up = np.where(r < 0, v, 0), np.where(r >= 0, v, 0)
        return np.column_stack([one, np.log(mean_of(down, 5) + 1e-7), np.log(mean_of(up, 5) + 1e-7), np.log(mean_of(down, 21) + 1e-7), np.log(mean_of(up, 21) + 1e-7), logs[0]])
    if kind == "night":
        g, d = gap * gap, np.maximum(v - gap * gap, 0)
        return np.column_stack([one, *(np.log(mean_of(z, k) + 1e-7) for z in (g, d) for k in (1, 5, 21))])
    if kind == "jumps":
        usual = np.minimum(v, 4 * np.r_[np.nan, mean_of(v, 21)[:-1]])  # a day of more than four usual ones is a jump
        return np.column_stack([one, _log(np.where(np.isfinite(usual), usual, v)), np.log(mean_of(np.where(np.isfinite(usual), usual, v), 5)), np.log(mean_of(np.where(np.isfinite(usual), usual, v), 21)), np.log1p(mean_of(np.nan_to_num(v - usual), 21) / mean_of(v, 252))])
    raise ValueError(kind)


# --- the GARCH family --------------------------------------------------------
# kind: 0 GARCH, 1 GJR (falls count more), 2 range GARCH (the day's own variance in place of the squared return), 3 two components, 4 EGARCH


@njit(cache=True)
def _run(kind, p, r, v, base, s, l):
    """Goes through the days and leaves the variance said for each next day in s; l is the slow part of the two components. Returns minus the likelihood."""
    n = len(r)
    if kind == 4:
        a, g, b = p[0], p[1], p[2]
        if not (0 < b < 0.9999 and abs(a) < 1.5 and abs(g) < 1):
            return 1e12
        q, w = math.log(base), math.log(base) * (1 - b)
        t = 0.0
        for i in range(n):
            x = math.exp(q)
            z = r[i] / math.sqrt(x)
            t += q + min(z * z, 1e6)
            z = max(min(z, 8.0), -8.0)
            q = w + b * q + a * (abs(z) - 0.7978845608) + g * z
            if not -30 < q < 5:
                return 1e12
            s[i] = math.exp(q)
        return t
    if kind == 3:
        a, b, rho, f = p[0], p[1], p[2], p[3]
        if not (a > 0 and b > 0 and f > 0 and a + b < rho < 0.99995 and f < b + 0.2):
            return 1e12
        x = slow = base
        t = 0.0
        for i in range(n):
            t += math.log(x) + r[i] * r[i] / x
            e = r[i] * r[i] - x
            new = base * (1 - rho) + rho * slow + f * e
            x = new + a * (r[i] * r[i] - slow) + b * (x - slow)
            slow = new
            if x < 1e-10 or slow < 1e-10:
                return 1e12
            s[i], l[i] = x, slow
        return t
    a, b, g = p[0], p[1], p[2]
    hang = a + b + g / 2
    if not (a >= 0 and b >= 0 and a + g >= 0 and hang < 0.9995):
        return 1e12
    x, w = base, base * (1 - hang)
    t = 0.0
    for i in range(n):
        t += math.log(x) + r[i] * r[i] / x
        q = v[i] if kind == 2 else r[i] * r[i]
        x = w + a * q + b * x + (g * q if r[i] < 0 else 0.0)
        s[i] = x
    return t


START = np.array([[0.06, 0.90, 0.0, 0.0], [0.03, 0.90, 0.08, 0.0], [0.25, 0.70, 0.04, 0.0], [0.05, 0.85, 0.995, 0.03], [0.12, -0.08, 0.98, 0.0]])
STEP = np.array([[0.04, -0.06, 0.0, 0.0], [0.03, -0.06, 0.05, 0.0], [0.12, -0.12, 0.05, 0.0], [0.04, -0.08, 0.003, 0.02], [0.06, -0.05, -0.02, 0.0]])
SIZE = np.array([2, 3, 3, 4, 3])


@njit(cache=True)
def _fit(kind, r, v, base, x0, s, l):
    """Nelder and Mead's search from x0."""
    d = SIZE[kind]
    z = np.zeros((d + 1, 4))
    f = np.empty(d + 1)
    for i in range(d + 1):
        z[i] = x0
        if i:
            z[i, i - 1] += STEP[kind, i - 1]
        f[i] = _run(kind, z[i], r, v, base, s, l)
    for _ in range(160):
        order = np.argsort(f)
        z, f = z[order], f[order]
        if abs(f[-1] - f[0]) < 1e-5 * (abs(f[0]) + 1e-9) / 100:
            break
        mid = np.zeros(4)
        for i in range(d):
            mid += z[i] / d
        a = mid + (mid - z[-1])
        fa = _run(kind, a, r, v, base, s, l)
        if fa < f[0]:
            b = mid + 2 * (mid - z[-1])
            fb = _run(kind, b, r, v, base, s, l)
            z[-1], f[-1] = (b, fb) if fb < fa else (a, fa)
        elif fa < f[-2]:
            z[-1], f[-1] = a, fa
        else:
            b = mid + 0.5 * (z[-1] - mid)
            fb = _run(kind, b, r, v, base, s, l)
            if fb < f[-1]:
                z[-1], f[-1] = b, fb
            else:
                for i in range(1, d + 1):
                    z[i] = z[0] + 0.5 * (z[i] - z[0])
                    f[i] = _run(kind, z[i], r, v, base, s, l)
    k = np.argmin(f)
    return z[k], f[k]


@njit(cache=True)
def _forward(kind, p, base, x, slow, h):
    """The average variance of the next h days from where the model stands."""
    if kind == 4:
        q, b, t = math.log(x), p[2], 0.0
        for _ in range(h):
            t += math.exp(q)
            q = math.log(base) * (1 - b) + b * q
        return t / h
    if kind == 3:
        ab, rho, t = p[0] + p[1], p[2], 0.0
        gap, far = x - slow, slow - base
        for _ in range(h):
            t += base + far + gap
            gap *= ab
            far *= rho
        return t / h
    hang = p[0] + p[1] + p[2] / 2
    return base + (x - base) * (1 - hang**h) / (h * (1 - hang))


@njit(cache=True)
def garch(kind, r, v, horizons):
    """Forecasts of one model for all horizons, and the numbers of its last fit."""
    n = len(r)
    out = np.full((len(horizons), n), np.nan)
    s, l = np.empty(n), np.zeros(n)
    p = START[kind].copy()
    cap = 8.0
    for i in range(LEAST, n, REFIT):
        x = r[:i].copy()
        base = np.mean(x * x)
        top = cap * math.sqrt(base)
        x = np.minimum(np.maximum(x, -top), top)
        q = v[:i] * (base / max(v[:i].mean(), 1e-12))
        a, fa = _fit(kind, x, q, base, p, s, l)
        b, fb = _fit(kind, x, q, base, START[kind], s, l) if i == LEAST else (a, fa)
        p = a if fa <= fb else b
        end = min(i + REFIT, n)
        x = np.minimum(np.maximum(r[:end], -top), top)
        q = v[:end] * (base / max(v[:i].mean(), 1e-12))
        _run(kind, p, x, q, base, s, l)
        for j in range(i, end):
            for m in range(len(horizons)):
                out[m, j] = max(_forward(kind, p, base, s[j], l[j], horizons[m]), 1e-9)
    return out, p


# --- a volatility that depends on the path ----------------------------------


@njit(cache=True)
def _trails(r, v, half):
    """Fading sums of returns and of variance, one pair for each half-life."""
    n, k = len(r), len(half)
    a, b = np.zeros((n, k)), np.zeros((n, k))
    for m in range(k):
        q = 0.5 ** (1 / half[m])
        x, y = 0.0, v[:21].mean()
        for i in range(n):
            x = q * x + (1 - q) * r[i]
            y = q * y + (1 - q) * v[i]
            a[i, m], b[i, m] = x, y
    return a, b


def path(r: np.ndarray, v: np.ndarray, y: np.ndarray, h: int) -> np.ndarray:
    """Guyon and Lekeufack's idea in a form least squares can fit: volatility as a line in fading averages of past returns and in the root of fading averages of past variance, fast and slow."""
    a, b = _trails(r, v, np.array([3.0, 60.0, 5.0, 120.0]))
    x = np.column_stack([np.ones(len(r)), a[:, 0], a[:, 1], np.sqrt(np.maximum(b[:, 2], 1e-12)), np.sqrt(np.maximum(b[:, 3], 1e-12))])
    f = regress(x, np.sqrt(y), h, logs=False)
    return f * f


def memory(v: np.ndarray, h: int, d: float = 0.42) -> np.ndarray:
    """Long memory: logs of variance as noise added up with weights that fade like a power, not like a half-life. The usual strength, 0.42, is used for every name."""
    x = _log(v)
    n = len(x)
    reach = 500
    pi = np.ones(reach + 1)
    for k in range(1, reach + 1):
        pi[k] = pi[k - 1] * (k - 1 - d) / k
    out = np.full(n, np.nan)
    w = -pi[1:]
    # weights of the past in the forecast for each day ahead, found once by feeding forecasts back in
    ways = np.zeros((h, reach))
    ways[0] = w
    for s in range(1, h):
        ways[s, : reach - s] = w[s:]
        for q in range(s):
            ways[s] += w[q] * ways[s - 1 - q]
    rest = 1 - ways.sum(1)
    mean = np.cumsum(x) / np.arange(1, n + 1)
    if n > LEAST:
        seen = np.lib.stride_tricks.sliding_window_view(x, reach)[LEAST - reach :][:, ::-1]
        at = np.arange(LEAST - 1, LEAST - 1 + len(seen))
        paths = seen @ ways.T + mean[at][:, None] * rest[None, :]
        out[at] = np.exp(paths).mean(1)
    return out


# --- how right ----------------------------------------------------------------


@njit(cache=True)
def _blocks(n, length):
    """Days drawn in runs, so that days that hang together stay together (Politis and Romano 1994)."""
    out = np.empty(n, np.int64)
    i = np.random.randint(n)
    for k in range(n):
        out[k] = i
        i = np.random.randint(n) if np.random.random() < 1 / length else (i + 1) % n
    return out


@every_core
def _means(loss, draws, length, seed):
    n, m = loss.shape
    out = np.empty((draws, m))
    for d in prange(draws):
        np.random.seed(seed + d)
        its = _blocks(n, length)
        s = np.zeros(m)
        for i in its:
            s += loss[i]
        out[d] = s / n
    return out


def confidence_set(loss: np.ndarray, length: int, draws: int = 1000, seed: int = 7) -> np.ndarray:
    """Hansen, Lunde and Nason's model confidence set: for each model the level at which it is thrown out. At 0.1 or more it stays among those that cannot be told from the best."""
    m = loss.shape[1]
    mean = loss.mean(0)
    drawn = _means(loss, draws, max(length, 1), seed)
    p, left, last = np.ones(m), list(range(m)), 0.0
    while len(left) > 1:
        a = mean[left] - mean[left].mean()
        b = drawn[:, left] - drawn[:, left].mean(1, keepdims=True) - a
        se = np.sqrt((b**2).mean(0)) + 1e-300
        last = max(last, float(((b / se).max(1) >= (a / se).max()).mean()))
        worst = left[int(np.argmax(a / se))]
        p[worst] = last
        left.remove(worst)
    return p


# --- ranges -------------------------------------------------------------------


@njit(cache=True)
def reach(e, h, share, start, step):
    """The quantile of misses e = log(outcome / forecast) as it is followed from day to day: raised when a miss passes it, lowered when not, so the share that passes comes out right in the long run whatever the misses look like (Gibbs and Candes 2021)."""
    out = np.empty(len(e))
    q = start
    for i in range(len(e)):
        g = i - h
        if g >= 0 and np.isfinite(e[g]):
            q += step * (share - (1.0 if e[g] <= out[g] else 0.0))
        out[i] = q
    return out


SHARES = np.array([0.05, 0.25, 0.5, 0.75, 0.95])


def begins(h: int) -> tuple[np.ndarray, float]:
    """Where the followed quantiles start and how fast they move. Far horizons move slower, since their outcomes overlap."""
    sd = 1.2 if h == 1 else 0.6
    return sd * np.array([-1.8, -0.7, -0.1, 0.6, 1.6]), 0.05 * sd * h**-0.25


def bands(f: np.ndarray, y: np.ndarray, h: int) -> np.ndarray:
    """The forecast times each quantile of its past misses, one column for each of SHARES. The middle column is the likely outcome; the forecast itself is the average, which rare storms pull up."""
    e = np.log(y / f)
    start, step = begins(h)
    got = np.column_stack([reach(e, h, s, q, step) for s, q in zip(SHARES, start, strict=True)])
    return f[:, None] * np.exp(np.sort(got, 1))
