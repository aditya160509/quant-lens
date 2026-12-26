"""What the reader saves on the chart: layouts, lists, scripts, alerts. One small table, each kept version of a script beside it."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.services.portfolio_v2.core.data_loader import BACKEND_DATA

KINDS = ("layout", "list", "script", "alert", "template", "note", "workflow", "project", "drawing")
VERSIONS = 100
PATH = BACKEND_DATA / "charts.sqlite"


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS kept (id TEXT PRIMARY KEY, kind TEXT, name TEXT, doc TEXT, updated REAL, gone REAL)")
    con.execute("CREATE TABLE IF NOT EXISTS versions (id TEXT, at REAL, doc TEXT, note TEXT, PRIMARY KEY (id, at))")
    try:
        with con:
            yield con
    finally:
        con.close()


def _row(r: sqlite3.Row, whole: bool = True) -> dict[str, Any]:
    d = json.loads(r["doc"])
    return {"id": r["id"], "kind": r["kind"], "name": r["name"], "updated": r["updated"]} | ({"doc": d} if whole else {"about": {k: d[k] for k in ("title", "type", "symbol", "count", "lines", "on") if k in d}})


def listing(kind: str, whole: bool = False) -> list[dict[str, Any]]:
    with db() as con:
        return [_row(r, whole) for r in con.execute("SELECT * FROM kept WHERE kind=? AND gone IS NULL ORDER BY updated DESC", (kind,))]


def one(kid: str) -> dict[str, Any]:
    with db() as con:
        r = con.execute("SELECT * FROM kept WHERE id=? AND gone IS NULL", (kid,)).fetchone()
    if r is None:
        raise KeyError("This is no longer kept")
    return _row(r)


def save(kind: str, name: str, doc: dict[str, Any], kid: str | None = None, note: str = "") -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"Nothing of the kind {kind} is kept here")
    text = json.dumps(doc, allow_nan=False)
    if len(text) > 4_000_000:
        raise ValueError("This is too large to keep")
    kid, now = kid or uuid.uuid4().hex[:12], time.time()
    with db() as con:
        old = con.execute("SELECT doc, kind FROM kept WHERE id=?", (kid,)).fetchone()
        if old and old["kind"] != kind:
            raise ValueError("Something else is kept under this id")
        if kind == "script" and (old is None or json.loads(old["doc"]).get("source") != doc.get("source")):
            con.execute("INSERT INTO versions VALUES (?,?,?,?)", (kid, now, text, note[:200]))
            con.execute("DELETE FROM versions WHERE id=? AND at NOT IN (SELECT at FROM versions WHERE id=? ORDER BY note != '' DESC, at DESC LIMIT ?)", (kid, kid, VERSIONS))
        con.execute("INSERT INTO kept VALUES (?,?,?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET name=excluded.name, doc=excluded.doc, updated=excluded.updated, gone=NULL", (kid, kind, name.strip()[:120] or "Untitled", text, now))
    return one(kid)


def drop(kid: str) -> None:
    with db() as con:
        con.execute("UPDATE kept SET gone=? WHERE id=?", (time.time(), kid))


def back(kid: str) -> dict[str, Any]:
    with db() as con:
        con.execute("UPDATE kept SET gone=NULL WHERE id=?", (kid,))
    return one(kid)


def versions(kid: str) -> list[dict[str, Any]]:
    with db() as con:
        return [{"at": r["at"], "note": r["note"], "doc": json.loads(r["doc"])} for r in con.execute("SELECT * FROM versions WHERE id=? ORDER BY at DESC", (kid,))]
