"""A risk model of our own, after the published notes on Barra's: what every name is exposed to, what each factor returned each day, how those returns move together, and what each name does by itself.

Exposures are set once a month at a close and used from the next day on. A forecast for a day uses only days before it."""

from __future__ import annotations

import math
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import RLock

import numpy as np
import pandas as pd
from numba import njit, prange

from app.services.shared.cores import every_core

from . import build as B
from .market import Market, market, version
from .scores import BETA, DOWN, OWN, Scores
from .statements import Statements, quoted, source

YEAR = 252


@dataclass(frozen=True)
class Spec:
    """How the model is made. Every field is something the reader can set."""

    styles: tuple[str, ...] = ()  # none: all that can be built here
    most: int = 0
    dollars: float = 1e6
    weight: str = "root"  # root of size, equal
    swing: int = 84  # half-life of the days that set each factor's swing
    link: int = 252  # half-life of the days that set how factors move together
    own: int = 84  # half-life of the days that set each name's own risk
    lags: int = 2  # days a return may spill into
    regime: bool = True  # lift or lower everything when all swings change together
    mixes: bool = True  # allow for mixes an optimiser has picked


SHORT = {"swing": 21, "link": 126, "own": 42}
STYLES: dict[str, tuple[str, str, Callable[[Scores, Statements], np.ndarray], bool]] = {
    "beta": ("Beta", "Moves more than the market", lambda s, f: s.window(252, BETA), False),
    "momentum": ("Momentum", "Rose over the past year, the last month left out", lambda s, f: s.past(252, 21), False),
    "reversal": ("Short reversal", "Fell over the past month", lambda s, f: -s.past(21), False),
    "long_reversal": ("Long reversal", "Fell from five years to one year ago", lambda s, f: -s.past(1260, 252), False),
    "own_swing": ("Own volatility", "Swings by itself", lambda s, f: np.log(s.window(252, OWN)), False),
    "downside": ("Downside", "Falls more in falling markets than its beta says", lambda s, f: s.window(252, DOWN) - s.window(252, BETA), False),
    "liquidity": ("Liquidity", "Trades much", lambda s, f: s.dollars(), False),
    "season": ("Seasonality", "Did well in the coming month in earlier years", lambda s, f: s.same_month(), False),
    "size": ("Size", "Large", lambda s, f: np.log(f.value), True),
    "value": ("Value", "Cheap against book, earnings, sales and cash flow", lambda s, f: f.together("book", "earnings", "sales", "cash_flow"), True),
    "yield": ("Yield", "Pays much in dividends", lambda s, f: f.paid if quoted() is not None else np.full((len(f.at), len(f.m.names)), np.nan), True),
    "growth": ("Growth", "Sales grow", lambda s, f: f.growth("revenue"), True),
    "quality": ("Quality", "Makes much from what it owns", lambda s, f: f.together("gross_profit", "op_profit", "low_accruals"), True),
    "leverage": ("Leverage", "Owes much against its value", lambda s, f: f("debt") / f.value, True),
    "investment": ("Investment", "Expands fast", lambda s, f: f.growth("assets"), True),
}


def style(key: str) -> tuple[str, str, Callable[[Scores, Statements], np.ndarray], bool]:
    """A style of the model: one of ours, or any daily factor, by how much each name moves with it once the market is out."""
    if key in STYLES:
        return STYLES[key]
    from .published import series

    f = series(key)
    if f.per_year != 252:
        raise ValueError(f"{f.name} is by month. The model needs a factor with a return for every day")
    return f.name, f"Moves with {f.name}", lambda s, _: s.with_line(pd.Series(f.r, f.dates)), False


AFTER = {"liquidity": ("size",), "own_swing": ("beta",)}  # what is taken out first, where the two would say the same


def available() -> list[str]:
    return [k for k, v in STYLES.items() if not v[3] or source()]


