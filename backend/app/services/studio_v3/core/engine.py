"""Two engines over one fill model (docs/studio/plan/PLAN.md §5.1).

`vector`: one numba kernel over (bars x symbols) arrays; used for signal strategies, sweeps and robustness repeats.
`event`:  a plain Python bar loop with a strategy hook (`on_bar(ctx)`); used for Python strategies and as the cross-check.
Both take every price decision from `fills.py`; a test asserts they agree trade for trade.

Bar order (both engines):
1. open: pending exits fill, then pending entries in symbol order (next-open mode)
2. inside the bar: stops and targets (scale-out level before the final target)
3. close: time stop, breakeven, trailing stop, exit signal, delisting settle; borrow and interest; mark equity
4. close: entry signals take free slots by score, sized on the equity just marked
5. same-close mode: the orders of steps 3 and 4 fill at this close instead of the next open.
   Next-close and next-average modes: they fill late in the next bar, after its stops and targets, at its close or at (O+H+L+C)/4
6. close: risk stops. A breach of max_drawdown or max_daily_loss flats every position at the next fill and blocks new orders.
"""

from __future__ import annotations

import math
import weakref
from collections import OrderedDict
from dataclasses import astuple, dataclass, field, fields
from typing import NamedTuple

import numpy as np

from . import fills
from .fills import STOP as F_STOP
from .fills import TARGET as F_TARGET

try:
    from numba import njit
except ImportError:  # pragma: no cover - fallback: the same kernel runs uncompiled
    def njit(*a, **k):
        return (lambda f: f) if not (a and callable(a[0])) else a[0]


@dataclass(frozen=True)
class Params:
    fill: float = 0  # 0 next open, 1 same close, 2 next close, 3 the next day's average price
    stop: float = 0.0  # fraction of entry price
    target: float = 0.0
    trail: float = 0.0
    time_stop: float = 0  # bars
    breakeven: float = 0.0  # move the stop to entry after this favourable move
    scale_at: float = 0.0  # take `scale_frac` off at this favourable move
    scale_frac: float = 0.0
    size_mode: float = fills.EQUAL
    size: float = 0.0
    max_positions: float = 0  # 0 = no cap
    commission_bps: float = 1.0
    commission_share: float = 0.0
    commission_min: float = 0.0
    slippage_bps: float = 2.0
    slippage_range: float = 0.0
    borrow_bps: float = 50.0  # a year, on short notional
    volume_cap: float = 0.0  # max share of the fill bar's volume; 0 = off
    delist_haircut: float = 0.0
    leverage: float = 1.0
    capital: float = 100_000.0
    max_dd: float = 0.0  # flatten and stop trading at this fall from the equity peak
    max_daily_loss: float = 0.0  # the same, from the previous session's close
    max_position: float = 0.0  # share of equity per name; 0 = off
    max_gross: float = 0.0  # share of equity across all names; 0 = off
    scale_at2: float = 0.0  # second profit rung, above `scale_at`
    scale_frac2: float = 0.0
    cooldown_losses: float = 0  # after this many losing trades in a row, open nothing for `cooldown_bars`; 0 = off
    cooldown_bars: float = 0
    max_new_orders: float = 0  # orders that open or add to a position, a session; 0 = off
    financing_bps: float = 0.0  # a year, on cash borrowed under a leverage cap above 1
    spread: float = 0.0  # share of the name's bid-ask spread each fill pays; a market order pays half
    impact: float = 0.0  # price impact: this times daily volatility times the root of the order's share of a day's volume
    cash_bps: float = 0.0  # a year, earned on cash not in use
    lot: float = 0.0  # orders are whole multiples of this many shares; 0 allows fractions
    target_first: float = 0.0  # 1: a bar holding both the stop and the target fills the target


LATE = {2: "close", 3: "average"}  # fill choice -> when in the bar a plain order fills
EVENT_ONLY = ("cooldown_losses", "max_new_orders")  # limits only the event engine applies

(P_FILL, P_STOP, P_TGT, P_TRAIL, P_TIME, P_BE, P_SCALE_AT, P_SCALE_FRAC, P_SIZE_MODE, P_SIZE, P_MAXPOS, P_COMM_BPS, P_COMM_SHARE,
 P_COMM_MIN, P_SLIP_BPS, P_SLIP_RANGE, P_BORROW, P_VOLCAP, P_HAIRCUT, P_LEV, P_CAPITAL, P_MAXDD, P_MAXDAY, P_MAXPOSW, P_MAXGROSS,
 P_SCALE_AT2, P_SCALE_FRAC2, P_COOL_LOSSES, P_COOL_BARS, P_MAX_NEW, P_FINANCE, P_SPREAD, P_IMPACT, P_CASH, P_LOT, P_TGT1) = range(len(fields(Params)))

# exit reasons
R_SIGNAL, R_STOP, R_TARGET, R_TRAIL, R_TIME, R_DELISTED, R_OPEN, R_BREAKEVEN, R_SCALE, R_RISK = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
REASONS = {R_SIGNAL: "signal", R_STOP: "stop", R_TARGET: "target", R_TRAIL: "trailing stop", R_TIME: "time stop", R_DELISTED: "delisted",
           R_OPEN: "open at end", R_BREAKEVEN: "breakeven stop", R_SCALE: "scale out", R_RISK: "risk stop"}

ENGINE_VERSION = "3.3"  # bump when a change can move a run's numbers
MAX_ORDER_LOG = 20_000

# trade columns
(T_SYM, T_DIR, T_ENTRY_BAR, T_EXIT_BAR, T_ENTRY_PX, T_EXIT_PX, T_SHARES, T_PNL, T_RET, T_MAE, T_MFE, T_REASON, T_COSTS, T_SIGNAL_BAR,
 T_RISK, T_STOP, T_TGT, T_SLIP) = range(18)
NT = 18  # T_STOP and T_TGT: the stop and target levels when the trade closed, NaN when unset; T_SLIP: slippage paid, already inside the fill prices

# vector-engine state columns per symbol
SH, EPX, EBAR, STOP, TGT, SCL, HW, LO, HI, ECOST, ESLIP, SKIND, PDIR, PSH, PEXIT, SIGBAR, LAST, RISK, SCL2 = range(19)
NS = 19
CASH, COSTS, NTR, UNFILLED, TRADED = range(5)

_fill_price = njit(cache=True)(fills.fill_price)
_commission = njit(cache=True)(fills.commission)
_exit_check = njit(cache=True)(fills.exit_check)
_size_shares = njit(cache=True)(fills.size_shares)
_kelly = njit(cache=True)(fills.kelly)
_order_slippage = njit(cache=True)(fills.order_slippage)
_whole = njit(cache=True)(fills.whole)


_LIQUID: OrderedDict[int, tuple] = OrderedDict()  # the last few answers of `liquidity`, by the arrays they were read from


def liquidity(close: np.ndarray, volume: np.ndarray) -> np.ndarray:
    """`_liquidity`, kept while the same price arrays are traded again: a question may run one strategy hundreds of times."""
    kept = _LIQUID.get(id(close))
    if kept and kept[0]() is close and kept[1]() is volume:
        return kept[2]
    out = _liquidity(close, volume)
    _LIQUID[id(close)] = weakref.ref(close), weakref.ref(volume), out
    while len(_LIQUID) > 3:
        _LIQUID.popitem(last=False)
    return out


