"""Studio's daily formula operators over (bars x symbols) arrays, on the shared parser.

Every operator at bar t reads bars up to t only. Anything that could read a later bar is refused at compile time.
"""

from __future__ import annotations

import ast
import contextlib
import re
from collections import OrderedDict
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from app.services.shared.formula import BINOPS, CMPOPS, SignalError
from app.services.shared.formula import parse as _parse

from . import (
    fast,  # also puts its loops into ta
    ta,
)

MAX_WINDOW = 2000
FIELDS = {"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume", "returns": "Close-to-close return", "market": "SPY close (the market), same on every name"}


def known() -> dict[str, str]:
    """Every field a rule can read: prices, and the columns of your own tables."""
    from . import own

    return FIELDS | own.fields()


def _df(x) -> pd.DataFrame:
    return pd.DataFrame(x)


def _roll(fn):
    return lambda x, n: getattr(_df(x).rolling(n, min_periods=n), fn)().to_numpy()


_ema, _wilder, _rsi, true_range = ta.ema, ta.rma, ta.rsi, ta.tr  # one implementation for rules, Python strategies and the chart


def _delay(x, n):
    out = np.full_like(x, np.nan, dtype=float)
    if n == 0:
        return np.asarray(x, dtype=float)
    out[n:] = x[:-n]
    return out


def _cross(a, b, up: bool):
    """a passes b on this row: above (or below) now, and not on the row before. Sliced, so nothing is copied to look one row back."""
    a, b = np.broadcast_arrays(np.asarray(a, dtype=float), np.asarray(b, dtype=float))
    out = np.zeros(a.shape, dtype=bool)
    if up:
        np.logical_and(a[1:] > b[1:], a[:-1] <= b[:-1], out=out[1:])
    else:
        np.logical_and(a[1:] < b[1:], a[:-1] >= b[:-1], out=out[1:])
    return out


def _rank(x):
    return _df(x).rank(axis=1, pct=True).to_numpy()


def _ml_score(bars: dict[str, np.ndarray], n: int, every: int = 21, window: int = 756) -> np.ndarray:
    """The ML lab's ranking model inside a rule: a ridge on momentum, reversal, volatility and volume ranks, refitted monthly.
    A forecast made at bar t learns only from returns finished by t. Below five names there is nothing to rank."""
    close, volume = bars["close"].astype(float), bars["volume"].astype(float)
    out = np.full(close.shape, np.nan)
    rows, names = close.shape
    if names < 5 or rows <= n:
        return out
    ret = close / _delay(close, 1) - 1
    raw = [_delay(close, 21) / _delay(close, 252) - 1, _delay(close, 21) / _delay(close, 126) - 1, close / _delay(close, 21) - 1, _df(ret).rolling(63).std().to_numpy(),
           _roll("mean")(volume, 21) / _roll("mean")(volume, 126)]
    x = np.stack([_rank(f) - 0.5 for f in raw], axis=-1)
    ahead = np.full_like(close, np.nan)
    ahead[:-n] = close[n:] / close[:-n] - 1
    y = _rank(ahead) - 0.5
    ok = np.isfinite(x).all(axis=-1)
    fit = ok & np.isfinite(y)
    xf, yf = np.where(fit[..., None], x, 0.0), np.where(fit, y, 0.0)
    xx, xy = np.cumsum(np.einsum("tnk,tnj->tkj", xf, xf), axis=0), np.cumsum(np.einsum("tnk,tn->tk", xf, yf), axis=0)
    score = np.full(close.shape, np.nan)
    for t in range(0, rows, every):
        last, first = t - n, t - n - window
        if last < 252:
            continue
        a, b = xx[last] - (xx[first] if first >= 0 else 0), xy[last] - (xy[first] if first >= 0 else 0)
        size = np.trace(a) / len(b)
        if size <= 0:
            continue
        beta = np.linalg.solve(a + 0.01 * size * np.eye(len(b)), b)
        score[t:t + every] = np.where(ok[t:t + every], x[t:t + every] @ beta, np.nan)
    return _rank(score)


def _for_bars(x, n):
    truth = np.isfinite(x) & (x > 0)
    return _df(truth).rolling(n, min_periods=n).sum().to_numpy() == n


def _zscore(x):
    rows = _df(x)
    return rows.sub(rows.mean(axis=1), axis=0).div(rows.std(axis=1, ddof=0).replace(0, np.nan), axis=0).to_numpy()


