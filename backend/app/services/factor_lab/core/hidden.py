"""Factors nobody named: what moves a set of names together, found from their returns alone (principal components of their correlations)."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from .market import Market


@dataclass(frozen=True)
class Model:
    """The strongest first. `loads` are the correlations of each name with each factor; `moves` the daily returns of each, at a swing of one."""

    value: np.ndarray  # strength: how many names' worth of movement each holds
    vector: np.ndarray
    x: np.ndarray  # returns at equal swings, days by names
    swing: np.ndarray  # daily standard deviation of each name, or one for all where names keep their own size
    weight: np.ndarray | None = None  # what each day counts for, at an average of one

    @property
    def seen(self) -> np.ndarray:
        """The returns as they were weighed."""
        return self.x if self.weight is None else self.x * np.sqrt(self.weight)[:, None]

    @property
    def loads(self) -> np.ndarray:
        return self.vector * np.sqrt(np.maximum(self.value, 0))

    @property
    def moves(self) -> np.ndarray:
        return self.x @ self.vector / np.sqrt(np.maximum(self.value, 1e-12))

    def left(self, k: int) -> np.ndarray:
        """What the first k do not explain, at equal swings."""
        v = self.vector[:, :k]
        return self.x - self.x @ v @ v.T


def whole(m: Market, names: np.ndarray, days: int, end: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Returns of the names that traded on nearly every one of the days, and which those are. A missing day counts as no move."""
    end = len(m.dates) if end is None else end
    r = np.asarray(m.r)[max(end - days, 0) : end][:, names]
    ok = np.isfinite(r).mean(0) >= 0.98
    return np.nan_to_num(r[:, ok]).astype(float), names[ok]


def fit(r: np.ndarray, how: str = "plain", scale: str = "correlation", half: int = 126) -> Model:
    """The factors of these returns. `robust` pulls each name's days in at five middle distances, `recent` lets a day count half after `half` of them, `shrunk` pulls the strengths together by as much as so few days call for (Ledoit and Wolf 2004). By covariance a name that swings more counts for more."""
    if how == "robust":
        mid = np.median(r, 0)
        far = 5 * 1.4826 * np.median(np.abs(r - mid), 0)
        r = np.where(far > 0, np.clip(r, mid - far, mid + far), r)
    w = None
    if how == "recent":
        w = 0.5 ** (np.arange(len(r))[::-1] / half)
        w = w / w.mean()
    mean = r.mean(0) if w is None else (w[:, None] * r).mean(0)
    sd = r.std(0) if w is None else np.sqrt((w[:, None] * (r - mean) ** 2).mean(0))
    if scale == "covariance":
        sd = np.full_like(sd, np.sqrt((sd**2).mean()))
    x = (r - mean) / np.where(sd > 1e-9, sd, 1.0)
    value, vector = _strongest(x if w is None else x * np.sqrt(w)[:, None])
    if how == "shrunk":
        from sklearn.covariance import ledoit_wolf_shrinkage

        a = float(ledoit_wolf_shrinkage(x, assume_centered=True))
        value = (1 - a) * value + a * (x**2).mean()
    side = np.where((vector**3).sum(0) < 0, -1.0, 1.0)  # the few names a factor leans on most are on its upper side
    side[0] = 1.0 if vector[:, 0].sum() >= 0 else -1.0
    return Model(value, vector * side, x, sd, w)


def steady(m: Model, before: Model) -> Model:
    """The same factors, each with the side up that it had in an earlier fit of the same names, so that a new day does not turn one over."""
    link = m.vector.T @ before.vector[:, : min(30, before.vector.shape[1])]
    best = np.abs(link).argmax(1)
    way = link[np.arange(len(link)), best]
    return replace(m, vector=m.vector * np.where((np.abs(way) > 0.3) & (way < 0), -1.0, 1.0))


