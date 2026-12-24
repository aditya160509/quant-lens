"""The tests a validation is made of. Each is one entry of CHECKS: what the reader can set, and a function that answers from a Case. The full validation runs them all with the
reader's kept settings; a card on the page runs one with the settings on that card. There is no other way to run a test, so both always agree."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pandas as pd

from . import compile as C
from . import edge, engine, formula, goals, paths, store, tryout, verdict
from . import validate as V
from .backtest import FEW_TRADES, Refusal, _simulate_python, prepare, simulate
from .spec import Settings, Strategy

READS = {"skill": "Skill", "sharpe": "Sharpe", "cagr": "Return a year", "calmar": "Return over worst fall", "formula": "Formula"}
DEATHS = 0.03  # share of US stocks that stop trading in a year; counts since 1980 are higher, so this accuses late


@dataclass(frozen=True)
class Opt:
    """One thing the reader can set on a card. `default` may name a size in validate.PROFILES, so Quick, Standard and Full start from different numbers."""

    key: str
    label: str
    default: Any
    lo: float = 0
    hi: float = 1
    step: float = 1
    kind: str = "number"  # number, share (shown as percent), choice, switch, text, param (one of the strategy's own settings)
    choices: tuple[tuple[str, str], ...] = ()
    unit: str = ""
    needs: tuple[str, str] | None = None  # shown only while another setting has this value

    def read(self, given: Any, prof: dict) -> Any:
        start = prof[self.default] if isinstance(self.default, str) and self.default in prof else self.default
        if given is None or given == "":
            return start
        if self.kind == "switch":
            return bool(given)
        if self.kind in ("text", "param"):
            return str(given)[:400]
        if self.kind == "choice":
            if str(given) not in dict(self.choices):
                raise ValueError(f"{self.label} is one of {', '.join(dict(self.choices))}")
            return str(given)
        v = float(given)
        if not math.isfinite(v):
            raise ValueError(f"{self.label} needs a number")
        v = min(self.hi, max(self.lo, v))
        return round(v) if self.kind == "number" and float(self.step).is_integer() else v

    def shown(self, prof: dict) -> dict:
        return {"key": self.key, "label": self.label, "default": self.read(None, prof), "lo": self.lo, "hi": self.hi, "step": self.step, "kind": self.kind, "choices": [list(c) for c in self.choices], "unit": self.unit, "needs": list(self.needs) if self.needs else None}


@dataclass
class Answer:
    """What a check found: graded tests, rows for its card, and the odd number for the page's words."""

    tests: list[dict] = field(default_factory=list)
    tables: dict[str, list] = field(default_factory=dict)
    charts: dict[str, list] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)
    took: float = 0.0  # seconds

    def test(self, key: str, value, finding: str = "", reason: str = "", **more) -> None:
        self.tests.append({"key": key, "value": value, "finding": finding, "reason": reason, **more})


@dataclass(frozen=True)
class Check:
    key: str
    tests: tuple[str, ...]  # what it grades
    opts: tuple[Opt, ...]
    run: Callable[[Case, dict], Answer]
    stage: str


