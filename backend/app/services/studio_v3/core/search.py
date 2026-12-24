"""Where a sweep looks: the ranges, the rules between parameters, and the ways to choose the next settings.

A method is a generator. It yields a batch of settings and the share of the period to score them on, and is sent back their scores.
"""

from __future__ import annotations

import itertools
import math
import re
import warnings
from collections.abc import Generator
from dataclasses import dataclass, field

import numpy as np

from .backtest import Refusal
from .goals import arith, check_expr, split
from .spec import Strategy

METHODS = {"auto": "Automatic", "grid": "Grid", "random": "Random", "sobol": "Sobol", "zoom": "Coarse to fine", "one_by_one": "One at a time", "bayesian": "Bayesian", "genetic": "Genetic", "hill": "Plateau seeker", "halving": "Halving"}
LEARN = ("zoom", "one_by_one", "bayesian", "genetic", "hill")  # the next settings depend on earlier scores
BATCH = 8  # settings a learning search asks for at once; fixed, so the same seed gives the same search on any machine
Batch = tuple[list[dict[str, float]], float]
Search = Generator[Batch, list[float | None], None]
_RANGE = re.compile(r"^\s*(-?[\d.]+)\s*\.\.\s*(-?[\d.]+)\s*(?::\s*([\d.]+)\s*(%?))?\s*$")


@dataclass
class Axis:
    lo: float
    hi: float
    step: float | None = None
    log: bool = False
    values: list[float] | None = None  # the only values allowed

    def all(self) -> np.ndarray | None:
        """Every value on the axis; None when it is continuous."""
        return np.array(self.values) if self.values else np.unique(np.round(np.arange(self.lo, self.hi + self.step / 2, self.step), 6)) if self.step else None

    def at(self, u: float) -> float:
        """The value a share `u` of the way along."""
        if self.values:
            return self.values[min(len(self.values) - 1, int(u * len(self.values)))]
        v = math.exp(math.log(self.lo) + u * (math.log(self.hi) - math.log(self.lo))) if self.log and self.lo > 0 else self.lo + u * (self.hi - self.lo)
        return min(self.hi, round(self.lo + round((v - self.lo) / self.step) * self.step, 6)) if self.step else round(v, 6)

    def spread(self, n: int, lo: float | None = None, hi: float | None = None) -> np.ndarray:
        """Up to `n` values, evenly over the axis or over a part of it."""
        a, b = self.lo if lo is None else max(lo, self.lo), self.hi if hi is None else min(hi, self.hi)
        whole = self.all()
        if whole is None:
            return np.unique(np.round(np.geomspace(a, b, n) if self.log and a > 0 else np.linspace(a, b, n), 6))
        part = whole[(whole >= a - 1e-9) & (whole <= b + 1e-9)]
        return part if len(part) <= n else part[np.unique(np.linspace(0, len(part) - 1, n).round().astype(int))]


def read_values(text: str) -> dict:
    """`5..25:5`, `10..200:20%` or `10, 20, 50` as an axis row."""
    m = _RANGE.match(text)
    try:
        if m:
            lo, hi, by = float(m[1]), float(m[2]), float(m[3]) if m[3] else None
            if m[4] and by:
                if lo <= 0 or hi <= lo:
                    raise ValueError
                whole, out = lo.is_integer() and hi.is_integer(), [lo]
                while (v := out[-1] * (1 + by / 100)) <= hi * (1 + 1e-9):
                    out.append(max(out[-1] + 1, round(v)) if whole else round(v, 6))
                return {"values": [v for v in out if v <= hi]}
            return {"min": lo, "max": hi, "step": by}
        return {"values": sorted({float(v) for v in re.split(r"[,\s]+", text.strip()) if v})}
    except ValueError as e:
        raise Refusal(f"Cannot read the values '{text}'.", ["write 5..25:5, 10..200:20% or 10, 20, 50"]) from e


