"""Weights by trees, by a score, by several methods together, and the past reweighted so that it agrees with the reader's views."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

SCORE_HOW = {"equal": "Equally", "score": "By how high they score", "calm": "By how calm they are"}


@dataclass(frozen=True)
class Extra:
    """What some methods and limits need beside the estimates. `side` holds the days of the market and then of each driver, on the days of the returns."""

    score: str = ""
    more: bool = True  # more of the score is better
    keep: float = 0.5
    how: str = "equal"
    parts: tuple[tuple[str, float], ...] = ()  # methods and their shares, for a blend
    gamma: float = 0.5
    beta: tuple[float, float] | None = None
    band: float = 0.05  # how far from no exposure to a driver is still none
    side: np.ndarray | None = None
    risk_most: tuple[tuple[np.ndarray, float], ...] = ()  # which holdings, and the most of the risk they may carry

    def at(self, days: slice, which: np.ndarray) -> Extra:
        """The same for some of the days and holdings."""
        return replace(self, side=None if self.side is None else self.side[days], risk_most=tuple((m[which], top) for m, top in self.risk_most))

    def lines(self, x: np.ndarray) -> dict[str, tuple[np.ndarray, float, float]]:
        """Limits on what moves the mix, as straight lines in the weights."""
        if self.side is None or not len(self.side):
            return {}
        out = {}
        for k in range(self.side.shape[1]):
            if k == 0 and self.beta is None:
                continue
            s = np.nan_to_num(self.side[:, k])
            s = s - s.mean()
            to = s @ (x - x.mean(axis=0)) / max(float(s @ s), 1e-300)
            out["beta" if k == 0 else f"driver {k}"] = (to, *(self.beta if k == 0 else (-self.band, self.band)))
        return out


def clusters(cov: np.ndarray, linkage: str = "ward", most: int | None = None) -> list[np.ndarray]:
    """Names that move together, cut where they sit closest to their own and furthest from the rest (the best average silhouette)."""
    from scipy.cluster.hierarchy import fcluster

    from .construction import tree

    n = len(cov)
    if n < 4:
        return [np.arange(n)] if n < 3 else [np.array([j]) for j in range(n)]
    sd = np.sqrt(np.diag(cov))
    corr = np.clip(cov / np.outer(sd, sd), -1, 1)
    z, _ = tree(corr, linkage)
    apart = np.sqrt((1 - corr) / 2)
    best, chosen = -np.inf, None
    for k in range(2, min(most or n // 2, 12) + 1):
        label = fcluster(z, k, "maxclust")
        if len(np.unique(label)) < 2:
            continue
        near = np.array([[apart[i, label == g][apart[i, label == g] > 0].mean() if (label == g).sum() - (label[i] == g) > 0 else 0.0 for g in np.unique(label)] for i in range(n)])
        own = np.searchsorted(np.unique(label), label)
        a = near[np.arange(n), own]
        rest = near.copy()
        rest[np.arange(n), own] = np.inf
        b = rest.min(axis=1)
        s = np.where(a > 0, (b - a) / np.maximum(np.maximum(a, b), 1e-12), 0.0).mean()
        if s > best:
            best, chosen = s, label
    return [np.flatnonzero(chosen == g) for g in np.unique(chosen)] if chosen is not None else [np.arange(n)]


def nested(cov: np.ndarray, linkage: str = "ward") -> np.ndarray:
    """Nested clusters (Lopez de Prado 2019): the calmest long mix inside each cluster, then the calmest mix of the clusters."""
    from .construction import Limits, quad

    calm = lambda q: quad(q, np.zeros(len(q)), Limits.free(len(q)))
    groups = clusters(cov, linkage)
    inside = np.zeros((len(cov), len(groups)))
    for k, g in enumerate(groups):
        inside[g, k] = calm(cov[np.ix_(g, g)])
    return inside @ calm(inside.T @ cov @ inside)


def equal_contribution(cov: np.ndarray, linkage: str = "ward") -> np.ndarray:
    """Hierarchical equal risk (Raffinot 2018): down the tree of clusters the money is split so that both sides carry the same risk, and inside a cluster by inverse volatility."""
    from scipy.cluster.hierarchy import to_tree

    from .construction import tree

    n = len(cov)
    sd = np.sqrt(np.diag(cov))
    if n < 3:
        return (1 / sd) / (1 / sd).sum()
    groups = clusters(cov, linkage)
    owner = {int(j): k for k, g in enumerate(groups) for j in g}
    w = np.zeros(n)
    for g in groups:
        w[g] = (1 / sd[g]) / (1 / sd[g]).sum()
    risk = lambda names: float(np.sqrt(max(w[names] @ cov[np.ix_(names, names)] @ w[names], 1e-300)))
    scale = np.ones(len(groups))

    def down(node, share: float) -> None:
        names = node.pre_order()
        ks = {owner[j] for j in names}
        if len(ks) == 1:
            scale[ks.pop()] = share
            return
        a, b = node.get_left().pre_order(), node.get_right().pre_order()
        if ks == {owner[j] for j in a} or ks == {owner[j] for j in b}:  # the cut did not follow this branch
            for k in ks:
                scale[k] = share / len(ks)
            return
        ra, rb = 1 / risk(a), 1 / risk(b)
        down(node.get_left(), share * ra / (ra + rb))
        down(node.get_right(), share * rb / (ra + rb))

    down(to_tree(tree(np.clip(cov / np.outer(sd, sd), -1, 1), linkage)[0]), 1.0)
    for k, g in enumerate(groups):
        w[g] *= scale[k]
    return w / w.sum()


def schur(cov: np.ndarray, gamma: float = 0.5, linkage: str = "ward") -> np.ndarray:
    """Between hierarchical risk parity and the calmest mix (Cotton 2024): each half of the tree is told a share `gamma` of what the other half explains. At 1 it is the calmest mix, shorts included."""
    from .construction import tree

    n = len(cov)
    sd = np.sqrt(np.diag(cov))
    order = np.array(tree(np.clip(cov / np.outer(sd, sd), -1, 1), linkage)[1]) if n > 2 else np.arange(n)

    def solve(m: np.ndarray, b: np.ndarray) -> np.ndarray:
        """The mix with the least m-risk whose b-weighted size is 1."""
        if len(m) == 1:
            return 1 / b
        k = len(m) // 2
        a, d, off = m[:k, :k], m[k:, k:], m[:k, k:]
        da, db = gamma * np.linalg.solve(d, off.T).T, gamma * np.linalg.solve(a, off).T
        parts = []
        for q, c in ((a - da @ off.T, b[:k] - da @ b[k:]), (d - db @ off, b[k:] - db @ b[:k])):
            c = np.where(np.abs(c) < 1e-9, 1e-9, c)
            v = solve(q, c)
            parts.append(v / max(float(v @ q @ v), 1e-300))
        w = np.concatenate(parts)
        return w / (b @ w)

    w = np.empty(n)
    w[order] = solve(cov[np.ix_(order, order)] * (1 / np.mean(np.diag(cov))), np.ones(n))
    return w


def scored(x: np.ndarray, extra: Extra, bench: np.ndarray | None = None) -> np.ndarray:
    """The holdings that score best by the reader's formula on these days, weighted as asked."""
    from . import figures

    market = extra.side[:, 0] if extra.side is not None and extra.side.shape[1] else bench
    s = figures.evaluate(figures.read(extra.score), figures.Lines(x, 0.0, bench, market)) * (1 if extra.more else -1)
    if not np.isfinite(s).any():
        raise ValueError("The score has no value for any holding")
    s = np.where(np.isfinite(s), s, -np.inf)
    many = max(1, round(extra.keep * len(s)))
    on = np.zeros(len(s), bool)
    on[np.argsort(-s, kind="stable")[:many]] = True
    on &= np.isfinite(s)
    if extra.how == "equal":
        w = on * 1.0
    elif extra.how == "calm":
        w = np.where(on, 1 / np.maximum(x.std(axis=0), 1e-12), 0.0)
    else:  # by place among those kept, so one wild score does not take everything
        place = np.zeros(len(s))
        who = np.flatnonzero(on)
        place[who[np.argsort(s[who], kind="stable")]] = np.arange(1, len(who) + 1)
        w = place
    return w / w.sum()


