"""What a mix can lose, and where that comes from. Weights are shares of the portfolio, returns are daily, results are yearly unless named otherwise."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numba import njit
from scipy import stats

from .covariance import covariance

YEAR = math.sqrt(252)
LOSS = {"past": "Past days", "scaled": "Past days, scaled to volatility now", "normal": "Normal curve"}


def shares(cov: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Each holding's share of the variance (Euler). They add up to 1; a hedge is below zero."""
    part = w * (cov @ w)
    total = part.sum()
    return part / total if total > 0 else np.zeros(len(w))


def volatility(cov: np.ndarray, w: np.ndarray) -> float:
    return math.sqrt(max(w @ cov @ w, 0)) * YEAR


def bets(cov: np.ndarray, w: np.ndarray) -> dict[str, float | None]:
    """How many equal holdings the money and the risk are worth, and how many independent things the mix holds (the diversification ratio squared, Choueifaty)."""
    money = w / w.sum() if abs(w.sum()) > 1e-9 else w
    risk = shares(cov, w)
    vol = volatility(cov, w)
    ratio = float(np.abs(w) @ np.sqrt(np.diag(cov))) * YEAR / vol if vol > 0 else None
    return {"money": float(1 / np.sum(money**2)) if money.any() else None, "risk": float(1 / np.sum(risk**2)) if risk.any() else None, "independent": ratio**2 if ratio else None}


def beta(r: np.ndarray, market: np.ndarray) -> float | None:
    ok = np.isfinite(r) & np.isfinite(market)
    m = market[ok] - market[ok].mean() if ok.sum() > 20 else np.zeros(1)
    return float(m @ r[ok] / (m @ m)) if (m @ m) > 0 else None


def tail(r: np.ndarray, confidence: float) -> tuple[float, float]:
    """The daily loss passed on 1 - confidence of the days, and the average loss on those days, as positive numbers."""
    x = np.sort(r)
    k = max(math.ceil((1 - confidence) * len(x)), 1)
    return float(-x[k - 1]), float(-x[:k].mean())


def _normal_tail(confidence: float) -> tuple[float, float]:
    z = stats.norm.ppf(confidence)
    return z, float(stats.norm.pdf(z) / (1 - confidence))


@njit(cache=True, nogil=True)
def _rolling(r, window, share, z, es_z, decay, method):
    """Loss and shortfall for each day from the days before it. 0 past days, 1 past days scaled to volatility now, 2 normal curve."""
    n = len(r)
    level, short = np.full(n, np.nan), np.full(n, np.nan)
    k = max(int(np.ceil(share * window)), 1)
    var = np.mean(r[:window] ** 2)
    vols = np.empty(n)
    v = np.mean(r[:21] ** 2)
    for t in range(n):  # the forecast for day t
        vols[t] = np.sqrt(v)
        v = decay * v + (1 - decay) * r[t] ** 2
    for t in range(window, n):
        past = r[t - window : t]
        if method == 2:
            sd = np.std(past)
            level[t], short[t] = z * sd - np.mean(past), es_z * sd - np.mean(past)
            continue
        x = past.copy()
        if method == 1:
            for i in range(window):
                x[i] = x[i] / max(vols[t - window + i], 1e-12) * vols[t]
        x = np.partition(x, k - 1)
        level[t], short[t] = -x[k - 1], -np.mean(x[:k])
    return level, short, vols, var


@dataclass
class Record:
    level: np.ndarray  # loss limit for each day, NaN in the first window
    short: np.ndarray
    broken: np.ndarray
    days: int
    expected: float
    breaks: int
    p_count: float  # Kupiec: is the number of breaks right
    p_apart: float | None  # Christoffersen: do breaks come one after another
    beyond: float | None  # loss on broken days over the shortfall forecast
    p_beyond: float | None  # McNeil and Frey: are losses beyond the limit worse than forecast

    @property
    def verdict(self) -> str:
        if self.p_count < 0.05:
            return "Too low" if self.breaks > self.expected else "Too high"
        if self.p_beyond is not None and self.p_beyond < 0.05:
            return "Too low beyond"
        if self.p_apart is not None and self.p_apart < 0.05:
            return "In clusters"
        return "Holds"


def _loglik(p: float, hits: int, days: int) -> float:
    return (hits * math.log(p) if hits else 0.0) + ((days - hits) * math.log(1 - p) if days - hits else 0.0)


