"""Cleaning steps. Each is a small record, `{"op": "drop_missing", "cols": [...]}`, that changes a copy of the table and says itself as a line of pandas. The file is never changed."""

from __future__ import annotations

import ast
import operator
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from ..studies.base import Cannot, Frame, _word, num
from . import reading

OPS: dict[str, Callable] = {}


@dataclass
class Work:
    df: pd.DataFrame
    info: dict[str, dict[str, Any]]
    other: Callable[[str], Frame] | None = None  # another table of the project, for a join
    opened: bool = False  # the rows a seal put away, in place of the others
    said: str = ""
    code: list[str] = field(default_factory=list)

    def col(self, c: str) -> pd.Series:
        if c not in self.df:
            raise Cannot(f"There is no column {c}")
        return self.df[c]

    def name(self, c: str) -> str:
        return self.info.get(c, {}).get("label") or c

    def add(self, key: str, values: pd.Series, kind: str = "number", label: str = "") -> str:
        key = re.sub(r"\W+", "_", key.strip().lower()).strip("_") or "new"
        self.df = self.df.assign(**{key: values})
        self.info[key] = {"label": label or key, "kind": kind}
        return key


def op(fn: Callable) -> Callable:
    OPS[fn.__name__.strip("_")] = fn
    return fn


def run(df: pd.DataFrame, info: dict[str, dict[str, Any]], steps: list[dict[str, Any]], other: Callable[[str], Frame] | None = None, opened: bool = False) -> tuple[Frame, list[dict[str, Any]]]:
    """The table after every step that is on, and what each did. A step that cannot run says why and is passed over."""
    w, log = Work(df.copy(deep=False), {k: dict(v) for k, v in info.items()}, other, opened=opened), []
    for step in steps:
        rows, w.said, w.code = len(w.df), "", []
        before, about = w.df, {k: dict(v) for k, v in w.info.items()}
        if step.get("off"):
            log.append({"said": "", "code": "", "off": True})
            continue
        try:
            fn = OPS.get(step.get("op", ""))
            if not fn:
                raise Cannot(f"There is no step called {step.get('op')}")
            fn(w, **{k: v for k, v in step.items() if k not in ("op", "off", "why")})
            log.append({"said": w.said, "code": "\n".join(w.code), "rows": len(w.df), "lost": rows - len(w.df)})
        except Exception as e:
            w.df, w.info = before, about
            log.append({"said": "", "code": "", "error": str(e) if isinstance(e, Cannot) else f"This step could not run: {str(e)[:140]}"})
    return Frame(w.df.reset_index(drop=True), {c: w.info.get(c, {"label": c, "kind": "number"}) for c in w.df.columns}), log


def _q(v: Any) -> str:
    return repr(v)


@op
def number(w: Work, col: str) -> None:
    got = w.col(col).map(reading.number).astype(float)
    bad = w.col(col).notna() & got.isna()
    w.said = f"{w.name(col)} read as numbers" + (f", {int(bad.sum())} could not be read and are missing" if bad.any() else "")
    w.df = w.df.assign(**{col: got})
    w.info[col]["kind"] = "number" if w.info[col].get("kind") not in ("scale",) else "scale"
    few = got.dropna()
    if 3 <= few.nunique() <= 7 and (few == few.round()).all() and few.min() in (0, 1) and few.max() <= 10 and len(few) >= 15:
        w.info[col]["kind"] = "scale"
    elif few.nunique() == 2 and set(few.unique()) <= {0, 1}:
        w.info[col]["kind"] = "yesno"
    w.code = [f"df[{_q(col)}] = pd.to_numeric(df[{_q(col)}].str.replace(r'[^0-9.-]', '', regex=True), errors='coerce')"]


@op
def date(w: Work, col: str, dayfirst: bool = False) -> None:
    got = reading.dates(w.col(col), dayfirst)
    bad = w.col(col).notna() & got.isna()
    w.said = f"{w.name(col)} read as dates, {'day' if dayfirst else 'month'} first" + (f", {int(bad.sum())} could not be read" if bad.any() else "")
    w.df = w.df.assign(**{col: got})
    w.info[col]["kind"] = "date"
    w.code = [f"df[{_q(col)}] = pd.to_datetime(df[{_q(col)}], dayfirst={dayfirst}, errors='coerce', format='mixed')"]