def paired(new: np.ndarray, old: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each column of `old`, which column of `new` is the same factor and how alike the two are, with its sign. No column is used twice."""
    from scipy.optimize import linear_sum_assignment

    link = old.T @ new
    row, col = linear_sum_assignment(-np.abs(link))
    order = np.argsort(row)
    return col[order], link[row, col][order]


@dataclass(frozen=True)
class Traced:
    """Today's factors, each followed back in time."""

    at: np.ndarray  # the last day of each fit, the earliest first
    value: np.ndarray  # fits by factors: strength, missing before a factor can be found
    alike: np.ndarray  # how alike to the same factor one fit later
    vector: list[np.ndarray]  # fits: names by factors, on the same side
    swing: list[np.ndarray]


def trace(r: np.ndarray, k: int, window: int, step: int = 21, least: float = 0.6, est: tuple = (), start: np.ndarray | None = None) -> Traced:
    """Factors found on the days before each step, matched from one to the next back from today's. One that matches by less than `least` is lost there, and before it."""
    ends = np.arange(len(r), window - 1, -step)
    now = start
    value, alike = np.full((len(ends), k), np.nan), np.full((len(ends), k), np.nan)
    vector, swing, live = [], [], np.ones(k, bool)
    for i, e in enumerate(ends):
        m = fit(r[e - window : e], *est)
        v = m.vector[:, : min(k + 5, m.vector.shape[1])]
        if now is None:
            now = v[:, :k]
        col, link = paired(v, now)
        live &= np.abs(link) >= least
        new = v[:, col] * np.where(link < 0, -1.0, 1.0)
        value[i, live], alike[i, live] = m.value[col][live], np.abs(link)[live]
        now = np.where(live, new, now)
        vector.append(np.where(live, new, np.nan))
        swing.append(m.swing)
    return Traced(ends[::-1] - 1, value[::-1], alike[::-1], vector[::-1], swing[::-1])


def turned(loads: np.ndarray, how: str) -> np.ndarray:
    """Loads turned so that each factor rests on few names: varimax keeps the factors apart (Kaiser 1958), promax then lets them lean on each other (Hendrickson and White 1964). Together they hold the same moves as before."""
    size = np.sqrt(np.maximum((loads**2).sum(1, keepdims=True), 1e-12))
    x, (n, k) = loads / size, loads.shape
    turn, was = np.eye(k), 0.0
    for _ in range(500):
        y = x @ turn
        u, s, v = np.linalg.svd(x.T @ (y**3 - y * (y**2).sum(0) / n))
        turn = u @ v
        if s.sum() < was * (1 + 1e-9):
            break
        was = s.sum()
    out = x @ turn
    if how == "promax":
        aim = np.sign(out) * np.abs(out) ** 4
        b = np.linalg.lstsq(out, aim, rcond=None)[0]
        b = b * np.sqrt(np.diag(np.linalg.inv(b.T @ b)))
        out = out @ b
    out = out * size
    order = np.argsort(-(out**2).sum(0))
    return out[:, order] * np.where((out[:, order] ** 3).sum(0) < 0, -1.0, 1.0)


def onatski(value: np.ndarray, most: int) -> int:
    """How many strengths stand apart from the slope of those after them (Onatski 2010)."""
    most = min(most, len(value) - 6)
    j, found = most + 1, 0
    for _ in range(12):
        at = np.arange(j, j + 5)
        line = np.polyfit((at - 1.0) ** (2 / 3), value[at - 1], 1)[0]
        gap = value[:most] - value[1 : most + 1]
        big = np.flatnonzero(gap >= 2 * abs(line))
        new = int(big[-1]) + 1 if len(big) else 0
        if new == found:
            break
        found, j = new, new + 1
    return found


def by_group(m: Model, group: np.ndarray, k: int) -> tuple[Model, dict[int, np.ndarray]]:
    """Factors found inside each group first, then across the groups through each group's own strongest one (Avellaneda 2019). Gives them, and the weights of each group's own."""
    n = m.x.shape[1]
    own, lead, line = {}, np.zeros(n), np.zeros((len(m.x), n))
    for g in np.unique(group):
        its = np.flatnonzero(group == g)
        value, vector = _strongest(m.x[:, its])
        v = vector[:, 0] * (1 if vector[:, 0].sum() >= 0 else -1)
        own[int(g)] = v
        f = m.x[:, its] @ v / np.sqrt(value[0])
        lead[its] = v * np.sqrt(value[0])
        line[:, its] = f[:, None]
    link = line.T @ line / len(m.x)
    c = np.outer(lead, lead) * link
    same = group[:, None] == group[None]
    c = np.where(same, m.x.T @ m.x / len(m.x), c)
    value, vector = np.linalg.eigh(c)
    value, vector = value[::-1], vector[:, ::-1]
    return Model(value[:k], vector[:, :k] * np.where((vector[:, :k] ** 3).sum(0) < 0, -1.0, 1.0), m.x, m.swing), own


def began(x: np.ndarray) -> tuple[int, bool]:
    """The day a series' average changed the most, and whether by more than chance (the largest gap of its running sum from a straight line, Brown, Durbin and Evans)."""
    z = x - x.mean()
    s = np.abs(np.cumsum(z)) / (z.std() * np.sqrt(len(z)) + 1e-12)
    i = int(np.argmax(s[:-1]))
    return i + 1, bool(s[i] > 1.358)


# --- factors that also look at what is earned --------------------------------


def ipca(w: np.ndarray, x: np.ndarray, k: int, rounds: int = 200, start: np.ndarray | None = None) -> np.ndarray:
    """Loads tied to company figures (Kelly, Pruitt and Su 2019): how each figure maps to k factors, by turns. `w` is each month's figures against figures and `x` the figures against the returns after them."""
    g = np.linalg.eigh(x.T @ x)[1][:, ::-1][:, :k] if start is None else start
    size, months = g.shape[0], len(x)
    flat = w.reshape(months, -1).T
    for _ in range(rounds):
        f = np.linalg.solve(g.T @ w @ g + 1e-10 * np.eye(k), (x @ g)[:, :, None])[:, :, 0]
        a = (flat @ (f[:, :, None] * f[:, None]).reshape(months, -1)).reshape(size, size, k, k).transpose(0, 2, 1, 3).reshape(size * k, size * k)
        new = np.linalg.solve(a + 1e-10 * np.trace(a) / len(a) * np.eye(len(a)), (x.T @ f).reshape(-1)).reshape(size, k)
        new = np.linalg.qr(new)[0]
        near = np.linalg.svd(new.T @ g, compute_uv=False).min()
        g = new
        if near > 1 - 1e-9:
            break
    return g


def priced(w: np.ndarray, x: np.ndarray, k: int, begin: int, again: int = 12, reward: float = 10.0) -> dict[str, np.ndarray]:
    """What each kind of factor made in months it had not seen, as its best mix of the months before at ten percent a year. `slopes` are the returns to each figure by itself, all of them; `pca` their k strongest; `reward` those that also pay for a high average (Lettau and Pelger 2020); `ipca` loads tied to the figures."""
    size, months = w.shape[1], len(x)
    ridge = 1e-6 * np.trace(w, axis1=1, axis2=2)[:, None, None] / size * np.eye(size)
    slope = np.linalg.solve(w + ridge, x[:, :, None])[:, :, 0]
    out = {n: np.full(months, np.nan) for n in ("slopes", "pca", "reward", "ipca")}
    g = None
    for a in range(begin, months, again):
        past, ahead = slice(0, a), slice(a, min(a + again, months))
        y = slope[past]
        sd = np.where(y.std(0) > 1e-9, y.std(0), np.inf)
        z, mean = y / sd, (y / sd).mean(0)
        ways = {"slopes": np.diag(1 / sd)}
        plain = np.cov(z.T, ddof=0)
        ways["pca"] = np.linalg.eigh(plain)[1][:, ::-1][:, :k] / sd[:, None]
        ways["reward"] = np.linalg.eigh(plain + (1 + reward) * np.outer(mean, mean))[1][:, ::-1][:, :k] / sd[:, None]
        g = ipca(w[past], x[past], k, start=g)  # from where the year before ended
        for name, way in ways.items():
            out[name][ahead] = _best_mix(slope[past] @ way, slope[ahead] @ way)
        got = lambda s, g=g: np.linalg.solve(g.T @ w[s] @ g + 1e-10 * np.eye(k), (x[s] @ g)[:, :, None])[:, :, 0]
        out["ipca"][ahead] = _best_mix(got(past), got(ahead))
    return out


def _best_mix(past: np.ndarray, ahead: np.ndarray) -> np.ndarray:
    """The mix with the highest average for its swing over the past, on what comes after. A little is added to every variance, since the past is short."""
    cov = np.cov(past.T).reshape(past.shape[1], -1)
    w = np.linalg.solve(cov + 0.1 * np.diag(np.diag(cov)) + 1e-14 * np.eye(len(cov)), past.mean(0))
    return ahead @ w * (0.10 / np.sqrt(12) / max(float((past @ w).std()), 1e-12))


def _strongest(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    t, n = x.shape
    if n <= t:
        value, vector = np.linalg.eigh(x.T @ x / t)
        return value[::-1], vector[:, ::-1]
    value, day = np.linalg.eigh(x @ x.T / t)  # fewer days than names: the same factors from the smaller table
    value, day = value[::-1][: t - 1], day[:, ::-1][:, : t - 1]
    vector = x.T @ day / np.sqrt(np.maximum(value, 1e-12) * t)
    return value, vector


def textbook(days: int, names: int) -> float:
    """The strongest factor pure noise would show if every day were equally wild (Marchenko and Pastur 1967)."""
    return (1 + math.sqrt(names / days)) ** 2


def fair(x: np.ndarray, draws: int = 40, seed: int = 7, sure: float = 0.95) -> float:
    """The strongest factor noise would show with each name's own calm and wild days kept: every return keeps its size and day and gets a random sign, which leaves the swings and removes every link."""
    rng = np.random.default_rng(seed)
    small = x if x.shape[0] >= x.shape[1] else x.T
    top = []
    for _ in range(draws):
        y = small * rng.choice((-1.0, 1.0), small.shape)
        top.append(np.linalg.eigvalsh(y.T @ y / x.shape[0])[-1])
    return float(np.sort(top)[min(math.ceil(sure * (draws + 1)), draws) - 1])  # so many of `draws` + 1 equal chances lie below it, no more


@dataclass(frozen=True)
class Counts:
    fair: int
    textbook: int
    bai_ng: int
    ratio: int
    line: float  # the fair line once the market is out
    book: float
    onatski: int = 0


def count(m: Model, draws: int = 40) -> Counts:
    """How many factors there are, by five rules. The fair rule takes the strongest out first, since it would drown the rest."""
    t, n = m.x.shape
    v = m.vector[:, :1]
    line0, rest = fair(m.seen, draws), m.seen - m.seen @ v @ v.T
    if m.weight is not None:
        t = int(m.weight.sum() ** 2 / (m.weight**2).sum())  # as many even days as these are worth
    line = fair(rest, draws)
    many = min(n, t) // 2
    value = np.maximum(m.value, 0)
    if value[0] <= line0:
        real = 0
    else:
        below = np.flatnonzero(value[1:] <= line)
        real = 1 + (int(below[0]) if len(below) else len(value) - 1)
    book = textbook(t, n)
    most = min(20, many)
    left = np.array([value[k:].sum() / n for k in range(most + 1)])
    pay = (n + t) / (n * t) * math.log(min(n, t))
    bai_ng = int(np.argmin(np.log(np.maximum(left, 1e-12)) + np.arange(most + 1) * pay))
    ratio = int(np.argmax(value[:most] / np.maximum(value[1 : most + 1], 1e-12)) + 1)
    return Counts(real, int((value > book).sum()), bai_ng, ratio, line, book, onatski(value, most))


def repeated(r: np.ndarray, m: Model, k: int, draws: int = 60, block: int = 21, seed: int = 11, est: tuple = ()) -> np.ndarray:
    """How often each of the first k comes back when the days are drawn again in blocks: the share of draws in which some factor among the first k + 3 has nearly the same names (0.8 or more)."""
    rng, (t, _) = np.random.default_rng(seed), r.shape
    came = np.zeros(k)
    for _ in range(draws):
        start = rng.integers(0, t, t // block + 1)
        at = ((start[:, None] + np.arange(block)) % t).ravel()[:t]
        v = fit(r[at], *est).vector[:, : k + 3]
        came += np.abs(m.vector[:, :k].T @ v).max(1) >= 0.8
    return came / draws


def least_risk(r: np.ndarray, k: int | None, m: Model | None = None) -> np.ndarray:
    """Weights of the mix with the least risk when names are linked only through the first k factors. None: every link, shrunk (Ledoit and Wolf)."""
    if k is None:
        from sklearn.covariance import LedoitWolf

        cov = LedoitWolf().fit(r).covariance_
    else:
        m = m or fit(r)
        b = m.vector[:, :k] * np.sqrt(np.maximum(m.value[:k], 0))
        c = b @ b.T
        np.fill_diagonal(c, 1.0)
        cov = c * np.outer(m.swing, m.swing)
    w = np.linalg.solve(cov + np.eye(len(cov)) * 1e-10, np.ones(len(cov)))
    return w / w.sum()


def angle(a: np.ndarray, b: np.ndarray) -> float:
    """How far two sets of factors are turned from each other, 0 for the same and 1 for nothing in common."""
    s = np.clip(np.linalg.svd(a.T @ b, compute_uv=False), 0, 1)
    return float(np.sqrt(np.mean(1 - s**2)))


@dataclass(frozen=True)
class Stretch:
    """How far each name has drifted from what its factors explain, and how fast such drifts have closed."""

    score: np.ndarray  # distance in its own usual swings: below zero is cheap against its factors
    half: np.ndarray  # days to come half way back
    gap: np.ndarray  # return from here back to its middle
    explained: np.ndarray
    beta: np.ndarray


def stretch(r: np.ndarray, f: np.ndarray) -> Stretch:
    """After Avellaneda and Lee (2010): the running sum of what each name did beyond its factors over the days given, taken as something that is pulled back to a middle."""
    t = len(r)
    z = np.column_stack([np.ones(t), f])
    b, *_ = np.linalg.lstsq(z, r, rcond=None)
    e = r - z @ b
    x = np.cumsum(e, 0)
    was, now = x[:-1], x[1:]
    mw, mn = was.mean(0), now.mean(0)
    var = ((was - mw) ** 2).mean(0)
    pull = ((was - mw) * (now - mn)).mean(0) / np.where(var > 0, var, np.nan)
    a = mn - pull * mw
    step = now - a - pull * was
    ok = (pull > 0) & (pull < 1)
    pull = np.where(ok, pull, np.nan)
    middle, usual = a / (1 - pull), np.sqrt(step.var(0) / (1 - pull**2))
    middle = middle - np.nanmean(middle)
    with np.errstate(divide="ignore", invalid="ignore"):
        return Stretch((x[-1] - middle) / usual, -math.log(2) / np.log(pull), middle - x[-1], 1 - e.var(0) / np.where(r.var(0) > 0, r.var(0), np.nan), b[1:])


@dataclass(frozen=True)
class Traded:
    at: np.ndarray  # days, as places in the returns
    returns: np.ndarray  # after costs
    gross: np.ndarray
    held: np.ndarray  # how many names


def trade(r: np.ndarray, k: int, begin: int, window: int = 252, fit_days: int = 60, enter: float = 1.25, leave: float = 0.5, cost: float = 0.0005, slowest: float = 30.0) -> Traded:
    """All stretched names traded together on days not yet seen. Factors come from the window before each month, distances from the 60 days before each close, and what they say is traded a close later. Each position is hedged with the factors; the books are kept at one dollar in all."""
    t, n = r.shape
    place, held = np.zeros(n), np.zeros(n)
    out, gross, many, days = [], [], [], []
    v = None
    for d in range(max(begin, window), t - 1):
        if v is None or (d - max(begin, window)) % 21 == 0:
            m = fit(r[d - window + 1 : d + 1])
            v = m.vector[:, :k] / np.where(m.swing > 1e-9, m.swing, np.inf)[:, None]
            v = v / np.abs(v).sum(0)
        f = r[d - fit_days + 1 : d + 1] @ v
        s = stretch(r[d - fit_days + 1 : d + 1], f)
        live = np.isfinite(s.score) & (s.half < slowest)
        place = np.where((place == 0) & live & (s.score < -enter), 1.0, np.where((place == 0) & live & (s.score > enter), -1.0, place))
        place = np.where((place > 0) & (~np.isfinite(s.score) | (s.score > -leave)), 0.0, np.where((place < 0) & (~np.isfinite(s.score) | (s.score < leave)), 0.0, place))
        own = place / max((place != 0).sum(), 1)
        want = own - v @ (s.beta @ own)  # the names, and against them the factors' own baskets
        size = np.abs(want).sum()
        want = want / size if size > 0 else want
        if held.any() or size > 0:
            made = float(held @ r[d + 1])  # what was decided the day before, traded at this close, earns from here
            paid = float(np.abs(want - held).sum()) * cost
        else:
            made = paid = 0.0
        out.append(made - paid)
        gross.append(made)
        many.append(int((held != 0).sum() and (place != 0).sum()))
        days.append(d + 1)
        held = want
    return Traded(np.array(days), np.array(out), np.array(gross), np.array(many))