def wild(x: np.ndarray, w: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """Scores as exposures: pulled in at three standard deviations, the market's average at zero and a swing of one. A name without one is at zero."""
    out = np.zeros(x.shape, np.float32)
    for a in range(len(x)):
        its = ok[a] & np.isfinite(x[a])
        if its.sum() < 20:
            continue
        v = x[a][its]
        mid = np.median(v)
        far = 1.4826 * np.median(np.abs(v - mid))
        v = np.clip(v, mid - 5 * far, mid + 5 * far) if far > 0 else v
        v = v - np.average(v, weights=w[a][its])
        sd = v.std()
        if sd > 0:
            v = np.clip(v / sd, -3, 3)
            out[a][its] = v - np.average(v, weights=w[a][its])
    return out


def _without(x: np.ndarray, others: list[np.ndarray], ok: np.ndarray) -> np.ndarray:
    out = x.copy()
    for a in range(len(x)):
        its = ok[a] & np.isfinite(x[a])
        if its.sum() > 30:
            z = np.column_stack([np.ones(its.sum()), *(o[a][its] for o in others)])
            out[a][its] = x[a][its] - z @ np.linalg.lstsq(z, x[a][its], rcond=None)[0]
    return out


@every_core
def _days(r, x, sector, sectors, w, ok, begin, end):
    """Each day's factor returns by one weighted regression over the names, sectors adding to nothing against the market. Gives returns, t-values, what is left of each name, and the share explained."""
    t, n = r.shape
    s, p = x.shape[2], x.shape[0]
    k = 1 + sectors + s
    out, sure = np.zeros((t, k)), np.zeros((t, k))
    left = np.full((n, t), np.nan, np.float32).T
    said = np.full(t, np.nan)
    for a in prange(p):
        size = np.zeros(sectors)
        for j in range(n):
            if ok[a, j] and sector[j] >= 0:
                size[sector[j]] += w[a, j] ** 2  # the root of size is the weight, so this is size
        big = int(np.argmax(size)) if sectors else 0
        q = 1 + max(sectors - 1, 0) + s
        row, col = np.zeros(q), np.zeros(sectors, np.int64)
        c = 1
        for g in range(sectors):
            if g != big:
                col[g] = c
                c += 1
        for d in range(begin[a], end[a]):
            live = 0
            seen = np.empty(n)
            for j in range(n):
                if ok[a, j] and np.isfinite(r[d, j]):
                    seen[live] = r[d, j]
                    live += 1
            if live < 3 * q:
                continue
            mid = np.median(seen[:live])
            edge = max(8 * 1.4826 * np.median(np.abs(seen[:live] - mid)), 0.05)
            m, v = np.zeros((q, q)), np.zeros(q)
            whole = mean = square = 0.0
            for j in range(n):
                if not (ok[a, j] and np.isfinite(r[d, j])):
                    continue
                row[:] = 0
                row[0] = 1
                g = sector[j]
                if g >= 0:
                    if g == big:
                        for h in range(sectors):
                            if h != big:
                                row[col[h]] = -size[h] / size[big]
                    else:
                        row[col[g]] = 1
                for i in range(s):
                    row[q - s + i] = x[a, j, i]
                y = min(max(float(r[d, j]), mid - edge), mid + edge)  # one wild name does not set a factor's return
                u = w[a, j]
                whole += u
                mean += u * y
                square += u * y * y
                for i in range(q):
                    if row[i] != 0:
                        v[i] += u * row[i] * y
                        for h in range(i, q):
                            m[i, h] += u * row[i] * row[h]
            for i in range(q):
                m[i, i] += 1e-9 * whole
                for h in range(i):
                    m[i, h] = m[h, i]
            back = np.linalg.inv(m)
            f = back @ v
            full = np.zeros(k)
            full[0] = f[0]
            for g in range(sectors):
                if g != big:
                    full[1 + g] = f[col[g]]
                    full[1 + big] -= size[g] / size[big] * f[col[g]] if size[big] > 0 else 0.0
            for i in range(s):
                full[1 + sectors + i] = f[q - s + i]
            out[d] = full
            wrong = 0.0
            for j in range(n):
                if not np.isfinite(r[d, j]) or not ok[a, j]:
                    continue
                e = full[0] + (full[1 + sector[j]] if sector[j] >= 0 else 0.0)
                for i in range(s):
                    e += x[a, j, i] * full[1 + sectors + i]
                left[d, j] = r[d, j] - e
                y = min(max(float(r[d, j]), mid - edge), mid + edge)
                wrong += w[a, j] * (y - e) ** 2
            spread = square - mean * mean / whole
            said[d] = 1 - wrong / spread if spread > 0 else np.nan
            var = wrong / max(live - q, 1)  # names with twice the weight are taken to have half the variance
            sure[d, 0] = full[0] / math.sqrt(max(back[0, 0] * var, 1e-30))
            for g in range(sectors):
                if g != big:
                    sure[d, 1 + g] = full[1 + g] / math.sqrt(max(back[col[g], col[g]] * var, 1e-30))
            if sectors and size[big] > 0:  # the largest sector is what the others leave
                both = 0.0
                for g in range(sectors):
                    for h in range(sectors):
                        if g != big and h != big:
                            both += size[g] * size[h] / size[big] ** 2 * back[col[g], col[h]]
                sure[d, 1 + big] = full[1 + big] / math.sqrt(max(both * var, 1e-30))
            for i in range(s):
                sure[d, 1 + sectors + i] = full[1 + sectors + i] / math.sqrt(max(back[q - s + i, q - s + i] * var, 1e-30))
    return out, sure, left, said


@njit(cache=True)
def _links(f, swing, link, lags, pick):
    """Covariance of the factors as known at the close of each day in `pick`. Recent days count more, for swings faster than for links, and returns that spill into the next days are added (Newey and West). With it, how large the days have been of late against what was forecast."""
    t, k = f.shape
    a, b = 0.5 ** (1 / swing), 0.5 ** (1 / link)
    fast, slow = np.zeros((lags + 1, k)), np.zeros((lags + 1, k, k))
    wa = wb = 0.0
    out, lift = np.zeros((len(pick), k, k)), np.ones(len(pick))
    heat, hw, h = 0.0, 0.0, 0.5 ** (1 / 42)
    q = 0
    for d in range(t):
        if wa > 0 and d > 120:  # the day against its forecast, before it is learned from
            z, many = 0.0, 0
            for i in range(k):
                v = fast[0, i] / wa
                if v > 1e-16:
                    z += min(f[d, i] ** 2 / v, 25.0)
                    many += 1
            if many:
                heat, hw = heat * h + z / many * (1 - h), hw * h + (1 - h)
        wa, wb = wa * a + 1, wb * b + 1
        for g in range(lags + 1):
            for i in range(k):
                fast[g, i] *= a
                for j in range(k):
                    slow[g, i, j] *= b
            if d >= g:
                for i in range(k):
                    fast[g, i] += f[d, i] * f[d - g, i]
                    for j in range(k):
                        slow[g, i, j] += f[d, i] * f[d - g, j]
        while q < len(pick) and pick[q] == d:
            c, sd = np.zeros((k, k)), np.zeros(k)
            for i in range(k):
                v = fast[0, i]
                for g in range(1, lags + 1):
                    v += 2 * (1 - g / (lags + 1)) * fast[g, i]
                sd[i] = math.sqrt(max(v / wa, 0.25 * fast[0, i] / wa))
                for j in range(k):
                    c[i, j] = slow[0, i, j]
                    for g in range(1, lags + 1):
                        c[i, j] += (1 - g / (lags + 1)) * (slow[g, i, j] + slow[g, j, i])
            for i in range(k):
                for j in range(k):
                    s = c[i, i] * c[j, j]
                    out[q, i, j] = (c[i, j] / math.sqrt(s) if s > 0 else (1.0 if i == j else 0.0)) * sd[i] * sd[j]
            lift[q] = math.sqrt(heat / hw) if hw > 0 else 1.0
            q += 1
    return out, lift


@every_core
def _alone(u, half, pick):
    """Each name's own variance as known on the days in `pick`, how many days it rests on, and how large its days were of late against that."""
    t, n = u.shape
    out, count, heat = np.full((len(pick), n), np.nan), np.zeros((len(pick), n)), np.full((len(pick), n), np.nan)
    a, h = 0.5 ** (1 / half), 0.5 ** (1 / 42)
    for j in prange(n):
        s = w = k = z = zw = 0.0
        q = 0
        for d in range(t):
            x = u[d, j]
            if np.isfinite(x):
                if k > 60 and s > 0:
                    z, zw = z * h + min(x * x / (s / w), 25.0), zw * h + 1
                s, w, k = s * a + x * x, w * a + 1, k + 1
            while q < len(pick) and pick[q] == d:
                if k >= 21:
                    out[q, j], count[q, j] = s / w, k
                    heat[q, j] = z / zw if zw > 0 else np.nan
                q += 1
    return out, count, heat


def pulled(var: np.ndarray, count: np.ndarray, size: np.ndarray, half: int, groups: int = 10) -> np.ndarray:
    """Own risk pulled towards that of names of the same size: the further off it is, and the shorter its record, the more."""
    out = var.copy()
    for a in range(len(var)):
        sd = np.sqrt(var[a])
        rank = np.full(len(sd), -1)
        ok = np.isfinite(size[a])
        if ok.sum() < groups * 5:
            continue
        rank[ok] = np.minimum((np.argsort(np.argsort(size[a][ok])) * groups / ok.sum()).astype(int), groups - 1)
        for g in range(groups):
            its = rank == g
            known = its & np.isfinite(sd)
            if known.sum() < 3:
                continue
            old = known & (count[a] > half)
            mid = float(np.mean(sd[old if old.sum() >= 3 else known]))
            apart = float(np.sqrt(np.mean((sd[known] - mid) ** 2))) or 1e-9
            far = np.abs(sd - mid)
            pull = np.maximum(0.1 * far / (apart + 0.1 * far), 1 - np.minimum(count[a] / (2 * half), 1))
            new = np.where(np.isfinite(sd), pull * mid + (1 - pull) * np.nan_to_num(sd), mid)
            out[a][its] = new[its] ** 2
    return out


def for_mixes(cov: np.ndarray, days: float, draws: int = 60, more: float = 1.4, seed: int = 5) -> np.ndarray:
    """Covariances (days by factors by factors) with their smallest directions lifted by as much as an estimate from so few days makes them too small (Menchero, Wang and Orr 2011)."""
    value, turn = np.linalg.eigh(cov)
    value = np.maximum(value, 1e-14)
    rng, k, t = np.random.default_rng(seed), cov.shape[-1], int(days)
    a = np.tril(rng.standard_normal((draws, k, k)), -1)  # covariances of made-up days, drawn at once (Bartlett 1933)
    a[:, np.arange(k), np.arange(k)] = np.sqrt(rng.chisquare(t - np.arange(k), (draws, k)))
    w = a @ a.transpose(0, 2, 1) / t
    out = np.empty_like(cov)
    for i, v in enumerate(value):
        root = np.sqrt(v)
        got, side = np.linalg.eigh(w * root[:, None] * root)
        true = np.einsum("mik,i,mik->mk", side, v, side)
        bias = np.sqrt((true / np.maximum(got, 1e-14)).mean(0))
        out[i] = (turn[i] * (v * (more * (bias - 1) + 1) ** 2)) @ turn[i].T
    return out


@dataclass
class Model:
    spec: Spec
    m: Market = field(repr=False)
    names: list[str]  # of the factors: the market, sectors, styles
    kinds: list[str]
    at: np.ndarray  # closes at which exposures are set
    x: np.ndarray  # exposures: changes, names, styles
    size: np.ndarray  # weight of each name in the regression, squared where it is a root
    ok: np.ndarray
    f: np.ndarray  # factor returns by day
    sure: np.ndarray
    left: np.ndarray
    said: np.ndarray
    begin: int  # the first day with factor returns
    _kept: dict = field(default_factory=dict, repr=False)

    @property
    def sectors(self) -> int:
        return self.kinds.count("sector")

    def exposures(self, a: int, names: np.ndarray | None = None) -> np.ndarray:
        """What each name is exposed to from change `a` on: names by factors."""
        j = np.arange(len(self.m.names)) if names is None else names
        s = self.m.sectors[j]
        one = np.zeros((len(j), self.sectors))
        one[np.flatnonzero(s >= 0), s[s >= 0]] = 1
        return np.column_stack([np.ones(len(j)), one, self.x[a][j].astype(float)])

    def change(self, day: int) -> int:
        """Which exposures are known at the close of a day."""
        return max(int(np.searchsorted(self.at, day, side="right")) - 1, 0)

    def forecasts(self, days: np.ndarray, **other) -> Forecasts:
        """Covariance of the factors and each name's own risk as known at the closes of `days`."""
        s = Spec(**{**self.spec.__dict__, **other})
        key = (tuple(days.tolist()), s)
        if key not in self._kept:
            cov, lift = _links(self.f, float(s.swing), float(s.link), s.lags, np.asarray(days, np.int64))
            var, count, heat = _alone(self.left, float(s.own), np.asarray(days, np.int64))
            size = np.stack([np.where(self.ok[self.change(int(d))], self.size[self.change(int(d))], np.nan) for d in days])
            var = pulled(var, count, size, s.own)
            if s.regime:
                cov = cov * lift[:, None, None] ** 2
                calm = np.nanmean(np.where(np.isfinite(size), heat, np.nan), axis=1)
                var = var * np.where(np.isfinite(calm), calm, 1)[:, None]
            if s.mixes:
                cov = for_mixes(cov, min(2 * s.link / math.log(2), 2000))
            self._kept[key] = Forecasts(np.asarray(days), cov, var, lift, count)
            while len(self._kept) > 12:
                self._kept.pop(next(iter(self._kept)))
        return self._kept[key]


@dataclass(frozen=True)
class Forecasts:
    days: np.ndarray
    cov: np.ndarray  # by day: factors by factors, a day
    own: np.ndarray  # by day: each name's own variance a day
    lift: np.ndarray
    count: np.ndarray


def make(spec: Spec, m: Market | None = None) -> Model:
    m = m or market()
    keys = [k for k in spec.styles if ":" not in k] or available()
    keys = [*keys, *(k for k in spec.styles if ":" in k)]
    styles = {k: style(k) for k in keys}
    lost = [k for k in keys if styles[k][3] and not source()]
    if lost:
        raise ValueError(f"{styles[lost[0]][0]} needs company figures, which are not on this computer yet")
    at = B.changes(m.dates, "month")
    at = at[at >= max(252, m.begin)]
    if len(at) < 24:
        raise ValueError("The model needs three years of prices or more")
    s, f = Scores(m, at), Statements(m, at)
    ok = B.counted(m, at, B.Recipe(most=spec.most, dollars=spec.dollars))
    enough = ok.sum(1) >= 60
    if not enough.any():
        raise ValueError("Fewer than 60 names trade enough. Ask for less trading, or more names")
    size = np.nan_to_num(m.traded[at].astype(float))
    if source():
        with np.errstate(all="ignore"):
            value = np.asarray(f.value, float)
        # where a name's value is not known it is taken from its trading, at the usual rate of names that day
        with np.errstate(all="ignore"):
            rate = np.array([np.nanmedian(np.where(o, v / np.where(z > 0, z, np.nan), np.nan)) if (o & np.isfinite(v) & (z > 0)).sum() > 20 else np.nan for v, z, o in zip(value, size, ok, strict=True)])
        size = np.where(np.isfinite(value), value, size * np.where(np.isfinite(rate), rate, 1)[:, None])
    size = np.where(ok, np.maximum(size, 1.0), 0.0)
    cap = np.array([np.quantile(z[o], 0.95) if o.any() else 1.0 for z, o in zip(size, ok, strict=True)])  # the largest twentieth weigh alike
    size = np.minimum(size, cap[:, None])
    made: dict[str, np.ndarray] = {}
    with np.errstate(all="ignore"):
        for k in sorted(keys, key=lambda k: k in AFTER):
            v = np.asarray(styles[k][2](s, f), float)
            v = np.where(np.isfinite(v), v, np.nan)
            z = wild(v, size, ok)
            others = [made[o] for o in AFTER.get(k, ()) if o in made]
            made[k] = wild(_without(np.where(np.isfinite(v), z, np.nan), others, ok), size, ok) if others else z
    x = np.stack([made[k] for k in keys], axis=2)
    first = int(np.argmax(enough))
    at, ok, x, size = at[first:], ok[first:], x[first:], size[first:]
    begin, end = at + 1, np.r_[at[1:] + 1, len(m.dates)]
    w = np.sqrt(size) if spec.weight == "root" else ok.astype(float)
    out, sure, left, said = _days(np.asarray(m.r), np.ascontiguousarray(x), np.asarray(m.sectors, np.int64), len(m.sector_names), w, ok, begin, end)
    names = ["Market", *m.sector_names, *(styles[k][0] for k in keys)]
    kinds = ["market", *["sector"] * len(m.sector_names), *["style"] * len(keys)]
    return Model(spec, m, names, kinds, at, x, size, ok, out, sure, left, said, int(begin[0]))


_MODELS: OrderedDict[tuple, Model] = OrderedDict()
_LOCK = RLock()


def model(spec: Spec) -> Model:
    key = (version(), spec)
    with _LOCK:
        if key not in _MODELS:
            _MODELS[key] = make(spec)
            while len(_MODELS) > 3:
                _MODELS.popitem(last=False)
        _MODELS.move_to_end(key)
        return _MODELS[key]


# --- mixes -------------------------------------------------------------------


def variance(b: np.ndarray, cov: np.ndarray, w: np.ndarray, own: np.ndarray) -> float:
    """Variance a day of a mix with exposures b, and weights w in names with these own variances."""
    return float(b @ cov @ b + (w**2 * np.nan_to_num(own)).sum())


def solve(x: np.ndarray, cov: np.ndarray, own: np.ndarray, want: np.ndarray) -> np.ndarray:
    """The covariance of the names undone on `want`, one or many in rows, without ever building it (Woodbury)."""
    d = 1 / own
    core = np.linalg.inv(cov + np.eye(len(cov)) * 1e-12) + (x * d[:, None]).T @ x
    y = want * d
    return y - d * (x @ np.linalg.solve(core, x.T @ y.T)).T


@dataclass(frozen=True)
class Record:
    """Forecasts beside what followed, one of each for every period."""

    days: np.ndarray
    said: np.ndarray  # mixes by periods: standard deviation a day
    made: np.ndarray  # return over the period
    moved: np.ndarray  # sum of squared daily returns
    length: np.ndarray

    @property
    def z(self) -> np.ndarray:
        return self.made / (self.said * np.sqrt(self.length))

    def bias(self, which: np.ndarray | None = None) -> np.ndarray:
        """How large returns were against the forecast, for each mix: 1 is right, above 1 too low a forecast."""
        z = self.z if which is None else self.z[:, which]
        with np.errstate(invalid="ignore"):
            return np.sqrt(np.nanmean(z**2, axis=1))

    def loss(self, which: np.ndarray | None = None) -> np.ndarray:
        """Q-like loss (Patton 2011): 0 when each forecast is what followed, more for one too low than for one too high."""
        with np.errstate(invalid="ignore", divide="ignore"):
            q = self.moved / (self.said**2 * self.length)
            q = np.where(q > 0, q - np.log(q) - 1, np.nan)
        return np.nanmean(q if which is None else q[:, which], axis=1)


def periods(o: Model, step: int = 21, warm: int = 504) -> np.ndarray:
    """Closes at which forecasts are made, each for the days until the next."""
    return np.arange(o.begin + warm, len(o.m.dates) - 1, step)


def follow(o: Model, fc: Forecasts, mixes: Callable[[int, int, np.ndarray, np.ndarray, np.ndarray, np.ndarray], np.ndarray], step: int = 21) -> Record:
    """Forecast each mix at each close and see what it did until the next one. `mixes` gives weights (mixes by names) from the change, the period, the names, their exposures, the factors' covariance and own variances."""
    said, made, moved, length = [], [], [], []
    r = np.asarray(o.m.r)
    for i, d in enumerate(fc.days):
        a = o.change(int(d))
        its = np.flatnonzero(o.ok[a] & np.isfinite(fc.own[i]))
        x = o.exposures(a, its)
        w = mixes(a, i, its, x, fc.cov[i], fc.own[i][its])
        b = w @ x
        said.append(np.sqrt(((b @ fc.cov[i]) * b).sum(1) + (w**2) @ fc.own[i][its]))
        day = np.nan_to_num(r[d + 1 : d + 1 + step][:, its]).astype(float) @ w.T
        made.append(day.sum(0))
        moved.append((day**2).sum(0))
        length.append(len(day))
    return Record(fc.days, np.array(said).T, np.array(made).T, np.array(moved).T, np.array(length))


KINDS = ("The market", "Sectors", "Random, 50 names", "Long and short, 100 names", "Picked by an optimiser", "Least risk")


def sample_mixes(o: Model, many: int = 40, seed: int = 3) -> tuple[list[str], Callable]:
    """Mixes of every kind to judge a model on. The random ones are drawn afresh each period."""
    labels = ["The market", *["Sectors"] * o.sectors, *["Random, 50 names"] * many, *["Long and short, 100 names"] * many, *["Picked by an optimiser"] * many, "Least risk"]

    def give(a: int, i: int, its: np.ndarray, x: np.ndarray, cov: np.ndarray, own: np.ndarray) -> np.ndarray:
        rng, n = np.random.default_rng((seed, i)), len(its)
        size = o.size[a][its]
        rows = [size / size.sum()]
        for g in range(o.sectors):
            v = size * (o.m.sectors[its] == g)
            rows.append(v / v.sum() if v.sum() else np.full(n, np.nan))
        for _ in range(many):
            v = np.zeros(n)
            v[rng.choice(n, min(50, n), replace=False)] = 1 / min(50, n)
            rows.append(v)
        for _ in range(many):
            v, pick = np.zeros(n), rng.permutation(n)[: min(100, n // 2 * 2)]
            v[pick] = np.where(np.arange(len(pick)) % 2, 1.0, -1.0) / len(pick)
            rows.append(v)
        best = solve(x, cov, own, rng.standard_normal((many, n)) * np.sqrt(own))  # the best mixes for made-up expected returns: where errors of the covariance gather
        rows += list(best / np.abs(best).sum(1, keepdims=True))
        v = solve(x, cov, own, np.ones(n))
        rows.append(v / v.sum())
        return np.array(rows)

    return labels, give
