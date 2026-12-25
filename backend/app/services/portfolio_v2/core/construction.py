"""Weights. Every method in the app is solved here, and everything rests on one problem: minimise w'Qw/2 - c'w within the limits.

Plain least and most limits are solved by a compiled kernel in microseconds; group, borrowing, short and turnover limits go to cvxpy. A method with its own closed form (equal weight, inverse volatility, equal risk, hierarchical) that breaks a limit is replaced by the allowed mix that tracks it most closely."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from numba import njit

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
}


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
        return Limits(least, most, self.net, self.gross, groups, None if current is None else current[which], self.turnover if current is not None else None)

    @property
    def simple(self) -> bool:
        return not self.groups and self.turnover is None and (self.gross is None or (self.least >= 0).all())

    def broken(self, w: np.ndarray, tol: float = 1e-6) -> bool:
        return bool(
            abs(w.sum() - self.net) > tol or (w < self.least - tol).any() or (w > self.most + tol).any()
            or (self.gross is not None and np.abs(w).sum() > self.gross + tol)
            or any(not lo - tol <= w[m].sum() <= hi + tol for m, lo, hi in self.groups.values())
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


def _constraints(w, limits: Limits):
    import cvxpy as cp

    out = [cp.sum(w) == limits.net, w >= limits.least, w <= limits.most]
    if limits.gross is not None:
        out.append(cp.norm1(w) <= limits.gross)
    for m, lo, hi in limits.groups.values():
        out += [cp.sum(w[np.flatnonzero(m)]) >= lo, cp.sum(w[np.flatnonzero(m)]) <= hi]
    if limits.turnover is not None and limits.current is not None:
        out.append(cp.norm1(w - limits.current) <= 2 * limits.turnover)
    return out


def _solve(problem, w) -> np.ndarray:
    import cvxpy as cp

    problem.solve(solver="CLARABEL")
    if problem.status not in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE) or w.value is None:
        raise Infeasible("No mix meets every limit at once")
    return np.asarray(w.value, float)


def _general(q, c, limits: Limits) -> np.ndarray:
    import cvxpy as cp

    scale = 1 / max(np.trace(q) / len(q), 1e-300)
    w = cp.Variable(len(q))
    root = np.linalg.cholesky(q * scale)
    return _solve(cp.Problem(cp.Minimize(cp.sum_squares(root.T @ w) / 2 - (c * scale) @ w), _constraints(w, limits)), w)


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
    if limits.simple:
        # max net*v - sum(most*up) + sum(least*down)  with  day weights p in [0, 1/((1-a)t)] that sum to 1
        cost = np.r_[np.zeros(t), -limits.net, limits.most, -limits.least]
        rows = np.block([[x.T, np.ones((n, 1)), -np.eye(n), np.eye(n)], [np.ones((1, t)), np.zeros((1, 2 * n + 1))]])
        # names: v + sum_t p_t x_ti - up_i + down_i = 0
        bounds = [(0, 1 / ((1 - confidence) * t))] * t + [(None, None)] + [(0, None)] * (2 * n)
        got = linprog(cost, A_eq=csc_matrix(rows), b_eq=np.r_[np.zeros(n), 1], bounds=bounds, method="highs")
        if got.status == 0:
            w = -got.eqlin.marginals[:n]
            if not limits.broken(w, 1e-5):
                return w
    import cvxpy as cp

    w, level = cp.Variable(n), cp.Variable()
    loss = level + cp.sum(cp.pos(-x @ w - level)) / ((1 - confidence) * t)
    return _solve(cp.Problem(cp.Minimize(loss * 100), _constraints(w, limits)), w)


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
) -> np.ndarray:
    """Weights of one method. `mu` is the expected daily return above cash. `blend` moves the answer that far towards equal weight (Tu and Zhou 2011)."""
    n = len(cov)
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
    else:
        raise ValueError(f"Method is one of {', '.join(METHODS)}")
    if method in ("equal", "inverse_vol", "risk_parity", "hrp"):
        w = w * limits.net
        if limits.broken(w):
            w = quad(cov, cov @ w, limits, w)
    if blend:
        w = (1 - blend) * w + blend * limits.net / n
        if limits.broken(w):
            w = quad(cov, cov @ w, limits, w)
    return w


def frontier(cov: np.ndarray, mu: np.ndarray, limits: Limits, points: int = 40) -> np.ndarray:
    """Best mixes from the least risk to the most return, one row each, spread evenly in risk."""
    first = quad(cov, np.zeros(len(cov)), limits)
    last = quad(cov * 1e-7 * max(np.abs(mu).max(), 1e-12) / np.trace(cov) * len(cov), mu, limits, first)
    low, high = np.sqrt(first @ cov @ first), np.sqrt(last @ cov @ last)
    grid = np.geomspace(1e-4, 1e5, 160) * max(np.abs(mu).max(), 1e-12) / (np.trace(cov) / len(cov))
    path, w = [first], first
    if limits.simple:
        for g in grid[::-1]:
            w = quad(cov * g, mu, limits, w)
            path.append(w)
    else:
        path += [quad(cov * g, mu, limits) for g in grid[::-1][::6]]
    path.append(last)
    mixes = np.array(path)
    risk = np.maximum.accumulate(np.sqrt(np.einsum("ij,jk,ik->i", mixes, cov, mixes)))
    keep = np.r_[True, np.diff(risk) > 1e-12]
    want = np.linspace(low, high, points)
    return np.column_stack([np.interp(want, risk[keep], mixes[keep, j]) for j in range(mixes.shape[1])])