def loss_record(r: np.ndarray, method: str = "scaled", confidence: float = 0.95, window: int = 500, decay: float = 0.94) -> Record:
    """A loss limit made every day from the days before it, scored against what happened."""
    z, es_z = _normal_tail(confidence)
    if len(r) < window + 60:
        raise ValueError(f"Needs {window + 60} days of returns")
    level, short, vols, _ = _rolling(np.ascontiguousarray(r), window, 1 - confidence, z, es_z, decay, list(LOSS).index(method))
    seen = slice(window, None)
    hit = -r[seen] > level[seen]
    n, x, p = len(hit), int(hit.sum()), 1 - confidence
    lr = -2 * (_loglik(p, x, n) - _loglik(x / n, x, n)) if 0 < x < n else -2 * _loglik(p, x, n)
    p_count = float(stats.chi2.sf(max(lr, 0), 1))
    a, b = hit[:-1], hit[1:]
    n00, n01, n10, n11 = int((~a & ~b).sum()), int((~a & b).sum()), int((a & ~b).sum()), int((a & b).sum())
    p_apart = None
    if n01 + n11 and n10 + n11:
        pi, pi0, pi1 = (n01 + n11) / (n - 1), n01 / max(n00 + n01, 1), n11 / (n10 + n11)
        lr2 = -2 * (_loglik(pi, n01 + n11, n - 1) - _loglik(pi0, n01, n00 + n01) - _loglik(pi1, n11, n10 + n11)) if 0 < pi < 1 else 0
        p_apart = float(stats.chi2.sf(max(lr2, 0), 1))
    beyond = p_beyond = None
    if x >= 5:
        loss, want = -r[seen][hit], short[seen][hit]
        beyond = float(loss.mean() / want.mean())
        over = (loss - want) / vols[seen][hit]
        draw = np.random.default_rng(7).choice(over - over.mean(), (2000, x))
        sd = draw.std(axis=1, ddof=1)
        t = np.where(sd > 0, draw.mean(axis=1) / np.where(sd > 0, sd, 1), 0)
        p_beyond = float((t >= over.mean() / over.std(ddof=1)).mean()) if over.std(ddof=1) > 0 else None
    broken = np.zeros(len(r), bool)
    broken[seen] = hit
    return Record(level, short, broken, n, n * p, x, p_count, p_apart, beyond, p_beyond)


def loss_now(r: np.ndarray, method: str, confidence: float, window: int = 500, decay: float = 0.94) -> tuple[float, float]:
    """Loss limit and shortfall for the next day."""
    z, es_z = _normal_tail(confidence)
    window = min(window, len(r))
    level, short, _, _ = _rolling(np.ascontiguousarray(np.r_[r, 0.0]), window, 1 - confidence, z, es_z, decay, list(LOSS).index(method))
    return float(level[-1]), float(short[-1])


FORECASTS = {"year": "Last year", "half": "Last six months", "ewma": "Recent days weigh more", "garch": "GARCH"}


def forecast(r: np.ndarray, method: str = "ewma", horizon: int = 21) -> float:
    """Volatility a year over the next `horizon` days."""
    if method == "year":
        return float(np.std(r[-252:], ddof=1) * YEAR)
    if method == "half":
        return float(np.std(r[-126:], ddof=1) * YEAR)
    if method == "ewma":
        return float(_ewma(np.ascontiguousarray(r), 0.94)[-1] * YEAR)
    if method == "garch":
        a = _garch_fit(np.ascontiguousarray(r[-1512:]))
        v = _garch_next(np.ascontiguousarray(r[-1512:]), *a)
        long = a[0] / (1 - a[1] - a[2])
        path = long + (v - long) * (a[1] + a[2]) ** np.arange(horizon)
        return float(np.sqrt(path.mean()) * YEAR)
    raise ValueError(f"Volatility is one of {', '.join(FORECASTS)}")


@njit(cache=True, nogil=True)
def _ewma(r, decay):
    """Volatility for each day from the days before it, and one more for tomorrow."""
    out = np.empty(len(r) + 1)
    v = np.mean(r[: min(21, len(r))] ** 2)
    for t in range(len(r)):
        out[t] = np.sqrt(v)
        v = decay * v + (1 - decay) * r[t] ** 2
    out[-1] = np.sqrt(v)
    return out


@njit(cache=True, nogil=True)
def _garch_loss(r, w, a, b):
    v = np.mean(r**2)
    total = 0.0
    for x in r:
        total += np.log(v) + x * x / v
        v = w + a * x * x + b * v
    return total


@njit(cache=True, nogil=True)
def _garch_next(r, w, a, b):
    v = np.mean(r**2)
    for x in r:
        v = w + a * x * x + b * v
    return v


@njit(cache=True, nogil=True)
def _garch_search(r):
    """Best (a, a + b) for returns of variance 1, by a pattern search that halves its step until it stops helping."""

    def loss(a, p):
        return _garch_loss(r, 1 - p, a, p - a) if 1e-4 <= a <= 0.5 and a + 0.3 <= p <= 0.9995 else np.inf

    a, p, da, dp = 0.08, 0.98, 0.04, 0.01
    best = loss(a, p)
    while da > 1e-4:
        moved = False
        for x, y in ((a + da, p), (a - da, p), (a, p + dp), (a, p - dp), (a + da, p + dp), (a - da, p - dp)):
            got = loss(x, y)
            if got < best - 1e-10:
                best, a, p, moved = got, x, y, True
        if not moved:
            da, dp = da / 2, dp / 2
    return a, p