@dataclass
class Space:
    axes: dict[str, Axis]
    base: dict[str, float]  # the strategy's own values, for parameters that stay still
    rules: list[str] = field(default_factory=list)
    derived: dict[str, str] = field(default_factory=dict)  # name: expression
    whole: set[str] = field(default_factory=set)  # derived parameters that take whole numbers
    removed: dict[str, int] = field(default_factory=dict)

    @property
    def names(self) -> list[str]:
        return list(self.axes)

    def complete(self, p: dict[str, float]) -> dict[str, float] | None:
        """The setting with its derived parameters worked out; None when a rule rejects it."""
        full = {**self.base, **p}
        for name, expr in self.derived.items():
            v = arith(expr, full)
            if v is None:
                return None
            full[name] = float(round(v)) if name in self.whole else round(float(v), 6)
        for rule in self.rules:
            if not arith(rule, full):
                self.removed[rule] = self.removed.get(rule, 0) + 1
                return None
        return {n: full[n] for n in (*self.axes, *self.derived)}

    def size(self) -> float:
        """Settings on the whole grid; infinite when a parameter has no step."""
        return math.prod(math.inf if (v := a.all()) is None else len(v) for a in self.axes.values())

    def grid(self, n: int, box: dict[str, tuple[float, float]] | None = None) -> list[dict[str, float]]:
        """The finest even grid of at most `n` settings. A short axis leaves its share to the longer ones."""
        room = [math.inf if (v := a.all()) is None else len(v) for a in self.axes.values()]
        per = 2
        while per < n and math.prod(min(r, per + 1) for r in room) <= n and any(r > per for r in room):
            per += 1
        axes = [a.spread(int(min(r, per)), *(box or {}).get(k, (None, None))) for (k, a), r in zip(self.axes.items(), room, strict=True)]
        return [dict(zip(self.axes, map(float, c), strict=True)) for c in itertools.islice(itertools.product(*axes), n)]

    def draw(self, u: np.ndarray) -> list[dict[str, float]]:
        return [{k: float(a.at(x)) for x, (k, a) in zip(row, self.axes.items(), strict=True)} for row in u]

    def random(self, n: int, seed: int) -> list[dict[str, float]]:
        return self.draw(np.random.default_rng(seed).random((n, len(self.axes))))

    def sobol(self, n: int, seed: int) -> list[dict[str, float]]:
        """Points spread evenly over the whole space: fewer gaps and clumps than random."""
        from scipy.stats import qmc

        return self.draw(qmc.Sobol(len(self.axes), seed=seed).random_base2(max(1, math.ceil(math.log2(n))))[:n])

    def unit(self, p: dict[str, float]) -> list[float]:
        return [0.0 if a.hi == a.lo else (math.log(p[k] / a.lo) / math.log(a.hi / a.lo) if a.log and a.lo > 0 else (p[k] - a.lo) / (a.hi - a.lo)) for k, a in self.axes.items()]

    def keep(self, draw, n: int) -> list[dict[str, float]]:
        """`n` distinct settings that pass the rules, asking for more when some are rejected."""
        for k in (n, n * 2, n * 4):
            self.removed.clear()
            todo = [p for p in {tuple(p.values()): p for p in draw(k)}.values() if self.complete(p)]
            if len(todo) >= n:
                break
        return todo[:n]

    def present(self) -> dict[str, float] | None:
        """The strategy's own setting, when it lies inside the ranges and passes the rules."""
        p = {k: float(self.base[k]) for k in self.axes}
        inside = all(p[k] in a.values if a.values else a.lo <= p[k] <= a.hi and (not a.step or abs((p[k] - a.lo) / a.step - round((p[k] - a.lo) / a.step)) < 1e-6) for k, a in self.axes.items())
        return p if inside and self.complete(p) else None


def space_of(spec: Strategy, sheet: dict | None = None, link: str = "") -> Space:
    """What to search: each parameter's own range, or the one the setup sheet gives it ({name: {on, min, max, step, log, values}}), and the rules between them."""
    sheet, params, base = sheet or {}, spec.parameter_definitions(), spec.values()
    rules, derived = [], {}
    for part in split(link):
        m = re.match(r"^([A-Za-z_]\w*)\s*=(?!=)\s*(.+)$", part)
        if m and m[1] not in params:
            raise Refusal(f"There is no parameter {m[1]}.", [f"parameters: {', '.join(params)}"])
        check_expr(m[2] if m else part, list(params))
        if m:
            derived[m[1]] = m[2]
        else:
            rules.append(part)
    axes = {}
    for k, p in params.items():
        row = dict(sheet.get(k) or {})
        if row.get("on") is False or k in derived:
            continue
        if isinstance(row.get("values"), str) and row["values"].strip():
            row = {"log": row.get("log"), **read_values(row["values"])}
        log = p.log if row.get("log") is None else bool(row["log"])
        if row.get("values"):
            v = sorted({float(x) for x in row["values"]})
            if len(v) > 1:
                axes[k] = Axis(v[0], v[-1], None, log, v)
            continue
        lo, hi, step = (row.get(f) if row.get(f) is not None else getattr(p, f) for f in ("min", "max", "step"))
        if lo is not None and hi is not None and float(hi) > float(lo):
            axes[k] = Axis(float(lo), float(hi), float(step) if step else None, log)
    if not axes:
        raise Refusal("No parameter has a range to search.", ["give a parameter a lowest and highest value"])
    return Space(axes, base, rules, derived, {k for k in derived if float(base[k]).is_integer()})


