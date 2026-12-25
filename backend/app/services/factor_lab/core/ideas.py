"""Factors of the reader's own, with every version kept, the files of scores they brought, and how many ways each was tried. One SQLite file."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from functools import lru_cache
from io import StringIO
from typing import Any

import numpy as np
import pandas as pd

from app.services.portfolio_v2.core import importer
from app.services.portfolio_v2.core.data_loader import BACKEND_DATA, normalize_symbol

DB_PATH = BACKEND_DATA / "factor_lab" / "ideas.sqlite"
_LOCK = threading.Lock()
_SCHEMA = """
CREATE TABLE IF NOT EXISTS ideas (id TEXT PRIMARY KEY, name TEXT NOT NULL, created REAL, updated REAL, frozen REAL, trashed REAL);
CREATE TABLE IF NOT EXISTS versions (idea TEXT, n INTEGER, payload TEXT NOT NULL, changed TEXT, at REAL, PRIMARY KEY (idea, n));
CREATE TABLE IF NOT EXISTS tries (idea TEXT, hash TEXT, sharpe REAL, at REAL, PRIMARY KEY (idea, hash));
CREATE TABLE IF NOT EXISTS files (id TEXT PRIMARY KEY, name TEXT, kind TEXT, doc TEXT, at REAL);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
"""
NEW = "new"  # tries made before an idea is saved are counted here
JUDGE = ("have", "more_tries", "idea")  # settings that do not change the factor


class Frozen(ValueError):
    """A factor that is being followed cannot be edited."""


@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        try:
            con.executescript(_SCHEMA)
            yield con
            con.commit()
        finally:
            con.close()


def design_only(payload: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in sorted(payload.items()) if k not in JUDGE and v not in (None, "")}


def hashed(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(design_only(payload), sort_keys=True).encode()).hexdigest()[:16]


# --- tries -------------------------------------------------------------------


def tries(idea: str, payload: dict[str, Any]) -> tuple[int, float]:
    """How many different factors were tried under this idea, this one among them, and how far apart their yearly Sharpe ratios are."""
    with db() as con:
        rows = con.execute("SELECT hash, sharpe FROM tries WHERE idea = ?", (idea or NEW,)).fetchall()
    known = [r["sharpe"] for r in rows if r["sharpe"] is not None]
    return len({r["hash"] for r in rows} | {hashed(payload)}), float(np.std(known, ddof=1)) if len(known) >= 5 else 0.5


def tried(idea: str, payload: dict[str, Any], sharpe: float | None) -> None:
    with db() as con:
        con.execute("INSERT INTO tries VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET sharpe = excluded.sharpe", (idea or NEW, hashed(payload), sharpe, time.time()))


def fresh() -> None:
    """A new idea starts with no tries."""
    with db() as con:
        con.execute("DELETE FROM tries WHERE idea = ?", (NEW,))


# --- ideas -------------------------------------------------------------------


def _row(con, r: sqlite3.Row, full: bool = False) -> dict[str, Any]:
    v = con.execute("SELECT * FROM versions WHERE idea = ? ORDER BY n DESC", (r["id"],)).fetchall()
    out = {"id": r["id"], "name": r["name"], "created": r["created"], "updated": r["updated"], "frozen": r["frozen"], "version": v[0]["n"], "payload": json.loads(v[0]["payload"]), "tries": con.execute("SELECT COUNT(*) c FROM tries WHERE idea = ?", (r["id"],)).fetchone()["c"]}
    if full:
        out["versions"] = [{"n": x["n"], "payload": json.loads(x["payload"]), "changed": json.loads(x["changed"]), "at": x["at"]} for x in v]
    return out


def listing() -> list[dict[str, Any]]:
    with db() as con:
        return [_row(con, r) for r in con.execute("SELECT * FROM ideas WHERE trashed IS NULL ORDER BY updated DESC").fetchall()]


def get(iid: str) -> dict[str, Any]:
    with db() as con:
        r = con.execute("SELECT * FROM ideas WHERE id = ? AND trashed IS NULL", (iid,)).fetchone()
        if r is None:
            raise KeyError("No such factor")
        return _row(con, r, True)


def _named(name: str) -> str:
    if not name.strip():
        raise ValueError("Give the factor a name")
    return name.strip()[:80]


def create(name: str, payload: dict[str, Any], tries_of: str = NEW) -> dict[str, Any]:
    """A saved factor. The tries made on the way to it come along."""
    iid, now, name = uuid.uuid4().hex[:12], time.time(), _named(name)
    kept = {k: v for k, v in payload.items() if k != "idea"}
    with db() as con:
        con.execute("INSERT INTO ideas VALUES (?,?,?,?,NULL,NULL)", (iid, name, now, now))
        con.execute("INSERT INTO versions VALUES (?,1,?,'[]',?)", (iid, json.dumps(kept), now))
        con.execute("INSERT OR IGNORE INTO tries SELECT ?, hash, sharpe, at FROM tries WHERE idea = ?", (iid, tries_of))
        if tries_of == NEW:
            con.execute("DELETE FROM tries WHERE idea = ?", (NEW,))
    return get(iid)


def save(iid: str, payload: dict[str, Any] | None = None, name: str | None = None) -> dict[str, Any]:
    """A new version when a setting is another one, with what changed; or only another name."""
    now = get(iid)
    with db() as con:
        if name is not None:
            con.execute("UPDATE ideas SET name = ?, updated = ? WHERE id = ?", (_named(name), time.time(), iid))
        if payload is not None:
            if now["frozen"]:
                raise Frozen("This factor is being followed, so it cannot be changed. Copy it to go on")
            kept, was = {k: v for k, v in payload.items() if k != "idea"}, now["payload"]
            changed = [{"key": k, "was": was.get(k), "now": kept.get(k)} for k in dict.fromkeys([*was, *kept]) if was.get(k) != kept.get(k)]
            if changed:
                con.execute("INSERT INTO versions VALUES (?,?,?,?,?)", (iid, now["version"] + 1, json.dumps(kept), json.dumps(changed), time.time()))
                con.execute("UPDATE ideas SET updated = ? WHERE id = ?", (time.time(), iid))
    return get(iid)


def freeze(iid: str) -> dict[str, Any]:
    """Follow it from today. Days before this one no longer count for it."""
    if get(iid)["frozen"]:
        raise ValueError("It is being followed already")
    with db() as con:
        con.execute("UPDATE ideas SET frozen = ? WHERE id = ?", (time.time(), iid))
    return get(iid)


def trash(iid: str, back: bool = False) -> None:
    with db() as con:
        if not con.execute("UPDATE ideas SET trashed = ? WHERE id = ?", (None if back else time.time(), iid)).rowcount:
            raise KeyError("No such factor")


# --- files -------------------------------------------------------------------


def _day(texts: list[str]) -> list[str | None]:
    unique = list(dict.fromkeys(texts))  # a day stands once for every name
    of = dict(zip(unique, importer._dates(unique), strict=True))
    return [of[t] for t in texts]


def read_file(data: bytes | str, known: set[str]) -> dict[str, Any]:
    """A file of scores (a name, a date, a score, or names across the top) or of one factor's returns (a date and a return), with each row that could not be read."""
    rows = [r for r in importer.cells(data) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("The file has no rows")
    head, body = [c.strip().lower() for c in rows[0]], rows[1:]
    if len(body) > 3_000_000:
        raise ValueError("The file has more than three million rows")
    wide = len(head) >= 3 and sum(normalize_symbol(c) in known for c in head[1:] if c) >= max(2, 0.5 * len(head[1:]))
    problems: list[dict[str, Any]] = []

    def bad(row: int, why: str) -> None:
        problems.append({"row": row + 2, "why": why})

    if wide:
        names = [normalize_symbol(c) for c in head[1:]]
        dates = _day([r[0] for r in body])
        out = []
        for j, n in enumerate(names):
            if n not in known:
                problems.append({"row": 1, "why": f"No prices for {rows[0][j + 1].strip() or 'a column without a name'}"})
        for i, (r, d) in enumerate(zip(body, dates, strict=True)):
            if d is None:
                bad(i, f"“{r[0]}” is not a date")
                continue
            out += [(n, d, v) for n, c in zip(names, r[1:], strict=False) if n in known and (v := importer.number(c)) is not None]
        table, columns = pd.DataFrame(out, columns=["name", "date", "score"]), {"date": rows[0][0], "names": f"{sum(n in known for n in names)} columns"}
        kind = "scores"
    else:
        width = max(len(r) for r in rows)
        cols = [[r[j].strip() if j < len(r) else "" for r in body] for j in range(width)]
        test = [c[:200] for c in cols]
        full = lambda c: max(sum(bool(x) for x in c), 1)
        dated = [sum(x is not None for x in _day(c)) / full(c) for c in test]
        named = [sum(normalize_symbol(x) in known for x in c if x) / full(c) for c in test]
        when = max(range(width), key=lambda j: dated[j])
        who = max(range(width), key=lambda j: named[j] if j != when else -1)
        if dated[when] < 0.5:
            raise ValueError("No column holds dates")
        kind = "scores" if named[who] >= 0.3 else "returns"
        used = {when, who} if kind == "scores" else {when}
        what = max((j for j in range(width) if j not in used), key=lambda j: (any(w in (head[j] if j < len(head) else "") for w in ("score", "value", "signal", "return", "ret")), sum(importer.number(x) is not None for x in test[j])), default=None)
        if what is None or not any(importer.number(x) is not None for x in test[what]):
            raise ValueError("No column holds numbers")
        dates, out = _day(cols[when]), []
        for i, d in enumerate(dates):
            v = importer.number(cols[what][i])
            n = normalize_symbol(cols[who][i]) if kind == "scores" else ""
            if d is None:
                bad(i, f"“{cols[when][i]}” is not a date")
            elif v is None:
                bad(i, f"“{cols[what][i]}” is not a number")
            elif kind == "scores" and n not in known:
                bad(i, f"No prices for {cols[who][i] or 'a row without a name'}")
            else:
                out.append((n, d, v / 100 if kind == "returns" and cols[what][i].endswith("%") else v))
        table = pd.DataFrame(out, columns=["name", "date", "score"])
        columns = {"date": rows[0][when], **({"name": rows[0][who]} if kind == "scores" else {}), kind.removesuffix("s"): rows[0][what]}
    if table.empty:
        raise ValueError(f"No row could be read. The first problem: row {problems[0]['row']}, {problems[0]['why']}" if problems else "No row could be read")
    twice = int(table.duplicated(["name", "date"]).sum())
    if twice:
        problems.append({"row": None, "why": f"{twice} rows give a second figure for the same day. The last one is used"})
    table = table.drop_duplicates(["name", "date"], keep="last").sort_values(["name", "date"]).reset_index(drop=True)
    if kind == "returns" and table["score"].abs().median() > 0.2:
        table["score"] /= 100
        problems.append({"row": None, "why": "The returns look like percent and are read so"})
    return {"kind": kind, "table": table, "columns": columns, "problems": problems[:200], "problem_count": len(problems), "rows": len(table), "names": int(table["name"].nunique()), "from": str(table["date"].min()), "to": str(table["date"].max())}


def keep_file(name: str, got: dict[str, Any]) -> dict[str, Any]:
    fid = uuid.uuid4().hex[:12]
    said = {k: v for k, v in got.items() if k != "table"}
    with db() as con:
        con.execute("INSERT INTO files VALUES (?,?,?,?,?)", (fid, name[:120], got["kind"], json.dumps({"csv": got["table"].to_csv(index=False), **said}), time.time()))
    return {"id": fid, "name": name[:120], **said}


@lru_cache(maxsize=8)
def _file(fid: str) -> pd.DataFrame:
    with db() as con:
        r = con.execute("SELECT doc FROM files WHERE id = ?", (fid,)).fetchone()
    if r is None:
        raise ValueError("That file is not kept here any more")
    t = pd.read_csv(StringIO(json.loads(r["doc"])["csv"]), keep_default_na=False, na_values={"score": [""]})  # a company called NA is a name
    t["date"] = pd.to_datetime(t["date"])
    return t


def file(fid: str) -> pd.DataFrame:
    return _file(fid)


def drop_file(fid: str) -> None:
    with db() as con:
        if not con.execute("DELETE FROM files WHERE id = ?", (fid,)).rowcount:
            raise KeyError("That file is not kept here")
    _file.cache_clear()


def files() -> list[dict[str, Any]]:
    with db() as con:
        rows = con.execute("SELECT * FROM files ORDER BY at DESC").fetchall()
    return [{"id": r["id"], "name": r["name"], "kind": r["kind"], "at": r["at"], **{k: v for k, v in json.loads(r["doc"]).items() if k in ("rows", "names", "from", "to", "columns", "problems", "problem_count")}} for r in rows]


# --- the reader's own defaults and lines -------------------------------------


def kv(key: str, value: Any = None) -> Any:
    with db() as con:
        if value is not None:
            con.execute("INSERT INTO kv VALUES (?,?) ON CONFLICT DO UPDATE SET value = excluded.value", (key, json.dumps(value)))
            return value
        r = con.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return json.loads(r["value"]) if r else None
