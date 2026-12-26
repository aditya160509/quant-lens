"""What is wrong with a table, each with the step that mends it."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from ..studies.base import Frame, _word, clean

NEVER_NEGATIVE = re.compile(r"(^|_)(age|income|salary|price|sales|revenue|assets|employees|height|weight|volume|shares|experience|quantity|count|distance|duration)(_|$)")


def many(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def find(f: Frame) -> list[dict[str, Any]]:
    """The worst first. `step` mends it in one press; `cells` says where to look."""
    out: list[dict[str, Any]] = []
    n = len(f.df)

    def tell(level: int, col: str | None, said: str, *steps: tuple[str, dict[str, Any]], rows: Any = None) -> None:
        out.append({"level": level, "col": col, "said": said, "steps": [{"label": k, "step": v} for k, v in steps], "rows": [int(i) for i in np.flatnonzero(rows)[:200]] if rows is not None else []})

    double = f.df.duplicated()
    if double.any() and len(f.df.columns) > 2:
        tell(2, None, f"{many(int(double.sum()), 'row')} repeat another row", ("Leave out the copies", {"op": "drop_doubles"}), rows=double)
    for c in f.df.columns:
        s, kind, name = f.df[c], f.kind(c), f.label(c)
        gone, held = s.isna(), s.dropna()
        if gone.mean() > 0.05:
            fixes = [("Leave out these rows", {"op": "drop_missing", "cols": [c]})] + ([("Set the column aside", {"op": "drop_columns", "cols": [c]})] if gone.mean() > 0.5 else [])
            tell(3 if gone.mean() > 0.3 else 1, c, f"{name} is missing in {int(gone.sum())} of {n} rows ({gone.mean():.0%})", *fixes, rows=gone)
        if held.nunique() == 1 and len(held) > 5:
            tell(1, c, f"{name} is the same in every row, so it cannot explain anything", ("Set the column aside", {"op": "drop_columns", "cols": [c]}))
            continue
        if kind in ("group", "yesno") and not pd.api.types.is_numeric_dtype(s):
            text = held.astype(str)
            key = text.str.strip().str.replace(r"\s+", " ", regex=True).str.lower()
            if key.nunique() < text.nunique():
                pairs = text.groupby(key).unique()
                tell(3, c, f"{name} spells the same group in more than one way: {', '.join(next(p for p in pairs if len(p) > 1)[:3])}", ("Use one spelling", {"op": "tidy", "col": c}))
        if kind == "group" and len(held) > 30 and (small := held.map(_word).value_counts().loc[lambda v: v < 5]).size:
            tell(1, c, f"{name} has {many(small.size, 'group')} with fewer than 5 rows. Tests between groups need more")
        if f.info[c].get("many"):
            tell(2, c, f"{name} holds several answers in one cell", ("Split into yes or no columns", {"op": "split", "col": c}))
        if not pd.api.types.is_numeric_dtype(s) or kind in ("id", "group"):
            continue
        if kind == "scale":
            words = [float(k) for k in f.words(c)]
            if words and (off := s.notna() & ~s.between(min(words), max(words))).any():
                tell(3, c, f"{name} has {many(int(off.sum()), 'answer')} outside {min(words):g} to {max(words):g}", ("Set them to missing", {"op": "replace", "col": c, "map": {_word(v): None for v in s[off].unique()}}), rows=off)
            continue
        if NEVER_NEGATIVE.search(c) and not re.search(r"growth|change|return|log|diff|net|excess|surprise", c) and (low := s < 0).any():
            tell(3, c, f"{name} is below zero in {many(int(low.sum()), 'row')}", ("Set them to missing", {"op": "replace", "col": c, "map": {_word(v): None for v in s[low].unique()[:200]}}), rows=low)
        if re.search(r"(^|_)age(_|$)", c) and (old := s > 110).any():
            tell(3, c, f"{name} is above 110 in {many(int(old.sum()), 'row')}", ("Set them to missing", {"op": "replace", "col": c, "map": {_word(v): None for v in s[old].unique()[:200]}}), rows=old)
        codes = [v for v in (-99, -999, -9999, 99, 999, 9999) if (held == v).sum() >= 2 and held[held != v].abs().max() < abs(v) * 0.8]
        if codes:
            tell(3, c, f"{name} has {', '.join(f'{int((held == v).sum())} times {v}' for v in codes)}, which often stands for missing", ("Set to missing", {"op": "replace", "col": c, "map": {str(v): None for v in codes}}), rows=s.isin(codes))
            continue
        if len(held) >= 20 and (iqr := held.quantile(0.75) - held.quantile(0.25)) > 0:
            far = (s > held.quantile(0.75) + 6 * iqr) | (s < held.quantile(0.25) - 6 * iqr)
            if 0 < far.sum() <= max(3, 0.02 * n):
                tell(2, c, f"{name} has {many(int(far.sum()), 'value')} far from all others, the furthest {s[far].iloc[(s[far] - held.median()).abs().argmax()]:,.6g} against a middle of {held.median():,.6g}", ("Pull in the outer 1%", {"op": "trim", "cols": [c], "share": 0.01}), rows=far)
    return clean(sorted(out, key=lambda x: -x["level"]))


def shape(f: Frame) -> dict[str, Any]:
    """What the table is: people once, one series, or units over time. With what that allows."""
    dates = [c for c in f.df if re.fullmatch(r"(fiscal_|calendar_|f|fin_)?years?", c)]
    dates += [c for c in f.df if f.kind(c) == "date" and not re.search(r"timestamp|submitted|start|end|recorded|known", c) and c not in dates]
    ids = [c for c in f.df if f.kind(c) in ("id", "group", "text", "number") and c not in dates and 1 < f.df[c].nunique() < len(f.df)]
    kinds = pd.Series([f.kind(c) for c in f.df])
    scales, numbers = int((kinds == "scale").sum()), int((kinds == "number").sum())
    time = dates[0] if dates else None
    if time and f.df[time].is_unique and f.df[time].notna().all():
        return {"kind": "series", "said": f"One series of dates, {len(f.df)} rows", "time": time, "unit": None, "pages": ["timeseries", "regression"]}
    if time:
        likely = sorted((c for c in ids if re.search(r"(^|_)(id|firm|company|ticker|symbol|code|country|state|district|name|permno|gvkey|bank|unit)(_|$)", c)), key=lambda c: -f.df[c].nunique()) or sorted((c for c in ids if f.kind(c) != "number"), key=lambda c: -f.df[c].nunique())
        for c in likely[:6]:
            if not f.df.dropna(subset=[c, time]).duplicated([c, time]).any():
                return {"kind": "panel", "said": f"{f.df[c].nunique()} units over {f.df[time].nunique()} dates", "time": time, "unit": c, "pages": ["regression", "causal", "events"]}
    if scales >= 3:
        return {"kind": "survey", "said": f"{len(f.df)} people, {scales} questions on a scale", "time": None, "unit": None, "pages": ["survey", "regression"]}
    return {"kind": "rows", "said": f"{len(f.df)} rows, {numbers} numbers", "time": time, "unit": None, "pages": ["regression", "survey"]}


def column(f: Frame, c: str) -> dict[str, Any]:
    """One column at a glance."""
    s, kind = f.df[c], f.kind(c)
    held = s.dropna()
    out: dict[str, Any] = {"key": c, **f.info[c], "kind": kind, "missing": int(s.isna().sum()), "different": int(held.nunique())}
    if kind in ("group", "yesno", "scale") or (kind == "text" and held.nunique() <= 30):
        top = f.groups(c).value_counts()
        if kind == "scale":
            top = top.reindex([f.words(c).get(v, v) for v in f.levels(c)])
        out["counts"] = [[str(k), int(v)] for k, v in top.head(12).items()]
    if pd.api.types.is_numeric_dtype(s) and len(held) and kind != "id":
        # One number of decimals for the whole column: as many as were written, up to four, else enough for three figures.
        v = held.to_numpy(float)
        v = v[np.isfinite(v)][:5000]
        few = next((k for k in range(5) if len(v) and np.allclose(np.round(v, k), v, rtol=0, atol=1e-9)), None)
        size = float(np.median(np.abs(v[v != 0]))) if (v != 0).any() else 1.0
        out["dp"] = few if few is not None else int(np.clip(2 - np.floor(np.log10(size)), 0, 6))
        out |= {"mean": held.mean(), "sd": held.std(), "min": held.min(), "median": held.median(), "max": held.max()}
        if kind == "number":
            count, edge = np.histogram(held.clip(held.quantile(0.01), held.quantile(0.99)).astype(float), bins=16)
            out["bins"] = [count.tolist(), [edge[0], edge[-1]]]
    elif kind == "date" and len(held):
        out |= {"min": held.min(), "max": held.max()}
    return clean(out)