def _liquidity(close: np.ndarray, volume: np.ndarray, days: int = 20) -> np.ndarray:
    """(2, bars, names): the spread as a share of the price, and daily volatility over the root of a day's volume. Both read the days before each bar.
    The spread is dollars a day to the power -0.4 (0.4% at $1 million a day, 0.01% at $10 billion), as Portfolio123 uses where it holds no quotes."""
    import pandas as pd

    c = pd.DataFrame(close).ffill()
    moves = np.log(c).diff()
    volatility = moves.rolling(days, min_periods=5).std().shift(1).fillna(0.02).to_numpy()
    shares = pd.DataFrame(volume).where(np.isfinite(close)).rolling(days, min_periods=1).mean().shift(1).bfill(limit=1).to_numpy()
    prices = c.shift(1).bfill(limit=1).to_numpy()
    shares = np.where(np.isfinite(shares) & (shares > 0), shares, 1e4 / np.where(np.isfinite(prices) & (prices > 0), prices, 1.0))  # unknown volume trades like a very thin name
    dollars = np.maximum(shares * np.nan_to_num(prices, nan=1.0), 1.0)
    return np.stack([np.minimum(dollars**-0.4, fills.MOST_SLIPPAGE), volatility / np.sqrt(shares)])


@njit(cache=True)
def _close(S, acct, trades, P, Q, n, t, raw, reason, frac, bar_range):
    d = 1.0 if S[n, SH] > 0 else -1.0
    held = abs(S[n, SH])
    sh = held * frac
    if frac < 1.0 and P[P_LOT] > 0.0:
        sh = _whole(sh, P[P_LOT])
        if sh <= 0.0:
            return
        frac = min(sh / held, 1.0)
    extra = _order_slippage(sh, P[P_SPREAD], P[P_IMPACT], Q[0, t, n], Q[1, t, n]) if P[P_SPREAD] > 0.0 or P[P_IMPACT] > 0.0 else 0.0
    px = _fill_price(raw, -d, P[P_SLIP_BPS], P[P_SLIP_RANGE], bar_range, extra)
    comm = _commission(sh, px, P[P_COMM_BPS], P[P_COMM_SHARE], P[P_COMM_MIN])
    slip = sh * abs(px - raw)
    ecost, eslip, risk = S[n, ECOST] * frac, S[n, ESLIP] * frac, S[n, RISK] * frac
    pnl = d * sh * (px - S[n, EPX]) - comm - ecost
    acct[CASH] += d * sh * px - comm
    acct[COSTS] += comm + slip
    acct[TRADED] += sh * px
    lo, hi = min(S[n, LO], raw), max(S[n, HI], raw)
    k = int(acct[NTR])
    trades[k, T_SYM], trades[k, T_DIR], trades[k, T_ENTRY_BAR], trades[k, T_EXIT_BAR] = n, d, S[n, EBAR], t
    trades[k, T_ENTRY_PX], trades[k, T_EXIT_PX], trades[k, T_SHARES], trades[k, T_PNL] = S[n, EPX], px, sh, pnl
    trades[k, T_RET] = pnl / (sh * S[n, EPX])
    trades[k, T_MAE] = (lo / S[n, EPX] - 1.0) if d > 0 else -(hi / S[n, EPX] - 1.0)
    trades[k, T_MFE] = (hi / S[n, EPX] - 1.0) if d > 0 else -(lo / S[n, EPX] - 1.0)
    trades[k, T_REASON], trades[k, T_COSTS], trades[k, T_SIGNAL_BAR], trades[k, T_RISK] = reason, comm + slip + ecost + eslip, S[n, SIGBAR], risk
    trades[k, T_STOP], trades[k, T_TGT], trades[k, T_SLIP] = S[n, STOP], S[n, TGT], slip + eslip
    acct[NTR] += 1
    if frac >= 1.0:
        S[n, SH] = 0.0
        S[n, PEXIT] = 0.0
    else:
        S[n, SH] -= d * sh
        S[n, ECOST] -= ecost
        S[n, ESLIP] -= eslip
        S[n, RISK] -= risk


@njit(cache=True)
def _take(S, acct, trades, P, Q, n, t, o, h, l, px, rng):
    """Take profit in order: the first scale rung, the second, then the rest at the target. Each rung sells a
    fraction of what is left and is priced at its own level, so a gap through both is not split at one price."""
    d = 1.0 if S[n, SH] > 0.0 else -1.0
    for k in range(2):
        col = SCL if k == 0 else SCL2
        frac = P[P_SCALE_FRAC] if k == 0 else P[P_SCALE_FRAC2]
        if S[n, SH] == 0.0:
            return
        if np.isfinite(S[n, col]):
            _close(S, acct, trades, P, Q, n, t, px, R_SCALE, frac, rng)
            S[n, col] = np.nan
            level = S[n, SCL] if np.isfinite(S[n, SCL]) else (S[n, SCL2] if np.isfinite(S[n, SCL2]) else S[n, TGT])
            reason, px = _exit_check(d, o, h, l, np.nan, level)
            if reason != F_TARGET:
                return
    if S[n, SH] != 0.0:
        _close(S, acct, trades, P, Q, n, t, px, R_TARGET, 1.0, rng)


@njit(cache=True)
def _mark(S, acct):
    eq, gross, net, npos = acct[CASH], 0.0, 0.0, 0
    for n in range(S.shape[0]):
        if S[n, SH] != 0.0:
            val = S[n, SH] * S[n, LAST]
            eq += val
            gross += abs(val)
            net += val
            npos += 1
    return eq, gross, net, npos


@njit(cache=True)
def _execute(S, acct, trades, P, Q, t, px, rng, vol, stop_dist, has_dist):
    """Fill pending exits, then pending entries, at this row of prices. An exit marked below zero was asked for on this bar and waits for the next."""
    N = S.shape[0]
    for n in range(N):
        if S[n, PEXIT] > 0.0 and S[n, SH] != 0.0 and np.isfinite(px[n]):
            _close(S, acct, trades, P, Q, n, t, px[n], S[n, PEXIT], 1.0, rng[n])
    eq, gross, _, _ = _mark(S, acct)
    for n in range(N):
        d = S[n, PDIR]
        if d == 0.0 or not np.isfinite(px[n]):
            continue
        sh = S[n, PSH]
        if P[P_VOLCAP] > 0.0 and np.isfinite(vol[n]) and sh > P[P_VOLCAP] * vol[n]:
            sh = P[P_VOLCAP] * vol[n]
        extra = _order_slippage(sh, P[P_SPREAD], P[P_IMPACT], Q[0, t, n], Q[1, t, n]) if P[P_SPREAD] > 0.0 or P[P_IMPACT] > 0.0 else 0.0
        p = _fill_price(px[n], d, P[P_SLIP_BPS], P[P_SLIP_RANGE], rng[n], extra)
        avail = eq * P[P_LEV] - gross
        if P[P_MAXGROSS] > 0.0:
            avail = min(avail, eq * P[P_MAXGROSS] - gross)
        if P[P_MAXPOSW] > 0.0:
            avail = min(avail, eq * P[P_MAXPOSW])
        if sh * p > avail:
            sh = max(avail, 0.0) / p
        sh = _whole(sh, P[P_LOT])
        S[n, PDIR] = 0.0
        if sh < S[n, PSH] - 1e-9:
            acct[UNFILLED] += 1
        if sh <= 1e-9:
            continue
        comm = _commission(sh, p, P[P_COMM_BPS], P[P_COMM_SHARE], P[P_COMM_MIN])
        slip = sh * abs(p - px[n])
        acct[CASH] -= d * sh * p + comm
        acct[COSTS] += comm + slip
        acct[TRADED] += sh * p
        gross += sh * p
        dist = stop_dist[int(S[n, SIGBAR]), n] if has_dist else p * P[P_STOP]
        S[n, SH], S[n, EPX], S[n, EBAR], S[n, LAST] = d * sh, p, t, p
        S[n, STOP] = p - d * dist if dist > 0.0 else np.nan
        S[n, TGT] = p * (1.0 + d * P[P_TGT]) if P[P_TGT] > 0.0 else np.nan
        S[n, SCL] = p * (1.0 + d * P[P_SCALE_AT]) if P[P_SCALE_AT] > 0.0 and P[P_SCALE_FRAC] > 0.0 else np.nan
        S[n, SCL2] = p * (1.0 + d * P[P_SCALE_AT2]) if P[P_SCALE_AT2] > 0.0 and P[P_SCALE_FRAC2] > 0.0 else np.nan
        S[n, HW], S[n, LO], S[n, HI] = p, p, p
        S[n, ECOST], S[n, ESLIP], S[n, SKIND], S[n, PEXIT] = comm, slip, R_STOP, 0.0
        S[n, RISK] = sh * dist if dist > 0.0 else np.nan