@op
def order(w: Work, col: str, map: dict[str, float]) -> None:
    """Answers in words to an ordered scale."""
    got = w.col(col).astype("string").map(lambda v: map.get(v) if v is not pd.NA else None).astype(float)
    w.df = w.df.assign(**{col: got})
    w.info[col] |= {"kind": "scale", "words": {_word(v): k for k, v in sorted(map.items(), key=lambda x: x[1])}}
    w.said = f"{w.name(col)} put in order, {min(map.values()):g} ({next(k for k, v in map.items() if v == min(map.values()))}) to {max(map.values()):g} ({next(k for k, v in map.items() if v == max(map.values()))})"
    w.code = [f"df[{_q(col)}] = df[{_q(col)}].map({map})"]


@op
def kind(w: Work, col: str, kind: str) -> None:
    if kind in ("number", "scale") and not pd.api.types.is_numeric_dtype(w.col(col)):
        number(w, col)
    if kind == "date" and not pd.api.types.is_datetime64_any_dtype(w.col(col)):
        date(w, col, reading.day_first(w.col(col)))
    w.info[col]["kind"] = kind
    w.said = f"{w.name(col)} treated as {dict(number='a number', scale='an ordered answer', group='groups', yesno='yes or no', date='a date', text='text', id='a name for each row').get(kind, kind)}"


@op
def label(w: Work, col: str, label: str) -> None:
    w.said = f"{w.name(col)} is now called {label}"
    w.info[col]["label"] = label


@op
def words(w: Work, col: str, words: dict[str, str]) -> None:
    """What each code means."""
    w.info[col]["words"] = {**(w.info[col].get("words") or {}), **words}
    w.said = f"{w.name(col)}: " + ", ".join(f"{k} is {v}" for k, v in list(words.items())[:4])


@op
def replace(w: Work, col: str, map: dict[str, Any]) -> None:
    s = w.col(col)
    keys = {k: (None if v in ("", None) else v) for k, v in map.items()}
    text = s.map(lambda v: None if pd.isna(v) else _word(v))
    hit = text.isin(list(keys))
    if pd.api.types.is_numeric_dtype(s):
        new = s.astype(float).mask(hit, text.map(lambda v: float(keys[v]) if v in keys and keys[v] is not None else np.nan))
    else:
        new = s.astype("string").mask(hit, text.map(lambda v: keys.get(v)).astype("string"))
    w.df = w.df.assign(**{col: new})
    w.said = f"{w.name(col)}: {int(hit.sum())} values changed, " + ", ".join(f"{k} to {'missing' if v is None else v}" for k, v in list(keys.items())[:4])
    w.code = [f"df[{_q(col)}] = df[{_q(col)}].replace({keys})"]


@op
def tidy(w: Work, col: str) -> None:
    """One spelling for each group: spaces and capitals no longer matter, the commonest spelling wins."""
    s = w.col(col).astype("string")
    key = s.str.strip().str.replace(r"\s+", " ", regex=True).str.lower()
    best = s.str.strip().groupby(key).agg(lambda v: v.value_counts().index[0])
    new = key.map(best)
    w.said = f"{w.name(col)}: {s.nunique()} spellings became {new.nunique()} groups"
    w.df = w.df.assign(**{col: new.astype("string")})
    w.code = [f"df[{_q(col)}] = df[{_q(col)}].str.strip().str.lower()"]


@op
def drop_columns(w: Work, cols: list[str]) -> None:
    w.said = f"{len(cols)} columns set aside" if len(cols) > 1 else f"{w.name(cols[0])} set aside"
    w.df = w.df.drop(columns=[c for c in cols if c in w.df])
    w.code = [f"df = df.drop(columns={cols})"]


TESTS = {"is": operator.eq, "is not": operator.ne, "above": operator.gt, "below": operator.lt, "at least": operator.ge, "at most": operator.le}