class Case:
    """A strategy as tested, and everything the checks share: its account, its skill, and results that more than one of them needs."""

    def __init__(self, spec: Strategy, settings: Settings, prep=None, *, sid: str | None = None, ledger: dict | None = None, walk: dict | None = None, prof: dict | None = None):
        self.spec, self.settings, self.own_world, self.sid, self.given_ledger = spec, settings, prep is None, sid, ledger
        self.walk, self.prof, self.made = {"anchored": False, "purge": 5, "reopt": True, **(walk or {})}, prof or V.PROFILES["quick"], {}
        self.prep = prep or prepare(settings)
        if self.prep.sig_bars.memo is None:
            self.prep.sig_bars.memo = formula.Memo()
        self.panel, self.dates, self.cap, self.seed = self.prep.panel, self.prep.panel.dates, settings.capital, settings.seed
        self.sig = None if spec.code.strip() else C.signals(spec, self.prep.sig_bars, self.dates)  # Python trades through its own engine in every test
        self.base = simulate(spec, self.prep, settings, sig=self.sig)
        if len(self.base.trades) == 0:
            raise Refusal("0 trades: nothing to validate.", ["the rule never fires on this universe"])
        self.closed = self.base.trades[self.base.trades[:, engine.T_REASON] != engine.R_OPEN]
        self.years, self.few = len(self.dates) / 252, len(self.closed) < FEW_TRADES
        self.daily, self.market = V._daily(self.base.equity), edge.universe_return(self.panel.close)
        self.skill, self.beta = edge.split(self.daily, self.market)
        self.skill_sharpe, self.sharpe = edge.sharpe(self.skill), V._sharpe(self.base.equity)
        self.by_skill = self.skill_sharpe > 0  # what is left after a change is read on skill where there is some, on the plain Sharpe otherwise
        self.traded = np.unique(self.base.trades[:, engine.T_SYM].astype(int))

    def rng(self, *key: int) -> np.random.Generator:
        return np.random.default_rng([self.seed, *key])

    def once(self, key, make):
        if key not in self.made:
            self.made[key] = make()
        return self.made[key]

    # --- reading an account ------------------------------------------------------------------------------------------

    def skill_of(self, eq: np.ndarray, market: np.ndarray | None = None) -> float:
        return edge.sharpe(edge.split(V._daily(eq), self.market if market is None else market)[0])

    def reader(self, o: dict) -> Callable[[np.ndarray], float]:
        """The statistic the reader chose, as a function of an account's value."""
        kind, formula = o.get("reads", "skill"), o.get("formula", "")
        if kind == "skill":
            return self.skill_of if self.by_skill else V._sharpe
        if kind == "sharpe":
            return V._sharpe
        if kind == "formula":
            goals.check_expr(formula, goals.NAMES)
            return lambda eq: float(goals.value(goals.measure(eq, np.zeros(0)), "custom", formula) or 0.0)
        return lambda eq: float(goals.measure(eq, np.zeros(0)).get(kind) or 0.0)

    def word(self, o: dict) -> str:
        kind = o.get("reads", "skill")
        return ("skill" if self.by_skill else "Sharpe") if kind == "skill" else {"sharpe": "Sharpe", "cagr": "return", "calmar": "return over its worst fall", "formula": "score"}[kind]

    def kept(self, values, o: dict) -> tuple[float | None, str]:
        """The share of the tested statistic left after a change, or why it cannot be told. A skill smaller than its own error moves by chance alone, so nothing is read into it."""
        level, kind = self.reader(o)(self.base.equity), o.get("reads", "skill")
        if level <= 0.0:
            return None, "there is nothing to lose"
        if kind in ("skill", "sharpe") and level < 1 / math.sqrt(self.years):
            return None, f"the {self.word(o)} is smaller than its own error, so a change in it says nothing"
        return float(np.nanmedian(values) / level), ""

    # --- settings of the strategy ------------------------------------------------------------------------------------

    def grid(self, n: int) -> tuple[list[dict], list, np.ndarray, list]:
        """(settings, their accounts, days by settings of skill, the same as accounts of skill alone)."""

        def make():
            cells = V._cells(self.spec, n)
            curves = list(zip(cells, V.cores(lambda c: simulate(self.spec, self.prep, self.settings, params=c).equity, cells), strict=True)) if cells else [({}, self.base.equity)]
            skills = np.stack([edge.split(V._daily(eq), self.market)[0] for _, eq in curves], 1)
            return cells, curves, skills, [(c, self.cap * edge.curve(skills[:, k])) for k, (c, _) in enumerate(curves)]

        return self.once(("grid", n), make)

    def moving(self) -> dict[str, Any]:
        return {k: d for k, d in self.spec.parameter_definitions().items() if d.value and not isinstance(d.value, bool)}

    def whole(self, name: str, v: float) -> float:
        return float(max(1, round(v))) if float(self.moving()[name].value).is_integer() else float(v)

    # --- the account under a change ----------------------------------------------------------------------------------

    def changed(self, late: int = 0, missed: float = 0.0, seed: int = 0) -> np.ndarray:
        return self.once(("changed", late, missed, seed), lambda: V.played(self.spec, self.prep, self.settings, self.sig, self.seed + seed, late, missed).equity)

    def misread(self, scale: float, n: int, seed: int = 21) -> list[np.ndarray]:
        """The strategy misreads prices by this many times their daily volatility; its orders still fill at the real ones."""

        def make():
            rng = self.rng(seed, round(1000 * scale))
            return V.cores(lambda bars: simulate(self.spec, replace(self.prep, sig_bars=bars), self.settings).equity, (V._noisy(self.prep.sig_bars, rng, scale) for _ in range(n)))

        return self.once(("misread", scale, n), make)

    def at_cost(self, multiple: float) -> np.ndarray:
        return self.once(("cost", multiple), lambda: self.base.equity if multiple == 1 else simulate(self.spec, self.prep, self.settings, sig=self.sig, cost_multiple=multiple).equity)

    def world(self, bars):
        return replace(self.prep, sig_bars=bars, panel=V._panel_from(self.panel, bars))

    def states(self, o: dict | None = None) -> np.ndarray | None:
        if self.prep.benchmark is None:
            return None
        o = {"trend": 200, "vol": 20, "cut": 0.5, **{k: v for k, v in (o or {}).items() if k in ("trend", "vol", "cut")}}
        return self.once(("states", *o.values()), lambda: paths.regimes(pd.Series(self.prep.benchmark).bfill().to_numpy(), self.dates, o["trend"], o["vol"], o["cut"]))  # bfill only touches the warm-up


def steady(draw: Callable[[int], float], least: int, most: int, close: float) -> np.ndarray:
    """Repeats a random change until the middle result is known to within `close`, so the answer is not one lucky draw."""
    got: list[float] = []
    while len(got) < most:
        got += V.cores(draw, range(len(got), min(most, len(got) + max(least, 8))))
        x = np.array(got)[np.isfinite(got)]
        if len(got) >= least and len(x) > 2 and 1.25 * x.std(ddof=1) / math.sqrt(len(x)) <= close:
            break
    return np.array(got)


q = lambda a, pc: float(np.percentile(a, pc))
RUNS = lambda default, hi=2000, label="Runs", key="runs": Opt(key, label, default, 5, hi, 1)
READ = (Opt("reads", "Read", "skill", kind="choice", choices=tuple(READS.items())), Opt("formula", "Formula", "sharpe", kind="text", needs=("reads", "formula")))
WALK = (Opt("anchored", "From the first day", False, kind="switch"), Opt("purge", "Gap", 5, 0, 60, 1, unit="days"), Opt("reopt", "Choose again each window", True, kind="switch"))
NO_RANGE = "no parameter has a range"


# 1. Is there an edge -------------------------------------------------------------------------------------------------