_PERIODS = {"weekly": "W-FRI", "monthly": "M"}


def _closed_period(x, dates: pd.DatetimeIndex, frequency: str):
    """Hold the last observed value of the preceding closed period."""
    periods = dates.to_period(frequency)
    last = _df(x).groupby(periods).last()
    return last.shift(1).reindex(periods).to_numpy()


# name -> (callable, arg names, doc, example); window args are named "n"
OPERATORS: dict[str, tuple[Any, list[str], str, str]] = {
    "sma": (lambda x, n: fast.rolling_mean(np.ascontiguousarray(_df(x).to_numpy(float)), n) if n >= 1 else _roll("mean")(x, n), ["x", "n"], "Simple moving average over n bars", "sma(close, 50)"),
    "ema": (_ema, ["x", "n"], "Exponential moving average, span n", "ema(close, 20)"),
    "std": (lambda x, n: _df(x).rolling(n, min_periods=n).std(ddof=0).to_numpy(), ["x", "n"],
            "Population standard deviation over n bars (LEAN StandardDeviation; Bollinger width)", "std(returns, 20)"),
    "highest": (_roll("max"), ["x", "n"], "Highest value over n bars, this bar included", "highest(high, 20)"),
    "lowest": (_roll("min"), ["x", "n"], "Lowest value over n bars, this bar included", "lowest(low, 20)"),
    "sum": (_roll("sum"), ["x", "n"], "Sum over n bars", "sum(volume, 5)"),
    "rsi": (_rsi, ["x", "n"], "Wilder RSI over n bars", "rsi(close, 14)"),
    "roc": (lambda x, n: x / _delay(x, n) - 1, ["x", "n"], "Rate of change over n bars", "roc(close, 20)"),
    "delay": (_delay, ["x", "n"], "Value n bars ago (n >= 0)", "delay(close, 1)"),
    "crosses_above": (lambda a, b: _cross(a, b, True), ["a", "b"], "a moves above b on this bar", "crosses_above(sma(close, 50), sma(close, 200))"),
    "crosses_below": (lambda a, b: _cross(a, b, False), ["a", "b"], "a moves below b on this bar", "crosses_below(close, sma(close, 50))"),
    "rank": (_rank, ["x"], "Percentile rank across the universe on each bar", "rank(roc(close, 126))"),
    "abs": (np.abs, ["x"], "Absolute value", "abs(returns)"),
    "min": (np.fmin, ["a", "b"], "Smaller of two values", "min(open, close)"),
    "max": (np.fmax, ["a", "b"], "Larger of two values", "max(open, close)"),
    "if_else": (lambda c, a, b: np.where(c, a, b), ["cond", "a", "b"], "a where cond holds, else b", "if_else(close > open, 1, -1)"),
    "ml_score": (None, ["n"], "ML lab ranking model: percentile of the expected return over the next n bars, learned only from past bars (needs 5 names or more)", "ml_score(21) > 0.8"),
    "atr": (None, ["n"], "Average true range (Wilder) over n bars", "atr(14)"),
    "for_bars": (_for_bars, ["x", "n"], "Condition is true for n consecutive bars", "for_bars(close > open, 3)"),
    "rising": (lambda x, n: _for_bars(x > _delay(x, 1), n), ["x", "n"], "Series rose on each of the last n transitions", "rising(close, 3)"),
    "falling": (lambda x, n: _for_bars(x < _delay(x, 1), n), ["x", "n"], "Series fell on each of the last n transitions", "falling(close, 3)"),
    "zscore": (_zscore, ["x"], "Cross-sectional z-score on this bar", "zscore(roc(close, 20))"),
    "week_start": (None, [], "First observed bar of the week", "week_start()"),
    "month_start": (None, [], "First observed bar of the calendar month", "month_start()"),
    "quarter_start": (None, [], "First observed bar of the calendar quarter", "quarter_start()"),
    "year_start": (None, [], "First observed bar of the calendar year", "year_start()"),
    "weekday": (None, [], "Day of the week, 0 Monday to 4 Friday", "weekday() == 4"),
    "month": (None, [], "Calendar month, 1 to 12", "month() == 12"),
    "day_of_month": (None, [], "Calendar day of the month, 1 to 31", "day_of_month() <= 3"),
    "between": (lambda x, low, high: (x >= low) & (x <= high), ["x", "low", "high"], "x is from low to high, both included", "between(rsi(close, 14), 30, 70)"),
    "weekly": (None, ["x"], "x as of the last closed week", "weekly(sma(close, 10))"),
    "monthly": (None, ["x"], "x as of the last closed calendar month", "monthly(close)"),
}
_STARTS = {"week_start": "W-FRI", "month_start": "M", "quarter_start": "Q", "year_start": "Y"}
_CALENDAR = {"weekday": "weekday", "month": "month", "day_of_month": "day"}
ARITY = {k: (len(v[1]), len(v[1])) for k, v in OPERATORS.items()}
_FORWARD = {"lead", "shift_forward", "future", "center", "centered"}


