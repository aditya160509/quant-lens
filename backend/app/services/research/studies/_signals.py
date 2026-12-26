"""The working parts of the Signals page. Scores, groups, weights and prices come from the Factors lab; this adds months, costs name by name, and the loops that ask the same thing many times."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any

import numpy as np
import pandas as pd
from numba import prange

from app.services.factor_lab.core import build as B
from app.services.factor_lab.core import library, own, statements
from app.services.factor_lab.core.market import Market, View, looking, market
from app.services.factor_lab.core.scores import SD, Scores
from app.services.shared.cores import every_core
from app.services.shared.french import factor_returns
from app.services.shared.prices import normalize_symbol

from ._series import hac, t_p, usual_lags
from .base import Answer, Cannot, In, num

FACTORS = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom"]
LARGE = 500
SIGNAL = (
    In("signal", "Signal", "choice", "mom_12", (*((k, f.name) for k, f in library.ALL.items()), ("own", "My own formula"))),
    In("formula", "Formula", "text", "delay(close, 21) / delay(close, 252) - 1", when=("signal", ("own",)), help="The language of Factors and Studio, on daily bars. A high number is bought"),
    In("most", "Most traded names on each date", "number", 1000, lo=100, hi=5000, step=100, help="Chosen again each month from what was known then"),
    In("names", "Only these names", "names", optional=True, more=True, help="Empty: all shares we hold"),
    In("since", "From", "date", optional=True, more=True),
    In("until", "To", "date", optional=True, more=True),
)


@dataclass
class Work:
    """A signal on the last day of each month, and what each name made from the day after until a month later."""

    m: Market
    at: np.ndarray
    x: np.ndarray  # the score, only where the name counts
    ok: np.ndarray  # who counts
    value: np.ndarray
    made: np.ndarray
    s: Scores
    name: str
    factor: library.Factor | None
    end: np.ndarray  # the last day each month's groups are held
    delay: int  # days from the score to the purchase
    sized: np.ndarray  # months with market values; in the others dollars traded stand in

    @cached_property
    def dates(self) -> pd.DatetimeIndex:
        """The month that is held."""
        return (self.m.dates[self.at].to_period("M") + 1).to_timestamp("M").normalize()

    @cached_property
    def known(self) -> pd.DataFrame:
        """Factors and cash over the same days as `made`."""
        try:
            f = factor_returns()[[*FACTORS, "RF"]].reindex(self.m.dates)
        except FileNotFoundError:
            raise Cannot("The returns of the known factors are not on this computer") from None
        total = np.vstack([np.zeros(7), np.cumsum(np.log1p(f.fillna(0).to_numpy()), axis=0)])
        start = np.minimum(self.at + self.delay, len(self.m.dates) - 1)
        end = self.end
        out = np.expm1(total[end + 1] - total[start + 1])
        out[end > np.flatnonzero(f["Mkt-RF"].notna().to_numpy())[-1]] = np.nan  # French publishes some weeks later
        return pd.DataFrame(out, columns=f.columns)

    @cached_property
    def spread(self) -> np.ndarray:
        """Half of what it costs to buy and sell each name, from its own daily highs and lows, one hundredth of a percent at least."""
        x = self.s.spread()
        middle = np.nanmedian(np.where(self.ok, x, np.nan), axis=1, keepdims=True)
        return np.maximum(np.where(np.isfinite(x), x, middle), 1e-4) / 2

    @cached_property
    def wild(self) -> np.ndarray:
        """The usual swing of a day over the past year, the middle name's where it is not known."""
        x = self.s.window(252, SD)
        middle = np.nanmedian(np.where(self.ok, x, np.nan), axis=1, keepdims=True)
        return np.where(np.isfinite(x), x, np.nan_to_num(middle, nan=0.02))

    @cached_property
    def large(self) -> np.ndarray:
        """The largest companies on each date."""
        v = np.where(self.ok, np.nan_to_num(self.value), -1.0)
        return self.ok & (np.argsort(np.argsort(-v, axis=1, kind="stable"), axis=1, kind="stable") < LARGE)

    @property
    def weights(self) -> str:
        """How a side is weighted, for a note."""
        if self.sized.all():
            return "Weighted by market value."
        if not self.sized.any():
            return "Weighted by dollars traded, because market values are not known."
        return f"Weighted by market value from {self.dates[int(np.argmax(self.sized))]:%Y-%m} on, and by dollars traded before, when market values are not known."


