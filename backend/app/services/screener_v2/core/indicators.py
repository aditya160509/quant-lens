"""Every indicator of the Screener for many names at one date, in one pass over the arrays. A gap means what it meant to pandas: a window with a hole has no answer."""

from __future__ import annotations

import math

import numpy as np
from numba import njit

NAN = np.nan
SMA = (20, 50, 100, 200)
RETURNS = ((1, "return_1d"), (5, "return_1w"), (21, "return_1m"), (63, "return_3m"), (126, "return_6m"), (252, "return_12m"))


@njit(cache=True, nogil=True)
def _mean(x, a, b, whole=True):
    """Mean of x[a:b]. With `whole` every value has to be there."""
    if a < 0:
        return NAN
    s, n = 0.0, 0
    for i in range(a, b):
        if x[i] == x[i]:
            s += x[i]
            n += 1
        elif whole:
            return NAN
    return s / n if n else NAN


@njit(cache=True, nogil=True)
def _var(x, a, b, ddof, whole):
    m = _mean(x, a, b, whole)
    if m != m:
        return NAN
    s, n = 0.0, 0
    for i in range(a, b):
        if x[i] == x[i]:
            s += (x[i] - m) ** 2
            n += 1
    return s / (n - ddof) if n > ddof else NAN


@njit(cache=True, nogil=True)
def _count(x, a):
    n = 0
    for i in range(max(a, 0), len(x)):
        n += x[i] == x[i]
    return n


@njit(cache=True, nogil=True)
def _ewm(x, span, least, out):
    """The exponential mean of pandas with adjust off: a gap ages what is known."""
    alpha = 2.0 / (span + 1.0)
    v, old, n = NAN, 1.0, 0
    for i in range(len(x)):
        c = x[i]
        if v == v:
            if c == c:
                n += 1
                if old == 1.0:  # nothing missing since the last one: no need to divide
                    v += alpha * (c - v)
                else:
                    old *= 1.0 - alpha
                    v, old = (old * v + alpha * c) / (old + alpha), 1.0
            else:
                old *= 1.0 - alpha
        elif c == c:
            v, n = c, n + 1
        out[i] = v if n >= least else NAN


@njit(cache=True, nogil=True)
def _wilder(x, period, out):
    """Wilder's average: from the mean of the first `period` values on, and nothing after a gap."""
    t = len(x)
    out[:] = NAN
    start = 0
    while start < t and not np.isfinite(x[start]):
        start += 1
    seed = start + period - 1
    if seed >= t:
        return
    s = 0.0
    for i in range(start, seed + 1):
        if not np.isfinite(x[i]):
            return
        s += x[i]
    v = out[seed] = s / period
    share = 1.0 / period
    for i in range(seed + 1, t):
        if not np.isfinite(x[i]):
            return
        v += share * (x[i] - v)
        out[i] = v


@njit(cache=True, nogil=True)
def _sma(x, w, begin, out):
    """The simple mean of the last `w` at each day from `begin` on: a running sum that keeps what rounding drops (Neumaier)."""
    out[:] = NAN
    s, lost, n = 0.0, 0.0, 0
    first = max(begin - w + 1, 0)
    for i in range(first, len(x)):
        for v, held in ((x[i], 1), (-x[i - w] if i - w >= first else 0.0, -1 if i - w >= first else 0)):
            if held and v == v:
                n += held
                t = s + v
                lost += (s - t) + v if abs(s) >= abs(v) else (v - t) + s
                s = t
        if n == w and i >= begin:
            out[i] = (s + lost) / w


@njit(cache=True, nogil=True)
def _cross_age(x, a):
    """Values seen since x last changed sign, looking from `a` on."""
    n, last, before = 0, -1, 0.0
    for i in range(max(a, 0), len(x)):
        if x[i] != x[i]:
            continue
        sign = np.sign(x[i])
        if n and sign != before:
            last = n - 1
        before = sign
        n += 1
    return float(n - last - 2) if last >= 0 else NAN


