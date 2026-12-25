"""Weights. Every method in the app is solved here, and everything rests on one problem: minimise w'Qw/2 - c'w within the limits.

Plain least and most limits are solved by a compiled kernel in microseconds; group, borrowing, short and turnover limits go to Clarabel, in under a millisecond. A method with its own answer (equal weight, inverse volatility, equal risk, hierarchical, the reader's own) that breaks a limit is replaced by the allowed mix that tracks it most closely."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
from numba import njit

from . import methods as more_methods

METHODS = {
    "equal": "Equal weight",
    "inverse_vol": "Inverse volatility",
    "min_variance": "Minimum variance",
    "risk_parity": "Equal risk",
    "hrp": "Hierarchical risk parity",
    "max_diversification": "Maximum diversification",
    "max_sharpe": "Maximum Sharpe",
    "mean_variance": "Mean-variance",
    "min_es": "Minimum expected shortfall",
    "nested": "Nested clusters",
    "herc": "Hierarchical equal risk",
    "schur": "Schur complementary",
}
LOOSE = ("equal", "inverse_vol", "risk_parity", "hrp", "nested", "herc", "schur", "own", "score", "mix")  # answers of their own, brought inside the limits afterwards


class Infeasible(ValueError):
    """No mix meets the limits."""


@dataclass
class Limits:
    """Limits on a mix. `net` is the share invested; the rest is cash."""

    least: np.ndarray
    most: np.ndarray
    net: float = 1.0
    gross: float | None = None  # longs plus shorts, as a share of the money
    groups: dict[str, tuple[np.ndarray, float, float]] = field(default_factory=dict)  # name: (which holdings, least, most)
    current: np.ndarray | None = None
    turnover: float | None = None  # one way
    count: int | None = None  # holdings at most
    smallest: float = 0.0  # a holding is nothing or at least this
    step: float = 0.0  # a trade from `current` is nothing or at least this
    apart: list[np.ndarray] = field(default_factory=list)  # of each set of holdings, one at most
    lines: dict[str, tuple[np.ndarray, float, float]] = field(default_factory=dict)  # name: (how much of it each holding brings, least, most)

    def __post_init__(self) -> None:
        self.least, self.most = np.asarray(self.least, float), np.asarray(self.most, float)
        if (self.least > self.most + 1e-12).any():
            raise Infeasible("A least weight is above its most")
        if self.least.sum() > self.net + 1e-9:
            raise Infeasible(f"The least weights add up to {self.least.sum():.0%}, more than the {self.net:.0%} invested")
        if self.most.sum() < self.net - 1e-9:
            raise Infeasible(f"The most weights add up to {self.most.sum():.0%}, less than the {self.net:.0%} invested")

    @classmethod
    def free(cls, n: int, most: float = 1.0) -> Limits:
        return cls(np.zeros(n), np.full(n, max(most, 1 / n)))

    def pick(self, which: np.ndarray, current: np.ndarray | None = None) -> Limits:
        """The same limits for some of the holdings. Where too few are left to be fully invested, the most each may be is raised to an equal share."""
        most = self.most[which]
        if most.sum() < self.net:
            most = np.maximum(most, self.net / max(len(most), 1))
        least = self.least[which]
        groups = {k: (m[which], min(lo, float(most[m[which]].sum())), hi) for k, (m, lo, hi) in self.groups.items() if m[which].any() and not m[which].all()}
        return Limits(least, most, self.net, self.gross, groups, None if current is None else current[which], self.turnover if current is not None else None, self.count, self.smallest, self.step, [m[which] for m in self.apart if m[which].sum() > 1], {k: (m[which], lo, hi) for k, (m, lo, hi) in self.lines.items()})

    def plain(self, least: np.ndarray, most: np.ndarray) -> Limits:
        """The same with other ends for each holding, and without what is yes or no."""
        return Limits(least, most, self.net, self.gross, self.groups, self.current, self.turnover, lines=self.lines)

    @property
    def whole(self) -> bool:
        """Has a limit that is yes or no, which no smooth problem can hold."""
        return self.count is not None or self.smallest > 0 or bool(self.apart) or (self.step > 0 and self.current is not None)

    @property
    def simple(self) -> bool:
        return not self.groups and not self.lines and self.turnover is None and (self.gross is None or (self.least >= 0).all())

    def broken(self, w: np.ndarray, tol: float = 1e-6) -> bool:
        return bool(
            abs(w.sum() - self.net) > tol or (w < self.least - tol).any() or (w > self.most + tol).any()
            or (self.gross is not None and np.abs(w).sum() > self.gross + tol)
            or any(not lo - tol <= w[m].sum() <= hi + tol for m, lo, hi in self.groups.values())
            or any(not lo - tol <= w @ m <= hi + tol for m, lo, hi in self.lines.values())
            or (self.turnover is not None and self.current is not None and np.abs(w - self.current).sum() / 2 > self.turnover + tol)
        )

    def binding(self, w: np.ndarray, tol: float = 1e-5) -> list[tuple[str, int | str]]:
        out: list[tuple[str, int | str]] = [("least", i) for i in range(len(w)) if w[i] <= self.least[i] + tol and self.least[i] > 0]
        out += [("most", i) for i in range(len(w)) if w[i] >= self.most[i] - tol and self.most[i] < self.net]
        for name, (m, lo, hi) in self.groups.items():
            if w[m].sum() >= hi - tol:
                out.append(("group_most", name))
            elif lo > 0 and w[m].sum() <= lo + tol:
                out.append(("group_least", name))
        out += [("line", name) for name, (m, lo, hi) in self.lines.items() if w @ m >= hi - tol or w @ m <= lo + tol]
        if self.gross is not None and (self.least < 0).any() and np.abs(w).sum() >= self.gross - tol:
            out.append(("gross", ""))
        if self.turnover is not None and self.current is not None and np.abs(w - self.current).sum() / 2 >= self.turnover - tol:
            out.append(("turnover", ""))
        return out


@njit(cache=True, nogil=True)
def _box_quad(q, c, lo, hi, net, w, tol, max_steps):
    """Two-coordinate descent: move money from the name that gains least to the one that gains most, by the exact best amount, until no pair helps. The gap between the two is the proof that the answer is the best one."""
    n = len(w)
    # start inside the box with the right total
    for i in range(n):
        w[i] = min(max(w[i], lo[i]), hi[i])
    gap = net - w.sum()
    for i in range(n):
        if gap > 0:
            step = min(gap, hi[i] - w[i])
        else:
            step = max(gap, lo[i] - w[i])
        w[i] += step
        gap -= step
    g = q @ w - c
    for step_count in range(max_steps):
        up, down, best_up, best_down = -1, -1, np.inf, -np.inf
        for i in range(n):
            if w[i] < hi[i] and g[i] < best_up:
                best_up, up = g[i], i
            if w[i] > lo[i] and g[i] > best_down:
                best_down, down = g[i], i
        if up < 0 or down < 0 or best_down - best_up <= tol:
            break
        # among the names that can give, take the one with the largest gain in the goal
        best_gain = 0.0
        for j in range(n):
            if w[j] > lo[j] and g[j] > best_up:
                diff = g[j] - best_up
                curve = max(q[up, up] + q[j, j] - 2 * q[up, j], 1e-18)
                gain = diff * diff / curve
                if gain > best_gain:
                    best_gain, down = gain, j
        curve = max(q[up, up] + q[down, down] - 2 * q[up, down], 1e-18)
        move = min((g[down] - best_up) / curve, hi[up] - w[up], w[down] - lo[down])
        if hi[up] - w[up] <= move:
            w[up] = hi[up]
        else:
            w[up] += move
        if w[down] - lo[down] <= move:
            w[down] = lo[down]
        else:
            w[down] -= move
        for i in range(n):
            g[i] += move * (q[i, up] - q[i, down])
    return w


def quad(q: np.ndarray, c: np.ndarray, limits: Limits, start: np.ndarray | None = None) -> np.ndarray:
    """The weights that minimise w'Qw/2 - c'w within the limits."""
    n = len(q)
    if limits.simple:
        scale = 1 / max(np.trace(q) / n, 1e-300)
        w = np.full(n, limits.net / n) if start is None else start.astype(float).copy()
        return _box_quad(np.ascontiguousarray(q * scale), c * scale, limits.least, limits.most, limits.net, w, 1e-10, 200_000)
    return _general(q, c, limits)


def _rows(limits: Limits) -> tuple[np.ndarray, np.ndarray]:
    """The limits as A y <= b. y is the weights, then the size of each weight if longs plus shorts are limited, then of each trade if turnover is."""
    n = len(limits.least)
    eye, rows, most = np.eye(n), [], []
    sizes = [(np.zeros(n), limits.gross)] * (limits.gross is not None) + [(limits.current, 2 * (limits.turnover or 0.0))] * (limits.turnover is not None and limits.current is not None)
    wide = n * (1 + len(sizes))

    def add(block: np.ndarray, top) -> None:
        rows.append(np.pad(block, ((0, 0), (0, wide - block.shape[1]))))
        most.append(np.atleast_1d(top))

    add(-eye, -limits.least)
    add(eye, limits.most)
    for m, lo, hi in (*limits.groups.values(), *limits.lines.values()):
        add(m[None] * 1.0, hi)
        add(m[None] * -1.0, -lo)
    for k, (at, top) in enumerate(sizes, 1):
        gap = np.zeros((n, n * (k - 1)))
        add(np.hstack([eye, gap, -eye]), at)
        add(np.hstack([-eye, gap, -eye]), -at)
        add(np.hstack([np.zeros((1, n * k)), np.ones((1, n))]), top)
    return np.vstack(rows), np.concatenate(most)


def _general(q, c, limits: Limits) -> np.ndarray:
    """Clarabel, an interior-point solver, called directly: describing the same problem through cvxpy took 40 times as long as solving it."""
    import clarabel
    from scipy.sparse import csc_matrix

    n, (rows, most) = len(q), _rows(limits)
    scale, more = 1 / max(np.trace(q) / n, 1e-300), rows.shape[1] - n
    quiet = clarabel.DefaultSettings()
    quiet.verbose = False
    got = clarabel.DefaultSolver(
        csc_matrix(np.pad(np.triu(q * scale), (0, more))), np.r_[-c * scale, np.zeros(more)],
        csc_matrix(np.vstack([np.r_[np.ones(n), np.zeros(more)], rows])), np.r_[limits.net, most],
        [clarabel.ZeroConeT(1), clarabel.NonnegativeConeT(len(most))], quiet,
    ).solve()  # fmt: skip
    if str(got.status) not in ("Solved", "AlmostSolved"):
        raise Infeasible("No mix meets every limit at once")
    return np.array(got.x[:n])


def _ratio(q: np.ndarray, reward: np.ndarray, limits: Limits) -> np.ndarray:
    """The mix with the most reward per unit of risk. Each step solves one quadratic problem and can only raise the ratio."""
    best = quad(q, reward, limits)
    if best @ reward <= 0:  # take the most reward the limits allow before giving up
        best = quad(q * 1e-6, reward, limits, best)
    if best @ reward <= 0:
        return quad(q, np.zeros(len(q)), limits)
    last = 0.0
    for _ in range(100):
        risk = best @ q @ best
        ratio = best @ reward / np.sqrt(risk)
        if ratio <= last * (1 + 1e-12):
            break
        last = ratio
        best = quad(q * (best @ reward / risk), reward, limits, best)
    return best


@njit(cache=True, nogil=True)
def _risk_budget(q, budget, tol, sweeps):
    """Cyclical coordinate descent on the convex form of risk budgeting (Griveau-Billion, Richard and Roncalli 2013)."""
    n = len(budget)
    x = 1 / np.sqrt(np.diag(q))
    qx = q @ x
    for _ in range(sweeps):
        for i in range(n):
            rest = qx[i] - q[i, i] * x[i]
            new = (-rest + np.sqrt(rest * rest + 4 * q[i, i] * budget[i])) / (2 * q[i, i])
            qx += q[:, i] * (new - x[i])
            x[i] = new
        if np.max(np.abs(x * qx - budget)) < tol:
            break
    return x / x.sum()


def risk_parity(cov: np.ndarray, budget: np.ndarray | None = None) -> np.ndarray:
    """Long weights whose shares of the risk equal the budget."""
    n = len(cov)
    budget = np.full(n, 1 / n) if budget is None else np.asarray(budget, float) / np.sum(budget)
    if (budget < 0).any():
        raise ValueError("Risk shares cannot be below zero")
    w, on = np.zeros(n), budget > 0
    w[on] = _risk_budget(np.ascontiguousarray(cov[np.ix_(on, on)] / np.mean(np.diag(cov))), budget[on], 1e-12, 10_000)
    return w


def tree(corr: np.ndarray, linkage: str = "ward") -> tuple[np.ndarray, list[int]]:
    from scipy.cluster.hierarchy import leaves_list
    from scipy.cluster.hierarchy import linkage as link
    from scipy.spatial.distance import squareform

    distance = np.sqrt(np.clip((1 - corr) / 2, 0, 1))
    np.fill_diagonal(distance, 0)
    if linkage not in ("ward", "single", "average", "complete"):
        raise ValueError("Linkage is ward, single, average or complete")
    z = link(squareform(distance, checks=False), linkage, optimal_ordering=True)
    return z, [int(i) for i in leaves_list(z)]


def hrp(cov: np.ndarray, linkage: str = "ward") -> np.ndarray:
    """Hierarchical risk parity (Lopez de Prado 2016): order the names by their tree, then split the money by inverse variance down the halves."""
    n = len(cov)
    if n == 1:
        return np.ones(1)
    sd = np.sqrt(np.diag(cov))
    order = tree(cov / np.outer(sd, sd), linkage)[1] if n > 2 else list(range(n))
    w, stack = np.ones(n), [order]

    def variance(names):
        sub = cov[np.ix_(names, names)]
        iv = 1 / np.diag(sub)
        iv /= iv.sum()
        return iv @ sub @ iv

    while stack:
        names = stack.pop()
        if len(names) < 2:
            continue
        a, b = names[: len(names) // 2], names[len(names) // 2 :]
        va, vb = variance(a), variance(b)
        w[a] *= vb / (va + vb)
        w[b] *= va / (va + vb)
        stack += [a, b]
    return w


def min_es(x: np.ndarray, limits: Limits, confidence: float = 0.95) -> np.ndarray:
    """The smallest average loss on the worst days (Rockafellar and Uryasev 2000), solved through its dual, which has one row for each name in place of one for each day."""
    from scipy.optimize import linprog
    from scipy.sparse import csc_matrix

    t, n = x.shape
    a, most = _rows(limits)
    # least net*v + most*u  with  day weights p in [0, 1/((1-a)t)] that sum to 1, u >= 0, and for every name  sum_t p_t x_ti = v + sum_k u_k a_ki
    more = a.shape[1] - n
    rows = np.block([[x.T, -np.ones((n, 1)), -a[:, :n].T], [np.zeros((more, t + 1)), a[:, n:].T], [np.ones((1, t)), np.zeros((1, 1 + len(most)))]])
    bounds = [(0, 1 / ((1 - confidence) * t))] * t + [(None, None)] + [(0, None)] * len(most)
    got = linprog(np.r_[np.zeros(t), limits.net, most], A_eq=csc_matrix(rows), b_eq=np.r_[np.zeros(n + more), 1], bounds=bounds, method="highs")
    if got.status != 0:
        raise Infeasible("No mix meets every limit at once")
    return -got.eqlin.marginals[:n]


def practical(solve, limits: Limits, score=None, swaps: int = 400) -> np.ndarray:
    """Weights under limits that are yes or no. Solve without them, let the smallest go, solve again for those that stay, then swap one name at a time for as long as `score` falls.

    `solve(limits)` gives the best weights within ordinary limits. With `score` the answer is the best one for every short list tried in the tests; without it, it is a good one."""
    n = len(limits.least)
    count = limits.count or n
    must = limits.least > 0
    if must.sum() > count:
        raise Infeasible(f"{int(must.sum())} holdings have a least weight, but only {count} may be held")
    if np.sort(limits.most)[::-1][:count].sum() < limits.net - 1e-9:
        raise Infeasible(f"{count} holdings cannot reach {limits.net:.0%} within the most each may be")
    if limits.smallest * max(1, int(must.sum())) > limits.net + 1e-9:
        raise Infeasible("The smallest holding is larger than the money there is")

    def among(on: np.ndarray, hold: np.ndarray | None = None) -> np.ndarray | None:
        least = np.where(on, np.where(limits.least > 0, np.maximum(limits.least, limits.smallest), limits.least), 0.0)
        most = np.where(on, limits.most, 0.0)
        if hold is not None:
            least, most = np.where(hold & on, limits.current, least), np.where(hold & on, limits.current, most)
        try:
            return solve(limits.plain(least, most))
        except Infeasible:
            return None

    def finish(on: np.ndarray) -> np.ndarray | None:
        """The best weights for these names, none of them too small."""
        while on.any():
            w = among(on)
            if w is None:
                return None
            small = on & (np.abs(w) < limits.smallest - 1e-9) & ~must
            if not small.any():
                return w
            if (np.abs(w)[small] > 1e-6).any() and limits.smallest * on.sum() <= limits.net:  # large enough or gone: see which is better
                least = np.where(on, np.maximum(limits.least, limits.smallest), 0.0)
                try:
                    kept = solve(limits.plain(least, np.where(on, limits.most, 0.0)))
                except Infeasible:
                    kept = None
                fewer = on.copy()
                fewer[np.where(small, np.abs(w), np.inf).argmin()] = False
                less = finish(fewer)
                if kept is None or less is None or score is None:
                    return less if less is not None else kept
                return kept if score(kept) <= score(less) else less
            on = on & ~small
        return None

    def ok(on: np.ndarray) -> bool:
        return on.sum() <= count and all(on[m].sum() <= 1 for m in limits.apart) and not (must & ~on).any()

    first = among(limits.most > 0) if limits.count or limits.apart or limits.smallest else solve(limits.plain(limits.least, limits.most))
    if first is None:
        raise Infeasible("No mix meets every limit at once")
    on = (np.abs(first) > 1e-6) | must
    for m in limits.apart:
        if on[m].sum() > 1:
            who = np.flatnonzero(m & on)
            best = who[np.argmax(np.where(must[who], 9, np.abs(first[who])))]
            on[who] = False
            on[best] = True
    while on.sum() > count:
        w = among(on) if score is not None else None  # solving again after each cut helps little where nothing is swapped later, and costs most there
        if w is None:
            w = first
        go = np.flatnonzero(on & ~must)
        many = max(1, int(on.sum() - count) // (3 if score is not None else 1))
        on[go[np.argsort(np.abs(w[go]))[:many]]] = False
    best = finish(on)
    if best is None:  # what is left cannot hold the limits: start from the names that may be largest
        on = np.zeros(n, bool)
        on[np.flatnonzero(must)] = True
        for j in np.argsort(-limits.most, kind="stable"):
            on[j] = True
            if not ok(on):
                on[j] = bool(must[j])
        best = finish(on)
    if best is None:
        raise Infeasible("No mix meets every limit at once")
    if score is not None and (limits.count or limits.apart or limits.smallest):
        on, value, left, better = np.abs(best) > 1e-9, score(best), swaps, True
        while better and left > 0:
            better = False
            for new in _changes(on, must):
                if left <= 0:
                    break
                if not ok(new):
                    continue
                left -= 1
                w = finish(new)
                if w is not None and score(w) < value - 1e-12 * max(abs(value), 1e-12) - 1e-15:
                    best, value, on, better = w, score(w), np.abs(w) > 1e-9, True
                    break
    if limits.step > 0 and limits.current is not None:  # trades too small to make are not made
        on, hold = np.abs(best) > 1e-9, np.zeros(n, bool)
        for _ in range(n):
            tiny = ~hold & (np.abs(best - limits.current) > 1e-9) & (np.abs(best - limits.current) < limits.step - 1e-9)
            if not tiny.any():
                break
            hold |= tiny
            on |= hold & (np.abs(limits.current) > 1e-9)
            w = among(on, hold)
            if w is None:
                break
            best = w
    return best


def _changes(on: np.ndarray, must: np.ndarray):
    """Every list one change away: a name swapped, added or let go."""
    inside, outside = np.flatnonzero(on & ~must), np.flatnonzero(~on)
    for j in outside:
        for i in inside:
            new = on.copy()
            new[i], new[j] = False, True
            yield new
    for j in outside:
        new = on.copy()
        new[j] = True
        yield new
    for i in inside:
        new = on.copy()
        new[i] = False
        yield new


def _score_of(method: str, cov: np.ndarray, mu: np.ndarray, aversion: float):
    """What a method makes as small as it can, where that can be written down in the covariance."""
    risk = lambda w: float(np.sqrt(max(w @ cov @ w, 1e-300)))
    sd = np.sqrt(np.diag(cov))
    return {"min_variance": risk, "max_sharpe": lambda w: -float(w @ mu) / risk(w), "max_diversification": lambda w: -float(np.abs(w) @ sd) / risk(w), "mean_variance": lambda w: aversion * risk(w) ** 2 / 2 - float(w @ mu)}.get(method)


def weights(
    method: str,
    x: np.ndarray,
    cov: np.ndarray,
    mu: np.ndarray,
    limits: Limits,
    *,
    aversion: float = 5.0,
    confidence: float = 0.95,
    linkage: str = "ward",
    budget: np.ndarray | None = None,
    blend: float = 0.0,
    own: np.ndarray | None = None,
    aim=None,
    bench: np.ndarray | None = None,
    idle: float = 0.0,
    extra: more_methods.Extra | None = None,
) -> np.ndarray:
    """Weights of one method; `own` holds those of the reader's own. `mu` is the expected daily return above cash. `blend` moves the answer that far towards equal weight (Tu and Zhou 2011)."""
    n = len(cov)
    if extra is not None and (extra.beta or (extra.side is not None and extra.side.shape[1] > 1)) and method != "equal":
        limits, extra = replace(limits, lines=limits.lines | extra.lines(x)), replace(extra, beta=None, side=extra.side[:, :1])
    if extra is not None and extra.risk_most and method != "equal":
        return _calmed(lambda few: weights(method, x, cov, mu, few, aversion=aversion, confidence=confidence, linkage=linkage, budget=budget, blend=blend, own=own, aim=aim, bench=bench, idle=idle, extra=replace(extra, risk_most=())), cov, limits, extra.risk_most)
    if limits.whole and method != "equal":  # equal weight is what the others are compared with, so it always holds every name

        def solve(few: Limits) -> np.ndarray:
            on = few.most - few.least > 0
            on |= np.abs(few.least) > 0
            if method in LOOSE and method != "score" and not on.all():  # these give every name something, so they are asked about fewer
                w = np.zeros(n)
                sub = Limits(few.least[on], few.most[on], few.net, few.gross, {k: (m[on], lo, hi) for k, (m, lo, hi) in few.groups.items() if m[on].any()}, None if few.current is None else few.current[on], few.turnover, lines={k: (m[on], lo, hi) for k, (m, lo, hi) in few.lines.items()})
                w[on] = weights(method, x[:, on], cov[np.ix_(on, on)], mu[on], sub, aversion=aversion, confidence=confidence, linkage=linkage, budget=None if budget is None else budget[on], blend=blend, own=None if own is None else own[on], aim=aim, bench=bench, idle=idle, extra=extra)
                return w
            return weights(method, x, cov, mu, few, aversion=aversion, confidence=confidence, linkage=linkage, budget=budget, blend=blend, own=own, aim=aim, bench=bench, idle=idle, extra=extra)

        return practical(solve, limits, None if blend else _score_of(method, cov, mu, aversion))
    if method == "equal":
        w = np.full(n, 1 / n)
    elif method == "inverse_vol":
        w = 1 / np.sqrt(np.diag(cov))
        w /= w.sum()
    elif method == "risk_parity":
        w = risk_parity(cov, budget)
    elif method == "hrp":
        w = hrp(cov, linkage)
    elif method == "min_variance":
        w = quad(cov, np.zeros(n), limits)
    elif method == "max_diversification":
        w = _ratio(cov, np.sqrt(np.diag(cov)), limits)
    elif method == "max_sharpe":
        w = _ratio(cov, mu, limits)
    elif method == "mean_variance":
        w = quad(cov * aversion, mu, limits)
    elif method == "min_es":
        w = min_es(x, limits, confidence)
    elif method == "nested":
        w = more_methods.nested(cov, linkage)
    elif method == "herc":
        w = more_methods.equal_contribution(cov, linkage)
    elif method == "schur":
        w = more_methods.schur(cov, extra.gamma if extra else 0.5, linkage)
    elif method == "score":
        w = more_methods.scored(x, extra, bench)
    elif method == "mix":
        w = sum(share * weights(m, x, cov, mu, limits, aversion=aversion, confidence=confidence, linkage=linkage, budget=budget, own=own, aim=aim, bench=bench, idle=idle, extra=extra) for m, share in extra.parts) / max(limits.net, 1e-12)
    elif method == "aim":
        from .aims import solve as reach

        w = reach(aim, x, cov, mu, limits, bench, idle)[0]
    elif method == "own" and own is not None:
        w = np.asarray(own, float)
        if not np.isfinite(w).all() or w.sum() <= 1e-9:
            raise ValueError("Your method's weights do not add up to more than zero")
        w = w / w.sum()
    else:
        raise ValueError(f"Method is one of {', '.join(METHODS)}")
    if method in LOOSE:
        w = w * limits.net
        if limits.broken(w):
            w = quad(cov, cov @ w, limits, w)
    if blend:
        w = (1 - blend) * w + blend * limits.net / n
        if limits.broken(w):
            w = quad(cov, cov @ w, limits, w)
    return w