def _garch_fit(r: np.ndarray) -> tuple[float, float, float]:
    """GARCH(1,1) by likelihood, with the long-run variance held at the sample's (Engle and Mezrich 1996)."""
    var = float(np.mean(r**2))
    a, p = _garch_search(r / math.sqrt(var))
    return (1 - p) * var, float(a), float(p - a)


def forecast_record(r: np.ndarray, method: str, horizon: int = 21, warm: int = 504) -> dict[str, float | int | bool]:
    """How right the volatility forecast was: the spread of returns over their forecast. 1 is right, above 1 is too low (the bias statistic)."""
    at = np.arange(warm, len(r) - horizon + 1, horizon)
    if len(at) < 12:
        raise ValueError("Too little history to score a forecast")
    said = np.array([forecast(r[:t], method, horizon) for t in at]) / YEAR * math.sqrt(horizon)
    got = np.array([r[t : t + horizon].sum() for t in at])
    real = np.array([np.sqrt((r[t : t + horizon] ** 2).sum()) for t in at])
    z = got / said
    bias = float(z.std(ddof=1))
    edge = math.sqrt(2 / len(at))
    return {"bias": bias, "low": 1 - edge, "high": 1 + edge, "periods": len(at), "right": bool(1 - edge <= bias <= 1 + edge), "miss": float(np.mean((real / said) ** 2 - np.log((real / said) ** 2) - 1))}


DRIVERS = [("Market", ("SPY", "VTI"), None), ("Technology", ("QQQ", "XLK"), "SPY"), ("Small companies", ("IWM",), "SPY"), ("Outside the US", ("EFA", "VXUS"), "SPY"), ("Emerging markets", ("EEM",), "SPY"),
           ("Long rates", ("TLT", "IEF"), None), ("Credit", ("HYG", "LQD"), "IEF"), ("Gold", ("GLD",), None), ("Oil", ("USO",), None)]


def drivers(r: np.ndarray, moves: dict[str, np.ndarray]) -> tuple[list[dict], float, dict[str, float]]:
    """How the returns split over the things they move with, the part explained, and what is left over. Shares are of the variance and add up to the part explained; `made` is of the mean, and with `left` it adds up to it."""
    names = list(moves)
    x = np.column_stack([moves[n] for n in names])
    ok = np.isfinite(x).all(axis=1) & np.isfinite(r)
    x, y = x[ok], r[ok]
    if len(y) < len(names) + 30:
        raise ValueError("Too little shared history")
    xc, yc = x - x.mean(axis=0), y - y.mean()
    coef, *_ = np.linalg.lstsq(xc, yc, rcond=None)
    rest = yc - xc @ coef
    var = yc @ yc
    s2 = rest @ rest / (len(y) - len(names) - 1)
    inverse, mean = np.linalg.inv(xc.T @ xc), x.mean(axis=0)
    error = np.sqrt(np.diag(inverse) * s2)
    part = coef * (xc.T @ yc) / var
    rows = [{"driver": n, "beta": float(coef[i]), "low": float(coef[i] - 1.96 * error[i]), "high": float(coef[i] + 1.96 * error[i]), "share": float(part[i]), "made": float(coef[i] * mean[i])} for i, n in enumerate(names)]
    return rows, float(1 - rest @ rest / var), {"left": float(y.mean() - coef @ mean), "error": float(np.sqrt(s2 * (1 / len(y) + mean @ inverse @ mean))), "days": len(y)}


def tail_correlation(x: np.ndarray, market: np.ndarray, share: float = 0.1) -> dict[str, float]:
    """Average correlation of the holdings on the market's worst days, its best days and all days, and what a normal curve with the same overall correlation would show on the worst days."""
    ok = np.isfinite(x).all(axis=1) & np.isfinite(market)
    x, m = x[ok], market[ok]

    def average(rows):
        c = np.corrcoef(x[rows], rowvar=False)
        return float((c.sum() - len(c)) / (len(c) * (len(c) - 1)))

    low, high = np.quantile(m, share), np.quantile(m, 1 - share)
    joint = np.column_stack([m, x])
    root = np.linalg.cholesky(covariance(joint, "sample"))
    fake = np.random.default_rng(7).standard_normal((20_000, joint.shape[1])) @ root.T
    down = fake[:, 0] <= np.quantile(fake[:, 0], share)
    c = np.corrcoef(fake[down, 1:], rowvar=False)
    return {"all": average(slice(None)), "worst": average(m <= low), "best": average(m >= high), "normal": float((c.sum() - len(c)) / (len(c) * (len(c) - 1)))}


def correlation(cov: np.ndarray) -> np.ndarray:
    sd = np.sqrt(np.diag(cov))
    return np.clip(cov / np.outer(sd, sd), -1, 1)


def days_to_sell(money: np.ndarray, traded: np.ndarray, vol: np.ndarray, part: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """Days to sell each holding at `part` of its volume, and the share of its value lost by selling in one day (square-root rule, Almgren and others 2005)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        days = np.abs(money) / (traded * part)
        hurry = vol / YEAR * np.sqrt(np.abs(money) / traded)
    return days, hurry