@njit(cache=True, nogil=True)
def _vector(o, h, l, c, v, entries, exits, score, has_score, stop_dist, has_dist, size_vol, has_vol, last_bar, P, Q):
    T, N = c.shape
    S = np.zeros((N, NS))
    acct = np.zeros(5)
    acct[CASH] = P[P_CAPITAL]
    trades = np.empty((2 * np.count_nonzero(entries) + N + 1, NT))
    net, gross_eq, gross_x, net_x, npos_t, traded = np.empty(T), np.empty(T), np.empty(T), np.empty(T), np.empty(T), np.empty(T)
    cand = np.empty(N, dtype=np.int64)
    peak, prev_eq, halted = P[P_CAPITAL], P[P_CAPITAL], 0
    risk_bar, risk_kind, risk_value = -1.0, 0.0, 0.0
    for t in range(T):
        acct[TRADED] = 0.0
        rng = h[t] - l[t]
        if P[P_FILL] == 0.0:
            _execute(S, acct, trades, P, Q, t, o[t], rng, v[t], stop_dist, has_dist)
        for n in range(N):
            if S[n, SH] == 0.0 or not np.isfinite(c[t, n]):
                continue
            d = 1.0 if S[n, SH] > 0 else -1.0
            asked = -1.0 if P[P_FILL] >= 2.0 else 1.0
            if S[n, EBAR] < t or P[P_FILL] == 0.0:  # a same-close entry has not lived through this bar
                level = S[n, SCL] if np.isfinite(S[n, SCL]) else (S[n, SCL2] if np.isfinite(S[n, SCL2]) else S[n, TGT])
                reason, px = _exit_check(d, o[t, n], h[t, n], l[t, n], S[n, STOP], level, P[P_TGT1] > 0.0)
                if reason == F_STOP:
                    _close(S, acct, trades, P, Q, n, t, px, S[n, SKIND], 1.0, rng[n])
                elif reason == F_TARGET:
                    _take(S, acct, trades, P, Q, n, t, o[t, n], h[t, n], l[t, n], px, rng[n])
            if S[n, SH] == 0.0:
                continue
            S[n, LO], S[n, HI], S[n, LAST] = min(S[n, LO], l[t, n]), max(S[n, HI], h[t, n]), c[t, n]
            if P[P_TIME] > 0.0 and t + 1 - S[n, EBAR] >= P[P_TIME] and S[n, PEXIT] == 0.0:
                S[n, PEXIT] = asked * R_TIME
            best = h[t, n] if d > 0 else l[t, n]
            if P[P_BE] > 0.0 and S[n, SKIND] != R_BREAKEVEN and d * (best / S[n, EPX] - 1.0) >= P[P_BE] and not d * (S[n, STOP] - S[n, EPX]) >= 0.0:
                S[n, STOP], S[n, SKIND] = S[n, EPX], R_BREAKEVEN
            if P[P_TRAIL] > 0.0:
                S[n, HW] = max(S[n, HW], best) if d > 0 else min(S[n, HW], best)
                ts = S[n, HW] * (1.0 - d * P[P_TRAIL])
                if not d * (S[n, STOP] - ts) >= 0.0:
                    S[n, STOP], S[n, SKIND] = ts, R_TRAIL
            if S[n, PEXIT] == 0.0 and (exits[t, n] & (1 if d > 0 else 2)) != 0:
                S[n, PEXIT] = asked * R_SIGNAL
        if P[P_FILL] >= 2.0:  # orders of the bar before fill late in this one, after its stops
            _execute(S, acct, trades, P, Q, t, c[t] if P[P_FILL] == 2.0 else (o[t] + h[t] + l[t] + c[t]) / 4.0, rng, v[t], stop_dist, has_dist)
            for n in range(N):
                S[n, PEXIT] = abs(S[n, PEXIT])
                if S[n, SH] != 0.0 and S[n, EBAR] == t and np.isfinite(c[t, n]):
                    S[n, LAST] = c[t, n]
                    if S[n, PEXIT] == 0.0 and (exits[t, n] & (1 if S[n, SH] > 0 else 2)) != 0:
                        S[n, PEXIT] = R_SIGNAL
        for n in range(N):
            if S[n, SH] != 0.0 and t == last_bar[n]:
                _close(S, acct, trades, P, Q, n, t, c[t, n] * (1.0 - P[P_HAIRCUT]), R_DELISTED, 1.0, 0.0)
        if P[P_BORROW] > 0.0:
            for n in range(N):
                if S[n, SH] < 0.0:
                    b = -S[n, SH] * S[n, LAST] * P[P_BORROW] / 1e4 / 252.0
                    acct[CASH] -= b
                    acct[COSTS] += b
                    S[n, ECOST] += b
        if P[P_FINANCE] > 0.0 and P[P_LEV] > 1.0 and acct[CASH] < 0.0:
            b = -acct[CASH] * P[P_FINANCE] / 1e4 / 252.0
            acct[CASH] -= b
            acct[COSTS] += b
        eq, gx, nx, npos = _mark(S, acct)
        if P[P_CASH] > 0.0:
            spare = max(acct[CASH] - (gx - nx) / 2.0, 0.0) * P[P_CASH] / 1e4 / 252.0  # what a short sale brought in is held against it
            acct[CASH] += spare
            eq += spare
        # entry signals
        k = 0
        held = 0
        for n in range(N):
            if S[n, SH] != 0.0 and S[n, PEXIT] == 0.0:
                held += 1
            if S[n, PDIR] != 0.0:
                held += 1
            if entries[t, n] != 0 and S[n, SH] == 0.0 and S[n, PDIR] == 0.0 and t < last_bar[n] and np.isfinite(c[t, n]):
                cand[k] = n
                k += 1
        if k > 0 and halted == 0:
            slots = k if P[P_MAXPOS] <= 0.0 else min(k, max(int(P[P_MAXPOS]) - held, 0))
            order = cand[:k]
            if has_score and slots < k:
                sc = np.empty(k)
                for i in range(k):
                    sc[i] = -score[t, cand[i]] if np.isfinite(score[t, cand[i]]) else np.inf
                order = cand[:k][np.argsort(sc, kind="mergesort")]
            per = min(P[P_MAXPOS], float(N)) if P[P_MAXPOS] > 0.0 else float(N)
            kf = _kelly(trades[:, T_RET], int(acct[NTR])) if int(P[P_SIZE_MODE]) == 7 else np.nan
            mean_par = np.nan
            if int(P[P_SIZE_MODE]) == 8 and has_vol:
                tot, cnt = 0.0, 0
                for i in range(slots):
                    v_ = size_vol[t, order[i]]
                    if np.isfinite(v_) and v_ > 0:
                        tot += 1.0 / v_
                        cnt += 1
                mean_par = tot / cnt if cnt else np.nan
            mean_sc = np.nan
            if int(P[P_SIZE_MODE]) == 6 and has_score:
                tot, cnt = 0.0, 0
                for i in range(slots):
                    v_ = score[t, order[i]]
                    if np.isfinite(v_) and v_ > 0:
                        tot += v_
                        cnt += 1
                mean_sc = tot / cnt if cnt else np.nan
            for i in range(slots):
                n = order[i]
                dist = stop_dist[t, n] if has_dist else c[t, n] * P[P_STOP]
                mult = kf
                if int(P[P_SIZE_MODE]) == 6:
                    v_ = score[t, n] if has_score else np.nan
                    mult = min(max(v_ / mean_sc, 0.0), 3.0) if np.isfinite(v_) and mean_sc > 0 else 1.0
                if int(P[P_SIZE_MODE]) == 8:
                    v_ = size_vol[t, n] if has_vol else np.nan
                    mult = min((1.0 / v_) / mean_par, 3.0) if np.isfinite(v_) and v_ > 0 and np.isfinite(mean_par) and mean_par > 0 else 1.0
                sh = _size_shares(int(P[P_SIZE_MODE]), P[P_SIZE], eq, c[t, n], dist, per, size_vol[t, n] if has_vol else np.nan, mult)
                sh = _whole(sh, P[P_LOT])
                if sh > 0.0:
                    S[n, PDIR], S[n, PSH], S[n, SIGBAR] = entries[t, n], sh, t
        if P[P_FILL] == 1.0:
            _execute(S, acct, trades, P, Q, t, c[t], rng, v[t], stop_dist, has_dist)
            eq, gx, nx, npos = _mark(S, acct)
        net[t], gross_eq[t], gross_x[t], net_x[t], npos_t[t], traded[t] = eq, eq + acct[COSTS], gx / eq, nx / eq, npos, acct[TRADED]
        if halted == 0:
            peak = max(peak, eq)
            kind, value = 0.0, 0.0
            if P[P_MAXDD] > 0.0 and peak > 0.0 and eq / peak - 1.0 <= -P[P_MAXDD]:
                kind, value = 1.0, eq / peak - 1.0
            elif P[P_MAXDAY] > 0.0 and prev_eq > 0.0 and eq / prev_eq - 1.0 <= -P[P_MAXDAY]:
                kind, value = 2.0, eq / prev_eq - 1.0
            if kind != 0.0:
                halted, risk_bar, risk_kind, risk_value = 1, float(t), kind, value
                for n in range(N):
                    S[n, PDIR] = 0.0
                    if S[n, SH] != 0.0:
                        S[n, PEXIT] = R_RISK
        prev_eq = eq
    for n in range(N):  # still open at the end: marked, not sold
        if S[n, SH] != 0.0:
            d = 1.0 if S[n, SH] > 0 else -1.0
            sh, k = abs(S[n, SH]), int(acct[NTR])
            pnl = d * sh * (S[n, LAST] - S[n, EPX]) - S[n, ECOST]
            trades[k, T_SYM], trades[k, T_DIR], trades[k, T_ENTRY_BAR], trades[k, T_EXIT_BAR] = n, d, S[n, EBAR], T - 1
            trades[k, T_ENTRY_PX], trades[k, T_EXIT_PX], trades[k, T_SHARES], trades[k, T_PNL] = S[n, EPX], S[n, LAST], sh, pnl
            trades[k, T_RET] = pnl / (sh * S[n, EPX])
            trades[k, T_MAE] = (S[n, LO] / S[n, EPX] - 1.0) if d > 0 else -(S[n, HI] / S[n, EPX] - 1.0)
            trades[k, T_MFE] = (S[n, HI] / S[n, EPX] - 1.0) if d > 0 else -(S[n, LO] / S[n, EPX] - 1.0)
            trades[k, T_REASON], trades[k, T_COSTS], trades[k, T_SIGNAL_BAR], trades[k, T_RISK] = R_OPEN, S[n, ECOST] + S[n, ESLIP], S[n, SIGBAR], S[n, RISK]
            trades[k, T_STOP], trades[k, T_TGT], trades[k, T_SLIP] = S[n, STOP], S[n, TGT], S[n, ESLIP]
            acct[NTR] += 1
    return trades[: int(acct[NTR])], net, gross_eq, gross_x, net_x, npos_t, traded, acct[UNFILLED], risk_bar, risk_kind, risk_value