def _calmed(solve, cov: np.ndarray, limits: Limits, tops: tuple[tuple[np.ndarray, float], ...]) -> np.ndarray:
    """Weights whose parts carry no more of the risk than they may. That is not a straight line in the weights, so the money each part may be is lowered until it holds."""
    share = lambda w, m: float((w * (cov @ w))[m].sum() / max(w @ cov @ w, 1e-300))
    groups, w = dict(limits.groups), solve(limits)
    for _ in range(3):  # one part can push another over
        over = [(k, m, top) for k, (m, top) in enumerate(tops) if share(w, m) > top + 1e-6]
        if not over:
            return w
        for k, m, top in over:
            low, high, best = 0.0, float(w[m].sum()), None
            for _ in range(18):
                mid = (low + high) / 2
                try:
                    tried = solve(replace(limits, groups=groups | {f"risk {k}": (m, -9.0, mid)}))
                except Infeasible:
                    low = mid
                    continue
                if share(tried, m) > top:
                    high = mid
                else:
                    low, best = mid, tried
            if best is None:
                raise Infeasible(f"No mix within the other limits keeps those holdings to {top:.0%} of the risk")
            groups[f"risk {k}"], w = (m, -9.0, low), best
    if any(share(w, m) > top + 1e-3 for m, top in tops):
        raise Infeasible("The limits on the risk of the groups cannot all hold")
    return w


def frontier(cov: np.ndarray, mu: np.ndarray, limits: Limits, points: int = 40) -> np.ndarray:
    """Best mixes from the least risk to the most return, one row each, spread evenly in risk."""
    first = quad(cov, np.zeros(len(cov)), limits)
    last = quad(cov * 1e-7 * max(np.abs(mu).max(), 1e-12) / np.trace(cov) * len(cov), mu, limits, first)
    low, high = np.sqrt(first @ cov @ first), np.sqrt(last @ cov @ last)
    grid = np.geomspace(1e-4, 1e5, 160) * max(np.abs(mu).max(), 1e-12) / (np.trace(cov) / len(cov))
    path, w = [first], first
    for g in grid[::-1]:
        w = quad(cov * g, mu, limits, w)
        path.append(w)
    path.append(last)
    mixes = np.array(path)
    risk = np.maximum.accumulate(np.sqrt(np.einsum("ij,jk,ik->i", mixes, cov, mixes)))
    keep = np.r_[True, np.diff(risk) > 1e-12]
    want = np.linspace(low, high, points)
    return np.column_stack([np.interp(want, risk[keep], mixes[keep, j]) for j in range(mixes.shape[1])])
