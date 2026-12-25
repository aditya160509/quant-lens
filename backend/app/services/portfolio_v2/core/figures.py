"""The reader's own measures: a formula over the figures of a portfolio, a holding, or many mixes at once.

A figure is worked out only when a formula names it. Every figure of returns takes a table of days by mixes, so one formula can score one portfolio, all its holdings or thousands of candidates."""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from app.services.shared.formula import BINOPS, CMPOPS, SignalError, parse

from .construction import Infeasible, Limits

DAYS = 252


@dataclass
class Lines:
    """Daily returns, a column for each thing measured, beside cash, the benchmark and the market on the same days."""

    x: np.ndarray
    cash: np.ndarray | float = 0.0
    bench: np.ndarray | None = None
    market: np.ndarray | None = None

    @cached_property
    def value(self) -> np.ndarray:
        return np.cumprod(1 + self.x, axis=0)

    @cached_property
    def under(self) -> np.ndarray:
        """How far each day is under the highest value before it, as a positive share."""
        return 1 - self.value / np.maximum(np.maximum.accumulate(self.value, axis=0), 1.0)

    @cached_property
    def over(self) -> np.ndarray:
        return self.x - (self.cash[:, None] if isinstance(self.cash, np.ndarray) else self.cash)

    @cached_property
    def yearly(self) -> np.ndarray:
        return np.maximum(self.value[-1], 0) ** (DAYS / len(self.x)) - 1

    @cached_property
    def tail(self) -> np.ndarray:
        return np.sort(self.x, axis=0)[: max(1, len(self.x) // 20)]


def _need(line: np.ndarray | None, name: str) -> np.ndarray:
    if line is None:
        raise ValueError(f"There is no {name} to measure against here")
    return line


def _beta(l: Lines) -> np.ndarray:
    m = _need(l.market, "market")
    d = m - m.mean()
    return d @ (l.x - l.x.mean(axis=0)) / max(float(d @ d), 1e-300)


def _ratio(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(b) > 1e-12, a / b, np.nan)


# name: (what it is, unit, how). Falls and losses are positive, so more of one is worse.
RETURNS: dict[str, tuple[str, str, Callable[[Lines], np.ndarray]]] = {
    "yearly": ("Return a year", "pct", lambda l: l.yearly),
    "volatility": ("Volatility a year", "pct", lambda l: l.x.std(axis=0, ddof=1) * np.sqrt(DAYS)),
    "sharpe": ("Sharpe ratio", "ratio", lambda l: _ratio(l.over.mean(axis=0), l.over.std(axis=0, ddof=1)) * np.sqrt(DAYS)),
    "sortino": ("Sortino ratio", "ratio", lambda l: _ratio(l.over.mean(axis=0), np.sqrt(np.mean(np.minimum(l.over, 0) ** 2, axis=0))) * np.sqrt(DAYS)),
    "fall": ("Worst fall", "pct", lambda l: l.under.max(axis=0)),
    "average_fall": ("Average fall", "pct", lambda l: l.under.mean(axis=0)),
    "below": ("Below the highest value now", "pct", lambda l: l.under[-1]),
    "loss": ("Loss on 1 day in 20, or more", "pct", lambda l: -l.tail[-1]),
    "short": ("Average loss on the worst 1 day in 20", "pct", lambda l: -l.tail.mean(axis=0)),
    "worst_day": ("Worst day", "pct", lambda l: -l.x.min(axis=0)),
    "worst_month": ("Worst 21 days", "pct", lambda l: -_months(l).min(axis=0)),
    "good_days": ("Share of days that gained", "pct", lambda l: (l.x > 0).mean(axis=0)),
    "skew": ("Skew of the days", "ratio", lambda l: _ratio(((l.x - l.x.mean(axis=0)) ** 3).mean(axis=0), l.x.std(axis=0) ** 3)),
    "beta": ("Market beta", "ratio", _beta),
    "alpha": ("Alpha a year", "pct", lambda l: ((l.over.mean(axis=0)) - _beta(l) * (_need(l.market, "market") - l.cash).mean()) * DAYS),
    "tracking": ("Tracking error", "pct", lambda l: (l.x - _need(l.bench, "benchmark")[:, None]).std(axis=0, ddof=1) * np.sqrt(DAYS)),
    "lead": ("Return a year beyond the benchmark", "pct", lambda l: l.yearly - (np.prod(1 + _need(l.bench, "benchmark")) ** (DAYS / len(l.x)) - 1)),
}
# What only one side has. Its values are given by whoever measures.
WHOLE = {"value": ("Value", "money"), "day": ("Return on the last day", "pct"), "cash": ("Share in cash", "pct"), "holdings": ("Number of holdings", "count"), "largest": ("Largest holding", "pct"), "largest_risk": ("Largest share of the risk", "pct"), "bets": ("Independent bets, by risk", "ratio")}
EACH = {"value": ("Value", "money"), "day": ("Return on the last day", "pct"), "price": ("Last price", "price"), "weight": ("Share of the money", "pct"), "target": ("Target", "pct"), "risk": ("Share of the risk", "pct"), "gain": ("Gain on cost", "pct"), "correlation": ("Correlation with the rest", "ratio")}

OPERATORS: dict[str, Callable] = {"min": np.minimum, "max": np.maximum, "abs": np.abs, "sqrt": lambda a: np.sqrt(np.maximum(a, 0)), "log": lambda a: np.log(np.maximum(a, 1e-300)), "when": lambda a, b, c: np.where(a, b, c)}
ARITY = {"min": (2, 2), "max": (2, 2), "abs": (1, 1), "sqrt": (1, 1), "log": (1, 1), "when": (3, 3)}


def _months(l: Lines) -> np.ndarray:
    v = np.vstack([np.ones(l.x.shape[1]), l.value])
    return v[21:] / v[:-21] - 1 if len(v) > 21 else v[-1:] - 1


def read(text: str, extra: tuple[str, ...] = ()) -> ast.Expression:
    """The formula, checked. Says which word it does not know and names the nearest."""
    known = {*RETURNS, *extra}
    try:
        return parse(text, known, OPERATORS, ARITY)
    except SignalError as e:
        if "Unknown name" in e.message:
            from difflib import get_close_matches

            word = text[e.start : e.end]
            near = get_close_matches(word, [*known, *OPERATORS], 1)
            raise ValueError(f"There is no figure called {word}" + (f". Did you mean {near[0]}?" if near else "")) from None
        raise ValueError(e.message) from None


def names_in(tree: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - set(OPERATORS)


def evaluate(tree: ast.Expression, lines: Lines, extra: dict[str, np.ndarray | float] | None = None) -> np.ndarray:
    """The value for each column. What cannot be worked out is NaN."""
    extra, seen = extra or {}, {}

    def of(n: ast.AST):
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in seen:
                seen[n.id] = extra[n.id] if n.id in extra else RETURNS[n.id][2](lines)
            return seen[n.id]
        if isinstance(n, ast.UnaryOp):
            v = of(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = of(n.left), of(n.right)
            if isinstance(n.op, ast.BitAnd):
                return np.logical_and(a, b)
            if isinstance(n.op, ast.BitOr):
                return np.logical_or(a, b)
            return BINOPS[type(n.op)](np.asarray(a, float), np.asarray(b, float))
        if isinstance(n, ast.Compare):
            return CMPOPS[type(n.ops[0])](np.asarray(of(n.left), float), np.asarray(of(n.comparators[0]), float))
        return OPERATORS[n.func.id](*(np.asarray(of(a), float) if i or n.func.id != "when" else of(a) for i, a in enumerate(n.args)))

    with np.errstate(all="ignore"):
        got = np.broadcast_to(np.asarray(of(tree.body), float), (lines.x.shape[1],)).copy()
    got[~np.isfinite(got)] = np.nan
    return got


def _within(w: np.ndarray, limits: Limits) -> np.ndarray:
    """Which rows of candidate weights keep every limit."""
    ok = (w >= limits.least - 1e-9).all(axis=1) & (w <= limits.most + 1e-9).all(axis=1)
    if limits.gross is not None:
        ok &= np.abs(w).sum(axis=1) <= limits.gross + 1e-9
    if limits.turnover is not None and limits.current is not None:
        ok &= np.abs(w - limits.current).sum(axis=1) <= 2 * limits.turnover + 1e-9
    for m, lo, hi in limits.groups.values():
        part = w[:, m].sum(axis=1)
        ok &= (part >= lo - 1e-9) & (part <= hi + 1e-9)
    for m, lo, hi in limits.lines.values():
        part = w @ m
        ok &= (part >= lo - 1e-9) & (part <= hi + 1e-9)
    return ok


def search(text: str, more: bool, x: np.ndarray, starts: list[np.ndarray], limits: Limits, cash: float = 0.0, bench: np.ndarray | None = None, market: np.ndarray | None = None, steps: tuple[float, ...] = (0.1, 0.03, 0.01, 0.003), rounds: int = 40) -> np.ndarray:
    """The best mix by a formula that need not be smooth: from each start, the best move of a slice from one holding to another, in ever smaller slices, until no move helps. It can stop at a mix that only a jump would beat."""
    tree, n = read(text), x.shape[1]
    sign = 1.0 if more else -1.0
    idle = 1 - limits.net

    def score(w: np.ndarray) -> np.ndarray:
        got = sign * evaluate(tree, Lines(x @ w.T + idle * cash, cash, bench, market))
        return np.where(np.isfinite(got), got, -np.inf)

    pairs = np.array([(i, j) for i in range(n) for j in range(n) if i != j])
    begin = np.array([s for s in starts if _within(s[None], limits)[0]])
    if not len(begin):
        raise Infeasible("No mix to start from keeps these limits")
    first = score(begin)
    best, top = begin[int(np.argmax(first))].copy(), float(first.max())
    for step in steps:
        for _ in range(rounds):
            room = np.minimum(step, np.minimum(best[pairs[:, 0]] - limits.least[pairs[:, 0]], limits.most[pairs[:, 1]] - best[pairs[:, 1]]))
            use = room > 1e-6
            if not use.any():
                break
            w = np.repeat(best[None], int(use.sum()), axis=0)
            at = np.arange(len(w))
            w[at, pairs[use, 0]] -= room[use]
            w[at, pairs[use, 1]] += room[use]
            w = w[_within(w, limits)]
            if not len(w):
                break
            got = score(w)
            k = int(np.argmax(got))
            if got[k] <= top + 1e-9:
                break
            best, top = w[k], float(got[k])
    if not np.isfinite(top):
        raise ValueError("Your measure has no value for any mix here")
    return best