def choose_method(space: Space, n: int, ranked: bool = False) -> str:
    """Everything when it fits; otherwise the learner that suits the number of parameters and tries. A mix (`ranked`) cannot be learnt as it goes."""
    if space.size() <= n:
        return "grid"
    if n < 40 or ranked:
        return "sobol"
    return "genetic" if len(space.axes) > 6 or n > 1_500 else "bayesian" if len(space.axes) > 2 else "zoom"


def plan(method: str, space: Space, n: int, seed: int) -> Search:
    first = space.present()
    if method in ("bayesian", "genetic"):
        return _learn(method, space, n, seed, first)
    if method == "zoom":
        return _zoom(space, n)
    if method == "one_by_one":
        return _one_by_one(space, n)
    if method == "hill":
        return _hill(space, n, seed, first)
    if method == "halving":
        return _halving(space, n, seed)
    return _list(planned(method, space, n, seed))


def planned(method: str, space: Space, n: int, seed: int) -> list[dict[str, float]]:
    """The settings a search without feedback tries, in order. A drawn sample starts from the strategy's own setting."""
    if method == "grid":
        return space.keep(space.grid, n)
    todo = space.keep(lambda k: (space.sobol if method == "sobol" else space.random)(k, seed), n)
    first = space.present()
    return [first, *[p for p in todo if p != first]][:n] if first else todo


def _list(todo: list[dict[str, float]], size: int = BATCH * 4) -> Search:
    for i in range(0, len(todo), size):
        yield todo[i:i + size], 1.0


