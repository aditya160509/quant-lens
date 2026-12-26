"""Opens a file and says what each column is. Every change made on the way in is a cleaning step the reader can see and undo."""

from __future__ import annotations

import csv
import io
import re
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..studies.base import Cannot, _word

MAX_BYTES = 200 * 1024 * 1024
BLANK = {"", "na", "n/a", "nan", "null", "none", "-", "--", ".", "#n/a", "not available"}
YES = [{"yes", "no"}, {"y", "n"}, {"true", "false"}, {"male", "female"}, {"m", "f"}, {"treated", "control"}]
# Answers in words, from least to most.
SCALES = [
    ["strongly disagree", "disagree", "neutral", "agree", "strongly agree"],
    ["strongly disagree", "disagree", "neither agree nor disagree", "agree", "strongly agree"],
    ["strongly disagree", "disagree", "somewhat disagree", "neutral", "somewhat agree", "agree", "strongly agree"],
    ["strongly disagree", "disagree", "agree", "strongly agree"],
    ["very dissatisfied", "dissatisfied", "neutral", "satisfied", "very satisfied"],
    ["highly dissatisfied", "dissatisfied", "neutral", "satisfied", "highly satisfied"],
    ["very unlikely", "unlikely", "neutral", "likely", "very likely"],
    ["not at all important", "slightly important", "moderately important", "important", "very important"],
    ["not important", "slightly important", "moderately important", "important", "very important"],
    ["never", "rarely", "sometimes", "often", "always"],
    ["never", "rarely", "occasionally", "frequently", "always"],
    ["very poor", "poor", "average", "good", "excellent"],
    ["poor", "fair", "good", "very good", "excellent"],
    ["very low", "low", "moderate", "high", "very high"],
    ["very low", "low", "medium", "high", "very high"],
    ["not at all", "slightly", "moderately", "very", "extremely"],
]
SAME = {"undecided": "neutral", "neither": "neutral", "no opinion": "neutral", "not sure": "neutral", "neither satisfied nor dissatisfied": "neutral", "strongly satisfied": "very satisfied", "strongly dissatisfied": "very dissatisfied"}


def open_file(name: str, data: bytes, sheet: str | None = None) -> tuple[pd.DataFrame, dict[str, dict[str, Any]], list[str]]:
    """The table as it is in the file, what the file itself says about its columns, and the names of its sheets."""
    if len(data) > MAX_BYTES:
        raise Cannot("The file is larger than 200 MB")
    kind, info, sheets = Path(name).suffix.lower().lstrip("."), {}, []
    try:
        if kind in ("csv", "tsv", "txt", ""):
            df = _csv(data)
        elif kind in ("xlsx", "xlsm"):
            book = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")
            sheets = [str(s) for s in book.sheet_names]
            df = _headed(book.parse(sheet if sheet in sheets else sheets[0], header=None, dtype=object))
        elif kind == "xls":
            raise Cannot("This is an old Excel file. Open it in Excel and save it as .xlsx or CSV")
        elif kind == "parquet":
            df = pd.read_parquet(io.BytesIO(data))
        elif kind in ("sav", "zsav", "por", "dta", "sas7bdat", "xpt"):
            df, info = _stat(kind, data)
        else:
            raise Cannot(f"Files that end in .{kind} cannot be read. CSV, Excel, SPSS, Stata, SAS and Parquet can")
    except Cannot:
        raise
    except Exception as e:
        raise Cannot(f"The file could not be read: {str(e)[:160]}") from e
    if df.empty or not len(df.columns):
        raise Cannot("The file has no rows")
    if not isinstance(df.index, pd.RangeIndex):
        df = df.reset_index()
    names = short_names([str(c).strip() for c in df.columns])
    info = {names[i]: {"label": str(c).strip(), **info.get(str(c), {})} for i, c in enumerate(df.columns)}
    df.columns = names
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    for c in df.columns:
        if df[c].dtype == object or pd.api.types.is_string_dtype(df[c]):
            df[c] = _plain(df[c])
    return df, {c: info[c] for c in df.columns}, sheets


def _csv(data: bytes) -> pd.DataFrame:
    text = None
    for code in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(code)
            break
        except UnicodeDecodeError:
            continue
    head = "\n".join((text or "").splitlines()[:30])
    try:
        sep = csv.Sniffer().sniff(head, delimiters=",;\t|").delimiter
    except csv.Error:
        sep = max(",;\t|", key=head.count)
    return pd.read_csv(io.StringIO(text or ""), sep=sep, dtype=str, keep_default_na=False, skipinitialspace=True, on_bad_lines="warn", low_memory=False)