_ASSIGN = re.compile(r"\s*([A-Za-z_]\w*)\s*=(?!=)\s*(.+)")


def expand(expr: str) -> str:
    """Named variables (B-113): `fast = ema(close, 12)` lines, then one result line. Comments start with #.
    A single-line formula comes back unchanged, so token spans in the common case do not move."""
    if not isinstance(expr, str) or not re.search(r"[\n;#]", expr):
        return expr
    names: dict[str, str] = {}
    result = ""
    for raw in re.split(r"[\n;]", expr):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        for name, body in names.items():
            line = re.sub(rf"\b{name}\b", f"({body})", line)
        match = _ASSIGN.fullmatch(line)
        if match and match.group(1) not in OPERATORS and match.group(1) not in known():
            names[match.group(1)] = match.group(2)
        else:
            result = line
    return result


def parse(expr: str, params: dict[str, float] | None = None) -> ast.Expression:
    """Validate one formula. Look-ahead is refused with the offending token's span."""
    expr = expand(expr)
    try:
        tree = ast.parse(expr.strip(), mode="eval") if isinstance(expr, str) and expr.strip() else None
    except SyntaxError:
        tree = None
    lead = len(expr) - len(expr.lstrip()) if isinstance(expr, str) else 0
    for n in ast.walk(tree) if tree else ():
        span = (getattr(n, "col_offset", 0) + lead, getattr(n, "end_col_offset", 0) + lead)
        if isinstance(n, ast.Subscript):
            idx = n.slice.operand if isinstance(n.slice, ast.UnaryOp) and isinstance(n.slice.op, ast.UAdd) else n.slice
            ahead = isinstance(idx, ast.Constant) and isinstance(idx.value, (int, float)) and idx.value > 0
            raise SignalError("Look-ahead: this reads a bar after the current one" if ahead else "Use delay(x, n) for earlier bars; subscripts are not part of the language", *span)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            if n.func.id in _FORWARD:
                raise SignalError(f"Look-ahead: '{n.func.id}' reads bars after the current one", *span)
            if n.func.id == "delay" and len(n.args) == 2 and isinstance(n.args[1], ast.UnaryOp) and isinstance(n.args[1].op, ast.USub):
                raise SignalError("Look-ahead: delay with a negative lag reads a later bar", *span)
    return _parse(expr, set(known()) | set(params or {}), OPERATORS, ARITY, max_nodes=1000)


@lru_cache(maxsize=512)
def _parsed(expr: str, names: tuple[str, ...]) -> ast.Expression:
    return parse(expr, dict.fromkeys(names, 0.0))


def readings(expr: str) -> list[str]:
    """The values a rule compares, in reading order: `rsi(close, 14) < 30 and close > sma(close, 50)` reads rsi(close, 14), close and sma(close, 50)."""
    out: list[str] = []
    for node in ast.walk(ast.parse(expand(expr).strip(), mode="eval")):
        sides = [node.left, *node.comparators] if isinstance(node, ast.Compare) else node.args if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("crosses_above", "crosses_below", "cross_up", "cross_down") else []
        out += [ast.unparse(s) for s in sides if not isinstance(s, (ast.Constant, ast.Compare, ast.BoolOp, ast.UnaryOp))]
    return list(dict.fromkeys(out))


def tokens(tree: ast.Expression) -> tuple[set[str], set[str]]:
    """(fields and parameters, operators) a formula uses."""
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    return names - set(OPERATORS), names & set(OPERATORS)


def _window(v, op: str) -> int:
    if isinstance(v, np.ndarray) or v != int(v) or not 1 <= int(v) <= MAX_WINDOW:
        raise SignalError(f"{op}: the window must be a whole number from 1 to {MAX_WINDOW}")
    return int(v)