@njit(cache=True, nogil=True)
def _over(a, b):
    """a / b with nothing for a zero below or an answer without end."""
    r = a / b if b != 0 else NAN
    return r if np.isfinite(r) else NAN


@njit(cache=True, nogil=True)
def _per(a, b):
    return a / b if b != 0 else NAN


NAMES = (
    "open", "high", "low", "close", "volume_today", "volume_20d", "volume_spike_ratio", "price_usd", "dollar_volume_20d",
    *(k for _, k in RETURNS), "momentum_jt", "realized_vol_63d", "realized_vol_252d", "high_252", "low_252",
    *(f"{k}_{w}" for w in SMA for k in ("sma", "ema", "above", "below")),
    "sma20_50_cross_days", "sma50_200_cross_days", "golden_cross_today", "death_cross_today", "golden_cross_within_20d", "death_cross_within_20d", "golden_cross_age_days", "death_cross_age_days",
    "macd", "macd_signal", "macd_histogram", "macd_cross_days", "bollinger_upper", "bollinger_lower", "bollinger_pct_b", "bollinger_band_width",
    "atr_14", "adx_14", "dmi_plus", "dmi_minus", "stochastic_k", "stochastic_d", "williams_r", "obv_20d_slope", "rsi_14", "gap_1d",
    "max_1d_return_252d", "max_1d_return_21d", "min_1d_return_252d", "up_days", "down_days", "amihud_20d", "yang_zhang",
)