# ---------------------------------------------------------------------------
# event engine


@dataclass
class Position:
    shares: float  # signed
    entry_px: float
    entry_bar: int
    signal_bar: int
    stop: float
    target: float
    scale: float
    scale2: float
    high_water: float
    lo: float
    hi: float
    cost: float  # entry commission and borrow, already paid in cash
    slip: float
    risk: float
    stop_kind: int = R_STOP
    trail: float = -1.0  # a bracket's own trailing fraction; negative uses Params.trail
    entries: int = 1  # fills that built this position, for max_entries
    last: float = 0.0
    exit_reason: int = 0  # pending exit at the next fill
    exit_tag: str = ""
    scale_frac: float = 0.0  # shares sold at `scale` and `scale2`, as a part of what is held then
    scale_frac2: float = 0.0


class Order(NamedTuple):
    """One working order per symbol; it stays until it fills, is replaced or cancelled, or passes `last_bar`."""

    quantity: float  # signed shares
    limit: float  # NaN when unset
    stop: float
    bar: int  # the signal bar
    at: str = ""  # "open": only at an open, "close": only at a close, "": any price
    trail: float = math.nan  # the stop follows the best price since the order at this fraction
    last_bar: float = math.inf
    partial: str = "cancel"  # what the volume cap left unfilled: "cancel", "keep" working, or "none" (all or nothing)


class Bracket(NamedTuple):
    """Exit levels as fractions of the entry price, applied when the order opens a position."""

    stop: float
    target: float
    trail: float
    scales: tuple[tuple[float, float], ...] = ()  # up to two (level, part of what is held then)


@dataclass(frozen=True, slots=True)
class Fill:
    symbol: int
    bar: int
    side: str
    quantity: float
    price: float
    fee: float


class Context:
    """What a strategy sees at the close of bar t: data up to t only, and two order calls."""

    def __init__(self, engine: EventEngine):
        self._e = engine
        self.t = 0

    def history(self, field: str, symbol: int, n: int = 1) -> np.ndarray:
        return self._e.bars[field][max(self.t + 1 - n, 0): self.t + 1, symbol]

    def position(self, symbol: int) -> float:
        p = self._e.positions.get(symbol)
        return p.shares if p else 0.0

    def enter(self, symbol: int, direction: int = 1) -> None:
        self._e.wants[symbol] = direction

    def submit(self, symbol: int, order: tuple, bracket: tuple | None = None) -> None:
        """Replace whatever this symbol had working with one order (`Order` fields), and its exits (`Bracket` fields)."""
        e = self._e
        e.pending.pop(symbol, None)
        e.wants.pop(symbol, None)
        e.brackets.pop(symbol, None)
        if bracket is not None:
            e.brackets[symbol] = Bracket(*bracket)
        e.orders[symbol] = Order(*order)

    def exit(self, symbol: int, tag: str = "") -> None:
        p = self._e.positions.get(symbol)
        if p and not p.exit_reason:
            p.exit_reason, p.exit_tag = R_SIGNAL, tag
            self._e._log(self.t, symbol, "submitted", -p.shares, self.t, note="exit")


class SignalStrategy:
    """Entry and exit arrays as an `on_bar` strategy."""

    def __init__(self, entries: np.ndarray, exits: np.ndarray):
        self.entries, self.exits = entries, exits

    def on_bar(self, ctx: Context) -> None:
        t = ctx.t
        for n in np.flatnonzero(self.exits[t]):
            pos = ctx.position(int(n))
            if pos and self.exits[t, n] & (1 if pos > 0 else 2):
                ctx.exit(int(n))
        for n in np.flatnonzero(self.entries[t]):
            ctx.enter(int(n), int(self.entries[t, n]))