def signal(s: dict[str, Any], delay: int = 1, shift: int = 0) -> Work:
    """The reader's signal worked out, on the last day of each month or `shift` trading days later. What the Factors lab refuses is said in its words."""
    names = tuple(normalize_symbol(n) for n in s["names"] or [])
    day = lambda v: str(pd.Timestamp(v).date()) if v else ""  # noqa: E731
    try:
        with looking(View(day(s["since"]), day(s["until"]), names)):
            m = market()
            at = B.changes(m.dates, "month") + shift
            w = scored(s, m, at[(at >= max(60, m.begin)) & (at + delay < len(m.dates) - 1)], delay)
            cut = {k: getattr(w, k)[:-1] for k in ("at", "x", "ok", "value", "made", "end", "sized")}  # the last month is still running
            return replace(w, s=Scores(m, cut["at"]), **cut)
    except Cannot:
        raise
    except (ValueError, KeyError) as e:
        raise Cannot(str(e).strip("'\"")) from e


def scored(s: dict[str, Any], m: Market, at: np.ndarray, delay: int = 1) -> Work:
    sc, f = Scores(m, at), statements.Statements(m, at)
    part = own.Part("formula", s["formula"]) if s["signal"] == "own" else own.Part("lib", s["signal"])
    ok = B.counted(m, at, B.Recipe(most=int(s["most"])))
    raw = own.raw(part, m, at, sc, f, dict)
    have = np.isfinite(raw) & ok
    enough = have.sum(1) >= 50
    if enough.sum() < 36:
        raise Cannot(f"Only {int(enough.sum())} months have 50 names or more with this signal, and 36 are needed. " + (f"The most in any month is {int(have.sum(1).max())}. Use more names" if have.sum(1).max() < 50 else "Use more years"))
    first = int(np.argmax(enough))
    value, dollars = f.value if statements.source() else np.full(have.shape, np.nan), np.asarray(m.traded[at], float)
    sized = (np.isfinite(value) & ok).sum(1) >= 0.7 * np.maximum(ok.sum(1), 1)
    value = np.where(sized[:, None], value, dollars)
    lib = library.ALL.get(s["signal"])
    return Work(m, at[first:], np.where(have, raw, np.nan)[first:], ok[first:], value[first:], B.between(m, at, delay)[first:], Scores(m, at[first:]), lib.name if lib else "Your signal", lib, np.r_[at[1:] + delay, len(m.dates) - 1][first:], delay, sized[first:])


def split(w: Work, who: np.ndarray, breaks: str, groups: int) -> np.ndarray:
    """Each name's group, -1 for none. Edges are set by the half of the names that trades most, as exchange breakpoints do, so that small names do not decide them, or by all."""
    x = np.where(who & np.isfinite(w.made), w.x, np.nan)
    if breaks == "large":
        g = B.edges(x, w.m.traded[w.at], groups)
    else:
        p = statements.ranks(x)
        g = np.where(np.isfinite(p), np.minimum(np.nan_to_num(p) * groups, groups - 1), -1).astype(np.int8)
    g[np.isfinite(x).sum(1) < 4 * groups] = -1
    return g


def sides(w: Work, who: np.ndarray | None = None, breaks: str = "large") -> tuple[np.ndarray, np.ndarray]:
    """Each name's fifth, and its share of it by size."""
    v = np.nan_to_num(w.value)
    g = split(w, (v > 0) if who is None else who & (v > 0), breaks, 5)
    return g, B.weigh(g, np.full(g.shape, 0.5), v, B.Recipe(weight="value"))


def returns(w: Work, g: np.ndarray, share: np.ndarray) -> np.ndarray:
    """What each group made each month. A month without a group is missing."""
    made = np.nan_to_num(w.made)
    return np.stack([np.where((g == k).any(1), (np.where(g == k, share, 0) * made).sum(1), np.nan) for k in range(5)], axis=1)


