"""Any table held here, looked at by the page: prices, and every table and line of a run. Steps taken by click are also given as Python."""

from __future__ import annotations

import json
import math
from collections import OrderedDict
from datetime import date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from app.services.screener_v2.core import data_loader

from . import data, store
from .runs import KINDS

SIGNS = {">": "__gt__", ">=": "__ge__", "<": "__lt__", "<=": "__le__", "=": "__eq__", "not": "__ne__"}
MATHS = {"+": "__add__", "-": "__sub__", "*": "__mul__", "/": "__truediv__"}
AGGS = ("mean", "sum", "min", "max", "median", "std", "count", "first", "last")
SHOWN = 20  # bars in the picture of a column
SAMPLE = 200_000  # rows a picture is drawn from; missing values are counted in all
_seen: OrderedDict[tuple, pl.DataFrame] = OrderedDict()  # the last few tables, so that a page turns without reading again


def sources(folder: Path) -> list[dict]:
    out = [{"id": "prices", "name": "Daily prices", "group": "Market"}]
    for r in store.recent_runs(60):
        if (folder / f"{r['job_id']}.json").is_file():
            out.append({"id": f"run:{r['job_id']}", "name": f"{r['strategy'] or 'Unsaved strategy'}, {KINDS.get(r['feature'], '').lower()}", "at": r["at"], "group": "Runs"})
    return out


def _read(folder: Path, source: str) -> tuple[pl.LazyFrame, list[str], str]:
    """The table, the other tables beside it, and the Python that reads it."""
    if source == "prices":
        f = data_loader.load_market_frame()
        return f.with_columns(data_loader.NORMALIZED_TICKER.alias("Ticker")), [], 'df = pl.read_parquet("market_universe.parquet")'
    kind, _, rest = source.partition(":")
    job, _, name = rest.partition("/")
    path = folder / f"{Path(job).name}.json"
    if kind != "run" or not path.is_file():
        raise KeyError("That table is gone")
    r = json.loads(path.read_text())
    got = {k: v for part in ("tables", "charts") for k, v in (r.get(part) or {}).items() if isinstance(v, list) and v and isinstance(v[0], dict)}
    if not got:
        raise KeyError("This run holds no tables")
    name = name or ("trades" if "trades" in got else next(iter(got)))
    if name not in got:
        raise KeyError(f"This run has no table {name}")
    flat = [{k: json.dumps(v) if isinstance(v, dict | list) else v for k, v in row.items()} for row in got[name]]
    f = pl.DataFrame(flat, infer_schema_length=None, strict=False)
    days = [c for c, t in f.schema.items() if t == pl.String and (c == "date" or c.endswith(("_date", "start", "end"))) and f[c].drop_nulls().head(5).str.contains(r"^\d{4}-\d\d-\d\d$").all()]
    return f.with_columns(pl.col(days).str.to_date(strict=False)).lazy() if days else f.lazy(), sorted(got), f'df = pl.DataFrame(json.load(open("{job}.json"))["{"tables" if name in (r.get("tables") or {}) else "charts"}"]["{name}"])'


def _value(v: Any, kind: pl.DataType) -> Any:
    if kind.is_numeric():
        return float(str(v).rstrip("%")) / (100 if str(v).endswith("%") else 1)
    if kind in (pl.Date, pl.Datetime):
        return date.fromisoformat(str(v)[:10])
    return str(v).lower() == "true" if kind == pl.Boolean else str(v)


