"""What a sweep can score, limit and mix: every statistic of one setting's curve and trades, and the small expression language over them."""

from __future__ import annotations

import ast
import itertools
import math
import operator
import re
import statistics
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.services.shared import metrics as M

from . import paths
from .backtest import Refusal

# key: (label, group, unit, True when higher is better)
CATALOG = {
    "sharpe": ("Sharpe", "Return for risk", "num", True), "low_sharpe": ("Low end of the Sharpe", "Return for risk", "num", True), "sortino": ("Sortino", "Return for risk", "num", True), "calmar": ("Calmar", "Return for risk", "num", True),
    "ulcer_return": ("Return over Ulcer", "Return for risk", "num", True), "recovery": ("Return over worst fall", "Return for risk", "num", True), "recent_sharpe": ("Sharpe, recent years count more", "Return for risk", "num", True),
    "cagr": ("CAGR", "Return", "pct", True), "total_return": ("Total return", "Return", "pct", True), "return_on_time": ("CAGR over time invested", "Return", "pct", True),
    "excess": ("CAGR over the benchmark", "Against the benchmark", "pct", True), "alpha": ("Alpha", "Against the benchmark", "pct", True), "information": ("Information ratio", "Against the benchmark", "num", True), "beta": ("Beta", "Against the benchmark", "num", False),
    "worst_year": ("Worst year", "Steadiness", "pct", True), "middle_year": ("Middle year", "Steadiness", "pct", True), "worst_year_sharpe": ("Sharpe in the worst year", "Steadiness", "num", True), "worst_fifth": ("Sharpe in the worst fifth", "Steadiness", "num", True),
    "good_months": ("Months in profit", "Steadiness", "pct", True), "straightness": ("Straightness of the equity line", "Steadiness", "num", True), "sharpe_without_best": ("Sharpe without the best days", "Steadiness", "num", True),
    "max_drawdown": ("Max drawdown", "Risk", "pct", True), "tail_loss": ("Average of the worst 5% of days", "Risk", "pct", True), "annual_vol": ("Volatility", "Risk", "pct", False), "ulcer": ("Ulcer index", "Risk", "num", False), "under_water": ("Time below the last high", "Risk", "pct", False), "exposure": ("Average exposure", "Risk", "pct", False),
    "profit_factor": ("Profit factor", "Trades", "num", True), "cautious_factor": ("Profit factor, pessimistic", "Trades", "num", True), "quality": ("System quality number", "Trades", "num", True), "expectancy": ("Average trade", "Trades", "pct", True), "names_up": ("Names in profit", "Trades", "pct", True), "win_rate": ("Win rate", "Trades", "pct", True),
    "trades": ("Trades", "Trades", "int", True), "trades_a_year": ("Trades a year", "Trades", "num", False), "losing_streak": ("Losing trades in a row", "Trades", "int", False), "holding": ("Sessions held", "Trades", "num", False),
    "folds": ("Middle Sharpe over five folds", "Steadiness", "num", True), "adds": ("Sharpe added to what is held", "Against the benchmark", "num", True),
    "pass_chance": ("Chance of passing the account rules", "Rules", "pct", True),
}
NAMES = tuple(CATALOG)
OBJECTIVES = {**{k: v[0] for k, v in CATALOG.items() if v[3] and k != "trades"}, "mix": "Mix", "custom": "Formula", "python": "objective.py"}
BASIC = ("sharpe", "cagr", "max_drawdown", "profit_factor", "total_return", "win_rate", "trades")
MORE = tuple(k for k in NAMES if k not in BASIC and k not in ("pass_chance", "adds"))

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
        ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}


