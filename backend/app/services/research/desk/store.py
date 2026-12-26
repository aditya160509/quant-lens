"""Projects, their tables, runs, papers and library on disk. Files stay as they came; everything made from them can be made again."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any

import pandas as pd

from app.services.shared.prices import BACKEND_DATA
from app.services.shared.sqlite import opened

from ..studies.base import Cannot, Frame
from . import cleaning, reading

ROOT = BACKEND_DATA / "research"
SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT, kind TEXT, state TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS tables (id TEXT PRIMARY KEY, project TEXT, name TEXT, file TEXT, sheets TEXT, sheet TEXT, info TEXT, steps TEXT, print TEXT, source TEXT, created REAL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, project TEXT, study TEXT, tab TEXT, options TEXT, answer TEXT, print TEXT, title TEXT, note TEXT, mark TEXT, seconds REAL, created REAL);
CREATE TABLE IF NOT EXISTS papers (project TEXT PRIMARY KEY, doc TEXT, setup TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS versions (id INTEGER PRIMARY KEY, project TEXT, doc TEXT, words INTEGER, at REAL);
CREATE TABLE IF NOT EXISTS refs (id TEXT PRIMARY KEY, project TEXT, key TEXT, csl TEXT, mine TEXT, file TEXT, text TEXT, created REAL);
CREATE TABLE IF NOT EXISTS links (token TEXT PRIMARY KEY, project TEXT, role TEXT, name TEXT, created REAL, seen REAL);
CREATE TABLE IF NOT EXISTS groups (code TEXT PRIMARY KEY, secret TEXT, name TEXT, task TEXT, project TEXT, exercise INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS comments (id TEXT PRIMARY KEY, project TEXT, place TEXT, who TEXT, text TEXT, done INTEGER, at REAL);
CREATE TABLE IF NOT EXISTS diary (id INTEGER PRIMARY KEY, project TEXT, what TEXT, said TEXT, place TEXT, at REAL);
CREATE INDEX IF NOT EXISTS runs_of ON runs(project, created);
CREATE INDEX IF NOT EXISTS diary_of ON diary(project, at);
"""
_LOCK = threading.RLock()
_JSON = {"state", "sheets", "info", "steps", "options", "answer", "doc", "setup", "csl", "mine"}
_frames: OrderedDict[str, tuple[Frame, list[dict[str, Any]]]] = OrderedDict()
KEEP = 12  # cleaned tables held in memory


def db() -> Any:
    return opened(ROOT / "desk.sqlite", SCHEMA, _LOCK)


def _row(r: Any) -> dict[str, Any]:
    return {k: (json.loads(r[k]) if k in _JSON and r[k] is not None else r[k]) for k in r.keys()}


def rows(sql: str, *args: Any) -> list[dict[str, Any]]:
    with db() as c:
        return [_row(r) for r in c.execute(sql, args).fetchall()]


def one(table: str, id: str, key: str = "id") -> dict[str, Any]:
    got = rows(f"SELECT * FROM {table} WHERE {key} = ?", id)  # noqa: S608  table and key are written in this file
    if not got:
        raise KeyError({"projects": "This project is not here", "tables": "This table is not here", "runs": "This run is not here", "refs": "This paper is not here"}.get(table, "Not found"))
    return got[0]


def put(table: str, values: dict[str, Any]) -> None:
    v = {k: json.dumps(x, ensure_ascii=False) if k in _JSON else x for k, x in values.items()}
    with db() as c:
        c.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", list(v.values()))  # noqa: S608


def change(table: str, id: str, key: str = "id", **values: Any) -> None:
    v = {k: json.dumps(x, ensure_ascii=False) if k in _JSON else x for k, x in values.items()}
    with db() as c:
        c.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in v)} WHERE {key} = ?", [*v.values(), id])  # noqa: S608


def run_sql(sql: str, *args: Any) -> None:
    with db() as c:
        c.execute(sql, args)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def tell(project: str, what: str, said: str, place: str = "") -> None:
    """A line in the diary. The same thing done again within ten minutes changes the line instead of adding one."""
    now = time.time()
    with db() as c:
        last = c.execute("SELECT id FROM diary WHERE project = ? AND what = ? AND place = ? AND at > ? ORDER BY at DESC LIMIT 1", (project, what, place, now - 600)).fetchone()
        if last and place:
            c.execute("UPDATE diary SET said = ?, at = ? WHERE id = ?", (said, now, last["id"]))
        else:
            c.execute("INSERT INTO diary (project, what, said, place, at) VALUES (?, ?, ?, ?, ?)", (project, what, said, place, now))
        c.execute("UPDATE projects SET updated = ? WHERE id = ?", (now, project))


# --- projects ----------------------------------------------------------------