@op
def keep(w: Work, col: str, test: str, value: Any = None) -> None:
    """Keep the rows that pass. "is one of" takes a list, "between" two numbers."""
    s = w.col(col)
    if test in ("is one of", "is none of"):
        hit = s.map(lambda v: None if pd.isna(v) else _word(v)).isin([str(v) for v in value])
        hit = hit if test == "is one of" else ~hit & s.notna()
        w.code = [f"df = df[{'~' if test == 'is none of' else ''}df[{_q(col)}].isin({value})]"]
    elif test == "between":
        lo, hi = (pd.Timestamp(v) if pd.api.types.is_datetime64_any_dtype(s) else float(v) for v in value)
        hit = s.between(lo, hi)
        w.code = [f"df = df[df[{_q(col)}].between({value[0]!r}, {value[1]!r})]"]
    elif test in TESTS:
        v = pd.Timestamp(value) if pd.api.types.is_datetime64_any_dtype(s) else float(value) if pd.api.types.is_numeric_dtype(s) else str(value)
        hit = TESTS[test](s, v).fillna(False)
        sign = {"is": "==", "is not": "!=", "above": ">", "below": "<", "at least": ">=", "at most": "<="}[test]
        w.code = [f"df = df[df[{_q(col)}] {sign} {value!r}]"]
    else:
        raise Cannot(f"There is no test called {test}")
    if not hit.any():
        raise Cannot("No row would be left")
    w.said = f"Kept rows where {w.name(col)} {test} {', '.join(map(str, value)) if isinstance(value, list) else value}"
    w.df = w.df[hit.astype(bool)]


@op
def seal(w: Work, share: float = 0.2, how: str = "last", col: str | None = None) -> None:
    """Puts a part of the rows away until one claim is signed: the latest dates, whole units, or rows by lot. The lot is the same every time."""
    n = len(w.df)
    if how == "last":
        if not col:
            raise Cannot("Choose the date column")
        s = w.col(col)
        days = s.dropna().sort_values().unique()
        away = s >= days[int(np.clip(round(len(days) * (1 - share)), 1, len(days) - 1))] if len(days) > 1 else pd.Series(False, index=s.index)
        what = f"the last dates of {w.name(col)}"
    elif how == "units":
        if not col:
            raise Cannot("Choose the column that names the unit")
        ids = w.col(col).dropna().unique()
        gone = set(np.random.default_rng(20260101).permutation(ids)[: max(1, round(len(ids) * share))])
        away, what = w.col(col).isin(gone), f"whole units of {w.name(col)}, by lot"
    else:
        gone = np.random.default_rng(20260101).permutation(n)[: max(1, round(n * share))]
        away, what = pd.Series(np.isin(np.arange(n), gone), index=w.df.index), "rows by lot"
    if not away.any() or away.all():
        raise Cannot("This would seal nothing, or everything")
    w.said = f"{int(away.sum()):,} rows sealed: {what}"
    w.df = w.df[away if w.opened else ~away]
    w.code = [f"# {w.said}"]


@op
def drop_missing(w: Work, cols: list[str] | None = None) -> None:
    left = w.df.dropna(subset=cols or None)
    if left.empty:
        raise Cannot("Every row has something missing, so none would be left")
    w.said = f"Rows without {'an answer in ' + ', '.join(w.name(c) for c in cols) if cols else 'every answer'} left out"
    w.df = left
    w.code = [f"df = df.dropna(subset={cols})" if cols else "df = df.dropna()"]


@op
def drop_doubles(w: Work, cols: list[str] | None = None) -> None:
    w.said = "Rows that repeat " + (f"the same {', '.join(w.name(c) for c in cols)}" if cols else "another row") + " left out, the first is kept"
    w.df = w.df.drop_duplicates(subset=cols or None)
    w.code = [f"df = df.drop_duplicates({f'subset={cols}' if cols else ''})"]


@op
def fill(w: Work, col: str, how: str = "median", value: Any = None) -> None:
    s = w.col(col)
    empty = int(s.isna().sum())
    v = value if how == "value" else s.mode().iloc[0] if how == "most common" else getattr(pd.to_numeric(s, errors="coerce"), {"middle": "median"}.get(how, how))()
    w.df = w.df.assign(**{col: s.fillna(float(v) if pd.api.types.is_numeric_dtype(s) else str(v))})
    w.said = f"{w.name(col)}: {empty} missing filled with {'the ' + how + ', ' if how != 'value' else ''}{num(v) if isinstance(v, (int, float, np.number)) else v}. Filling makes the data look surer than it is"
    w.code = [f"df[{_q(col)}] = df[{_q(col)}].fillna({v!r})"]