class ScaleInStrategy(SignalStrategy):
    """Signals plus adds: while a long is held and `adds` fires, buy one more first-entry's size at the next open, up to `max_entries` fills (B-124)."""

    def __init__(self, entries: np.ndarray, exits: np.ndarray, adds: np.ndarray, max_entries: int):
        super().__init__(entries, exits)
        self.adds, self.max_entries = adds, max_entries

    def on_bar(self, ctx: Context) -> None:
        super().on_bar(ctx)
        e = ctx._e
        e.max_entries = self.max_entries
        for n in np.flatnonzero(self.adds[ctx.t]):
            pos = e.positions.get(int(n))
            if pos and pos.shares > 0 and not pos.exit_reason and int(n) not in e.orders:
                e.orders[int(n)] = Order(pos.shares / pos.entries, math.nan, math.nan, ctx.t)


class EventEngine:
    def __init__(self, bars: dict[str, np.ndarray], params: Params, score=None, stop_dist=None, size_vol=None):
        self.bars, self.p, self.score, self.stop_dist, self.size_vol = bars, params, score, stop_dist, size_vol
        self.liquidity = liquidity(bars["close"], bars["volume"]) if params.spread or params.impact else None
        self.positions: dict[int, Position] = {}
        self.pending: dict[int, tuple[int, float, int]] = {}  # symbol -> (direction, shares, signal bar)
        self.wants: dict[int, int] = {}
        self.orders: dict[int, Order] = {}
        self.brackets: dict[int, Bracket] = {}
        self.tags: dict[tuple[int, int], str] = {}  # (symbol, signal bar) -> the label given to the order
        self.equity: list[float] = []  # marked at each finished close
        self.losing_run, self.cool_until = 0, 0  # signals before bar `cool_until` open nothing
        self.max_entries = 0  # 0: add to a position without limit
        self.cash, self.costs, self.unfilled, self.traded = params.capital, 0.0, 0, 0.0
        self.trades: list[tuple] = []
        self.adds: list[tuple] = []  # (name, bar the position was opened, bar, shares, price, average price before) of every fill that made a held position larger
        self._fills: list[Fill] | None = None
        self.peak, self.prev_eq = params.capital, params.capital
        self.halted = False
        self.risk_events: list[dict] = []
        self.order_log: list[dict] = []  # submitted, filled, partial, rejected, cancelled; capped at MAX_ORDER_LOG

    def _log(self, t: int, n: int, state: str, quantity: float, signal_bar: int, price: float = math.nan, note: str = "", side: int = 0, tag: str | None = None) -> None:
        """quantity is signed shares; NaN with `side` (+1/-1) when the order never got a size."""
        if len(self.order_log) < MAX_ORDER_LOG:
            known = math.isfinite(quantity)
            self.order_log.append({"bar": int(t), "sym": int(n), "state": state, "side": "buy" if (quantity if known else side) > 0 else "sell",
                                   "quantity": abs(float(quantity)) if known else None, "signal_bar": int(signal_bar),
                                   "price": float(price) if math.isfinite(price) else None, "note": note,
                                   "tag": self.tags.get((int(n), int(signal_bar)), "") if tag is None else tag})

    def _slip(self, t: int, n: int, shares: float) -> float:
        """Slippage of one order beyond the flat rates, as a share of its price."""
        return 0.0 if self.liquidity is None else fills.order_slippage(shares, self.p.spread, self.p.impact, self.liquidity[0, t, n], self.liquidity[1, t, n])

    def _close(self, n: int, t: int, raw: float, reason: int, frac: float, bar_range: float, *, limit: float = math.nan) -> None:
        p, pos = self.p, self.positions[n]
        d = 1.0 if pos.shares > 0 else -1.0
        held = abs(pos.shares)
        sh = held * frac
        if frac < 1.0 and p.lot > 0:
            sh = fills.whole(sh, p.lot)
            if sh <= 0:
                return
            frac = min(sh / held, 1.0)
        px = fills.fill_price(raw, -d, p.slippage_bps, p.slippage_range, bar_range, self._slip(t, n, sh))
        if math.isfinite(limit):
            px = max(px, limit) if d > 0 else min(px, limit)
        comm = fills.commission(sh, px, p.commission_bps, p.commission_share, p.commission_min)
        slip = sh * abs(px - raw)
        ecost, eslip, risk = pos.cost * frac, pos.slip * frac, pos.risk * frac
        pnl = d * sh * (px - pos.entry_px) - comm - ecost
        self.cash += d * sh * px - comm
        self.costs += comm + slip
        self.traded += sh * px
        lo, hi = min(pos.lo, raw), max(pos.hi, raw)
        mae = (lo / pos.entry_px - 1.0) if d > 0 else -(hi / pos.entry_px - 1.0)
        mfe = (hi / pos.entry_px - 1.0) if d > 0 else -(lo / pos.entry_px - 1.0)
        self.trades.append((n, d, pos.entry_bar, t, pos.entry_px, px, sh, pnl, pnl / (sh * pos.entry_px), mae, mfe, reason,
                            comm + slip + ecost + eslip, pos.signal_bar, risk, pos.stop, pos.target, slip + eslip))
        if frac >= 1.0:
            del self.positions[n]
            self.losing_run = self.losing_run + 1 if pnl < 0 else 0
            if 0 < p.cooldown_losses <= self.losing_run:
                self.losing_run, self.cool_until = 0, t + int(p.cooldown_bars)
        else:
            pos.shares -= d * sh
            pos.cost -= ecost
            pos.slip -= eslip
            pos.risk -= risk
        if self._fills is not None:
            self._fills.append(Fill(n, t, "sell" if d > 0 else "buy", sh, px, comm))

    def _mark(self) -> tuple[float, float, float, int]:
        eq, gross, net = self.cash, 0.0, 0.0
        for n in sorted(self.positions):
            val = self.positions[n].shares * self.positions[n].last
            eq, gross, net = eq + val, gross + abs(val), net + val
        return eq, gross, net, len(self.positions)

    def _take(self, n: int, t: int, o: float, h: float, low: float, px: float, rng: float) -> None:
        pos = self.positions[n]
        d = 1.0 if pos.shares > 0 else -1.0
        for attribute, frac in (("scale", pos.scale_frac), ("scale2", pos.scale_frac2)):
            if n not in self.positions:
                return
            level = getattr(pos, attribute)
            if math.isfinite(level):
                self._close(n, t, px, R_SCALE, frac, rng)
                setattr(pos, attribute, math.nan)
                following = pos.scale if math.isfinite(pos.scale) else pos.scale2 if math.isfinite(pos.scale2) else pos.target
                reason, px = fills.exit_check(d, o, h, low, math.nan, following)
                if reason != fills.TARGET:
                    return
        if n in self.positions:
            self._close(n, t, px, R_TARGET, 1.0, rng)

    def _execute(self, t: int, px: np.ndarray, rng: np.ndarray) -> None:
        p, vol = self.p, self.bars["volume"][t]
        for n in sorted(self.positions):
            pos = self.positions[n]
            if pos.exit_reason > 0 and math.isfinite(px[n]):
                shares, reason, tag = pos.shares, pos.exit_reason, pos.exit_tag
                self._close(n, t, px[n], reason, 1.0, rng[n])
                self._log(t, n, "filled", -shares, pos.signal_bar, px[n], REASONS[reason], tag=tag)
        eq, gross, _, _ = self._mark()
        for n in sorted(self.pending):
            if not math.isfinite(px[n]):
                continue
            d, want, sigbar = self.pending.pop(n)
            sh = want
            if p.volume_cap > 0 and math.isfinite(vol[n]) and sh > p.volume_cap * vol[n]:
                sh = p.volume_cap * vol[n]
            price = fills.fill_price(px[n], d, p.slippage_bps, p.slippage_range, rng[n], self._slip(t, n, sh))
            avail = eq * p.leverage - gross
            if p.max_gross > 0:
                avail = min(avail, eq * p.max_gross - gross)
            if p.max_position > 0:
                avail = min(avail, eq * p.max_position)
            if sh * price > avail:
                sh = max(avail, 0.0) / price
            sh = fills.whole(sh, p.lot)
            if sh < want - 1e-9:
                self.unfilled += 1
            if sh <= 1e-9:
                self._log(t, n, "rejected", d * want, sigbar, note="no buying power")
                continue
            gross += sh * price
            self._open(n, t, sigbar, d, sh, px[n], price)
            self._log(t, n, "filled" if sh >= want - 1e-9 else "partial", d * sh, sigbar, price)

    def _open(self, n, t, sigbar, direction, shares, raw, price):
        p = self.p
        comm = fills.commission(shares, price, p.commission_bps, p.commission_share, p.commission_min)
        slip = shares * abs(price - raw)
        self.cash -= direction * shares * price + comm
        self.costs += comm + slip
        self.traded += shares * price
        dist = self.stop_dist[sigbar, n] if self.stop_dist is not None else price * p.stop
        pos = self.positions.get(n)
        if pos is None:
            stop_level = price - direction * dist if dist > 0 else math.nan
            target_level = price * (1 + direction * p.target) if p.target > 0 else math.nan
            trail = -1.0
            scales = [(p.scale_at, p.scale_frac), (p.scale_at2, p.scale_frac2)]
            bracket = self.brackets.pop(n, None)
            if bracket is not None:
                stop_fraction, target_fraction, trail_fraction, own_scales = bracket
                if own_scales:
                    scales = [*own_scales, (0.0, 0.0)][:2]
                stop_level = price * (1 - direction * stop_fraction) if math.isfinite(stop_fraction) else stop_level
                target_level = price * (1 + direction * target_fraction) if math.isfinite(target_fraction) else target_level
                trail = trail_fraction if math.isfinite(trail_fraction) else -1.0
            self.positions[n] = Position(
                shares=direction * shares, entry_px=price, entry_bar=t, signal_bar=sigbar,
                stop=stop_level, trail=trail,
                target=target_level,
                scale=price * (1 + direction * scales[0][0]) if min(scales[0]) > 0 else math.nan,
                scale2=price * (1 + direction * scales[1][0]) if min(scales[1]) > 0 else math.nan,
                scale_frac=scales[0][1], scale_frac2=scales[1][1],
                high_water=price, lo=price, hi=price, cost=comm, slip=slip, risk=shares * dist if dist > 0 else math.nan, last=price)
        else:
            self.adds.append((n, pos.entry_bar, t, shares, price, pos.entry_px))
            pos.entry_px = (abs(pos.shares) * pos.entry_px + shares * price) / (abs(pos.shares) + shares)
            pos.shares += direction * shares
            pos.cost += comm
            pos.slip += slip
            pos.risk += shares * dist
            pos.entries += 1
        if self._fills is not None:
            self._fills.append(Fill(n, t, "buy" if direction > 0 else "sell", shares, price, comm))

    def _room(self, equity: float, gross: float, held: float) -> float:
        """Dollars of new exposure an order may add in one name, under leverage and the per-name and gross caps."""
        p = self.p
        limits = [equity * p.leverage - gross]
        if p.max_gross > 0:
            limits.append(equity * p.max_gross - gross)
        if p.max_position > 0:
            limits.append(equity * p.max_position - held)
        return max(min(limits), 0.0)

    def _screen_new_orders(self, t: int, before: dict[int, Order]) -> None:
        """Refuse this bar's new exposure while cooling down or past the session's order limit; orders that reduce a position always stand."""
        p, room = self.p, self.p.max_new_orders or math.inf
        for n, order in list(self.orders.items()):
            pos = self.positions.get(n)
            if before.get(n) == order or (pos is not None and pos.shares * order.quantity < 0):
                continue
            room -= 1
            if t < self.cool_until or room < 0:
                del self.orders[n]
                self.brackets.pop(n, None)
                self._log(t, n, "rejected", order.quantity, t, note="cool-down after losses" if t < self.cool_until else f"over {p.max_new_orders:g} new orders a session")
        self.new_orders_left = max(room, 0)

    def _end_of_bar_orders(self, t, high, low, close):
        """After the session trades and before the strategy sees it: drop expired orders and move trailing stops with the bar's best price."""
        for n, order in list(self.orders.items()):
            if t >= order.last_bar:
                del self.orders[n]
                self._log(t, n, "cancelled", order.quantity, order.bar, note="expired")
            elif math.isfinite(order.trail) and math.isfinite(close[n]):
                stop = max(order.stop, high[n] * (1 - order.trail)) if order.quantity < 0 else min(order.stop, low[n] * (1 + order.trail))
                self.orders[n] = order._replace(stop=stop)

    def _execute_orders(self, t, prices, high, low, rng, *, phase="", closing=False):
        p = self.p
        if self.halted:  # a risk stop cancels every working order; exits still go through _execute
            return

        def increases_exposure(n):
            pos = self.positions.get(n)
            return pos is None or pos.shares * self.orders[n].quantity >= 0

        for n in sorted(self.orders, key=lambda n: (increases_exposure(n), n)):
            order = self.orders[n]
            quantity, limit, stop, sigbar = order[:4]
            raw = prices[n]
            at = order.at or (LATE.get(p.fill, "") if math.isnan(limit) and math.isnan(stop) else "")
            if not math.isfinite(raw) or (closing and sigbar != t) or (at and at != phase) or (phase in ("close", "average") and not at and not closing):
                continue
            direction = 1 if quantity > 0 else -1
            if math.isfinite(limit) and math.isfinite(stop):
                triggered, trigger_price = fills.exit_check(-direction, raw, high[n], low[n], stop, math.nan)
                if not triggered:
                    continue
                order = self.orders[n] = order._replace(stop=math.nan)
                # OHLC cannot establish whether an intrabar stop preceded the limit.
                if trigger_price != raw:
                    continue
                stop = math.nan
            if math.isfinite(limit) or math.isfinite(stop):
                reason, raw = fills.exit_check(-direction, raw, high[n], low[n], stop, limit)
                if not reason:
                    continue
            pos = self.positions.get(n)
            remaining = abs(quantity)
            volume = self.bars["volume"][t, n]
            allowance = p.volume_cap * volume if p.volume_cap > 0 and math.isfinite(volume) else math.inf
            if order.partial == "none" and allowance < remaining:
                continue
            capped = allowance < remaining
            del self.orders[n]
            if pos is not None and pos.shares * direction < 0:
                reduction = min(abs(pos.shares), remaining, allowance)
                if reduction > 1e-9:
                    self._close(n, t, raw, R_SIGNAL, reduction / abs(pos.shares), rng[n], limit=limit)
                    remaining -= reduction
                    allowance -= reduction
            if remaining > 1e-9:
                eq, gross, _, count = self._mark()
                price = fills.fill_price(raw, direction, p.slippage_bps, p.slippage_range, rng[n], self._slip(t, n, min(remaining, allowance)))
                if math.isfinite(limit):
                    price = min(price, limit) if direction > 0 else max(price, limit)
                held = self.positions.get(n)
                size = min(remaining, allowance, self._room(eq, gross, abs(held.shares) * price if held else 0.0) / price)
                if n not in self.positions and 0 < p.max_positions <= count:
                    size = 0.0
                if pos is not None and pos.shares * direction > 0 and 0 < self.max_entries <= pos.entries:
                    size = 0.0  # pyramiding cap (B-46)
                size = fills.whole(size, p.lot)
                if size > 1e-9:
                    self._open(n, t, sigbar, direction, size, raw, price)
                if size < remaining - 1e-9:
                    self.unfilled += 1
                remaining -= max(size, 0.0)
            done = abs(quantity) - remaining
            if capped and done > 1e-9 and remaining > 1e-9 and order.partial == "keep":
                self.orders[n] = order._replace(quantity=direction * remaining)
            self._log(t, n, "filled" if remaining <= 1e-9 else "partial" if done > 1e-9 else "rejected", direction * done if done > 1e-9 else quantity, sigbar,
                      raw if done > 1e-9 else math.nan, "" if remaining <= 1e-9 else "no buying power or position cap")

    def run(self, strategy, *, stop_after=None) -> tuple:
        p, b = self.p, self.bars
        o, h, l, c = b["open"], b["high"], b["low"], b["close"]
        T, N = c.shape
        last_bar = _last_bar(c)
        ctx = Context(self)
        on_fill = getattr(strategy, "on_fill", None)
        self._fills = [] if on_fill is not None else None
        out = np.empty((6, T))
        for t in range(T):
            self.traded = 0.0
            rng = h[t] - l[t]
            if p.fill == 0:
                self._execute(t, o[t], rng)
            if self.orders:
                self._execute_orders(t, o[t], o[t], o[t], rng, phase="open")
            for n in sorted(self.positions):
                pos = self.positions[n]
                if not math.isfinite(c[t, n]):
                    continue
                d = 1.0 if pos.shares > 0 else -1.0
                if pos.entry_bar < t or p.fill == 0:
                    level = pos.scale if math.isfinite(pos.scale) else pos.scale2 if math.isfinite(pos.scale2) else pos.target
                    reason, px = fills.exit_check(d, o[t, n], h[t, n], l[t, n], pos.stop, level, p.target_first > 0)
                    if reason == fills.STOP:
                        self._close(n, t, px, pos.stop_kind, 1.0, rng[n])
                    elif reason == fills.TARGET:
                        self._take(n, t, o[t, n], h[t, n], l[t, n], px, rng[n])
                if n not in self.positions:
                    continue
                pos.lo, pos.hi, pos.last = min(pos.lo, l[t, n]), max(pos.hi, h[t, n]), c[t, n]
                if p.time_stop > 0 and t + 1 - pos.entry_bar >= p.time_stop and not pos.exit_reason:
                    pos.exit_reason = -R_TIME if p.fill >= 2 else R_TIME
                best = h[t, n] if d > 0 else l[t, n]
                if p.breakeven > 0 and pos.stop_kind != R_BREAKEVEN and d * (best / pos.entry_px - 1.0) >= p.breakeven and not d * (pos.stop - pos.entry_px) >= 0:
                    pos.stop, pos.stop_kind = pos.entry_px, R_BREAKEVEN
                trail = pos.trail if pos.trail >= 0 else p.trail
                if trail > 0:
                    pos.high_water = max(pos.high_water, best) if d > 0 else min(pos.high_water, best)
                    ts = pos.high_water * (1.0 - d * trail)
                    if not d * (pos.stop - ts) >= 0:
                        pos.stop, pos.stop_kind = ts, R_TRAIL
            if self.orders:
                self._execute_orders(t, o[t], h[t], l[t], rng)
                if p.fill == 3:
                    middle = (o[t] + h[t] + l[t] + c[t]) / 4
                    self._execute_orders(t, middle, middle, middle, rng, phase="average")
                self._execute_orders(t, c[t], c[t], c[t], rng, phase="close")
                self._end_of_bar_orders(t, h[t], l[t], c[t])
                for n, pos in self.positions.items():
                    if math.isfinite(c[t, n]):
                        pos.last = c[t, n]
            if p.fill >= 2:  # orders of the bar before fill late in this one, after its stops
                self._execute(t, c[t] if p.fill == 2 else (o[t] + h[t] + l[t] + c[t]) / 4, rng)
                for n, pos in self.positions.items():
                    pos.exit_reason = abs(pos.exit_reason)
                    if pos.entry_bar == t and math.isfinite(c[t, n]):
                        pos.last = c[t, n]
            ctx.t = t
            self.wants = {}
            # Deliver open and intrabar fills at the close, when this bar's OHLC is observable.
            if self._fills:
                for fill in self._fills:
                    on_fill(ctx, fill)
                self._fills.clear()
            before = dict(self.orders)
            strategy.on_bar(ctx)
            self.new_orders_left = p.max_new_orders or math.inf
            if self.orders and (p.max_new_orders or t < self.cool_until):
                self._screen_new_orders(t, before)
            for n, order in self.orders.items():
                if before.get(n) != order:
                    self._log(t, n, "submitted", order.quantity, order.bar, note="trailing stop" if math.isfinite(order.trail) else "limit" if math.isfinite(order.limit)
                              else "stop" if math.isfinite(order.stop) else f"market on {order.at}" if order.at else "market")
            for n, order in before.items():
                if n not in self.orders:
                    self._log(t, n, "cancelled", order.quantity, order.bar)
            for n in sorted(self.positions):
                if t == last_bar[n]:
                    self._close(n, t, c[t, n] * (1.0 - p.delist_haircut), R_DELISTED, 1.0, 0.0)
            if p.borrow_bps > 0:
                for n in sorted(self.positions):
                    pos = self.positions[n]
                    if pos.shares < 0:
                        fee = -pos.shares * pos.last * p.borrow_bps / 1e4 / 252.0
                        self.cash -= fee
                        self.costs += fee
                        pos.cost += fee
            if p.financing_bps > 0 and p.leverage > 1 and self.cash < 0:
                fee = -self.cash * p.financing_bps / 1e4 / 252.0
                self.cash -= fee
                self.costs += fee
            eq, gx, nx, npos = self._mark()
            if p.cash_bps > 0:
                spare = max(self.cash - (gx - nx) / 2, 0.0) * p.cash_bps / 1e4 / 252.0  # what a short sale brought in is held against it
                self.cash += spare
                eq += spare
            cands = [n for n in sorted(self.wants) if n not in self.positions and n not in self.pending and t < last_bar[n] and math.isfinite(c[t, n])]
            if cands and not self.halted:
                held = sum(1 for q in self.positions.values() if not q.exit_reason) + len(self.pending)
                slots = len(cands) if p.max_positions <= 0 else min(len(cands), max(int(p.max_positions) - held, 0))
                refusal = "no free position slot"
                if t < self.cool_until or slots > self.new_orders_left:
                    slots, refusal = (0, "cool-down after losses") if t < self.cool_until else (int(self.new_orders_left), f"over {p.max_new_orders:g} new orders a session")
                if self.score is not None and slots < len(cands):
                    cands.sort(key=lambda n: (-self.score[t, n] if math.isfinite(self.score[t, n]) else math.inf, n))
                per = min(p.max_positions, float(N)) if p.max_positions > 0 else float(N)
                kf = fills.kelly([x[8] for x in self.trades], len(self.trades)) if int(p.size_mode) == fills.KELLY else math.nan
                pos_sc = [self.score[t, n] for n in cands[:slots] if self.score is not None and math.isfinite(self.score[t, n]) and self.score[t, n] > 0]
                mean_sc = sum(pos_sc) / len(pos_sc) if pos_sc else math.nan
                pos_par = [1.0 / self.size_vol[t, n] for n in cands[:slots]
                           if self.size_vol is not None and math.isfinite(self.size_vol[t, n]) and self.size_vol[t, n] > 0]
                mean_par = sum(pos_par) / len(pos_par) if pos_par else math.nan
                for n in cands[:slots]:
                    dist = self.stop_dist[t, n] if self.stop_dist is not None else c[t, n] * p.stop
                    mult = kf
                    if int(p.size_mode) == fills.SCORE:
                        v_ = self.score[t, n] if self.score is not None else math.nan
                        mult = min(max(v_ / mean_sc, 0.0), 3.0) if math.isfinite(v_) and mean_sc > 0 else 1.0
                    if int(p.size_mode) == fills.PARITY:
                        v_ = self.size_vol[t, n] if self.size_vol is not None else math.nan
                        mult = min((1.0 / v_) / mean_par, 3.0) if math.isfinite(v_) and v_ > 0 and math.isfinite(mean_par) and mean_par > 0 else 1.0
                    sh = fills.size_shares(int(p.size_mode), p.size, eq, c[t, n], dist, per, self.size_vol[t, n] if self.size_vol is not None else math.nan, mult)
                    sh = fills.whole(sh, p.lot)
                    if sh > 0:
                        self.pending[n] = (self.wants[n], sh, t)
                        self._log(t, n, "submitted", self.wants[n] * sh, t, note="market")
                for n in cands[slots:]:
                    self._log(t, n, "rejected", math.nan, t, note=refusal, side=self.wants[n])
            if p.fill == 1:
                self._execute(t, c[t], rng)
                if self.orders:
                    self._execute_orders(t, c[t], c[t], c[t], rng, phase="close", closing=True)
                eq, gx, nx, npos = self._mark()
            if self._fills:
                for fill in self._fills:
                    on_fill(ctx, fill)
                self._fills.clear()
            if not self.halted:
                self.peak = max(self.peak, eq)
                kind, value, bound = "", 0.0, 0.0
                if p.max_dd > 0 and self.peak > 0 and eq / self.peak - 1 <= -p.max_dd:
                    kind, value, bound = "drawdown", eq / self.peak - 1.0, p.max_dd
                elif p.max_daily_loss > 0 and self.prev_eq > 0 and eq / self.prev_eq - 1 <= -p.max_daily_loss:
                    kind, value, bound = "daily_loss", eq / self.prev_eq - 1.0, p.max_daily_loss
                if kind:
                    self.halted = True
                    event = {"bar": t, "kind": kind, "value": float(value), "limit": float(bound)}
                    self.risk_events.append(event)
                    for n, order in self.orders.items():
                        self._log(t, n, "cancelled", order.quantity, order.bar, note="risk stop")
                    for n, (d, sh, sigbar) in self.pending.items():
                        self._log(t, n, "cancelled", d * sh, sigbar, note="risk stop")
                    self.orders.clear()
                    self.pending.clear()
                    for pos in self.positions.values():
                        if not pos.exit_reason:
                            pos.exit_reason = R_RISK
                    hook = getattr(strategy, "on_risk_event", None)
                    if hook is not None:
                        hook(ctx, event)
            self.prev_eq = eq
            self.equity.append(eq)
            out[:, t] = eq, eq + self.costs, gx / eq, nx / eq, npos, self.traded
            if stop_after is not None and stop_after(t, eq):
                T = t + 1
                out = out[:, :T]
                break
        for n in sorted(self.positions):
            pos = self.positions[n]
            d = 1.0 if pos.shares > 0 else -1.0
            sh = abs(pos.shares)
            pnl = d * sh * (pos.last - pos.entry_px) - pos.cost
            mae = (pos.lo / pos.entry_px - 1.0) if d > 0 else -(pos.hi / pos.entry_px - 1.0)
            mfe = (pos.hi / pos.entry_px - 1.0) if d > 0 else -(pos.lo / pos.entry_px - 1.0)
            self.trades.append((n, d, pos.entry_bar, T - 1, pos.entry_px, pos.last, sh, pnl, pnl / (sh * pos.entry_px), mae, mfe, R_OPEN,
                                pos.cost + pos.slip, pos.signal_bar, pos.risk, pos.stop, pos.target, pos.slip))
        trades = np.array(self.trades, dtype=np.float64).reshape(-1, NT)
        return trades, *out, float(self.unfilled)