def create(name: str, kind: str = "thesis", **state: Any) -> dict[str, Any]:
    p = {"id": new_id(), "name": name.strip()[:120] or "Untitled", "kind": kind, "state": state, "created": time.time(), "updated": time.time()}
    put("projects", p)
    return p


def projects() -> list[dict[str, Any]]:
    out = rows("SELECT p.*, (SELECT COUNT(*) FROM tables t WHERE t.project = p.id) AS tables, (SELECT COUNT(*) FROM runs r WHERE r.project = p.id) AS runs, (SELECT words FROM versions v WHERE v.project = p.id ORDER BY at DESC LIMIT 1) AS words FROM projects p ORDER BY updated DESC")
    return out


def remove_project(id: str) -> None:
    one("projects", id)
    for t in rows("SELECT id FROM tables WHERE project = ?", id):
        remove_table(t["id"])
    for r in rows("SELECT file FROM refs WHERE project = ?", id):
        if r["file"]:
            (ROOT / "library" / r["file"]).unlink(missing_ok=True)
    for t in ("runs", "papers", "versions", "refs", "links", "comments", "diary", "groups"):
        run_sql(f"DELETE FROM {t} WHERE project = ?", id)  # noqa: S608
    run_sql("DELETE FROM projects WHERE id = ?", id)


# --- tables --------------------------------------------------------------------


def _path(id: str) -> Path:
    return ROOT / "tables" / f"{id}.parquet"


def add_table(project: str, name: str, df: pd.DataFrame, info: dict[str, Any], steps: list[dict[str, Any]], sheets: list[str] | None = None, sheet: str | None = None, source: str = "", file: str = "") -> dict[str, Any]:
    one("projects", project)
    id = new_id()
    _path(id).parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(_path(id), index=False)
    t = {"id": id, "project": project, "name": name[:120], "file": file, "sheets": sheets or [], "sheet": sheet or "", "info": info, "steps": steps, "print": hashlib.sha256(_path(id).read_bytes()).hexdigest()[:16], "source": source, "created": time.time()}
    put("tables", t)
    tell(project, "data", f"Added {name}, {len(df):,} rows and {len(df.columns)} columns", id)
    return t


def add_file(project: str, name: str, data: bytes, sheet: str | None = None) -> dict[str, Any]:
    df, info, sheets = reading.open_file(name, data, sheet)
    info, steps = reading.look(df, info)
    kept = f"{new_id()}{Path(name).suffix.lower()[:9]}"
    (ROOT / "files").mkdir(parents=True, exist_ok=True)
    (ROOT / "files" / kept).write_bytes(data)
    return add_table(project, Path(name).stem, df, info, [{**s, "why": "read"} for s in steps], sheets, sheet or (sheets[0] if sheets else None), name, kept)


def remove_table(id: str) -> None:
    t = one("tables", id)
    _path(id).unlink(missing_ok=True)
    if t["file"] and not rows("SELECT id FROM tables WHERE file = ? AND id != ?", t["file"], id):
        (ROOT / "files" / t["file"]).unlink(missing_ok=True)
    run_sql("DELETE FROM tables WHERE id = ?", id)
    run_sql("UPDATE runs SET tab = '' WHERE tab = ?", id)


def print_of(t: dict[str, Any], seen: frozenset[str] = frozenset()) -> str:
    """The fingerprint of a table as cleaned: its file, its steps and any table joined to it."""
    parts = [t["print"], json.dumps([{k: v for k, v in s.items() if k != "why"} for s in t["steps"] if not s.get("off")], sort_keys=True)]
    for s in t["steps"]:
        if s.get("op") == "join" and not s.get("off") and s["table"] not in seen:
            other = rows("SELECT * FROM tables WHERE id = ?", s["table"])
            parts.append(print_of(other[0], seen | {t["id"]}) if other else "gone")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def frame(id: str, seen: frozenset[str] = frozenset(), opened: bool = False) -> tuple[Frame, list[dict[str, Any]]]:
    """The table after its steps, and what each step did. `opened` gives the rows that were sealed, and only those."""
    if id in seen:
        raise Cannot("Two tables are joined to each other")
    t = one("tables", id)
    key = f"{id}:{print_of(t)}:{opened}"
    with _LOCK:
        if key in _frames:
            _frames.move_to_end(key)
            return _frames[key]
    got = cleaning.run(pd.read_parquet(_path(id)), t["info"], t["steps"], lambda other: frame(other, seen | {id})[0], opened)
    with _LOCK:
        _frames[key] = got
        while len(_frames) > KEEP:
            _frames.popitem(last=False)
    return got


def raw(id: str) -> pd.DataFrame:
    return pd.read_parquet(_path(id))