@op
def trim(w: Work, cols: list[str], share: float = 0.01, how: str = "pull in") -> None:
    for c in cols:
        s = pd.to_numeric(w.col(c), errors="coerce")
        lo, hi = s.quantile(share), s.quantile(1 - share)
        w.df = w.df.assign(**{c: s.clip(lo, hi) if how == "pull in" else s.where(s.between(lo, hi))})
        w.code.append(f"df[{_q(c)}] = df[{_q(c)}].clip(*df[{_q(c)}].quantile([{share}, {1 - share}]))" if how == "pull in" else f"df[{_q(c)}] = df[{_q(c)}].where(df[{_q(c)}].between(*df[{_q(c)}].quantile([{share}, {1 - share}])))")
    w.said = f"The largest and smallest {share:.1%} of {', '.join(w.name(c) for c in cols)} {'pulled in to the edge' if how == 'pull in' else 'set to missing'}"


@op
def reverse(w: Work, cols: list[str]) -> None:
    """Turns questions asked the other way round."""
    for c in cols:
        s = pd.to_numeric(w.col(c), errors="coerce")
        known = [float(k) for k in (w.info[c].get("words") or {})]
        lo, hi = (min(known), max(known)) if known else (s.min(), s.max())
        w.df = w.df.assign(**{c: lo + hi - s})
        w.info[c] |= {"reversed": True, **({"words": {_word(lo + hi - float(k)): v for k, v in w.info[c]["words"].items()}} if known else {})}
        w.code.append(f"df[{_q(c)}] = {lo + hi:g} - df[{_q(c)}]")
    w.said = f"{', '.join(w.name(c) for c in cols)} turned round, because the question was asked the other way"


@op
def score(w: Work, name: str, cols: list[str], how: str = "mean", least: float = 0.5) -> None:
    """One score from several questions."""
    part = w.df[cols].apply(pd.to_numeric, errors="coerce")
    enough = part.notna().mean(axis=1) >= least
    key = w.add(name, (part.mean(axis=1) if how == "mean" else part.mean(axis=1) * len(cols)).where(enough), label=name)
    w.info[key]["from"] = cols
    w.said = f"{name} is the {how} of {len(cols)} questions, for people who answered at least {least:.0%} of them"
    w.code = [f"df[{_q(key)}] = df[{cols}].{how}(axis=1)"]


@op
def groups(w: Work, col: str, name: str, edges: list[float], names: list[str] | None = None) -> None:
    """Cuts a number into groups at the given edges; the edge belongs to the lower group."""
    s, e = pd.to_numeric(w.col(col), errors="coerce"), sorted(map(float, edges))
    said = names if names and len(names) == len(e) + 1 else [f"Up to {e[0]:g}", *(f"{a:g} to {b:g}" for a, b in zip(e, e[1:], strict=False)), f"Above {e[-1]:g}"]
    cut = pd.cut(s, [-np.inf, *e, np.inf], labels=False)
    key = w.add(name, cut + 1.0, "group", name)
    w.info[key]["words"] = {str(i + 1): n for i, n in enumerate(said)}
    w.said = f"{name}: {', '.join(said)}"
    w.code = [f"df[{_q(key)}] = pd.cut(df[{_q(col)}], [-np.inf, {', '.join(f'{x:g}' for x in e)}, np.inf], labels={said})"]


@op
def split(w: Work, col: str) -> None:
    """Tick boxes: one yes or no column for each choice."""
    parts = w.col(col).astype("string").str.split(r"[;,]\s*", regex=True)
    counts = parts.explode().str.strip().value_counts()
    chosen = [c for c in counts.index if c][:30]
    for c, key in zip(chosen, reading.short_names([f"{col}_{c}" for c in chosen]), strict=True):
        w.add(key, parts.map(lambda v, c=c: np.nan if not isinstance(v, list) else float(c in [x.strip() for x in v])), "yesno", f"{w.name(col)}: {c}")
        w.info[key]["words"] = {"0": "No", "1": "Yes"}
    w.said = f"{w.name(col)} split into {len(chosen)} yes or no columns"
    w.code = [f"df = df.join(df[{_q(col)}].str.get_dummies(sep=', '))"]