# ---------------------------------------------------------------------------


@dataclass
class Result:
    trades: np.ndarray  # (K, NT), in the order they closed
    equity: np.ndarray  # net of costs, marked at each close
    gross_equity: np.ndarray  # equity plus every cost paid so far
    gross_exposure: np.ndarray
    net_exposure: np.ndarray
    positions: np.ndarray
    traded: np.ndarray  # notional traded per bar
    unfilled: int
    risk_events: list[dict] = field(default_factory=list)  # account-level breaches, with the bar they happened on
    adds: np.ndarray = field(default_factory=lambda: np.empty((0, 6)))  # event engine only: EventEngine.adds
    orders: list[dict] = field(default_factory=list)  # event engine only: each order's submitted, filled, partial, rejected or cancelled events


def _last_bar(close: np.ndarray) -> np.ndarray:
    """Last bar each name trades. A name alive on the final bar never delists inside the test (index T)."""
    ok, T = np.isfinite(close), close.shape[0]
    last = np.where(ok.any(axis=0), T - 1 - np.argmax(ok[::-1], axis=0), -1)
    return np.where(last == T - 1, T, last).astype(np.int64)


_EMPTY2, _EMPTY3 = np.zeros((1, 1)), np.zeros((2, 1, 1))


def warm() -> None:
    """Compiles the loops once. Done at start-up: the first run after a code change otherwise waits about 15 seconds."""
    c = np.cumprod(np.full((40, 1), 1.01), axis=0)
    e, x = np.zeros((40, 1), dtype=np.int8), np.zeros((40, 1), dtype=np.int8)
    e[5], x[20] = 1, 1
    run({"open": c, "high": c, "low": c, "close": c, "volume": np.full((40, 1), 1e6)}, e, x, Params())