def _headed(raw: pd.DataFrame) -> pd.DataFrame:
    """The header is the first row that is nearly full. Titles above it are left out."""
    full = raw.notna().sum(axis=1)
    top = next((i for i in range(min(15, len(raw))) if full.iloc[i] >= max(1, 0.7 * full.iloc[: min(200, len(raw))].max())), 0)
    out = raw.iloc[top + 1 :].copy()
    out.columns = [str(v).strip() if pd.notna(v) else f"Column {i + 1}" for i, v in enumerate(raw.iloc[top])]
    return out.reset_index(drop=True)


def _stat(kind: str, data: bytes) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    import pyreadstat

    read = {"sav": pyreadstat.read_sav, "zsav": pyreadstat.read_sav, "por": pyreadstat.read_por, "dta": pyreadstat.read_dta, "sas7bdat": pyreadstat.read_sas7bdat, "xpt": pyreadstat.read_xport}[kind]
    with tempfile.NamedTemporaryFile(suffix=f".{kind}") as f:
        f.write(data)
        f.flush()
        df, meta = read(f.name)
    info: dict[str, dict[str, Any]] = {}
    for c in df.columns:
        said, words = meta.column_names_to_labels.get(c), meta.variable_value_labels.get(c)
        info[str(c)] = {**({"label": said} if said else {}), **({"words": {_word(k): str(v) for k, v in words.items()}} if words else {})}
        if (measure := (getattr(meta, "variable_measure", None) or {}).get(c)) == "ordinal" and pd.api.types.is_numeric_dtype(df[c]):
            info[str(c)]["kind"] = "scale"
        elif measure == "nominal" and words and len(words) > 2:
            info[str(c)]["kind"] = "group"
    return df, info


def _plain(s: pd.Series) -> pd.Series:
    """Text without spaces at its ends, blanks as missing. Numbers and dates that came as such stay."""
    out = s.map(lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT else (None if isinstance(v, str) and v.strip().lower() in BLANK else v.strip() if isinstance(v, str) else v))
    held = out.dropna()
    if len(held) and held.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all():
        return pd.to_numeric(out).astype(float)
    if len(held) and held.map(lambda v: hasattr(v, "year")).all():
        return pd.to_datetime(out, errors="coerce")
    return out.map(lambda v: None if pd.isna(v) else str(v)).astype("string")


def short_names(labels: list[str]) -> list[str]:
    """A name to use in code for each heading. Short headings keep their words, long questions become q1, q2."""
    out, seen = [], set()
    for i, label in enumerate(labels):
        name = re.sub(r"\W+", "_", label.lower()).strip("_")
        if not name or len(name) > 28:
            name = f"q{i + 1}"
        if name[0].isdigit():
            name = f"c_{name}"
        base, n = name, 2
        while name in seen:
            name, n = f"{base}_{n}", n + 1
        seen.add(name)
        out.append(name)
    return out


def number(v: Any) -> float | None:
    """1,234.5 and (12) and 12% and Rs. 5,000 and 1.234,5 as numbers. None when it is not one."""
    if v is None or isinstance(v, (int, float)):
        return None if v is None or v != v else float(v)
    t = re.sub(r"(?i)\brs\b\.?|inr|usd|eur|gbp|[$€£₹%\s'\u00a0]", "", str(v)).replace("\u2212", "-")
    minus, t = t.startswith("(") and t.endswith(")"), t.strip("()")
    if re.fullmatch(r"[-+]?\d{1,3}(\.\d{3})+(,\d+)?|[-+]?\d+,\d{1,2}", t):
        t = t.replace(".", "").replace(",", ".")
    t = re.sub(r"(?<=\d),(?=\d{2,3}(\D|$))", "", t)
    try:
        return -float(t) if minus else float(t)
    except ValueError:
        return None


def dates(s: pd.Series, dayfirst: bool) -> pd.Series:
    text = s.astype("string")
    if text.str.fullmatch(r"\d{4}(\.0)?").fillna(True).all():
        return pd.to_datetime(text.str[:4], format="%Y", errors="coerce")
    text = text.str.replace(r"\s*(GMT|UTC|IST)?[+-]\d{1,2}:?\d{0,2}$", "", regex=True)
    return pd.to_datetime(text, errors="coerce", dayfirst=dayfirst, format="mixed")