# --- made from other columns -------------------------------------------------

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod}
_CMP = {ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Lt: operator.lt, ast.LtE: operator.le, ast.Eq: operator.eq, ast.NotEq: operator.ne}
_FN: dict[str, Callable] = {"log": lambda x: np.log(x.where(x > 0) if isinstance(x, pd.Series) else x), "log1p": np.log1p, "exp": np.exp, "sqrt": lambda x: np.sqrt(x.where(x >= 0) if isinstance(x, pd.Series) else x), "abs": np.abs, "mean": lambda x: x.mean(), "sd": lambda x: x.std(), "rank": lambda x: x.rank(pct=True), "zscore": lambda x: (x - x.mean()) / x.std(), "min": np.minimum, "max": np.maximum, "where": lambda t, a, b: pd.Series(np.where(t, a, b), index=t.index), "year": lambda x: x.dt.year.astype(float), "month": lambda x: x.dt.month.astype(float)}


def formula(df: pd.DataFrame, text: str) -> pd.Series:
    """`log(price * shares)`, `where(age > 30, 1, 0)`. Columns, numbers, + - * / ** and a short list of functions; nothing else runs."""

    def at(n: ast.AST) -> Any:
        match n:
            case ast.Expression():
                return at(n.body)
            case ast.Constant(value=v) if isinstance(v, (int, float, str)):
                return v
            case ast.Name(id=c):
                if c not in df:
                    raise Cannot(f"There is no column {c}")
                return df[c] if pd.api.types.is_datetime64_any_dtype(df[c]) or not pd.api.types.is_numeric_dtype(df[c]) else df[c].astype(float)
            case ast.BinOp(op=o) if type(o) in _BIN:
                return _BIN[type(o)](at(n.left), at(n.right))
            case ast.UnaryOp(op=ast.USub()):
                return -at(n.operand)
            case ast.Compare(ops=[o]) if type(o) in _CMP:
                return _CMP[type(o)](at(n.left), at(n.comparators[0]))
            case ast.BoolOp():
                parts = [at(v) for v in n.values]
                out = parts[0]
                for p in parts[1:]:
                    out = out & p if isinstance(n.op, ast.And) else out | p
                return out
            case ast.Call(func=ast.Name(id=f)) if f in _FN and not n.keywords:
                return _FN[f](*(at(a) for a in n.args))
        raise Cannot("Only columns, numbers, + - * / **, comparisons and " + ", ".join(_FN) + " can be used")

    try:
        out = at(ast.parse(text.strip(), mode="eval"))
    except SyntaxError as e:
        raise Cannot(f"The formula is not complete near character {e.offset}") from e
    except (TypeError, AttributeError) as e:
        raise Cannot("The formula does sums with a column that holds words") from e
    if not isinstance(out, pd.Series):
        out = pd.Series(out, index=df.index)
    return out.astype(float).replace([np.inf, -np.inf], np.nan)


@op
def compute(w: Work, name: str, formula: str) -> None:
    got = globals()["formula"](w.df, formula)
    if got.notna().sum() == 0:
        raise Cannot("The formula gives no number in any row")
    key = w.add(name, got, "yesno" if set(got.dropna().unique()) <= {0.0, 1.0} else "number", name)
    w.info[key]["formula"] = formula
    w.said = f"{name} = {formula}"
    w.code = [f"df[{_q(key)}] = df.eval({_q(formula)})"]


@op
def lag(w: Work, col: str, time: str, by: str | None = None, steps: int = 1, how: str = "lag", name: str = "") -> None:
    """The value some periods before, the change or the return, within the same unit only."""
    d = w.df.sort_values([by, time] if by else [time], kind="stable")
    if d.duplicated([by, time] if by else [time]).any():
        raise Cannot(f"{w.name(time)} repeats{' within ' + w.name(by) if by else ''}, so the row before is not known. {'Leave out doubles first' if by else 'Say which column names the unit'}")
    x = pd.to_numeric(d[col], errors="coerce")
    past = x.groupby(d[by].to_numpy()).shift(steps) if by else x.shift(steps)
    got = {"lag": past, "change": x - past, "growth": (x / past - 1).replace([np.inf, -np.inf], np.nan), "log growth": np.log((x / past).where(lambda v: v > 0))}[how]
    label = name or f"{w.name(col)}, {steps} before" if how == "lag" else name or f"{w.name(col)}, {how}"
    key = w.add(name or f"{col}_{'lag' if how == 'lag' else how.replace(' ', '_')}{steps if steps != 1 or how == 'lag' else ''}", got.reindex(w.df.index), "number", label)
    w.said = f"{label}{', never across ' + w.name(by) if by else ''}"
    g = f"df.sort_values({[by, time] if by else [time]})" + (f".groupby({_q(by)})" if by else "") + f"[{_q(col)}]"
    w.code = [f"df[{_q(key)}] = {g}." + {"lag": f"shift({steps})", "change": f"diff({steps})", "growth": f"pct_change({steps})", "log growth": f"transform(lambda s: np.log(s).diff({steps}))"}[how]]