def _apply(f: pl.LazyFrame, steps: list[dict]) -> tuple[pl.LazyFrame, list[str]]:
    said = ["import polars as pl"]
    for s in steps:
        kinds = f.collect_schema()
        do, col = s.get("do"), s.get("col")
        for c in filter(None, [col, *(s.get("by") or []), *([s["right"]] if do == "add" and isinstance(s.get("right"), str) else [])]):
            if c not in kinds:
                raise ValueError(f"There is no column {c}")
        c = pl.col(col) if col else None
        if do == "filter":
            op, v = s.get("op"), s.get("value")
            if op in ("empty", "filled"):
                f = f.filter(c.is_null() if op == "empty" else c.is_not_null())
                said.append(f"df = df.filter(pl.col({col!r}).{'is_null' if op == 'empty' else 'is_not_null'}())")
            elif op == "has":
                f = f.filter(c.cast(pl.String).str.to_lowercase().str.contains(str(v).lower(), literal=True))
                said.append(f"df = df.filter(pl.col({col!r}).cast(pl.String).str.to_lowercase().str.contains({str(v).lower()!r}, literal=True))")
            elif op in SIGNS:
                try:
                    v = _value(v, kinds[col])
                except ValueError as e:
                    raise ValueError(f"{v} does not fit {col}") from e
                f = f.filter(getattr(c, SIGNS[op])(v))
                sign = {"=": "==", "not": "!="}.get(op, op)
                said.append(f"df = df.filter(pl.col({col!r}) {sign} {f'pl.date({v.year}, {v.month}, {v.day})' if isinstance(v, date) else repr(v)})")
            else:
                raise ValueError("That filter is not known")
        elif do == "sort":
            f = f.sort(col, descending=bool(s.get("down")), nulls_last=True)
            said.append(f"df = df.sort({col!r}, descending={bool(s.get('down'))}, nulls_last=True)")
        elif do == "fill":
            how = s.get("how", "forward")
            f = f.with_columns(c.fill_null(strategy=how) if how in ("forward", "backward", "zero", "mean") else c.fill_null(_value(how, kinds[col])))
            said.append(f"df = df.with_columns(pl.col({col!r}).fill_null({f'strategy={how!r}' if how in ('forward', 'backward', 'zero', 'mean') else repr(_value(how, kinds[col]))}))")
        elif do == "add":
            name, op, right = str(s.get("name") or "new")[:60], s.get("op"), s.get("right")
            if op == "change":
                e, text = c.pct_change(), f"pl.col({col!r}).pct_change()"
                if (over := (s.get("by") or [None])[0]):
                    e, text = e.over(over), f"{text}.over({over!r})"
            elif op in MATHS:
                other = pl.col(right) if isinstance(right, str) and right in kinds else pl.lit(float(right))
                e, text = getattr(c, MATHS[op])(other), f"pl.col({col!r}) {op} {f'pl.col({right!r})' if isinstance(right, str) and right in kinds else float(right)}"
            else:
                raise ValueError("That sum is not known")
            f = f.with_columns(e.alias(name))
            said.append(f"df = df.with_columns(({text}).alias({name!r}))")
        elif do == "group":
            by, how = s.get("by") or [], s.get("how", "mean")
            if not by or how not in AGGS:
                raise ValueError("Choose what to group by")
            nums = [k for k, t in kinds.items() if t.is_numeric() and k not in by]
            f = f.group_by(by).agg(pl.len().alias("rows"), *([getattr(pl.col(nums), how)()] if nums and how != "count" else [])).sort(by)
            said.append(f"df = df.group_by({by!r}).agg(pl.len().alias('rows'){f', pl.col({nums!r}).{how}()' if nums and how != 'count' else ''}).sort({by!r})")
        elif do == "drop":
            f = f.drop(col)
            said.append(f"df = df.drop({col!r})")
        elif do == "unique":
            f = f.unique(subset=[col], keep="first", maintain_order=True)
            said.append(f"df = df.unique(subset=[{col!r}], keep='first', maintain_order=True)")
        else:
            raise ValueError("That step is not known")
    return f, said


def _picture(f: pl.DataFrame) -> list[dict]:
    whole, f = f, f.gather_every(max(1, len(f) // SAMPLE))
    out, n = [], len(f)
    for c in f.columns:
        s = f[c]
        one = {"name": c, "type": "number" if s.dtype.is_numeric() else "date" if s.dtype in (pl.Date, pl.Datetime) else "yes or no" if s.dtype == pl.Boolean else "text", "missing": int(whole[c].null_count() + (whole[c].is_nan().sum() if s.dtype.is_float() else 0)), "low": None, "high": None, "bars": [], "top": []}
        full = s.drop_nulls()
        if one["type"] in ("number", "date") and len(full):
            x = full.cast(pl.Float64) if one["type"] == "number" else full.cast(pl.Date).to_physical().cast(pl.Float64)
            x = x.filter(x.is_finite())
            if len(x):
                lo, hi = float(x.quantile(0.005)), float(x.quantile(0.995))  # one wild value must not flatten the picture
                w = (hi - lo) / SHOWN or 1.0
                at = ((x.clip(lo, hi) - lo) / w).floor().clip(0, SHOWN - 1).cast(pl.Int32)
                got = dict(at.value_counts().iter_rows())
                one |= {"low": whole[c].min(), "high": whole[c].max(), "middle": float(x.median()) if one["type"] == "number" else None, "bars": [int(got.get(i, 0)) for i in range(SHOWN)]}
        elif len(full):
            counts = full.cast(pl.String).value_counts(sort=True)
            one |= {"kinds": len(counts), "top": [{"value": v, "share": k / n} for v, k in counts.head(3).iter_rows()]}
        out.append(one)
    return out


def _plain(v: Any) -> Any:
    return str(v)[:10] if isinstance(v, datetime) else str(v) if isinstance(v, date) else None if isinstance(v, float) and not math.isfinite(v) else v


def look(folder: Path, source: str, steps: list[dict], offset: int, limit: int) -> dict:
    f, others, how = _read(folder, source)
    f, said = _apply(f, steps)
    key = (source, json.dumps(steps, sort_keys=True), data.data_version())
    if key not in _seen:
        try:
            _seen[key] = f.collect()
        except (pl.exceptions.PolarsError, TypeError) as e:
            raise ValueError(str(e).split("\n")[0][:300]) from e
        while len(_seen) > 1 and (len(_seen) > 6 or sum(x.estimated_size() for x in _seen.values()) > 800e6):
            _seen.popitem(last=False)
    whole = _seen[key]
    _seen.move_to_end(key)
    page = whole.slice(offset, limit)
    return {"total": len(whole), "columns": [{**c, "low": _plain(c["low"]), "high": _plain(c["high"])} for c in _picture(whole)] if offset == 0 else None, "rows": [[_plain(v) for v in r] for r in page.iter_rows()], "names": whole.columns, "tables": others, "python": "\n".join([*(["import json\n"] if source != "prices" else []), said[0], how, *said[1:]]).replace("\n\n", "\n")}