class _Eval:
    def __init__(self, bars: dict[str, np.ndarray], dates: pd.DatetimeIndex, params: dict[str, float], memo: Memo | None = None):
        self.bars, self.dates, self.params, self.cache, self.memo = bars, dates, params, {}, memo

    def field(self, name: str):
        if name in self.params:
            return float(self.params[name])
        if name == "returns":
            return self.bars["close"] / _delay(self.bars["close"], 1) - 1
        return self.bars[name]

    def go(self, n: ast.AST):
        if isinstance(n, ast.Expression):
            return self.go(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return self.field(n.id)
        if isinstance(n, ast.UnaryOp):
            v = self.go(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = self.go(n.left), self.go(n.right)
            if isinstance(n.op, (ast.BitAnd, ast.BitOr)):
                a, b = np.asarray(a) > 0, np.asarray(b) > 0
                return (a & b) if isinstance(n.op, ast.BitAnd) else (a | b)
            with np.errstate(divide="ignore", invalid="ignore"):
                return BINOPS[type(n.op)](np.asarray(a, dtype=float) if isinstance(a, np.ndarray) else a, np.asarray(b, dtype=float) if isinstance(b, np.ndarray) else b)
        if isinstance(n, ast.Compare):
            with np.errstate(invalid="ignore"):
                return CMPOPS[type(n.ops[0])](self.go(n.left), self.go(n.comparators[0]))
        if isinstance(n, ast.Call):
            key = ast.dump(n)
            if key not in self.cache:
                self.cache[key] = self.call(n) if self.memo is None else self._remembered(key, n)
            return self.cache[key]
        raise SignalError("Unsupported expression", getattr(n, "col_offset", 0), getattr(n, "end_col_offset", 0))

    def _remembered(self, key: str, n: ast.Call):
        used = tuple(sorted((x.id, float(self.params[x.id])) for x in ast.walk(n) if isinstance(x, ast.Name) and x.id in self.params))
        out = self.memo.get((key, used))
        if out is None:
            out = self.call(n)
            if isinstance(out, np.ndarray):
                self.memo.put((key, used), out)
        return out

    def call(self, n: ast.Call):
        name = n.func.id  # type: ignore[union-attr]
        args = [self.go(a) for a in n.args]
        fn, arg_names = OPERATORS[name][0], OPERATORS[name][1]
        try:
            args = [_window(a, name) if arg_names[i] == "n" and not (name == "delay" and a == 0) else a for i, a in enumerate(args)]
            if name == "ml_score":
                return _ml_score(self.bars, args[0])
            if name == "atr":
                return _wilder(true_range(self.bars["high"], self.bars["low"], self.bars["close"]), args[0])
            if name in _STARTS:
                periods = self.dates.to_period(_STARTS[name])
                starts = np.ones(len(periods), dtype=bool)
                starts[1:] = periods[1:] != periods[:-1]
                return np.broadcast_to(starts[:, None], self.bars["close"].shape)
            if name in _CALENDAR:  # a function of the bar's own date, so it never reads another bar
                column = np.asarray(getattr(self.dates, _CALENDAR[name]), dtype=float)
                return np.broadcast_to(column[:, None], self.bars["close"].shape)
            if name in _PERIODS:
                return _closed_period(self._array(args[0], name), self.dates, _PERIODS[name])
            if "x" in arg_names:
                args[arg_names.index("x")] = self._array(args[arg_names.index("x")], name)
            return fn(*args)
        except SignalError as e:
            if e.start == 0 and e.end == 0:
                e.start, e.end = n.col_offset, n.end_col_offset
            raise

    def _array(self, v, op: str) -> np.ndarray:
        if not isinstance(v, np.ndarray):
            raise SignalError(f"{op} needs a series (for example close), not a number")
        return v.astype(float)


class Memo:
    """Results of formula calls kept across evaluations on the same bars: a sweep of 20 by 20 windows needs 40 averages, not 800."""

    def __init__(self, limit: int = 256 << 20):
        self._rows: OrderedDict[tuple, np.ndarray] = OrderedDict()
        self._size, self._limit = 0, limit

    def get(self, key: tuple) -> np.ndarray | None:
        row = self._rows.get(key)
        if row is not None:
            with contextlib.suppress(KeyError):  # another thread may have just let it go
                self._rows.move_to_end(key)
        return row

    def put(self, key: tuple, row: np.ndarray) -> None:
        self._rows[key] = row
        self._size += row.nbytes
        while self._size > self._limit and len(self._rows) > 1:
            self._size -= self._rows.popitem(last=False)[1].nbytes


class History(dict):
    """A run's bars (bars x names per field) that also hold the sessions before its first one, so an indicator is ready on day one.
    Reading a field gives the run's own bars; `evaluate` uses all of them and returns the run's part."""

    def __init__(self, bars: dict[str, np.ndarray], earlier: dict[str, np.ndarray] | None = None, earlier_dates: pd.DatetimeIndex | None = None):
        super().__init__(bars)
        self.earlier = earlier if earlier and len(earlier_dates) else None
        self.earlier_dates = earlier_dates if self.earlier else pd.DatetimeIndex([])
        self._whole: dict[str, np.ndarray] | None = None
        self.memo: Memo | None = None  # set by a caller that evaluates the same formulas many times

    @property
    def lead(self) -> int:
        return len(self.earlier_dates)

    def whole(self) -> dict[str, np.ndarray]:
        if self._whole is None:
            self._whole = {k: np.vstack([self.earlier[k], v]) for k, v in self.items() if k in self.earlier} if self.earlier else dict(self)
        return self._whole

    def like(self, bars: dict[str, np.ndarray]) -> History:
        """Other bars for the run after the same earlier ones."""
        return History(bars, self.earlier, self.earlier_dates)

    def until(self, end: int) -> History:
        return self.like({k: v[:end] for k, v in self.items()})

    def since(self, at: int, dates: pd.DatetimeIndex) -> History:
        """The run started `at` bars later, or earlier when negative; `dates` are this run's sessions."""
        if not at:
            return self
        all_bars, all_dates, cut = self.whole(), self.earlier_dates.append(dates), self.lead + at
        return History({k: v[cut:] for k, v in all_bars.items()}, {k: v[:cut] for k, v in all_bars.items()}, all_dates[:cut])

    def columns(self, mask: np.ndarray) -> History:
        return History({k: v[:, mask] for k, v in self.items()}, {k: v[:, mask] for k, v in self.earlier.items()} if self.earlier else None, self.earlier_dates)


def evaluate(expr: str, bars: dict[str, np.ndarray], dates: pd.DatetimeIndex, params: dict[str, float] | None = None, cache: dict | None = None, memo: Memo | None = None) -> np.ndarray:
    """Formula -> (bars x symbols) array. Booleans come back as bool arrays; a bare number is broadcast."""
    params = params or {}
    if isinstance(bars, History) and bars.lead:
        return evaluate(expr, bars.whole(), bars.earlier_dates.append(dates), params, cache, bars.memo)[bars.lead:]
    ev = _Eval(bars, dates, params, memo or getattr(bars, "memo", None))
    if cache is not None:
        ev.cache = cache
    out = ev.go(_parsed(expr, tuple(sorted(params))))
    if not isinstance(out, np.ndarray):
        out = np.full(bars["close"].shape, out, dtype=float)
    return out


# Published signals from Research on daily bars (EX-27). Research counts in months, so each is written out here at 21 sessions a month and
# signed so that higher is better. Those that need fundamentals or sectors stay in Research.
RESEARCH = {
    "mom_12_1": "delay(close, 21) / delay(close, 252) - 1", "mom_6_1": "delay(close, 21) / delay(close, 126) - 1", "mom_intermediate": "delay(close, 147) / delay(close, 252) - 1",
    "mom_52w_high": "close / highest(close, 252)", "str_1m": "0 - roc(close, 21)", "str_2m": "0 - roc(close, 42)", "ltr_36_12": "0 - (delay(close, 252) / delay(close, 756) - 1)",
    "rvol_daily": "0 - std(returns, 21)", "vol_12m": "0 - std(returns, 252)", "maxret": "0 - highest(returns, 21)", "amihud": "sma(abs(returns) / (close * volume), 21)",
    "dollar_volume": "0 - sma(close * volume, 21)", "volume_trend": "sma(volume, 63) / sma(volume, 252)", "price_level": "0 - close",
}


def research_signals() -> list[dict[str, str]]:
    from app.services.research_v2.core.signal_library import BY_ID

    return [{"name": BY_ID[k]["name"], "doc": f"{BY_ID[k]['citation']}; higher is better", "example": text} for k, text in RESEARCH.items()]


def catalogue() -> dict[str, Any]:
    return {"research": research_signals(), "fields": [{"name": k, "doc": v} for k, v in known().items()],
            "operators": [{"name": k, "args": v[1], "doc": v[2], "example": v[3]} for k, v in OPERATORS.items()]}