@op
def every(w: Work, time: str, freq: str, by: str | None = None, how: str = "last") -> None:
    """Daily to weekly, monthly, quarterly or yearly."""
    rule = {"week": "W", "month": "M", "quarter": "Q", "year": "Y"}[freq]
    d = w.df.sort_values(time)
    keys = [*([d[by]] if by else []), d[time].dt.to_period(rule).rename(time)]
    out = d.drop(columns=[c for c in (by, time) if c]).groupby(keys).agg({c: (how if pd.api.types.is_numeric_dtype(d[c]) and w.info[c]["kind"] not in ("group", "id") else "last") for c in d.columns if c not in (by, time)}).reset_index()
    out[time] = out[time].dt.to_timestamp(how="end").dt.normalize()
    w.said = f"One row for each {freq}{' and ' + w.name(by) if by else ''}, the {how} of the numbers in it"
    w.df = out[[c for c in w.df.columns if c in out]]
    w.code = [f"df = df.groupby([{(_q(by) + ', ') if by else ''}df[{_q(time)}].dt.to_period({_q(rule)})]).{how}().reset_index()"]


@op
def long(w: Work, keep: list[str], cols: list[str], name: str = "item", value: str = "value") -> None:
    """Columns under each other: one row for each row and column."""
    said = {c: w.name(c) for c in cols}
    w.df = w.df.melt(id_vars=keep, value_vars=cols, var_name=name, value_name=value).assign(**{name: lambda d: d[name].map(said).astype("string")})
    w.info |= {name: {"label": name, "kind": "group"}, value: {"label": value, "kind": "number"}}
    w.said = f"{len(cols)} columns put under each other as {name} and {value}"
    w.code = [f"df = df.melt(id_vars={keep}, value_vars={cols}, var_name={_q(name)}, value_name={_q(value)})"]


ENDINGS = re.compile(r"\b(incorporated|inc|corporation|corp|company|co|limited|ltd|plc|llc|lp|sa|ag|nv|se|asa|ab|spa|gmbh|holdings?|group|the|pvt|private|cl(ass)? [abc]|com|common stock)\b")


def plain(name: Any) -> str:
    """A name without case, points, accents and the endings that companies carry."""
    t = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    t = " ".join(re.sub(r"[^a-z0-9 ]", " ", re.sub(r"[.']", "", t)).split())
    return " ".join(ENDINGS.sub(" ", t).split()) or t


def near(a: pd.Series, b: pd.Series) -> dict[str, Any]:
    """Each name of `a` with the closest name of `b`. Alike once made plain is sure; the rest is measured by the letters they share, and shown for a yes or no."""
    ours, theirs = [str(v) for v in pd.unique(a.dropna())], [str(v) for v in pd.unique(b.dropna())]
    if len(ours) > 20000 or len(theirs) > 20000:
        raise Cannot("More than 20,000 different names are too many to compare")
    known, same = set(theirs), {}
    by: dict[str, list[str]] = {}
    for t in theirs:
        by.setdefault(plain(t), []).append(t)
    left = []
    for n in ours:
        if n in known:
            continue
        got = by.get(plain(n), [])
        if len(got) == 1:
            same[n] = got[0]
        else:
            left.append(n)
    doubt, alone = [], []
    if left and theirs:
        from sklearn.feature_extraction.text import TfidfVectorizer

        v = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        T = v.fit_transform([plain(t) for t in theirs])
        L = v.transform([plain(n) for n in left])
        for s in range(0, len(left), 500):
            m = (L[s : s + 500] @ T.T).toarray()
            for i, row in enumerate(m):
                j = int(row.argmax())
                (doubt if row[j] >= 0.35 else alone).append({"a": left[s + i], "b": theirs[j], "like": round(float(row[j]), 2)})
    doubt.sort(key=lambda r: -r["like"])
    return {"exact": sum(n in known for n in ours), "same": same, "doubt": doubt[:300], "alone": [r["a"] for r in alone][:300], "all": len(ours)}