def day_first(s: pd.Series) -> bool:
    """True when some first part is above 12, or nothing says otherwise and no second part is."""
    parts = s.dropna().astype(str).str.extract(r"^(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}").dropna().astype(int)
    return bool(len(parts) and ((parts[0] > 12).any() or not (parts[1] > 12).any()))


def scale_of(words: list[str]) -> dict[str, int] | None:
    """The order of answers in words, when they are one of the usual sets. At least three of them, or both ends."""
    said = {SAME.get(re.sub(r"\s+", " ", w.lower().strip()), re.sub(r"\s+", " ", w.lower().strip())): w for w in words}
    for names in sorted(SCALES, key=len):
        if len(said) == len(words) and set(said) <= set(names) and (len(said) >= 3 or {names[0], names[-1]} <= set(said)):
            return {said[n]: i + 1 for i, n in enumerate(names) if n in said}
    # "5 - Strongly agree", "1 (Never)"
    lead = {w: re.match(r"^\s*(\d{1,2})\s*[-.:)(=]", w) for w in words}
    if len(words) >= 3 and all(lead.values()):
        return {w: int(m.group(1)) for w, m in lead.items() if m}
    return None


def look(df: pd.DataFrame, info: dict[str, dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """What each column holds, and the steps that turn text into numbers, dates and ordered answers."""
    steps: list[dict[str, Any]] = []
    for c in df.columns:
        s, meta = df[c].dropna(), info[c]
        if not len(s) or "kind" in meta:
            meta.setdefault("kind", "text")
            continue
        few = int(s.nunique())
        if pd.api.types.is_datetime64_any_dtype(s):
            meta["kind"] = "date"
            continue
        if not pd.api.types.is_numeric_dtype(s):
            sample = s.sample(min(len(s), 3000), random_state=0).astype(str)
            got = sample.map(number)
            if got.notna().mean() >= 0.9 and not sample.str.fullmatch(r"0\d+").any():
                steps.append({"op": "number", "col": c})
                s, few = s.map(number).dropna().astype(float), int(s.nunique())
            elif few <= 9 and (order := scale_of(list(map(str, s.unique())))):
                steps.append({"op": "order", "col": c, "map": order})
                meta["kind"] = "scale"
                continue
            elif few == 2 and {str(v).lower() for v in s.unique()} in YES:
                meta["kind"] = "yesno"
                continue
            elif sample.str.contains(r"\d").mean() > 0.9 and sample.str.contains(r"[/:-]|[A-Za-z]{3}").mean() > 0.9 and dates(sample, first := day_first(s)).notna().mean() >= 0.9:
                steps.append({"op": "date", "col": c, "dayfirst": first})
                meta["kind"] = "date"
                continue
            else:
                long = sample.str.len().mean() > 40
                meta["kind"] = "group" if few == 2 else "id" if few == len(s) and not long and len(s) > 20 else "group" if few <= max(12, min(60, len(s) // 8)) and not long else "text"
                parts = sample.str.split(r"[;,]\s+", regex=True)
                if few > 3 and (parts.str.len() > 1).mean() > 0.2 and parts.explode().nunique() < min(26, few):
                    meta |= {"kind": "text", "many": True}  # tick boxes: several answers in one cell
                continue
        whole = bool((s == s.round()).all())
        named = re.search(r"(^|_)(id|code|no|sr|serial|roll|phone|mobile|pin|zip|cusip|permno|gvkey|cik)(_|$)", c)
        if few == 2:
            meta["kind"] = "yesno" if set(s.unique()) <= {0, 1} or meta.get("words") else "group"
        elif whole and named and few > 0.9 * len(s) and len(s) > 10:
            meta["kind"] = "id"
        elif whole and re.fullmatch(r"(fiscal_|calendar_|f|fin_)?years?", c) and s.between(1800, 2100).all():
            meta["kind"] = "number"
        elif whole and 3 <= few <= 7 and s.min() in (0, 1) and s.max() <= 10 and len(s) >= 15:
            meta["kind"] = "scale"
        elif whole and meta.get("words") and few <= 12:
            meta["kind"] = "group"
        else:
            meta["kind"] = "number"
    return info, steps