@njit(cache=True, nogil=True)
def _one(o, h, l, c, v, u, live, p, out):
    """One name. `u` is its close in dollars, `live` the days on which any name has a range, `p` the lengths the reader chose."""
    rsi_p, sto_p, sto_d, adx_p, atr_p = int(p[0]), int(p[1]), int(p[2]), int(p[3]), int(p[4])
    bb_p, macd_f, macd_s, macd_n, look = int(p[5]), int(p[6]), int(p[7]), int(p[8]), int(p[9])
    t = len(c)
    z = t - 1
    k = 0
    a, b, w1 = np.empty(t), np.empty(t), np.empty(t)
    r = np.full(t, NAN)
    for i in range(1, t):
        r[i] = c[i] / c[i - 1] - 1.0
    # what it traded at
    out[0], out[1], out[2], out[3], out[4] = o[z], h[z], l[z], c[z], v[z]
    out[5] = _mean(v, t - 20, t)
    out[6] = _over(v[z], out[5])
    out[7] = u[z]
    for i in range(max(t - 20, 0), t):
        a[i] = v[i] * u[i]
    out[8] = _mean(a, t - 20, t)
    k = 9
    for d in (1, 5, 21, 63, 126, 252):
        out[k] = c[z] / c[z - d] - 1.0 if t > d else NAN
        k += 1
    out[k] = c[z - 21] / c[z - 252] - 1.0 if t > 252 else NAN
    out[k + 1] = math.sqrt(_var(r, max(t - 63, 0), t, 1, False)) * math.sqrt(252)
    out[k + 2] = math.sqrt(_var(r, max(t - 252, 0), t, 1, False)) * math.sqrt(252)
    top, low = NAN, NAN
    for i in range(max(t - 252, 0), t):
        if c[i] == c[i]:
            top = c[i] if top != top or c[i] > top else top
            low = c[i] if low != low or c[i] < low else low
    out[k + 3], out[k + 4] = top, low
    k += 5
    # means and their crossings
    back = max(look, 21) + 1
    s20, s50, s200 = np.empty(t), np.empty(t), np.empty(t)
    for w in (20, 50, 100, 200):
        s = s20 if w == 20 else s50 if w == 50 else s200 if w == 200 else a
        _sma(c, w, t - back, s)
        _ewm(c, w, min(w, t), b)
        out[k], out[k + 1] = s[z], b[z]
        fine = t > 1 and c[z] == c[z] and c[z - 1] == c[z - 1] and s[z] == s[z] and s[z - 1] == s[z - 1]
        now, was = c[z] > s[z], t > 1 and c[z - 1] > s[z - 1]
        out[k + 2] = (1.0 if now and not was else 0.0) if fine else NAN
        out[k + 3] = (1.0 if was and not now else 0.0) if fine else NAN
        k += 4
    out[k] = _cross_age(s20 - s50, t - look)
    out[k + 1] = _cross_age(s50 - s200, t - look)
    gold, death, gold20, death20, gold_age, death_age = 0.0, 0.0, 0.0, 0.0, NAN, NAN
    for i in range(max(t - max(look, 20), 1), t):
        if s50[i] == s50[i] and s200[i] == s200[i] and s50[i - 1] == s50[i - 1] and s200[i - 1] == s200[i - 1]:
            turn = int(s50[i] > s200[i]) - int(s50[i - 1] > s200[i - 1])
            if turn == 1:
                gold, gold20 = 1.0 if i == z else 0.0, 1.0 if i >= t - 20 else gold20
                gold_age = float(z - i) if i >= t - look else gold_age
            elif turn == -1:
                death, death20 = 1.0 if i == z else 0.0, 1.0 if i >= t - 20 else death20
                death_age = float(z - i) if i >= t - look else death_age
    out[k + 2], out[k + 3], out[k + 4], out[k + 5], out[k + 6], out[k + 7] = gold, death, gold20, death20, gold_age, death_age
    k += 8
    _ewm(c, macd_f, macd_f, a)
    _ewm(c, macd_s, macd_s, b)
    a -= b
    _ewm(a, macd_n, macd_n, b)
    out[k], out[k + 1], out[k + 2] = a[z], b[z], a[z] - b[z]
    out[k + 3] = _cross_age(a - b, t - 20)
    k += 4
    # bands
    mid, wide = _mean(c, t - bb_p, t), p[10] * math.sqrt(_var(c, t - bb_p, t, 0, True))
    up, down = mid + wide, mid - wide
    out[k], out[k + 1], out[k + 2], out[k + 3] = up, down, _per(c[z] - down, up - down), _per(up - down, mid)
    k += 4
    # true range, and direction from it
    n = 0
    for i in range(t):
        if live[i]:
            x = h[i] - l[i]
            if i:
                for y in (abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])):
                    x = y if x != x or y > x else x
            a[n] = x
            n += 1
    _wilder(a[:n], atr_p, b[:n])
    out[k] = b[n - 1] if n else NAN
    _wilder(a[:n], adx_p, b[:n])
    n = 0
    for i in range(t):  # back on every day
        w1[i] = NAN
        if live[i]:
            w1[i] = b[n] if b[n] != 0 else NAN
            n += 1
    plus, minus = np.full(t, NAN), np.full(t, NAN)
    for i in range(1, t):
        rise, fall = h[i] - h[i - 1], l[i - 1] - l[i]
        if rise == rise and fall == fall:
            plus[i] = rise if rise > fall and rise > 0 else 0.0
            minus[i] = fall if fall > rise and fall > 0 else 0.0
    _wilder(plus, adx_p, a)
    _wilder(minus, adx_p, b)
    for i in range(t):
        a[i], b[i] = 100 * a[i] / w1[i], 100 * b[i] / w1[i]
        w1[i] = _per(abs(a[i] - b[i]), a[i] + b[i]) * 100
    out[k + 2], out[k + 3] = a[z], b[z]
    _wilder(w1, adx_p, a)
    out[k + 1] = a[z]
    k += 4
    # where the close stands in its range
    s, whole = 0.0, True
    for i in range(z, z - sto_d, -1):
        hi, lo = NAN, NAN
        if i - sto_p + 1 >= 0:
            hi, lo = h[i], l[i]
            for j in range(i - sto_p + 1, i + 1):
                if h[j] != h[j]:
                    hi = NAN
                elif hi == hi and h[j] > hi:
                    hi = h[j]
                if l[j] != l[j]:
                    lo = NAN
                elif lo == lo and l[j] < lo:
                    lo = l[j]
        x = _per(c[i] - lo, hi - lo) * 100 if i >= 0 else NAN
        if i == z:
            out[k], out[k + 2] = x, _per(-100 * (hi - c[i]), hi - lo)
        s += x
        whole = whole and x == x
    out[k + 1] = s / sto_d if whole else NAN
    k += 3
    # volume that came with rises less that with falls
    s = 0.0
    for i in range(t):
        x = np.sign(c[i] - c[i - 1]) * v[i] if i else NAN
        a[i] = NAN
        if x == x:
            s += x
            a[i] = s
    x = NAN
    if t >= 20:
        x = 0.0
        for i in range(20):
            x += (i - 9.5) * (a[t - 20 + i] - a[t - 20])
        x /= 665.0
    out[k] = x
    for i in range(t):
        d = c[i] - c[i - 1] if i else NAN
        a[i], b[i] = d if d != d else max(d, 0.0), d if d != d else max(-d, 0.0)
    _wilder(a, rsi_p, w1)
    gain = w1[z]
    _wilder(b, rsi_p, w1)
    loss = w1[z]
    x = 100 - 100 / (1 + _per(gain, loss))
    if loss == 0 and gain > 0:
        x = 100.0
    elif gain == 0 and loss > 0:
        x = 0.0
    elif gain == 0 and loss == 0:
        x = 50.0
    out[k + 1] = x
    prior = c[z - 1] if t > 1 else NAN
    out[k + 2] = _over(o[z] - prior, prior)
    k += 3
    # the largest days
    for q, days in enumerate((252, 21, 252)):
        x = NAN
        for i in range(max(t - days, 0), t):
            if r[i] == r[i] and (x != x or (r[i] < x if q == 2 else r[i] > x)):
                x = r[i]
        out[k + q] = x
    n = 0
    while n < t and r[z - n] > 0:
        n += 1
    out[k + 3] = n
    n = 0
    while n < t and r[z - n] < 0:
        n += 1
    out[k + 4] = n
    for i in range(max(t - 20, 0), t):
        a[i] = _per(abs(r[i]), v[i] * u[i])
    out[k + 5] = _mean(a, t - 20, t)
    # Yang and Zhang's volatility
    x = NAN
    if t >= 63:
        for i in range(t - 63, t):
            a[i] = b[i] = w1[i] = NAN
            if o[i] > 0 and h[i] > 0 and l[i] > 0 and c[i] > 0:
                if i and c[i - 1] > 0:
                    a[i] = math.log(o[i] / c[i - 1])
                b[i] = math.log(c[i] / o[i])
                w1[i] = math.log(h[i] / o[i]) * math.log(h[i] / c[i]) + math.log(l[i] / o[i]) * math.log(l[i] / c[i])
        share = 0.34 / (1.34 + 64.0 / 62.0)
        x = _var(a, t - 63, t, 1, True) + share * _var(b, t - 63, t, 1, True) + (1.0 - share) * _mean(w1, t - 63, t)
        x = math.sqrt(max(x, 0.0) * 21.0) if x == x else NAN
    out[k + 6] = x


@njit(cache=True, nogil=True)
def _all(o, h, l, c, v, u, p, out):
    live = np.zeros(len(c), np.bool_)
    for j in range(c.shape[1]):
        for i in range(len(c)):
            hi, lo = h[i, j] == h[i, j], l[i, j] == l[i, j]
            live[i] |= (hi and lo) or (i > 0 and c[i - 1, j] == c[i - 1, j] and (hi or lo))
    for j in range(c.shape[1]):
        _one(o[:, j], h[:, j], l[:, j], c[:, j], v[:, j], u[:, j], live, p, out[j])


def indicators(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, v: np.ndarray, u: np.ndarray, lengths: tuple[float, ...]) -> dict[str, np.ndarray]:
    """`lengths` are RSI, stochastic, its mean, ADX, ATR, bands, MACD fast, slow and signal, days a crossing is looked for, and the width of the bands."""
    out = np.full((c.shape[1], len(NAMES)), NAN)
    _all(*(np.asfortranarray(x) for x in (o, h, l, c, v, u)), np.array(lengths, dtype=np.float64), out)
    return dict(zip(NAMES, out.T, strict=True))