@dataclass
class View:
    """What should be true of the days ahead: a sum over days of `what` equals, or is at least, `value`."""

    what: np.ndarray
    value: float
    least: bool = False


def pooled(views: list[View], days: int, prior: np.ndarray | None = None) -> np.ndarray:
    """A chance for each past day, as near as can be to equal ones, so that the views hold (entropy pooling, Meucci 2008). Solved in its dual, which has one unknown for each view."""
    from scipy.optimize import minimize

    q = np.full(days, 1 / days) if prior is None else prior
    a = np.array([v.what for v in views])
    size = np.maximum(a.std(axis=1), 1e-300)
    a, b = (a - np.array([v.value for v in views])[:, None]) / size[:, None], np.zeros(len(views))

    def dual(k):
        e = a.T @ k
        top = e.max()
        z = q * np.exp(e - top)
        total = z.sum()
        return float(np.log(total) + top - k @ b), (a @ z) / total - b

    got = minimize(dual, np.zeros(len(views)), jac=True, method="L-BFGS-B", bounds=[(0, None) if v.least else (None, None) for v in views], options={"maxiter": 500, "gtol": 1e-10, "ftol": 1e-14})
    e = a.T @ got.x
    p = q * np.exp(e - e.max())
    p /= p.sum()
    miss = a @ p
    if any(m < -1e-3 if v.least else abs(m) > 1e-3 for m, v in zip(miss, views, strict=True)):
        raise ValueError("No weighting of the past days makes all these views true. Bring them closer to what has happened.")
    return p


def days_in_use(p: np.ndarray) -> float:
    """How many days the weights leave, as a share: 1 when all count alike."""
    q = p[p > 0]
    return float(np.exp(-(q * np.log(q)).sum()) / len(p))