def run(bars: dict[str, np.ndarray], entries: np.ndarray, exits: np.ndarray, params: Params, *, engine: str = "vector",
        score: np.ndarray | None = None, stop_dist: np.ndarray | None = None, strategy=None, size_vol: np.ndarray | None = None) -> Result:
    """bars: open, high, low, close, volume as (bars x symbols) float arrays, NaN where a name has no bar.
    entries: int8, +1 long, -1 short. exits: int8 bits, 1 closes longs, 2 closes shorts.
    """
    o, h, l, c, v = (np.ascontiguousarray(bars[k], dtype=np.float64) for k in ("open", "high", "low", "close", "volume"))
    entries, exits = np.ascontiguousarray(entries, dtype=np.int8), np.ascontiguousarray(exits, dtype=np.int8)
    if engine == "event" or strategy is not None or any(getattr(params, name) for name in EVENT_ONLY):
        eng = EventEngine({"open": o, "high": h, "low": l, "close": c, "volume": v}, params, score, stop_dist, size_vol)
        out = eng.run(strategy or SignalStrategy(entries, exits))
        return Result(*out[:7], unfilled=int(out[7]), risk_events=eng.risk_events, orders=eng.order_log, adds=np.array(eng.adds, dtype=np.float64).reshape(-1, 6))
    out = _vector(o, h, l, c, v, entries, exits, score if score is not None else _EMPTY2, score is not None,
                  stop_dist if stop_dist is not None else _EMPTY2, stop_dist is not None,
                  np.ascontiguousarray(size_vol, dtype=np.float64) if size_vol is not None else _EMPTY2, size_vol is not None,
                  _last_bar(c), np.array(astuple(params), dtype=np.float64), liquidity(c, v) if params.spread or params.impact else _EMPTY3)
    risk = []
    if out[8] >= 0:
        drawdown = out[9] == 1
        risk = [{"bar": int(out[8]), "kind": "drawdown" if drawdown else "daily_loss", "value": float(out[10]),
                 "limit": float(params.max_dd if drawdown else params.max_daily_loss)}]
    return Result(*out[:7], unfilled=int(out[7]), risk_events=risk)