@op
def join(w: Work, table: str, on: list[list[str]], how: str = "left", same: dict[str, str] | None = None) -> None:
    """Another table beside this one. Counts what matched, what was lost and what was doubled. `same` holds names of the first key that are written differently there."""
    if not w.other:
        raise Cannot("There is no other table here")
    b = w.other(table)
    left, right = [p[0] for p in on], [p[1] for p in on]
    if missing := [c for c in right if c not in b.df]:
        raise Cannot(f"The other table has no column {', '.join(missing)}")
    d = b.df
    a = w.df
    for x, y in on:
        if pd.api.types.is_datetime64_any_dtype(a[x]) != pd.api.types.is_datetime64_any_dtype(d[y]):
            raise Cannot(f"{w.name(x)} and {b.label(y)} are not the same kind, one is a date")
        if not pd.api.types.is_datetime64_any_dtype(a[x]) and a[x].dtype != d[y].dtype:
            a, d = a.assign(**{x: a[x].map(lambda v: None if pd.isna(v) else _word(v))}), d.assign(**{y: d[y].map(lambda v: None if pd.isna(v) else _word(v))})
    asked = a[left[0]]
    if same:
        a = a.assign(_asked=asked, **{left[0]: asked.map(lambda v: same.get(str(v), v))})
    doubled = int(d.duplicated(right).sum())
    got = a.merge(d, how=how, left_on=left, right_on=right, suffixes=("", "_2"), indicator="_seen")
    both, alone = int((got["_seen"] == "both").sum()), int((got["_seen"] == "left_only").sum())
    taken = set(a.columns)
    w.info |= {c if c not in taken else f"{c}_2": dict(m) for c, m in b.info.items()}
    w.df = got.drop(columns=["_seen", *[c for c in right if c not in left and c in got]])
    lost = f", {alone} found no match" if how == "left" else f", {len(a) - a.merge(d[right].drop_duplicates(), left_on=left, right_on=right).shape[0]} rows found no match and are left out"
    w.said = f"Joined: {both} rows matched{lost}" + (f", and {len(got) - len(a)} rows were doubled because the other table repeats {doubled} keys" if doubled and len(got) > len(a) else "")
    if same:  # the reader's own spelling stays in the table
        w.df = w.df.assign(**{left[0]: w.df["_asked"]}).drop(columns="_asked")
        w.said += f". {len(same)} names were matched although written differently"
    w.code = [*([f"df[{_q(left[0])}] = df[{_q(left[0])}].replace({same})"] if same else []), f"df = df.merge(other, how={_q(how)}, left_on={left}, right_on={right})"]


@op
def careless(w: Work, cols: list[str], same: int = 0, seconds: str | None = None, fastest: float = 0, missing: float = 1.0) -> None:
    """People who gave one answer all the way down, went too fast or skipped too much."""
    part = w.df[cols].apply(pd.to_numeric, errors="coerce")
    out = {}
    if same:
        out["the same answer all the way"] = longest_run(part.to_numpy()) >= same
    if seconds and fastest:
        out[f"faster than {fastest:g} seconds"] = (pd.to_numeric(w.col(seconds), errors="coerce") < fastest).to_numpy()
    if missing < 1:
        out[f"more than {missing:.0%} not answered"] = (part.isna().mean(axis=1) > missing).to_numpy()
    if not out:
        raise Cannot("Set at least one rule")
    bad = np.logical_or.reduce(list(out.values()))
    if bad.all():
        raise Cannot("These rules would leave nobody")
    w.said = f"{int(bad.sum())} people left out: " + ", ".join(f"{int(v.sum())} {k}" for k, v in out.items())
    w.df = w.df[~bad]
    w.code = [f"# left out by rule: {', '.join(out)}"]


def longest_run(a: np.ndarray) -> np.ndarray:
    """The longest run of one and the same answer in each row."""
    best, now = np.ones(len(a), int), np.ones(len(a), int)
    for j in range(1, a.shape[1]):
        now = np.where(a[:, j] == a[:, j - 1], now + 1, 1)
        best = np.maximum(best, now)
    return best
