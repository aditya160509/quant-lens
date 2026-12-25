"""One aim, one kind of risk and limits on the result itself, solved as one convex problem.

Weights are found as y with y / k the weights. k is 1 for the least risk or the most return. For the most return for the risk it is free and the expected return is held at 1, which turns a ratio into a plain problem (Charnes and Cooper 1962)."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import coo_matrix, csc_matrix

from .construction import Infeasible, Limits, _rows, quad

GOALS = {"least": "Least risk", "ratio": "Most return for the risk", "most": "Most return", "own": "A measure of your own"}
RISKS = {
    "volatility": "Volatility",
    "downside": "Downside swings",
    "swings": "Average swing",
    "es": "Worst days",
    "worst_day": "Worst day",
    "fall": "Worst fall",
    "average_fall": "Average fall",
    "ulcer": "Ulcer index",
    "deep_falls": "Deepest falls",
    "tracking": "Distance from the benchmark",
}
YEARLY = ("volatility", "downside", "tracking")  # said a year; the others are over the days used


@dataclass
class Aim:
    goal: str = "least"
    risk: str = "volatility"
    confidence: float = 0.95
    caps: dict[str, float] = field(default_factory=dict)  # risk: the most it may be
    earn: float | None = None  # least return a day above cash
    own: tuple[str, bool] = ("", True)  # for the goal "own": the formula, and whether more of it is better
    bend: str = ""  # "" refuses limits that clash; "all", "results" or "holdings" says what gives way first


@dataclass
class Gave:
    """A limit that could not hold with the others, and what it would have to be."""

    limit: str
    at: float
    needs: float


def measure(kind: str, x: np.ndarray, w: np.ndarray, cov: np.ndarray, confidence: float = 0.95, bench: np.ndarray | None = None) -> float:
    """A risk of given weights by its own definition. Falls are of the sum of daily returns, as in the problem that is solved."""
    r = x @ w
    if kind == "volatility":
        return float(np.sqrt(w @ cov @ w * 252))
    if kind == "tracking":
        return float((r - bench).std(ddof=1) * np.sqrt(252))
    if kind == "downside":
        return float(np.sqrt(np.mean(np.minimum(r, 0) ** 2) * 252))
    if kind == "swings":
        return float(np.abs(r - r.mean()).mean())
    if kind == "worst_day":
        return float(-r.min())
    if kind == "es":
        return _tail(-r, confidence)
    d, falls = 0.0, np.empty(len(r))
    for t, v in enumerate(r):
        d = falls[t] = max(d - v, 0.0)
    return {"fall": lambda: float(falls.max()), "average_fall": lambda: float(falls.mean()), "ulcer": lambda: float(np.sqrt(np.mean(falls**2))), "deep_falls": lambda: _tail(falls, confidence)}[kind]()


def _tail(loss: np.ndarray, confidence: float) -> float:
    """Average of the worst share of the days, a part of a day included."""
    s, many = np.sort(loss)[::-1], (1 - confidence) * len(loss)
    whole = int(many)
    return float((s[:whole].sum() + (many - whole) * s[min(whole, len(s) - 1)]) / many)


class _Problem:
    """Rows of a cone problem, collected block by block."""

    def __init__(self) -> None:
        self.wide, self.parts, self.top = 0, {"zero": [], "less": [], "cone": []}, {"zero": [], "less": [], "cone": []}

    def var(self, n: int = 1) -> np.ndarray:
        self.wide += n
        return np.arange(self.wide - n, self.wide)

    def add(self, kind: str, blocks: list[tuple[np.ndarray, np.ndarray]], top) -> None:
        """Rows sum(block @ variables) = top ("zero"), <= top ("less"), or top - rows in a second-order cone ("cone")."""
        r, c, v, high = [], [], [], len(np.atleast_1d(top))
        for at, m in blocks:
            m = coo_matrix(m)
            r.append(m.row)
            c.append(at[m.col])
            v.append(m.data)
        self.parts[kind].append((np.concatenate(r), np.concatenate(c), np.concatenate(v), high))
        self.top[kind].append(np.atleast_1d(np.asarray(top, float)))

    def least(self, cost: np.ndarray) -> np.ndarray | None:
        import clarabel

        r, c, v, b, cones, low = [], [], [], [], [], 0
        for kind in ("zero", "less", "cone"):
            many = 0
            for (i, j, w, high), top in zip(self.parts[kind], self.top[kind], strict=True):
                r.append(i + low)
                c.append(j)
                v.append(w)
                b.append(top)
                low, many = low + high, many + high
                if kind == "cone":
                    cones.append(clarabel.SecondOrderConeT(high))
            if many and kind != "cone":
                cones.append(clarabel.ZeroConeT(many) if kind == "zero" else clarabel.NonnegativeConeT(many))
        a = csc_matrix((np.concatenate(v), (np.concatenate(r), np.concatenate(c))), shape=(low, self.wide))
        quiet = clarabel.DefaultSettings()
        quiet.verbose = False
        got = clarabel.DefaultSolver(csc_matrix((self.wide, self.wide)), np.pad(cost, (0, self.wide - len(cost))), a, np.concatenate(b), cones, quiet).solve()
        return np.array(got.x) if str(got.status) in ("Solved", "AlmostSolved") else None


def _risk(p: _Problem, kind: str, y: np.ndarray, k: np.ndarray, x: np.ndarray, root: np.ndarray, confidence: float, bench: np.ndarray | None, made: dict) -> np.ndarray:
    """A variable at least as large as the risk of y. The problem pushes it down to the risk itself."""
    if kind in made:
        return made[kind]
    t = len(x)
    eye = coo_matrix((np.ones(t), (np.arange(t), np.arange(t))), shape=(t, t))
    one, m = np.ones((t, 1)), p.var()

    def norm(blocks, size: float) -> None:
        """|blocks| <= m * size"""
        high = blocks[0][1].shape[0]
        first = np.zeros((high + 1, 1))
        first[0, 0] = -size
        p.add("cone", [(m, first), *((at, csc_matrix(np.vstack([np.zeros((1, b.shape[1])), b])) if isinstance(b, np.ndarray) else csc_matrix((b.data, (b.row + 1, b.col)), shape=(high + 1, b.shape[1]))) for at, b in blocks)], np.zeros(high + 1))

    def tail(loss: list) -> None:
        a, s = p.var(), p.var(t)
        p.add("less", [*loss, (a, -one), (s, -eye)], np.zeros(t))
        p.add("less", [(s, -eye)], np.zeros(t))
        p.add("less", [(a, np.ones((1, 1))), (s, np.full((1, t), 1 / ((1 - confidence) * t))), (m, -np.ones((1, 1)))], 0)

    if kind == "volatility":
        norm([(y, root.T)], 1 / np.sqrt(252))
    elif kind == "tracking":
        if bench is None:
            raise ValueError("The benchmark has no prices here")
        z = np.column_stack([x, -bench])
        z = np.linalg.qr((z - z.mean(axis=0)) / np.sqrt(t - 1), mode="r")
        norm([(np.r_[y, k], z)], 1 / np.sqrt(252))
    elif kind == "downside":
        s = p.var(t)
        p.add("less", [(y, -x), (s, -eye)], np.zeros(t))
        p.add("less", [(s, -eye)], np.zeros(t))
        norm([(s, eye)], np.sqrt(t / 252))
    elif kind == "swings":
        s, z = p.var(t), x - x.mean(axis=0)
        p.add("less", [(y, z), (s, -eye)], np.zeros(t))
        p.add("less", [(y, -z), (s, -eye)], np.zeros(t))
        p.add("less", [(s, np.full((1, t), 1 / t)), (m, -np.ones((1, 1)))], 0)
    elif kind == "worst_day":
        p.add("less", [(y, -x), (m, -one)], np.zeros(t))
    elif kind == "es":
        tail([(y, -x)])
    else:
        if "_falls" not in made:  # d is how far the sum of returns is below its highest so far: d(t) = max(d(t-1) - r(t), 0)
            d = made["_falls"] = p.var(t)
            back = coo_matrix((np.r_[np.full(t, -1.0), np.ones(t - 1)], (np.r_[np.arange(t), np.arange(1, t)], np.r_[np.arange(t), np.arange(t - 1)])), shape=(t, t))
            p.add("less", [(y, -x), (d, back)], np.zeros(t))
            p.add("less", [(d, -eye)], np.zeros(t))
        d = made["_falls"]
        if kind == "fall":
            p.add("less", [(d, eye), (m, -one)], np.zeros(t))
        elif kind == "average_fall":
            p.add("less", [(d, np.full((1, t), 1 / t)), (m, -np.ones((1, 1)))], 0)
        elif kind == "ulcer":
            norm([(d, eye)], np.sqrt(t))
        else:
            tail([(d, eye)])
    made[kind] = m
    return m


def solve(aim: Aim, x: np.ndarray, cov: np.ndarray, mu: np.ndarray, limits: Limits, bench: np.ndarray | None = None, idle: float = 0.0) -> tuple[np.ndarray, list[Gave]]:
    """The best weights for the aim, and the limits that had to give way. `mu` is the expected daily return above cash."""
    if aim.goal == "own":
        return _own(aim, x, cov, mu, limits, bench, idle), []
    w = _solve(aim, x, cov, mu, limits, bench)
    if w is not None:
        return w, []
    if aim.goal == "ratio" and _solve(Aim("least", aim.risk, aim.confidence, aim.caps, aim.earn), x, cov, mu, limits, bench) is not None:
        raise Infeasible("No mix is expected to earn more than cash")
    gave, loose, aim2 = loosen(aim, x, cov, mu, limits, bench)
    if not aim.bend:
        raise Infeasible("These limits cannot all hold. The least that would have to change: " + "; ".join(f"{g.limit} from {g.at:.1%} to {g.needs:.1%}" for g in gave))
    w = _solve(aim2, x, cov, mu, loose, bench)
    if w is None:
        raise Infeasible("No mix meets every limit at once")
    return w, gave


def _own(aim: Aim, x: np.ndarray, cov: np.ndarray, mu: np.ndarray, limits: Limits, bench: np.ndarray | None, idle: float) -> np.ndarray:
    """A formula need not be convex, so it is searched from the safest mix, the best for the risk, the one nearest to equal and the one held."""
    from .figures import search

    n = len(cov)
    if aim.caps or aim.earn:
        raise ValueError("Limits on the result do not work with a measure of your own. Put them in the formula, for example: when(fall < 0.2, yearly, -1)")
    starts = [quad(cov, np.zeros(n), limits), quad(cov * 3, mu, limits), quad(np.eye(n), np.full(n, limits.net / n), limits)]
    if limits.current is not None:
        starts.append(limits.current)
    return search(aim.own[0], aim.own[1], x, starts, limits, idle, bench, bench)


def _base(p: _Problem, limits: Limits, n: int, fixed: bool) -> tuple[np.ndarray, np.ndarray]:
    y, k = p.var(n), p.var()
    p.add("zero", [(y, np.ones((1, n))), (k, np.array([[-limits.net]]))], 0)
    if fixed:
        p.add("zero", [(k, np.ones((1, 1)))], 1)
    else:
        p.add("less", [(k, -np.ones((1, 1)))], 0)
    return y, k


def _solve(aim: Aim, x, cov, mu, limits: Limits, bench) -> np.ndarray | None:
    n, p = len(cov), _Problem()
    ratio = aim.goal == "ratio"
    y, k = _base(p, limits, n, not ratio)
    rows, most = _rows(limits)
    more = p.var(rows.shape[1] - n) if rows.shape[1] > n else np.array([], int)
    p.add("less", [(np.r_[y, more], rows), (k, -most[:, None])], np.zeros(len(most)))
    root, made = np.linalg.cholesky(cov + np.eye(n) * 1e-12 * np.trace(cov) / n), {}
    for kind, top in aim.caps.items():
        p.add("less", [(_risk(p, kind, y, k, x, root, aim.confidence, bench, made), np.ones((1, 1))), (k, np.array([[-top]]))], 0)
    if aim.earn is not None:
        p.add("less", [(y, -mu[None] * 252), (k, np.array([[aim.earn * 252]]))], 0)
    cost = np.zeros(p.wide)
    if aim.goal == "most":
        cost[y] = -mu * 252
        cost = np.pad(cost, (0, p.wide - len(cost)))
    else:
        m = _risk(p, aim.risk, y, k, x, root, aim.confidence, bench, made)
        cost = np.zeros(p.wide)
        cost[m] = 1.0
        if ratio:
            p.add("zero", [(y, mu[None] * 252)], 0.1)  # any fixed return gives the same weights
    got = p.least(cost)
    if got is None or got[k[0]] <= 1e-7:
        return None
    w = got[y] / got[k[0]]
    return np.clip(w, limits.least, limits.most)


def loosen(aim: Aim, x, cov, mu, limits: Limits, bench) -> tuple[list[Gave], Limits, Aim]:
    """The smallest changes that let every limit hold at once, each counted as a share of the limit itself. With `bend` one kind gives way before the other."""
    n, p = len(cov), _Problem()
    y, k = _base(p, limits, n, True)
    heavy = {"results": (1.0, 1e3), "holdings": (1e3, 1.0)}.get(aim.bend, (1.0, 1.0))
    root, made, price, slack = np.linalg.cholesky(cov + np.eye(n) * 1e-12 * np.trace(cov) / n), {}, [], {}

    def give(key, size: float, weight: float) -> np.ndarray:
        s = p.var()
        p.add("less", [(s, -np.ones((1, 1)))], 0)
        price.append((s[0], weight / max(abs(size), 0.02)))
        slack[key] = s[0]
        return s

    one = np.ones((1, 1))
    p.add("less", [(y, -np.eye(n))], -np.minimum(limits.least, 0))
    for j in range(n):
        e = np.eye(n)[j][None]
        p.add("less", [(y, e), (give(("most", j), limits.most[j], heavy[1]), -one)], limits.most[j])
        if limits.least[j] > 0:
            p.add("less", [(y, -e), (give(("least", j), limits.least[j], heavy[1]), -one)], -limits.least[j])
    for name, (m, lo, hi) in limits.groups.items():
        p.add("less", [(y, m[None] * 1.0), (give(("group_most", name), hi, heavy[1]), -one)], hi)
        if lo > 0:
            p.add("less", [(y, m[None] * -1.0), (give(("group_least", name), lo, heavy[1]), -one)], -lo)
    sizes = [("gross", np.zeros(n), limits.gross)] if limits.gross is not None else []
    if limits.turnover is not None and limits.current is not None:
        sizes.append(("turnover", limits.current, 2 * limits.turnover))
    for name, at, top in sizes:
        u = p.var(n)
        p.add("less", [(y, np.eye(n)), (u, -np.eye(n))], at)
        p.add("less", [(y, -np.eye(n)), (u, -np.eye(n))], -at)
        p.add("less", [(u, np.ones((1, n))), (give((name, ""), top, heavy[1]), -one)], top)
    for kind, top in aim.caps.items():
        p.add("less", [(_risk(p, kind, y, k, x, root, aim.confidence, bench, made), one), (give(("cap", kind), top, heavy[0]), -one)], top)
    if aim.earn is not None:
        p.add("less", [(y, -mu[None] * 252), (give(("earn", ""), aim.earn * 252, heavy[0]), -one)], -aim.earn * 252)
    cost = np.zeros(p.wide)
    for at, v in price:
        cost[at] = v
    got = p.least(cost)
    if got is None:
        raise Infeasible("No mix meets every limit at once")
    need = {key: float(got[at]) for key, at in slack.items() if got[at] > 1e-5}
    ease = lambda key: need[key] * 1.0005 + 1e-6 if key in need else 0.0
    least = np.array([v - ease(("least", j)) for j, v in enumerate(limits.least)])
    most = np.array([v + ease(("most", j)) for j, v in enumerate(limits.most)])
    groups = {g: (m, lo - ease(("group_least", g)), hi + ease(("group_most", g))) for g, (m, lo, hi) in limits.groups.items()}
    loose = Limits(least, most, limits.net, None if limits.gross is None else limits.gross + ease(("gross", "")), groups, limits.current, None if limits.turnover is None else limits.turnover + ease(("turnover", "")) / 2)
    caps = {kind: top + ease(("cap", kind)) for kind, top in aim.caps.items()}
    earn = None if aim.earn is None else aim.earn - ease(("earn", "")) / 252
    gave = [_said(key, v, limits, aim) for key, v in need.items()]
    return gave, loose, Aim(aim.goal, aim.risk, aim.confidence, caps, earn)


def _said(key: tuple, by: float, limits: Limits, aim: Aim) -> Gave:
    kind, who = key
    if kind == "cap":
        return Gave(f"{RISKS[who]} at most", aim.caps[who], aim.caps[who] + by)
    if kind == "earn":
        return Gave("Return above cash at least", aim.earn * 252, aim.earn * 252 - by)
    if kind in ("most", "least"):
        at = float(getattr(limits, kind)[who])
        return Gave(f"{{{who}}} at {kind}", at, at + by if kind == "most" else at - by)  # the caller knows the names
    if kind.startswith("group"):
        at = limits.groups[who][2 if kind.endswith("most") else 1]
        return Gave(f"{who} at {'most' if kind.endswith('most') else 'least'}", at, at + by if kind.endswith("most") else at - by)
    if kind == "gross":
        return Gave("Longs plus shorts at most", float(limits.gross), float(limits.gross) + by)
    return Gave("Most traded", float(limits.turnover), float(limits.turnover) + by / 2)


def furthest(way: np.ndarray, cov: np.ndarray, limits: Limits, volatility: float, mu: np.ndarray | None = None, earn: float = 0.0) -> np.ndarray | None:
    """The mix that goes furthest one way without more than this volatility a year, nor less than this return a day."""
    n, p = len(cov), _Problem()
    y, k = _base(p, limits, n, True)
    rows, most = _rows(limits)
    more = p.var(rows.shape[1] - n) if rows.shape[1] > n else np.array([], int)
    p.add("less", [(np.r_[y, more], rows)], most)
    m = _risk(p, "volatility", y, k, np.zeros((1, n)), np.linalg.cholesky(cov + np.eye(n) * 1e-12 * np.trace(cov) / n), 0.95, None, {})
    p.add("less", [(m, np.ones((1, 1)))], volatility)
    if mu is not None:
        p.add("less", [(y, -mu[None] * 252)], -earn * 252)
    cost = np.zeros(p.wide)
    cost[y] = -way / max(np.abs(way).max(), 1e-12)
    got = p.least(cost)
    return None if got is None else np.clip(got[y], limits.least, limits.most)


def nearly(w: np.ndarray, cov: np.ndarray, limits: Limits, slack: float, mu: np.ndarray | None = None, tries: int = 120, keep: int = 8, seed: int = 7) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(the least each holding can be, the most it can be, `keep` mixes as unlike each other as possible) among mixes at most `slack` worse than `w`, in risk and, with `mu`, in return."""
    n, vol = len(w), float(np.sqrt(w @ cov @ w * 252)) * (1 + slack)
    earn = 0.0 if mu is None else float(w @ mu) - abs(float(w @ mu)) * slack
    ends = [[furthest(s * np.eye(n)[j], cov, limits, vol, mu, earn) for s in (-1.0, 1.0)] for j in range(n)]
    low, high = (np.array([w[j] if e[i] is None else e[i][j] for j, e in enumerate(ends)]) for i in (0, 1))
    rng = np.random.default_rng(seed)
    found = [e for pair in ends for e in pair if e is not None]
    found += [g for g in (furthest(rng.standard_normal(n), cov, limits, vol, mu, earn) for _ in range(max(tries - 2 * n, 0))) if g is not None]
    if not found:
        return low, high, np.empty((0, n))
    pool, picked = np.array(found), []
    apart = np.abs(pool - w).sum(axis=1) / 2
    for _ in range(min(keep, len(pool))):
        i = int(np.argmax(apart))
        if apart[i] < 0.02:
            break
        picked.append(i)
        apart = np.minimum(apart, np.abs(pool - pool[i]).sum(axis=1) / 2)
    return np.minimum(low, w), np.maximum(high, w), pool[picked]