def _edge(c: Case, o: dict) -> Answer:
    a, against = Answer(), c.market
    if o["against"] == "benchmark" and c.prep.benchmark is not None:
        b = pd.Series(c.prep.benchmark).ffill().bfill().to_numpy(float)
        against = b[1:] / b[:-1] - 1
    skill, beta = edge.split(c.daily, against)
    t, p = edge.p_above_zero(skill, o["lags"] or None)
    gain = float(skill.mean() * 252)
    a.test("skill", p, edge.said("it", gain, p), sharpe=edge.sharpe(skill), t=t)
    step = max(1, len(c.daily) // 500)
    lines = np.stack([edge.curve(c.daily), edge.curve(beta * against), edge.curve(skill)], 1)
    a.charts["edge"] = [{"date": str(c.dates[i].date()), "strategy": float(x), "market": float(y), "skill": float(z)} for i in [*range(0, len(lines) - 1, step), len(lines) - 1] for x, y, z in [lines[i]]]
    a.detail["edge"] = {"beta": beta, "skill_sharpe": edge.sharpe(skill), "skill_year": gain, "market_year": float(beta * against.mean() * 252), "total_year": float(c.daily.mean() * 252), "t": t, "p": p}
    return a


def _random(c: Case, o: dict) -> Answer:
    a, states = Answer(), c.states() if o["match"] == "state" else None
    if o["match"] == "state" and states is None:
        a.test("vs_random", None, reason="matching the market state needs a benchmark")
        return a
    r = V.vs_random(c.base, c.panel.close, o["runs"], c.seed, states)
    if r["status"] == "skipped":
        a.test("vs_random", None, reason=r["reason"])
        return a
    a.test("vs_random", r["beats"], f"beats {r['beats']:.0%} of {o['runs']:,} random entries held as long")
    a.tables["vs_random"] = [{"run": i + 1, "average_trade": float(x)} for i, x in enumerate(r["means"])]
    a.detail["random"] = {"real": r["real"], "middle": r["random_median"], "beats": r["beats"]}
    return a


def _shuffled(c: Case, o: dict) -> Answer:
    a, rng = Answer(), c.rng(1)
    cells = c.grid(c.prof["cells"])[0] if o["search"] else []
    searched, runs = len(cells) > 1, max(o["runs"], o["search"])

    orders = ((i, edge.shuffle(len(c.dates) - 1, rng, o["length"] if o["how"] == "blocks" else 1)) for i in range(runs))  # the draws stay in order; the work goes to every core

    def none_there(at) -> tuple[float | None, float | None]:
        i, order = at
        bars = edge.reordered(c.prep.sig_bars, order)
        world = c.world(bars)
        bars.memo = formula.Memo(64 << 20)  # settings share most of their indicators
        m = edge.universe_return(world.panel.close)
        score = lambda **how: c.skill_of(simulate(c.spec, world, c.settings, **how).equity, m)
        return score() if i < o["runs"] else None, max(score(params=p) for p in cells) if searched and i < o["search"] else None

    found = V.cores(none_there, orders)
    alone, best = [x for x, _ in found if x is not None], [x for _, x in found if x is not None]
    beat = sum(x >= c.skill_sharpe for x in alone)
    a.test("mcpt", (1 + beat) / (1 + len(alone)), f"{beat} of {len(alone)} shuffled histories did as well")
    a.tables["mcpt"] = [{"run": i + 1, "sharpe": x, "p_so_far": (1 + sum(y >= c.skill_sharpe for y in alone[: i + 1])) / (i + 2)} for i, x in enumerate(alone)]
    if searched:
        skills = c.grid(c.prof["cells"])[2]
        top = max(edge.sharpe(skills[:, k]) for k in range(skills.shape[1]))
        beat = sum(x >= top for x in best)
        a.test("search", (1 + beat) / (1 + len(best)), f"the same search did as well on {beat} of {len(best)} shuffled histories", best=top)
        a.tables["search"] = [{"run": i + 1, "sharpe": x} for i, x in enumerate(best)]
        a.detail["best_setting"] = top
    else:
        a.test("search", None, reason=NO_RANGE if o["search"] else "switched off")
    return a


# 2. Is it more than luck ---------------------------------------------------------------------------------------------

def _luck(c: Case, o: dict) -> Answer:
    a = Answer()
    led = c.given_ledger or (store.ledger(c.sid) if c.sid and c.own_world else None) or {"raw": 1, "effective": 1.0, "trials": []}
    counted = {"different": led["effective"], "all": led["raw"], "own": o["tries"]}[o["count"]]
    lk = V.luck(c.skill, c.years, {**led, "effective": max(1.0, float(counted or 1))}, [x["sharpe"] for x in led.get("trials", []) if x.get("sharpe") is not None], c.seed)
    dsr = lk["dsr"]
    a.test("dsr", dsr, f"{dsr or 0:.0%} chance it is real after {lk['raw_trials'] if o['count'] != 'own' else o['tries']:,} tries" if dsr is not None else "", reason="returns too short or flat")
    a.tables["lottery"] = [{"run": i + 1, "sharpe": float(x)} for i, x in enumerate(lk.pop("best"))]
    a.tables["luck"] = [{"measure": k, "value": v} for k, v in lk.items()]
    a.detail["luck"] = lk
    skills = c.grid(c.prof["cells"])[2]
    if skills.shape[1] > 1:
        p = edge.spa(skills, c.seed, runs=o["runs"])
        a.test("spa", p, f"{p or 1:.0%} chance the best setting is luck", reason="too few days")
    else:
        a.test("spa", None, reason=NO_RANGE)
    return a


def _walk(c: Case, o: dict) -> Answer:
    a = Answer()
    if c.few:
        a.test("walk_forward", None, reason=f"{len(c.closed)} closed trades; needs {FEW_TRADES}")
        return a
    how = (o["windows"], o["anchored"], o["purge"], o["reopt"], o["length"])
    if len(c.dates) // (o["windows"] + o["length"]) < 40:
        a.test("walk_forward", None, reason="the windows are under 40 days; use fewer or shorter ones")
        return a
    curves, alone = c.grid(c.prof["cells"])[1::2]
    wf, rows, line = V.walk_forward(alone, c.dates, *how)
    raw = V.walk_forward(curves, c.dates, *how)
    a.tables["windows"] = rows
    a.charts["walk_forward"] = [{"date": x["date"], "oos": x["oos"], "skill": y["oos"]} for x, y in zip(raw[2], line, strict=False)]
    kept = None if wf["wfe"] is None else wf["wfe"] if wf["oos_sharpe"] > 0 else min(0.0, wf["wfe"])
    a.test("walk_forward", 0.0 if kept is None else kept, f"keeps {max(0, kept or 0):.0%} of its skill in {wf['windows']} later windows" if kept is not None else "no skill in the earlier windows to keep")
    a.detail["walk_forward"] = wf
    return a


def _matrix(c: Case, o: dict) -> Answer:
    a, (cells, _, _, alone) = Answer(), c.grid(c.prof["cells"])
    if len(cells) > 1 and not c.few:
        many = range(o["fewest"], max(o["fewest"], o["most"]) + 1)
        a.tables["wf_matrix"] = V.wf_matrix(alone, c.dates, o["anchored"], o["purge"], o["reopt"], [many[i] for i in sorted({round(x) for x in np.linspace(0, len(many) - 1, min(len(many), 8))})], range(1, o["longest"] + 1), o["need"])
        could = [r for r in a.tables["wf_matrix"] if r["pass"] is not None]
        a.detail["matrix"] = {"passed": sum(r["pass"] for r in could), "of": len(could)}
    return a


def _splits(c: Case, o: dict) -> Answer:
    a, (cells, _, skills, _) = Answer(), c.grid(c.prof["cells"])
    r = edge.random_splits(skills, c.seed, o["runs"], o["share"], o["blocks"], o["purge"]) if len(cells) > 1 else None
    if not r:
        a.test("splits", None, reason=NO_RANGE if len(cells) < 2 else "too few days")
        return a
    a.test("splits", r["above_zero"], f"the chosen setting had skill in {r['above_zero']:.0%} of unseen parts")
    a.tables["splits"], a.tables["folds"] = [{"run": i + 1, "unseen": x} for i, x in enumerate(r["unseen"])], r["folds"]
    return a


def _cpcv(c: Case, o: dict) -> Answer:
    a = Answer()
    r = V.cpcv(c.grid(c.prof["cells"])[3], c.dates, o["groups"], min(o["test"], o["groups"] - 1), o["purge"])
    if r:
        a.tables["cpcv"] = [{"path": j + 1, "sharpe": x} for j, x in enumerate(r["sharpes"])]
        a.charts["cpcv_paths"] = [{**row, "low": min(v), "middle": float(np.median(v)), "high": max(v)} for row in r.pop("curve") for v in [[x for k, x in row.items() if k != "date"]]]
    a.detail["cpcv"] = r
    return a


def _pbo(c: Case, o: dict) -> Answer:
    a, skills = Answer(), c.grid(c.prof["cells"])[2]
    r = V.pbo_detail(skills, 2 * round(o["parts"] / 2)) if skills.shape[1] >= 8 else None
    if r:
        a.tables["pbo_pairs"] = [{**p, "logit": v, "share_beaten": 1 / (1 + math.exp(-v))} for p, v in zip(r["pairs"], r["logits"], strict=True)]
    a.detail["pbo"] = r["pbo"] if r else None  # shown, not graded: on markets with and without an edge it passes about as often
    return a


def _hangs(c: Case, o: dict) -> Answer:
    a = Answer()
    a.tables["concentration"] = edge.concentration(c.skill, c.dates[1:].year.to_numpy(), c.closed[:, engine.T_PNL], c.closed[:, engine.T_SYM].astype(int), c.panel.symbols, tuple(sorted({o["days"], 2 * o["days"]})), o["others"])
    a.detail["fading"] = f = edge.fading(c.skill, c.dates, o["cut"])
    a.tables["skill_years"] = f["years"] if f else []
    return a


def _power(c: Case, o: dict) -> Answer:
    alone = c.made.get("shuffled")
    r = V.power(len(c.dates), len(c.closed), float(np.mean(np.array(alone) >= 1.645 / math.sqrt(max(c.years, 0.25)))) if alone else None, o["wrong"], o["sharpe"])
    return Answer(tables={"power": r["rows"]}, charts={"power_years": r.pop("curve")}, detail={"power": r})


# 3. Does it survive small changes ------------------------------------------------------------------------------------

def _altered(c: Case, o: dict) -> Answer:
    a = Answer()
    runs = c.misread(o["size"], o["runs"])
    after = [c.reader(o)(e) for e in runs]
    k, why = c.kept(after, o)
    a.test("noise", k, f"keeps {max(0, k or 0):.0%} of its {c.word(o)} on altered prices", reason=why, low=q(after, 5), high=q(after, 95), above=float(np.mean(np.array(after) < c.reader(o)(c.base.equity))))
    a.charts["noise"], a.detail["noise"] = V.stress(runs, c.base.equity, c.dates, c.cap)
    a.tables["noise_runs"] = [{"run": i + 1, "value": x} for i, x in enumerate(after)]
    a.detail["noise"]["level"] = c.reader(o)(c.base.equity)
    return a


def _redrawn(c: Case, o: dict) -> Answer:
    a, rng = Answer(), c.rng(2)

    def pasts():
        for i in range(o["runs"]):
            wild = o["spells"] == "new" or o["spells"] == "both" and i % 2
            yield c.world(edge.clustered(c.prep.sig_bars, rng) if wild else edge.redrawn(c.prep.sig_bars, rng, o["length"]))

    made = V.cores(lambda world: simulate(c.spec, world, c.settings).equity, pasts())
    paid = float(np.mean([e[-1] > c.cap for e in made]))
    a.test("redrawn", paid, f"made money in {paid:.0%} of {len(made)} other pasts")
    a.charts["redrawn"], a.detail["redrawn"] = V.stress(made, c.base.equity, c.dates, c.cap)
    a.tables["redrawn_runs"] = [{"run": i + 1, "value": float(e[-1] / c.cap - 1)} for i, e in enumerate(made)]
    return a


def _sensitivity(c: Case, o: dict) -> Answer:
    a, moving, read = Answer(), c.moving(), c.reader(o)
    cells, curves, skills, _ = c.grid(c.prof["cells"])
    if len(cells) > 1:
        share = float(np.mean([read(eq) > 0 for _, eq in curves]))
        a.test("parameters", share, f"{share:.0%} of {len(curves)} settings {'have skill' if c.word(o) == 'skill' else 'come out above zero'}")
        a.tables["parameters"] = [{**p, "sharpe": V._sharpe(eq), "skill": edge.sharpe(skills[:, i]), "total_return": float(eq[-1] / c.cap - 1)} for i, (p, eq) in enumerate(curves)]
    else:
        a.test("parameters", None, reason=NO_RANGE)
    if not moving:
        a.test("nudge", None, reason="there is no number to move")
        return a
    score, rng = lambda p: read(simulate(c.spec, c.prep, c.settings, params=p).equity), c.rng(3)
    at = [{k: c.whole(k, d.value * (1 + rng.uniform(-o["nudge"], o["nudge"]))) if rng.random() < 0.5 else float(d.value) for k, d in moving.items()} for _ in range(o["runs"])]
    nudged = V.cores(score, at)
    k, why = c.kept(nudged, o)
    a.test("nudge", k, f"keeps {max(0, k or 0):.0%} with settings moved up to {o['nudge']:.0%}", reason=why)
    a.tables["nudge"] = [{"run": i + 1, "value": x, **p} for i, (x, p) in enumerate(zip(nudged, at, strict=True))]
    moves = [round(m, 4) for m in np.linspace(-o["reach"], o["reach"], 2 * o["steps"] + 1)]
    names = list(moving)
    steps = [(k, mv, c.whole(k, moving[k].value * (1 + mv))) for k in names[: o["most"]] for mv in moves]
    a.tables["sensitivity"] = [{"parameter": k, "move": mv, "value": v, "result": x} for (k, mv, v), x in zip(steps, V.cores(lambda t: score({t[0]: t[2]}), steps), strict=True)]
    if len(names) > 1:
        x, y = (o[w] if o[w] in names else names[i] for i, w in enumerate(("x", "y")))
        y = y if y != x else next(n for n in names if n != x)
        pairs = [(mx, my) for my in moves for mx in moves]
        got = V.cores(lambda m: score({x: c.whole(x, moving[x].value * (1 + m[0])), y: c.whole(y, moving[y].value * (1 + m[1]))}), pairs)
        a.tables["pair"] = [{x: c.whole(x, moving[x].value * (1 + mx)), y: c.whole(y, moving[y].value * (1 + my)), "x_move": mx, "y_move": my, "result": v} for (mx, my), v in zip(pairs, got, strict=True)]
        a.detail["pair"] = {"x": x, "y": y, "names": names}
    return a


def _execution(c: Case, o: dict) -> Answer:
    a, read, word = Answer(), c.reader(o), c.word(o)
    lates = sorted({1, 2, 3, 5, o["late"]})
    late = dict(zip(lates, V.cores(lambda n: read(c.changed(late=n)), lates), strict=True))
    k, why = c.kept([late[1]], o)
    a.test("delay", k, f"keeps {max(0, k or 0):.0%} one bar late", reason=why)
    ladder = [m for m in (0, 1, 1.5, 2, 3, 5, 8, 16, 32, 64) if m <= max(o["costs"], 2)]
    rows = [{"multiple": m, "total_return": float(e[-1] / c.cap - 1), "sharpe": V._sharpe(e), "skill": c.skill_of(e), "result": read(e)} for m, e in zip(ladder, V.cores(c.at_cost, ladder), strict=True)]
    gone = next((i for i, x in enumerate(rows) if x["result"] <= 0), None)
    even = None if gone is None else 0.0 if gone == 0 else rows[gone - 1]["multiple"] + (rows[gone]["multiple"] - rows[gone - 1]["multiple"]) * rows[gone - 1]["result"] / (rows[gone - 1]["result"] - rows[gone]["result"])
    even = None if even is None else round(even, 1)
    a.tables["cost_sweep"] = [{**x, "break_even": even} for x in rows]
    paid = float(c.base.trades[:, engine.T_COSTS].sum() / c.base.equity.mean() / c.years)
    a.test("costs", ladder[-1] if even is None else even, f"still ahead at {ladder[-1]:g} times the costs" if even is None else f"the {word} is gone at {even:g} times the costs")
    a.detail["costs"] = {"a_year": paid, "break_even": even, "tested_to": ladder[-1]}
    level = max(abs(read(c.base.equity)), 1 / math.sqrt(c.years))
    draws = {s: steady(lambda i, s=s: read(c.changed(missed=s, seed=i + 1)), o["least"], o["most"], 0.05 * level) for s in sorted({0.1, 0.25, 0.5, o["missed"]})}
    other = c.settings.model_copy(update={"fill": "same_close" if c.settings.fill == "next_open" else "next_open"})
    capped = c.settings.model_copy(update={"costs": c.settings.costs.model_copy(update={"volume_cap": o["volume"]})})
    swapped, thin = (read(simulate(c.spec, c.prep, s, sig=c.sig).equity) for s in (other, capped))
    turned = "filled at the close" if other.fill == "same_close" else "filled at the next open"
    middle = {s: float(np.nanmedian(x)) for s, x in draws.items()}
    worst = min(((middle[o["missed"]], f"{o['missed']:.0%} of entries missed"), (swapped, turned), (thin, f"orders held to {o['volume']:.1%} of the day's volume")))
    k, why = c.kept([worst[0]], o)
    a.test("fills", k, f"keeps {max(0, k or 0):.0%} at worst, {worst[1]}", reason=why)
    row = lambda case, v, x=None: {"case": case, "result": v, "low": None if x is None else q(x, 5), "high": None if x is None else q(x, 95), "runs": 1 if x is None else len(x)}
    a.tables["execution"] = [row("As tested", read(c.base.equity)), *(row(f"{n} bar{'s' if n > 1 else ''} late", v) for n, v in late.items()), *(row(f"{s:.0%} of entries missed", middle[s], x) for s, x in draws.items()), row(turned.capitalize(), swapped), row(f"At most {o['volume']:.1%} of the volume", thin)]
    return a


def _trades(c: Case, o: dict) -> Answer:
    a, pnl, cost = Answer(), c.closed[:, engine.T_PNL], c.closed[:, engine.T_COSTS]
    if len(c.closed) < 10:
        for key in ("exits", "skip_trades"):
            a.test(key, None, reason=f"{len(c.closed)} closed trades; needs 10")
    else:
        was, runs = V.moved_exits(c.closed, c.panel.close, min(o["runs"], 20_000), c.seed, o["reach"])
        k = float(np.median(runs) / was) if was > 0 else None
        a.test("exits", k, f"the average trade keeps {max(0, k or 0):.0%} with exits moved", reason="the average trade loses")
        a.tables["exits"] = [{"run": i + 1, "average_trade": float(x)} for i, x in enumerate(runs[:2000])]
        a.detail["exits"] = {"was": was, "paid": float((runs > 0).mean())}
        ways = (("shuffle", "Order changed"), ("resample", "Drawn again"), ("skip", f"{o['skip']:.0%} skipped"))
        mc = {m: V.trade_mc(pnl, cost, c.cap, m, o["runs"], c.seed, c.years, o["skip"]) for m in ("shuffle", "resample", "skip", "slip")}
        a.tables["mc_trades"] = [{"method": label, "confidence": s, "max_drawdown": q(mc[m]["dd"], s), "final_return": q(mc[m]["ret"], 100 - s)} for m, label in ways for s in (80, 90, 95, 99)]
        a.tables["mc_runs"] = [{"method": label, "worst_fall": -float(d), "return": float(r)} for m, label in ways for d, r in zip(mc[m]["dd"][:400], mc[m]["ret"][:400], strict=True)]
        low = min((q(mc["skip"]["sharpe"], 5), f"{o['skip']:.0%} of trades skipped"), (q(mc["slip"]["sharpe"], 5), "extra slippage"))
        a.test("skip_trades", low[0], f"Sharpe {low[0]:.2f} near worst, {low[1]}")
        a.detail["fewer_wins"] = w = V.fewer_wins(pnl, c.cap, c.seed, step=o["fewer"])
        a.tables["fewer_wins"] = w["rows"] if w else []
    read = c.reader(o)
    stops = V.moved_stops(c.spec, c.prep, c.settings, c.sig, o["stop_runs"], c.seed, o["reach"])
    if stops:
        after = [read(r.equity) for r in stops]
        k, why = c.kept(after, o)
        a.test("stops", k, f"keeps {max(0, k or 0):.0%} with stops and targets moved", reason=why, low=q(after, 5), high=q(after, 95))
        a.tables["stops"] = [{"run": i + 1, "value": x} for i, x in enumerate(after)]
    else:
        a.test("stops", None, reason="it has no stop, target or time limit")
    return a


def _regimes(c: Case, o: dict) -> Answer:
    a, lab = Answer(), c.states(o)
    if o["rule"].strip():
        on = C.market_on(Strategy(entry_long="close > 0", market_filter=o["rule"]), c.prep.sig_bars, c.dates, {})
        lab = np.where(on.mean(1) > 0.5, "Rule true", "Rule false").astype(object)
    if lab is None:
        a.test("regimes", None, reason="needs a benchmark")
        return a
    rows, years = V.regime_tables(c.daily, lab, c.dates)
    for r in rows:
        r["skill"] = edge.sharpe(c.skill[lab[1:] == r["regime"]]) if r["judged"] else None
    a.tables["regimes"], a.tables["years"] = rows, years
    judged = [r for r in rows if r["judged"]]
    if judged:
        worst = min(judged, key=lambda r: r["skill"])
        a.test("regimes", worst["skill"], f"skill {worst['skill']:.2f} at its weakest, {worst['regime']}")
    else:
        a.test("regimes", None, reason="no state lasts 60 days")
    return a


def _shocks(c: Case, o: dict) -> Answer:
    rows, lines = V.shocks(c, c.made.get("kept_shocks"))
    return Answer(tables={"shocks": rows}, charts={"shock_lines": lines})


def _starts(c: Case, o: dict) -> Answer:
    return Answer(tables={"shifted": V.shifted_starts(c.spec, c.prep, c.settings, tuple(range(0, o["months"] * o["steps"] + 1, o["months"])))})


def _names(c: Case, o: dict) -> Answer:
    """Random halves of the names, the next names by size, and the reader's own markets."""
    a, ns, read = Answer(), len(c.panel.symbols), c.reader({"reads": "skill"})
    if ns < 10:
        a.test("unseen", None, reason=f"{ns} names; needs 10")
    else:
        rng, masks = c.rng(4), []
        for _ in range(o["splits"]):
            order = rng.permutation(ns)
            for part in (order[: ns // 2], order[ns // 2:]):
                masks.append(np.isin(np.arange(ns), part))
        got = V.cores(lambda m: simulate(c.spec, c.prep, c.settings, sig=c.sig, mask=m).equity, masks)
        rows = [{"split": i // 2 + 1, "half": "AB"[i % 2], "names": int(m.sum()), "result": read(eq), "total_return": float(eq[-1] / c.cap - 1)} for i, (m, eq) in enumerate(zip(masks, got, strict=True))]
        a.tables["unseen"] = rows
        weak, strong = (float(np.median([f(rows[2 * i]["result"], rows[2 * i + 1]["result"]) for i in range(o["splits"])])) for f in (min, max))
        a.test("unseen", weak / strong if strong > 0 else 0.0, f"{strong:.2f} on one half of the names, {weak:.2f} on the other")
    a.detail["related"] = rel = V.related(c.spec, c.settings) if c.own_world else {"status": "skipped", "reason": ""}
    a.tables["related"] = [rel] if rel["status"] == "ok" else []
    mine = c.made.get("kept_markets")
    if c.own_world and mine:
        a.tables["other_markets"] = tryout.markets(c.spec, c.settings, mine)["rows"][1:]
    return a


# 4. Can this test be trusted -----------------------------------------------------------------------------------------

def _data(c: Case, o: dict) -> Answer:
    a = Answer()
    faults = V.data_checks(c.panel, c.traded, o["stuck"], o["jump"], o["holes"], o["lean"])
    wrong = [r for r in faults if not r["ok"]]
    a.test("data", len(wrong), f"{wrong[0]['check'].lower()}, {wrong[0]['names']} of {len(c.traded)} names" if wrong else f"no fault in {len(c.traded)} names")
    a.tables["data"] = faults
    if not c.own_world:
        return a
    live = np.isfinite(c.panel.close)
    ended = int((live.any(0) & ~live[-5:].any(0)).sum())
    expected = DEATHS * float(live.sum()) / 252
    if len(c.panel.symbols) < 5 or expected < 1:
        a.test("survivors", None, reason="too few names or years for any to have died")
    else:
        a.test("survivors", 1.0 if ended else math.exp(-expected), f"{ended} names stopped trading" if ended else f"every name survived; about {expected:.0f} should not have")
    a.detail["survivors"] = {"ended": ended, "expected": expected}
    return a


def _trust(c: Case, o: dict) -> Answer:
    a = Answer()
    if "assert_invariant" in c.spec.code:  # B-39
        found: dict = {}
        _simulate_python(c.spec, c.prep, c.settings, output=found)
        broken = found.get("invariants")
        a.test("invariants", broken["count"] if broken else 0, f"{broken['count']} of your rules broken, first on {broken['rows'][0]['date']} at line {broken['rows'][0]['line']}: {broken['rows'][0]['text']}" if broken else "every rule you set held")
        if broken:
            a.tables["invariants"] = broken["rows"]
    look = V.lookahead(c.spec, c.prep, c.settings, c.sig, c.base, c.seed, o["cuts"])
    bad = sum(not r["ok"] for r in look)
    a.test("lookahead", bad, f"it reads the future: {bad} of {len(look)} runs changed when later prices were hidden" if bad else f"decides the same in {len(look)} runs with later prices hidden")
    a.tables["sanity"] = look
    a.test("sample", len(c.closed), f"{len(c.closed):,} closed trades in {c.years:.0f} years")
    if len(c.closed) >= 2:
        pnl = c.closed[:, engine.T_PNL]
        rest = float((pnl.sum() - pnl.max()) / c.cap)
        a.test("one_trade", rest, f"returns {rest:.0%} without its best trade")
    said = len(c.spec.hypothesis.strip()) >= 20
    a.test("reason", 1 if said else 0, "the reason it should work is written down" if said else "no reason is written in Build")
    return a


# What breaks it, and what to expect ----------------------------------------------------------------------------------

def _breaking(c: Case, o: dict) -> Answer:
    a, read = Answer(), c.reader(o)
    level = read(c.base.equity)
    if level <= (1 / math.sqrt(c.years) if o["reads"] in ("skill", "sharpe") else 0):
        a.tables["breaking"] = []
        return a
    gone = lambda v: v < (1 - o["share"]) * level
    first = lambda at, value: next((x for x in at if gone(value(x))), None)
    point = lambda what, at, most: {"what": what, "at": at, "tested_to": most}
    rows = []
    n = first((1, 2, 3, 5, 10, 20), lambda n: read(c.changed(late=n)))
    rows.append(point("Entering late", n and f"{n} bar{'s' if n > 1 else ''}", "20 bars"))
    n = first((1.5, 2, 3, 5, 8, 16, 32), lambda m: read(c.at_cost(m)))
    rows.append(point("Costs", n and f"{n:g} times", "32 times"))
    n = first((0.1, 0.25, 0.5, 0.75), lambda s: float(np.nanmedian(V.cores(lambda i: read(c.changed(missed=s, seed=i + 1)), range(12)))))
    rows.append(point("Entries missed", n and f"{n:.0%}", "75%"))
    n = first((0.25, 0.5, 1.0, 2.0), lambda z: float(np.nanmedian([read(e) for e in c.misread(z, 12)])))
    rows.append(point("Prices altered", n and f"{n:g} times daily volatility", "2 times daily volatility"))
    for k, d in list(c.moving().items())[:6]:
        at = [(mv, c.whole(k, d.value * (1 + mv))) for mv in (-0.1, 0.1, -0.2, 0.2, -0.3, 0.3, -0.5, 0.5)]
        got = dict(zip(at, V.cores(lambda t, k=k: read(simulate(c.spec, c.prep, c.settings, params={k: t[1]}).equity), at), strict=True))
        hit = next((t for t in at if gone(got[t])), None)
        rows.append(point(k, hit and f"{hit[0]:+.0%} ({hit[1]:g})", "50% either way"))
    a.tables["breaking"] = rows
    return a


def _expect(c: Case, o: dict) -> Answer:
    from .live import band  # Live draws the same line from the same seed

    a = Answer()
    luck = c.made.get("luck") or {}
    a.detail["expect"] = {"tested": c.sharpe, "skill": c.skill_sharpe, "after_tries": luck.get("sharpe_after_haircut"), "typical_loss": o["loss"]}
    if len(c.daily) > 60:
        days = sorted({21, 63, 126, 252, 21 * o["months"]})
        lo, mid, hi = band(c.daily, max(days), c.seed, sure=o["sure"])
        a.detail["alarm"] = [{"day": d, "low": float(lo[d - 1]), "middle": float(mid[d - 1]), "high": float(hi[d - 1])} for d in days]
        a.charts["expected"] = [{"day": d, "low": float(lo[d - 1]), "middle": float(mid[d - 1]), "high": float(hi[d - 1])} for d in range(1, max(days) + 1, max(1, max(days) // 120))]
        a.tables["alarm"] = a.detail["alarm"]
    return a


CHECKS: dict[str, Check] = {c.key: c for c in (
    Check("edge", ("skill",), (Opt("against", "Market", "names", kind="choice", choices=(("names", "The same names"), ("benchmark", "The benchmark"))), Opt("lags", "Days that move together", 0, 0, 60, 1, unit="days")), _edge, "Skill"),
    Check("random", ("vs_random",), (RUNS("random", 20_000), Opt("match", "Match", "time", kind="choice", choices=(("time", "Holding time"), ("state", "Holding time and market state")))), _random, "Random entries"),
    Check("shuffled", ("mcpt", "search"), (RUNS("mcpt"), RUNS("search", 1000, "Runs of the whole search", "search"), Opt("how", "Shuffle", "days", kind="choice", choices=(("days", "Single days"), ("blocks", "Runs of days"))), Opt("length", "Run length", 5, 2, 60, 1, unit="days", needs=("how", "blocks"))), _shuffled, "Shuffled prices"),
    Check("luck", ("dsr", "spa"), (Opt("count", "Count", "different", kind="choice", choices=(("different", "Tries that differ"), ("all", "Every try"), ("own", "My number"))), Opt("tries", "Tries", 100, 1, 1_000_000, 1, needs=("count", "own")), RUNS(500, 5000, "Runs for the best setting")), _luck, "Luck"),
    Check("walk", ("walk_forward",), (Opt("windows", "Windows", "windows", 2, 20, 1), Opt("length", "Earlier part, times a window", 1, 1, 8, 1), *WALK), _walk, "Walk-forward"),
    Check("matrix", (), (Opt("fewest", "Fewest windows", 3, 2, 20, 1), Opt("most", "Most windows", 8, 3, 24, 1), Opt("longest", "Longest earlier part", 5, 1, 8, 1), Opt("need", "Skill it must keep", 0.5, 0, 1, 0.05, "share"), *WALK), _matrix, "Walk-forward matrix"),
    Check("splits", ("splits",), (RUNS("splits", 20_000), Opt("share", "Held back", 0.3, 0.1, 0.7, 0.05, "share"), Opt("blocks", "Blocks", 20, 8, 60, 1), Opt("purge", "Gap", 5, 0, 60, 1, unit="days")), _splits, "Unseen parts"),
    Check("cpcv", (), (Opt("groups", "Groups", 6, 4, 12, 1), Opt("test", "Held back at a time", 2, 1, 5, 1), Opt("purge", "Gap", 5, 0, 60, 1, unit="days")), _cpcv, "Cross-validation"),
    Check("pbo", (), (Opt("parts", "Parts", 8, 4, 14, 2),), _pbo, "Overfitting"),
    Check("hangs", (), (Opt("days", "Best days left out", 5, 1, 50, 1), Opt("others", "Best years and names left out", 1, 1, 5, 1), Opt("cut", "Earlier part", 0.5, 0.2, 0.8, 0.05, "share")), _hangs, "Concentration"),
    Check("power", (), (Opt("sharpe", "True Sharpe", 0.5, 0.1, 3, 0.05), Opt("wrong", "Wrong this often", 0.05, 0.005, 0.2, 0.005, "share")), _power, "Power"),
    Check("altered", ("noise",), (Opt("size", "Change, of daily volatility", 0.25, 0.05, 3, 0.05, "share"), RUNS("noise"), *READ), _altered, "Altered prices"),
    Check("redrawn", ("redrawn",), (RUNS("redrawn"), Opt("length", "Run length", 60, 5, 252, 1, unit="days"), Opt("spells", "Calm and wild spells", "both", kind="choice", choices=(("kept", "As they came"), ("new", "In a new order"), ("both", "Half and half")))), _redrawn, "Other pasts"),
    Check("sensitivity", ("parameters", "nudge"), (Opt("reach", "Reach", 0.3, 0.05, 1, 0.05, "share"), Opt("steps", "Steps each way", 3, 1, 8, 1), Opt("nudge", "Nudged up to", 0.2, 0.05, 1, 0.05, "share"), RUNS("nudge"), Opt("most", "Settings shown", 6, 1, 20, 1), Opt("x", "Map, across", "", kind="param"), Opt("y", "Map, up", "", kind="param"), *READ), _sensitivity, "Settings"),
    Check("execution", ("delay", "costs", "fills"), (Opt("costs", "Costs up to", 8, 2, 64, 1, unit="×"), Opt("late", "Bars late", 10, 1, 60, 1), Opt("missed", "Entries missed", 0.25, 0.05, 0.9, 0.05, "share"), Opt("volume", "Most of a day's volume", 0.01, 0.0005, 0.2, 0.0005, "share"), Opt("least", "Fewest repeats", "fills", 5, 200, 1), Opt("most", "Most repeats", "steady", 5, 500, 1), *READ), _execution, "Costs and fills"),
    Check("trades", ("exits", "skip_trades", "stops"), (Opt("runs", "Runs", 1000, 100, 20_000, 100), Opt("reach", "Exits and stops moved up to", 0.3, 0.05, 1, 0.05, "share"), Opt("skip", "Trades skipped", 0.1, 0.01, 0.8, 0.01, "share"), Opt("fewer", "Points fewer wins, each step", 0.05, 0.01, 0.2, 0.01, "share"), Opt("stop_runs", "Runs for stops", "stops", 5, 500, 1), *READ), _trades, "Trades"),
    Check("regimes", ("regimes",), (Opt("trend", "Trend over", 200, 10, 400, 5, unit="days"), Opt("vol", "Volatility over", 20, 5, 120, 1, unit="days"), Opt("cut", "Calm below its own", 0.5, 0.1, 0.9, 0.05, "share"), Opt("rule", "Or a rule of my own", "", kind="text")), _regimes, "Market states"),
    Check("shocks", (), (), _shocks, "Shocks"),
    Check("starts", (), (Opt("months", "Later by", 3, 1, 12, 1, unit="months"), Opt("steps", "Steps", 4, 1, 12, 1)), _starts, "Later starts"),
    Check("names", ("unseen",), (Opt("splits", "Ways to halve the names", "halves", 1, 100, 1),), _names, "Other names"),
    Check("data", ("data", "survivors"), (Opt("stuck", "Price stuck for", 5, 2, 30, 1, unit="days"), Opt("jump", "A jump above", 0.5, 0.1, 2, 0.05, "share"), Opt("holes", "Days missing above", 0.02, 0.005, 0.2, 0.005, "share"), Opt("lean", "Opens lean by", 6, 2, 12, 0.5, unit="errors")), _data, "Price data"),
    Check("trust", ("invariants", "lookahead", "sample", "one_trade", "reason"), (Opt("cuts", "Dates cut at", 5, 1, 50, 1),), _trust, "Trust"),
    Check("breaking", (), (Opt("share", "Broken when it loses", 0.5, 0.1, 1, 0.05, "share"), *READ), _breaking, "Breaking points"),
    Check("expect", (), (Opt("months", "Months ahead", 12, 1, 60, 1), Opt("sure", "Range holds", 0.9, 0.5, 0.99, 0.01, "share"), Opt("loss", "Usual loss, test to live", 0.73, 0, 1, 0.01, "share")), _expect, "Expected live"),
)}


def options(key: str, given: dict | None, prof: dict) -> dict:
    return {o.key: o.read((given or {}).get(o.key), prof) for o in CHECKS[key].opts}


def described(profile: str) -> dict[str, list[dict]]:
    prof = V.PROFILES.get(profile, V.PROFILES["quick"])
    return {k: [o.shown(prof) for o in c.opts] for k, c in CHECKS.items() if c.opts}


def answer(case: Case, key: str, given: dict | None, rules: dict) -> Answer:
    """One check with the given settings, its tests graded by the reader's bars."""
    began = time.perf_counter()
    a = CHECKS[key].run(case, options(key, given, case.prof))
    a.took = round(time.perf_counter() - began, 2)
    a.tests = [verdict.answer(t.pop("key"), t.pop("value"), t.pop("finding"), t.pop("reason"), rules, **t) for t in a.tests]
    if key == "luck":
        case.made["luck"] = a.detail["luck"]
    if key == "shuffled":
        case.made["shuffled"] = [r["sharpe"] for r in a.tables["mcpt"]]
    return a


def ask(spec: Strategy, settings: Settings, key: str, given: dict, sid: str | None, profile: str) -> dict:
    """One check of a finished validation with the settings on its card."""
    case = tryout.tested(spec, settings, sid, profile)
    case.made["kept_shocks"], case.made["kept_markets"] = tryout.own("shocks"), tryout.own("markets")
    need = {"expect": "luck", "power": "shuffled"}.get(key)  # these two read what another check found
    if need and need not in case.made:
        answer(case, need, None, verdict.policy())
    a = answer(case, key, given, verdict.policy())
    return {"tests": a.tests, "tables": a.tables, "charts": a.charts, "detail": a.detail, "options": options(key, given, case.prof), "took": a.took}


def wanted(tests: Iterable[str]) -> list[str]:
    """The checks that grade any of these tests."""
    want = set(tests)
    return [k for k, c in CHECKS.items() if want & set(c.tests)]
