"""Your own data: tables brought in as CSV, kept by version, and read in rules as fields named own_<table>_<column>.

A value is known only after its date: it reaches a rule `lag` sessions later (one unless told otherwise) and stays until the next one, for no longer than `keep` sessions."""

from __future__ import annotations

import csv
import hashlib
import io
import re
import time
from datetime import date

import numpy as np
import pandas as pd

from app.services.shared.prices import BACKEND_DATA, normalize_symbol

from . import store

ROOT = BACKEND_DATA / "studio_v3" / "own"
MOST, WIDE = 2_000_000, 40
PREFIX = "own_"


_held: dict[str, dict] | None = None  # asked for on every rule that is read


def _tables() -> dict[str, dict]:
    global _held
    if _held is None:
        _held = store.kv_get("own:tables", {})
    return {k: dict(v) for k, v in _held.items()}


def _put(kept: dict[str, dict]) -> None:
    global _held
    store.kv_set("own:tables", kept)
    _held = kept


def _word(text: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", text.strip().lower())).strip("_")[:40]


def bring(name: str, text: str, date_column: str = "", symbol_column: str = "", lag: int = 1, keep: int = 63) -> dict:
    """Reads a CSV, says what is wrong with it, and keeps it as the next version of the table."""
    table = _word(name)
    if not table or table[0].isdigit():
        raise ValueError("Give the table a name that starts with a letter")
    if len(text) > 200_000_000:
        raise ValueError("The file is over 200 MB")
    try:
        d = pd.read_csv(io.StringIO(text), sep=None, engine="python", nrows=5)
        sep = csv.Sniffer().sniff(text[:5000], ",;\t|").delimiter if len(d.columns) > 1 else ","
        d = pd.read_csv(io.StringIO(text), sep=sep, nrows=MOST)
    except (ValueError, csv.Error, pd.errors.ParserError) as e:
        raise ValueError(f"This could not be read as a table: {str(e)[:200]}") from e
    d.columns = [_word(str(c)) for c in d.columns]
    dates = _word(date_column) or next((c for c in d.columns if c in ("date", "day", "datetime", "time", "timestamp", "period", "known", "released")), "")
    names = _word(symbol_column) or next((c for c in d.columns if c in ("symbol", "ticker", "name", "code")), "")
    if dates not in d.columns:
        raise ValueError(f"Which column holds the date? The columns are {', '.join(d.columns)}")
    day = pd.to_datetime(d[dates], errors="coerce", format="mixed").dt.tz_localize(None) if d[dates].dtype == object or str(d[dates].dtype).startswith("str") else pd.to_datetime(d[dates].astype(str), errors="coerce")
    values = [c for c in d.columns if c not in (dates, names) and pd.api.types.is_numeric_dtype(d[c])][:WIDE]
    if not values:
        raise ValueError("No column holds numbers")
    out = pd.DataFrame({"date": day.dt.normalize(), "symbol": d[names].astype(str).map(normalize_symbol) if names in d.columns else "", **{c: d[c].astype(float) for c in values}})
    doubts = []
    if n := int(out["date"].isna().sum()):
        doubts.append(f"{n:,} rows have no readable date and were left out")
    out = out.dropna(subset=["date"]).sort_values(["symbol", "date"])
    if n := int((out["date"] > pd.Timestamp(date.today())).sum()):
        doubts.append(f"{n:,} rows are dated in the future. If the date is not the day it was published, a rule would read the future")
    if n := int(out.duplicated(["symbol", "date"]).sum()):
        doubts.append(f"{n:,} days are there twice; the last one is used")
        out = out.drop_duplicates(["symbol", "date"], keep="last")
    if len(out) and out["date"].dt.is_quarter_end.mean() > 0.8:
        doubts.append("Nearly all dates are ends of quarters. Figures are published weeks later: raise the lag, or use the day they came out")
    if not lag:
        doubts.append("With no lag a rule sees a value on its own day, before that day is over")
    if not len(out):
        raise ValueError("No rows are left")
    kept = _tables()
    v = kept.get(table, {}).get("version", 0) + 1
    path = ROOT / table / f"{v}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.reset_index(drop=True).to_parquet(path)
    kept[table] = {"version": v, "at": time.time(), "rows": len(out), "names": int(out["symbol"].nunique()) if names in d.columns else 0, "from": str(out["date"].min().date()), "to": str(out["date"].max().date()),
                   "columns": values, "lag": max(0, min(int(lag), 400)), "keep": max(1, min(int(keep), 5000)), "doubts": doubts, "fields": [f"{PREFIX}{table}_{c}" for c in values]}
    _put(kept)
    return {"name": table, **kept[table]}


def listing() -> list[dict]:
    return [{"name": k, **v} for k, v in sorted(_tables().items())]


def change(name: str, lag: int | None = None, keep: int | None = None, version: int | None = None) -> dict:
    kept = _tables()
    if name not in kept:
        raise KeyError("That table is gone")
    t = kept[name]
    if version is not None:
        if not (ROOT / name / f"{version}.parquet").is_file():
            raise KeyError("That version is gone")
        t["version"] = version
    t |= {k: max(lo, min(int(v), hi)) for k, v, lo, hi in (("lag", lag, 0, 400), ("keep", keep, 1, 5000)) if v is not None}
    _put(kept)
    return {"name": name, **t}


def drop(name: str) -> None:
    kept = _tables()
    if kept.pop(name, None) is None:
        raise KeyError("That table is gone")
    _put(kept)  # its files stay, so an old run can still be explained


def fields() -> dict[str, str]:
    return {f"{PREFIX}{t}_{c}": f"Your table {t}, {c.replace('_', ' ')}, known {d['lag']} session{'' if d['lag'] == 1 else 's'} after its date" for t, d in _tables().items() for c in d["columns"]}


def stamp() -> str:
    """Changes when any table does, so that a run knows which data it was made with."""
    kept = _tables()
    return "" if not kept else "+" + hashlib.sha256(repr([(k, v["version"], v["lag"], v["keep"]) for k, v in sorted(kept.items())]).encode()).hexdigest()[:6]


def onto(dates: pd.DatetimeIndex, symbols: tuple[str, ...]) -> dict[str, np.ndarray]:
    """Each column as (sessions x names), every value placed on the session it could first be used."""
    out = {}
    for t, d in _tables().items():
        path = ROOT / t / f"{d['version']}.parquet"
        if not path.is_file():
            continue
        f = pd.read_parquet(path)
        # the first session on or after the date, then `lag` sessions on
        at = dates.searchsorted(f["date"].to_numpy()) + d["lag"]
        fits = at < len(dates)
        f, at = f[fits], at[fits]
        shared = d["names"] == 0
        col = {s: i for i, s in enumerate(symbols)}
        where = np.zeros(len(f), int) if shared else f["symbol"].map(col).fillna(-1).to_numpy(int)
        for c in d["columns"]:
            m = np.full((len(dates), 1 if shared else len(symbols)), np.nan)
            v, ok = f[c].to_numpy(), where >= 0
            ok &= np.isfinite(v)
            m[at[ok], where[ok]] = v[ok]
            m = pd.DataFrame(m).ffill(limit=d["keep"]).to_numpy()
            out[f"{PREFIX}{t}_{c}"] = np.repeat(m, len(symbols), axis=1) if shared else m
    return out