def arith(expr: str, names: dict[str, float | None]) -> float | bool | None:
    """Arithmetic and comparisons over named numbers; nothing else parses. None when a name has no value."""
    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in names:
                raise ValueError(f"unknown name '{n.id}'")
            return names[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "abs" and len(n.args) == 1:
            v = go(n.args[0])
            return None if v is None else abs(v)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            v = go(n.operand)
            return None if v is None else _OPS[type(n.op)](v)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = go(n.left), go(n.right)
            if a is None or b is None or (isinstance(n.op, ast.Div) and b == 0):
                return None
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in _OPS:
            a, b = go(n.left), go(n.comparators[0])
            return None if a is None or b is None else _OPS[type(n.ops[0])](a, b)
        raise ValueError("only numbers, names, + - * / **, abs() and one comparison")
    return go(ast.parse(expr.strip(), mode="eval"))


def check_expr(expr: str, names) -> None:
    try:
        arith(expr, dict.fromkeys(names, 1.0))
    except (SyntaxError, ValueError) as e:
        raise Refusal(f"Cannot read '{expr}': {e}", [f"names allowed: {', '.join(names)}"]) from e


def split(rules: str) -> list[str]:
    """One rule per line or comma, or joined by `and`."""
    return [r.strip() for r in re.split(r"[,;\n]|\band\b", rules) if r.strip()]


@dataclass
class Frame:
    """The searched part of a period: where each year and fifth starts, and the benchmark over it."""
    dates: pd.DatetimeIndex
    start: int  # first bar counted; earlier ones only warm the longest look-back up
    cut: int  # first unseen bar
    benchmark: np.ndarray | None = None
    half_life: float = 3.0  # years, for recent_sharpe
    rules: tuple[float, float, float, int] | None = None  # target, daily loss, total loss, days
    book: np.ndarray | None = None  # daily returns of the strategies already held, over the whole run
    years: list[slice] = field(init=False)
    months: np.ndarray = field(init=False)
    market: np.ndarray | None = field(init=False)
    weight: np.ndarray = field(init=False)

    def __post_init__(self):
        d = self.dates[self.start:self.cut]
        year = d.year.to_numpy()[1:]
        self.years = [slice(int(a[0]), int(a[-1]) + 1) for y in np.unique(year) if len(a := np.flatnonzero(year == y)) >= 60]
        month = (d.year * 12 + d.month).to_numpy()
        self.months = np.flatnonzero(np.append(month[1:] != month[:-1], True))
        self.market = None
        if self.benchmark is not None:
            b = pd.Series(self.benchmark[self.start:self.cut]).ffill().bfill().to_numpy(float)
            self.market = b[1:] / b[:-1] - 1 if np.isfinite(b).all() else None
        self.weight = 0.5 ** (np.arange(len(d) - 1)[::-1] / (M.ANN * max(self.half_life, 0.1)))


def _ratio(r: np.ndarray) -> float | None:
    if (n := len(r)) < 3:
        return None
    mean = float(r.sum()) / n
    sd = math.sqrt(max(float(r @ r) - n * mean * mean, 0.0) / (n - 1))
    return mean / sd * math.sqrt(M.ANN) if sd > 1e-9 else None


def _ratios(r: np.ndarray, parts: list[tuple[int, int]]) -> list[float]:
    """`_ratio` of many stretches of one series, from running sums; 0 where it has none."""
    one, two = np.concatenate([[0.0], np.cumsum(r)]).tolist(), np.concatenate([[0.0], np.cumsum(r * r)]).tolist()
    out = []
    for a, b in parts:
        n = b - a
        mean = (one[b] - one[a]) / n if n > 2 else 0.0
        sd = math.sqrt(max(two[b] - two[a] - n * mean * mean, 0.0) / (n - 1)) if n > 2 else 0.0
        out.append(mean / sd * math.sqrt(M.ANN) if sd > 1e-7 else 0.0)
    return out


def _fifths(n: int) -> list[tuple[int, int]]:
    size, extra = divmod(n, 5)
    ends = [0, *np.cumsum([size + (i < extra) for i in range(5)]).tolist()]
    return list(itertools.pairwise(ends))


def measure(eq: np.ndarray, pnl: np.ndarray, frame: Frame | None = None, ret: np.ndarray | None = None, bars: np.ndarray | None = None, exposure: np.ndarray | None = None, name: np.ndarray | None = None) -> dict:
    """The sweep's statistics for one curve, by the same definitions as a full run but without its calendar tables. `frame` adds the ones that need dates."""
    out: dict = dict.fromkeys(NAMES)
    out["trades"] = len(pnl)
    if len(eq) < 3 or not np.isfinite(eq).all() or (eq <= 0).any():
        return out
    r = eq[1:] / eq[:-1] - 1
    dd = eq / np.maximum.accumulate(eq) - 1
    sd, down = r.std(ddof=1), math.sqrt(float(np.mean(np.minimum(r, 0) ** 2)))
    cagr, fall, ulcer = float((eq[-1] / eq[0]) ** (M.ANN / len(r)) - 1), float(dd.min()), math.sqrt(float(np.mean(dd**2)))
    wins, losses = pnl[pnl > 0], -pnl[pnl < 0]
    out.update(sharpe=float(r.mean() / sd * math.sqrt(M.ANN)) if sd > 1e-12 else None, cagr=cagr, max_drawdown=fall, sortino=float(r.mean() * M.ANN / (down * math.sqrt(M.ANN))) if down > 1e-12 else None,
               total_return=float(eq[-1] / eq[0] - 1), profit_factor=float(wins.sum() / losses.sum()) if losses.sum() > 0 else None, ulcer=ulcer, ulcer_return=cagr / ulcer if ulcer > 1e-12 else None, win_rate=float((pnl > 0).mean()) if len(pnl) else None,
               calmar=cagr / abs(fall) if fall < -1e-12 else None, annual_vol=float(sd * math.sqrt(M.ANN)))
    if frame is None:
        return out
    years, ordered = len(r) / M.ANN, np.sort(r)
    if sd > 1e-12:
        z, s = (r - r.mean()) / sd, r.mean() / sd
        z2 = z * z
        error = math.sqrt(max(1 - float(z2 @ z) / len(z) * s + (float(z2 @ z2) / len(z) - 1) / 4 * s * s, 1e-6) / max(1, len(r) - 1))
        out["low_sharpe"] = float((s - 1.645 * error) * math.sqrt(M.ANN))
        w = frame.weight / frame.weight.sum()
        mean = float((w * r).sum())
        spread = math.sqrt(max(float((w * (r - mean) ** 2).sum()), 0))
        out["recent_sharpe"] = mean / spread * math.sqrt(M.ANN) if spread > 1e-12 else None
        out["sharpe_without_best"] = _ratio(ordered[: -max(1, len(r) // 100)])
        line = np.log(eq)
        x, y = np.arange(len(line)) - (len(line) - 1) / 2, line - line.mean()
        fit = float(x @ y) / math.sqrt(float(x @ x) * float(y @ y)) if float(y @ y) > 1e-20 else 0.0
        out["straightness"] = math.copysign(fit * fit, fit)
    out["recovery"] = float(out["total_return"] / abs(fall)) if fall < -1e-12 else None
    out["tail_loss"] = float(ordered[: max(1, len(r) // 20)].mean())
    out["under_water"] = float((dd < -1e-9).mean())
    by_year = [r[s] for s in frame.years]
    if by_year:
        grown = [float(np.prod(1 + y) - 1) for y in by_year]
        out["worst_year"], out["middle_year"] = min(grown), float(statistics.median(grown))
        out["worst_year_sharpe"] = min(_ratios(r, [(s.start, min(s.stop, len(r))) for s in frame.years]))
    if len(r) >= 300:  # the first week of a fold still holds trades chosen in the last one, so it is left out
        out["folds"] = float(statistics.median(_ratios(r, [(a + 5, b) for a, b in _fifths(len(r))])))
    if frame.book is not None:
        held = frame.book[frame.start:frame.cut][1:]
        if len(held) == len(r) and (now := _ratio(held)) is not None:
            out["adds"] = (_ratio(0.8 * held + 0.2 * r) or 0.0) - now
    if len(r) >= 100:
        out["worst_fifth"] = min(_ratios(r, _fifths(len(r))))
    ends = eq[frame.months]
    if len(ends) > 2:
        out["good_months"] = float((ends[1:] > ends[:-1]).mean())
    if frame.market is not None and len(frame.market) == len(r):
        b = frame.market
        gap, var = r - b, float(b.var())
        beta = float(((r - r.mean()) * (b - b.mean())).mean() / var) if var > 1e-16 else None
        out.update(excess=cagr - float(np.prod(1 + b) ** (M.ANN / len(b)) - 1), information=_ratio(gap), beta=beta, alpha=None if beta is None else float((r.mean() - beta * b.mean()) * M.ANN))
    if exposure is not None and len(exposure):
        held = float(np.mean(exposure > 1e-9))
        out["exposure"] = float(np.mean(exposure))
        out["return_on_time"] = cagr / held if held > 0.01 else None
    if len(pnl):
        out["trades_a_year"] = len(pnl) / years
        if len(wins) and len(losses):  # one standard error fewer wins and more losses (Vince's pessimistic return ratio)
            out["cautious_factor"] = float((len(wins) - math.sqrt(len(wins))) * wins.mean() / ((len(losses) + math.sqrt(len(losses))) * losses.mean()))
        lost = np.concatenate([[0], (pnl < 0).astype(int), [0]])
        edges = np.flatnonzero(np.diff(lost))
        out["losing_streak"] = int((edges[1::2] - edges[::2]).max()) if len(edges) else 0
        if ret is not None:
            out["expectancy"] = float(ret.mean())
            out["quality"] = float(ret.mean() / ret.std(ddof=1) * math.sqrt(min(len(ret), 100))) if len(ret) > 2 and ret.std(ddof=1) > 1e-12 else None
        if name is not None and len(by := np.unique(name)) > 1:
            out["names_up"] = float(np.mean([pnl[name == n].sum() > 0 for n in by]))
        if bars is not None:
            out["holding"] = float(bars.mean())
    if frame.rules:
        target, daily, total, days = frame.rules
        out["pass_chance"] = paths.rule_check(eq, frame.dates[frame.start:frame.cut], target, daily, total, days, every=21)["pass_share"]
    return out


def value(m: dict, objective: str, custom: str = "") -> float | None:
    v = arith(custom, m) if objective == "custom" else m.get(objective)
    return None if v is None or isinstance(v, bool) or not math.isfinite(v) else float(v)


def broken(limits: list[str], m: dict) -> str | None:
    """The first limit a setting breaks. A statistic without a value cannot meet a limit."""
    return next((f"breaks {rule}" for rule in limits if not arith(rule, m)), None)


def mixed(rows: list[dict], weights: dict[str, float]) -> list[float | None]:
    """Each row's average rank over the weighted statistics, 0 to 1, so one large number cannot drown the others."""
    use = {k: float(w) for k, w in weights.items() if k in CATALOG and float(w) > 0}
    if not use:
        raise Refusal("The mix has no statistic in it.", ["give at least one statistic a weight"])
    total = pd.Series(0.0, index=range(len(rows)))
    for k, w in use.items():
        column = pd.Series([r.get(k) for r in rows], dtype=float)
        total += w * column.rank(pct=True, ascending=CATALOG[k][3])
    return [None if not math.isfinite(v) else float(v) for v in total / sum(use.values())]