def _halving(space: Space, n: int, seed: int) -> Search:
    """Everything on the first quarter, the better third on the first half, the better third of those on all of it."""
    todo = planned("sobol", space, n, seed)
    for share in (0.25, 0.5):
        if len(todo) < 9:
            continue
        scores = yield todo, share
        order = sorted(range(len(todo)), key=lambda i: -(scores[i] if scores[i] is not None else -math.inf))
        keep = set(order[: max(3, -(-len(todo) // 3))])
        todo = [p for i, p in enumerate(todo) if i in keep]
    yield from _list(todo)


def _hood(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    from scipy.spatial import cKDTree

    k = min(len(x) - 1, 2 * x.shape[1] + 2)
    return np.median(y[cKDTree(x).query(x, k + 1)[1].reshape(len(x), -1)], axis=1)


def _zoom(space: Space, n: int) -> Search:
    """A wide grid, then two finer ones, each around the best hill of what is known so far."""
    known: dict[tuple, float] = {}
    box = None
    for left in (0.4, 0.5, 1.0):
        want = max(4, int((n - len(known)) * left))
        todo = [p for p in space.keep(lambda k, box=box: space.grid(k, box), want) if tuple(p.values()) not in known]
        if not todo:
            return
        for i in range(0, len(todo), BATCH * 4):
            batch = todo[i:i + BATCH * 4]
            scores = yield batch, 1.0
            known.update({tuple(p.values()): s for p, s in zip(batch, scores, strict=True) if s is not None})
        if len(known) < 5:
            return
        rows = [dict(zip(space.axes, k, strict=True)) for k in known]
        y = np.array(list(known.values()))
        hood = _hood(np.array([space.unit(p) for p in rows]), y)
        good = [p for p, h in zip(rows, hood, strict=True) if h >= hood.max() - 0.25 * (y.std() or 1e-9)]
        box = {}
        for k, a in space.axes.items():
            tried = sorted({p[k] for p in rows})
            lo, hi = min(p[k] for p in good), max(p[k] for p in good)
            i, j = tried.index(lo), tried.index(hi)
            box[k] = (tried[max(0, i - 1)], tried[min(len(tried) - 1, j + 1)]) if a.hi > a.lo else (lo, hi)


def _one_by_one(space: Space, n: int) -> Search:
    """Each parameter along its whole axis with the others held, keeping the middle of its flat part; then all of them once more."""
    now = space.present() or space.keep(space.grid, 1)[0]
    known: dict[tuple, float | None] = {}
    per = max(5, n // (2 * len(space.axes)))
    for _ in range(2):
        for k, a in space.axes.items():
            line = [p for v in a.spread(per) if space.complete(p := {**now, k: float(v)})]
            todo = [p for p in line if tuple(p.values()) not in known][: max(0, n - len(known))]
            if todo:
                scores = yield todo, 1.0
                known.update({tuple(p.values()): s for p, s in zip(todo, scores, strict=True)})
            done = [(p, s) for p in line if (s := known.get(tuple(p.values()))) is not None]
            if len(done) >= 3:
                y = np.array([s for _, s in done])
                now = done[int(np.argmax([np.median(y[max(0, i - 1):i + 2]) for i in range(len(y))]))][0]


def _learn(method: str, space: Space, n: int, seed: int, first: dict | None) -> Search:
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    sampler = optuna.samplers.TPESampler(seed=seed, constant_liar=True) if method == "bayesian" else optuna.samplers.NSGAIISampler(seed=seed, population_size=max(8, min(50, n // 6)))
    study = optuna.create_study(direction="maximize", sampler=sampler)
    if first:
        study.enqueue_trial({k: a.values.index(v) if a.values else v for (k, a), v in zip(space.axes.items(), first.values(), strict=True)})
    asked, known = 0, {}  # a learning search returns to good settings; a repeat is answered from here and is not another try
    while asked < n * 3 and len(known) < n:
        batch = []
        for _ in range(min(BATCH, n - len(known))):
            t = study.ask()
            asked += 1
            p = {k: a.values[t.suggest_int(k, 0, len(a.values) - 1)] if a.values else t.suggest_float(k, a.lo, a.hi, log=True) if a.log and a.lo > 0 else t.suggest_float(k, a.lo, a.hi, step=a.step) if a.step else t.suggest_float(k, a.lo, a.hi) for k, a in space.axes.items()}
            at = tuple(p.values())
            if not space.complete(p):
                study.tell(t, -1e9)
            elif at in known:
                study.tell(t, known[at])
            elif any(p == q for _, q in batch):
                study.tell(t, state=optuna.trial.TrialState.FAIL)
            else:
                batch.append((t, p))
        if batch:
            scores = yield [p for _, p in batch], 1.0
            for (t, p), s in zip(batch, scores, strict=True):
                known[tuple(p.values())] = s if s is not None else -1e9
                study.tell(t, known[tuple(p.values())])


def _hill(space: Space, n: int, seed: int, first: dict | None) -> Search:
    """Looks for a wide hill instead of a high point. A Gaussian process is fitted to the scores, and a setting is worth trying for the
    expected score of the settings around it, plus what is still unknown there."""
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel

    d = len(space.axes)
    known: dict[tuple, float | None] = {}
    todo = [p for p in ([first] if first else []) + space.keep(lambda k: space.sobol(k, seed), max(10, 5 * d))][: max(4, n)]
    kernel, fitted = None, 0
    while todo and len(known) < n:
        todo = list({tuple(p.values()): p for p in todo}.values())[: n - len(known)]
        scores = yield todo, 1.0
        known.update({tuple(p.values()): s for p, s in zip(todo, scores, strict=True)})
        done = [(dict(zip(space.axes, k, strict=True)), s) for k, s in known.items() if s is not None]
        if len(done) < 4:
            todo = [p for p in space.random(BATCH * 4, seed + len(known)) if tuple(p.values()) not in known and space.complete(p)][:BATCH]
            continue
        done = done if len(done) <= 600 else sorted(done, key=lambda q: -q[1])[:300] + done[-300:]
        x, y = np.array([space.unit(p) for p, _ in done]), np.array([s for _, s in done])
        y = (y - y.mean()) / (y.std() or 1.0)
        learn = kernel is None or len(known) >= 1.5 * fitted
        gp = GaussianProcessRegressor(kernel or ConstantKernel(1.0) * Matern([0.3] * d, (0.05, 5), nu=2.5) + WhiteKernel(0.1, (1e-3, 1)), optimizer="fmin_l_bfgs_b" if learn else None, random_state=seed)
        with warnings.catch_warnings():  # a length at its limit is an answer here, not a problem
            warnings.simplefilter("ignore")
            gp.fit(x, y)
        kernel, fitted = gp.kernel_, len(known) if learn else fitted
        pool = [p for p in {tuple(p.values()): p for p in space.random(1_024, seed + 7 * len(known))}.values() if tuple(p.values()) not in known and space.complete(p)]
        if not pool:
            return
        at = np.array([space.unit(p) for p in pool])
        around = np.clip(at[:, None, :] + np.vstack([np.zeros(d), 0.08 * np.eye(d), -0.08 * np.eye(d)])[None], 0, 1)
        flat = gp.predict(around.reshape(-1, d)).reshape(len(pool), -1)
        _, doubt = gp.predict(at, return_std=True)
        worth, todo = flat.mean(1) - 0.5 * flat.std(1) + doubt, []
        for _ in range(min(BATCH, len(pool))):
            i = int(np.argmax(worth))
            if not math.isfinite(worth[i]):
                break
            todo.append(pool[i])
            worth = np.where(np.abs(at - at[i]).max(1) < 0.05, -math.inf, worth)