def gap(w: Work, **how: Any) -> np.ndarray:
    r = returns(w, *sides(w, **how))
    return r[:, -1] - r[:, 0]


def booked(w: Work, side: np.ndarray, hold: int = 1) -> np.ndarray:
    """The shares held of one side when groups are kept for `hold` months and a part of the money is renewed each month (Jegadeesh and Titman 1993)."""
    out = side.copy()
    for k in range(1, hold):
        out[k:] += side[:-k]
    out = np.where(np.isfinite(w.made), out, 0.0)
    return out / np.maximum(out.sum(1, keepdims=True), 1e-300)


def earned(w: Work, side: np.ndarray) -> np.ndarray:
    """What one side made each month. A month in which nothing is held is missing."""
    return np.where(side.any(1), (side * np.nan_to_num(w.made)).sum(1), np.nan)


def trades(w: Work, side: np.ndarray) -> np.ndarray:
    """What is bought or sold of each name at each change, as a share of the side, after a month of drifting."""
    grown = side * (1 + np.nan_to_num(w.made))
    kept = np.vstack([np.zeros(side.shape[1]), (grown / np.maximum(grown.sum(1, keepdims=True), 1e-300))[:-1]])
    return np.abs(side - kept)


def costs(w: Work, up: np.ndarray, down: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For the bought and the sold side together: the cost of each month's trades at each name's own half spread, and the share of a side that is traded."""
    trade = trades(w, up) + trades(w, down)
    return (trade * np.nan_to_num(w.spread)).sum(1), trade.sum(1) / 4  # two sides, and each dollar moved is a sale and a purchase


def ends(w: Work, g: np.ndarray, v: np.ndarray, groups: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """The shares of the top and of the bottom group, by `v`."""
    return tuple(x / np.maximum(x.sum(1, keepdims=True), 1e-300) for x in (np.where(g == k, v, 0.0) for k in (groups - 1, 0)))


def mean(r: np.ndarray, x: np.ndarray | None = None) -> dict[str, float]:
    """The average a month in percent, or what is left of it after factors, with errors that allow for memory."""
    ok = np.isfinite(r) & (np.isfinite(x).all(1) if x is not None else True)
    n = int(ok.sum())
    k = 0 if x is None else x.shape[1]
    if n < 24 + k:
        return {"mean": np.nan, "lo": np.nan, "hi": np.nan, "t": np.nan, "p": np.nan, "n": n}
    b, v, _ = hac(r[ok] * 100, np.empty((n, 0)) if x is None else x[ok] * 100, usual_lags(n))
    se = v[0, 0] ** 0.5
    return {"mean": float(b[0]), "lo": float(b[0] - 1.96 * se), "hi": float(b[0] + 1.96 * se), "t": float(b[0] / se), "p": t_p(b[0] / se, n - k - 1), "n": n}


def nobody(w: Work) -> dict[str, dict[str, float]]:
    """What the same names earned with no signal at all, less the whole US market: the size of the survivor problem."""
    f = w.known
    whole = (f["Mkt-RF"] + f["RF"]).to_numpy()
    have = np.isfinite(w.x) & np.isfinite(w.made)
    made = np.nan_to_num(w.made)
    out = {}
    for key, v in (("value", np.where(have, np.nan_to_num(w.value), 0.0)), ("equal", have.astype(float))):
        out[key] = mean((v * made).sum(1) / np.maximum(v.sum(1), 1e-300) - whole)
    return out


def survivors(a: Answer, w: Work) -> dict[str, dict[str, float]]:
    """The same two lines on every study of the page."""
    b = nobody(w)
    a.table("nobody", "The same names with no signal at all, less the US market", [("how", "", "text"), ("mean", "A month (%)", "d2"), ("lo", "Low", "d2"), ("hi", "High", "d2"), ("t", "t", "d2")], [{"how": n, **{k: b[key][k] for k in ("mean", "lo", "hi", "t")}} for key, n in (("value", "Weighted by size"), ("equal", "All alike"))], "Anything above 0 belongs to the list of names, not to the signal. It is there because the list holds firms that are still around.")
    a.check("The list of names is not a head start", abs(b["equal"]["mean"]) < 0.1, f"With no signal at all these names made {num(b['equal']['mean'])}% a month more than the market, all alike, and {num(b['value']['mean'])}% weighted by size.", "" if abs(b["equal"]["mean"]) < 0.1 else "The list holds mostly firms that lasted. Judge the gap between groups, never the return of one side.")
    a.fact("nobody", "Same names, no signal, less the market, % a month", b["equal"]["mean"])
    a.limits.append("Our price file holds mostly shares that still trade today. A signal that picks firms about to fail cannot show its worth here, and one that buys falling firms looks better than it was.")
    return b


@every_core
def lagged(long, short, made, most):
    """For each month and each age of the groups, what the bought side less the sold side made in that single month. `long` and `short` are shares of a side on the day the groups were formed; names that are gone leave their place to the rest."""
    t, n = made.shape
    out = np.full((t, most), np.nan)
    for a in prange(t):
        for k in range(min(most, a + 1)):
            u, uw, d, dw = 0.0, 0.0, 0.0, 0.0
            for j in range(n):
                r = made[a, j]
                if np.isfinite(r):
                    if long[a - k, j] > 0:
                        u += long[a - k, j] * r
                        uw += long[a - k, j]
                    if short[a - k, j] > 0:
                        d += short[a - k, j] * r
                        dw += short[a - k, j]
            if uw > 0.3 and dw > 0.3:
                out[a, k] = u / uw - d / dw
    return out


@every_core
def _random_gaps(base, noise, memory, value, made, draws, pool, offset):
    """The gap between the top and the bottom fifth for made-up signals: `base` is the part of the real one that sector and size explain, the rest is noise as wide and as slow as the real rest. Names are dropped into 2,048 bins by their score, and the fifths are cut between bins."""
    t, n = base.shape
    out = np.full((draws, t), np.nan)
    lean = np.sqrt(1 - memory * memory)
    lo, hi = np.inf, -np.inf
    for a in range(t):
        for j in range(n):
            if np.isfinite(base[a, j]):
                lo, hi = min(lo, base[a, j]), max(hi, base[a, j])
    lo, wide = lo - 5 * noise, 2047.99 / (hi - lo + 10 * noise)
    for d in prange(draws):
        z = pool[offset[d, t] : offset[d, t] + n].copy()
        for a in range(t):
            o = offset[d, a]
            count, size, got = np.zeros(2048, np.int64), np.zeros(2048), np.zeros(2048)
            m = 0
            for j in range(n):
                z[j] = memory * z[j] + lean * pool[o + j]
                if np.isfinite(base[a, j]):
                    b = min(max(int((base[a, j] + noise * z[j] - lo) * wide), 0), 2047)
                    count[b] += 1
                    size[b] += value[a, j]
                    got[b] += value[a, j] * made[a, j]
                    m += 1
            if m < 20:
                continue
            s, u, uw, e, ew = 0, 0.0, 0.0, 0.0, 0.0
            for b in range(2048):
                s += count[b]
                if s <= 0.2 * m:
                    e += got[b]
                    ew += size[b]
                elif s - count[b] >= 0.8 * m:
                    u += got[b]
                    uw += size[b]
            if uw > 0 and ew > 0:
                out[d, a] = u / uw - e / ew
    return out


def random_gaps(base: np.ndarray, noise: float, memory: float, value: np.ndarray, made: np.ndarray, draws: int, seed: int) -> np.ndarray:
    """Noise comes from one long row of a million draws, read from a new place each month: ten times as fast as drawing it all."""
    rng, (t, n) = np.random.default_rng(seed), base.shape
    pool = rng.normal(size=(1 << 20) + n)
    return _random_gaps(np.ascontiguousarray(base), noise, memory, np.ascontiguousarray(value, float), np.ascontiguousarray(made, float), draws, pool, rng.integers(0, 1 << 20, (draws, t + 1)))
