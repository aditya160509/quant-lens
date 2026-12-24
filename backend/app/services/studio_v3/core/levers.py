"""Things a sweep can move besides a strategy's own parameters: stops, positions, rebalance day, entry delay, a rule switched off, the kind of average, a value of its own for shorts.

Each lever reads its present value from the strategy and writes another one into a copy. A setting of a sweep is then a plain dict of numbers, as before.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from dataclasses import dataclass

from . import compile as C
from . import engine
from .backtest import simulate as _simulate
from .spec import Settings, Strategy

STAGES = ("entry", "exit", "size")
LONG, SHORT = ("entry_long", "exit_long"), ("entry_short", "exit_short")
RULES = (*LONG, *SHORT, "score", "market_filter", "scale_in")
AVERAGES = ("sma", "ema")
DAYS = ("daily", "week_start", "month_start")


@dataclass(frozen=True)
class Lever:
    key: str
    label: str
    stage: str
    value: float
    write: Callable[[Strategy, float], Strategy]
    range: tuple[float, float, float] | None = None
    choices: tuple[str, ...] = ()  # the value is an index into these
    group: str = "Exits"


def _exit(name: str):
    return lambda s, v: s.model_copy(update={"exits": s.exits.model_copy(update={name: int(v) if name == "time_stop" else float(v)})})


def _size(name: str):
    return lambda s, v: s.model_copy(update={"sizing": s.sizing.model_copy(update={name: int(v) if name == "max_positions" else float(v)})})


def parts(rule: str) -> list[str]:
    """The conditions a rule joins with `and`, as written."""
    try:
        tree = ast.parse(rule.strip(), mode="eval").body
    except SyntaxError:
        return [rule]
    def go(n):
        return [x for v in n.values for x in go(v)] if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.And) else go(n.left) + go(n.right) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitAnd) else [ast.unparse(n)]
    return go(tree)


def _drop(role: str, part: str):
    def write(s: Strategy, v: float) -> Strategy:
        if v >= 0.5:
            return s
        rest = [p for p in parts(getattr(s, role)) if p != part]
        return s.model_copy(update={role: " & ".join(f"({p})" for p in rest), "groups": {}}) if rest else s
    return write


def _used(rule: str, name: str) -> bool:
    return bool(re.search(rf"\b{re.escape(name)}\b", rule))


def _own_short(name: str):
    def write(s: Strategy, v: float) -> Strategy:
        return s.model_copy(update={"groups": {}, "params": {**s.params, f"{name}_short": s.parameter_definitions()[name].model_copy(update={"value": float(v)})}, **{r: re.sub(rf"\b{re.escape(name)}\b", f"{name}_short", getattr(s, r)) for r in SHORT}})
    return write


def _average(s: Strategy, v: float) -> Strategy:
    kind = AVERAGES[int(v)]
    return s.model_copy(update={"groups": {}, **{r: re.sub(rf"\b({'|'.join(AVERAGES)})\(", f"{kind}(", getattr(s, r)) for r in RULES}})


def _late(s: Strategy, v: float) -> Strategy:
    """Entry rules read as they stood some sessions ago."""
    return s if v < 1 else s.model_copy(update={"groups": {}, **{r: f"delay({getattr(s, r)}, {int(v)})" for r in (LONG[0], SHORT[0]) if getattr(s, r).strip()}})


def available(spec: Strategy) -> dict[str, Lever]:
    """The levers this strategy has, by key. A key that a parameter already uses gets a trailing underscore."""
    rules, params = not spec.code.strip(), spec.parameter_definitions()
    e, z = spec.exits, spec.sizing
    out = [
        Lever("stop", "Stop", "exit", e.stop, _exit("stop"), (0, 0.2, 0.02)), Lever("target", "Target", "exit", e.target, _exit("target"), (0, 0.5, 0.05)), Lever("trail", "Trailing stop", "exit", e.trail, _exit("trail"), (0, 0.3, 0.03)),
        Lever("stop_atr", "Stop in ATRs", "exit", e.stop_atr, _exit("stop_atr"), (0, 6, 1)), Lever("time_stop", "Sessions held at most", "exit", e.time_stop, _exit("time_stop"), (0, 60, 10)), Lever("breakeven", "Move stop to entry after", "exit", e.breakeven, _exit("breakeven"), (0, 0.2, 0.05)),
        Lever("positions", "Positions at once", "size", z.max_positions, _size("max_positions"), (2, 20, 2), group="Size"),
    ]
    if z.value:
        out.append(Lever("size", "Size", "size", z.value, _size("value"), (z.value / 2, z.value * 2, z.value / 4), group="Size"))
    if rules:
        out += [Lever("entries_on", "Entries allowed", "entry", DAYS.index(spec.frequency), lambda s, v: s.model_copy(update={"frequency": DAYS[int(v)]}), choices=("Any day", "Start of the week", "Start of the month"), group="Timing"),
                Lever("entry_delay", "Entry delayed by", "entry", 0, _late, (0, 5, 1), group="Timing")]
        joined = {r: parts(getattr(spec, r)) for r in LONG[:1] + SHORT[:1] if getattr(spec, r).strip()}
        for role, conditions in joined.items():
            if len(conditions) > 1:
                side = "" if role == "entry_long" else "short_"
                out += [Lever(f"{side}rule_{i + 1}", f"{'Short: ' if side else ''}{c}", "entry", 1, _drop(role, c), choices=("Off", "On"), group="Rules") for i, c in enumerate(conditions)]
        out += [Lever(k, label, "entry", 1, lambda s, v, k=k: s if v >= 0.5 else s.model_copy(update={k: "", "groups": {r: g for r, g in s.groups.items() if r != k}}), choices=("Off", "On"), group="Rules")
                for k, label in (("market_filter", "Market rule"), ("scale_in", "Adding to winners"), ("score", "Ranking"), ("entry_short", "Short side")) if getattr(spec, k).strip() and (k != "entry_short" or spec.entry_long.strip())]
        kinds = set(re.findall(rf"\b({'|'.join(AVERAGES)})\(", " ".join(getattr(spec, r) for r in RULES)))
        if len(kinds) == 1:
            out.append(Lever("average_kind", "Average", "entry", AVERAGES.index(kinds.pop()), _average, choices=tuple(a.upper() for a in AVERAGES), group="Rules"))
        for n, p in params.items():
            if any(_used(getattr(spec, r), n) for r in LONG) and any(_used(getattr(spec, r), n) for r in SHORT):
                at = (float(p.min), float(p.max), float(p.step or (p.max - p.min) / 10)) if p.min is not None and p.max is not None and p.max > p.min else (p.value / 2, p.value * 2, max(p.value / 5, 1e-6))
                out.append(Lever(f"{n}_short", f"{n}, for shorts", "entry", p.value, _own_short(n), at, group="Rules"))
    return {lever.key + ("_" if lever.key in params else ""): lever for lever in out}


def apply(spec: Strategy, setting: dict[str, float]) -> tuple[Strategy, dict[str, float]]:
    """The strategy with the setting's levers pulled, and the setting's own parameters. A strategy with no lever in the setting comes back untouched."""
    own = spec.parameter_definitions()
    pulled = {k: v for k, v in setting.items() if k not in own}
    if not pulled:
        return spec, setting
    levers = available(spec)
    for k in sorted(pulled, key=lambda k: (k.rstrip("_") == "entry_delay", k.endswith("_short"))):  # a rule is switched off before its names change, and delayed last
        if k not in levers:
            raise ValueError(f"The strategy has no parameter {k}")
        spec = levers[k].write(spec, pulled[k])
    return spec, {k: v for k, v in setting.items() if k in own}


def written(spec: Strategy, setting: dict[str, float]) -> Strategy:
    """A setting as a strategy that can be saved."""
    out, own = apply(spec, setting)
    known = out.parameter_definitions()
    return out.model_copy(update={"params": {**out.params, **{k: known[k].model_copy(update={"value": float(v)}) for k, v in own.items()}}})


def simulate(spec: Strategy, prep, settings: Settings, *, params: dict[str, float], alter: Callable[[C.Signals], C.Signals] | None = None, **how) -> engine.Result:
    """`backtest.simulate` for one setting of a sweep. `alter` changes the signals first."""
    spec, own = apply(spec, params)
    if alter:
        how["sig"] = alter(C.signals(spec, prep.sig_bars, prep.panel.dates, own))
    return _simulate(spec, prep, settings, params=own, **how)


def stage_of(spec: Strategy, name: str, levers: dict[str, Lever]) -> str:
    """Whether a parameter decides entries, exits or size, from the rules that read it."""
    if name in levers:
        return levers[name].stage
    if spec.code.strip():
        return "exit" if re.search(r"stop|target|exit|trail|hold", name, re.IGNORECASE) else "size" if re.search(r"size|weight|risk|positions|lever", name, re.IGNORECASE) else "entry"
    return "entry" if any(_used(getattr(spec, r), name) for r in RULES if not r.startswith("exit")) else "exit"
