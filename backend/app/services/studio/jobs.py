"""Jobs of every lab: two at a time, in the order asked, kept in a small database so a restart or a second server still knows them."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

TERMINAL = {"completed", "failed", "cancelled", "partial"}


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _moved(job: dict[str, Any], status: str, **patch: Any) -> dict[str, Any]:
    percent = 0 if status == "queued" else 100 if status in TERMINAL else 50
    now = _now()
    return {**job, "status": status, "updated_at": now, "progress": {"percent": percent, "message": status}, **({"started_at": now} if status == "running" else {}), **patch}


def _taken_in(old: dict[str, Any]) -> dict[str, Any]:
    """A job of the older file, with when it started in place of its list of events."""
    began = next((e["at"] for e in old.get("events", []) if e["status"] == "running"), None)
    return {**{k: v for k, v in old.items() if k != "events"}, "started_at": began}


class JobStore:
    def __init__(self, path: Path) -> None:
        self.path = path  # the older form, one file of every job, taken in once
        self._lock = threading.RLock()
        self._db: sqlite3.Connection | None = None
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="job")
        self._waiting: list[tuple[str, Future[Any], Callable[[], Any]]] = []

    def _open(self) -> sqlite3.Connection:
        if self._db is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            file = self.path.with_suffix(".sqlite")
            db = sqlite3.connect(file, timeout=30, check_same_thread=False, isolation_level=None)
            os.chmod(file, 0o600)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'jobs'").fetchone():
                db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, status TEXT, body TEXT)")
                db.execute("CREATE INDEX by_status ON jobs (status)")
                if self.path.exists():
                    old = json.loads(self.path.read_text(encoding="utf-8")).get("jobs", {})
                    db.executemany("INSERT INTO jobs VALUES (?, ?, ?)", [(k, j["status"], json.dumps(_taken_in(j))) for k, j in old.items()])
            db.execute("COMMIT")
            self._db = db
        return self._db

    def _change(self, job_id: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any] | None:
        """The job after `change`. One that is over never changes again, and one whose server is gone has failed."""
        with self._lock:
            db = self._open()
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT body FROM jobs WHERE id = ?", (job_id,)).fetchone()
                job = json.loads(row[0]) if row else None
                if job and job["status"] not in TERMINAL:
                    after = change(job) if _alive(job.get("pid")) else _moved(job, "failed", error="Interrupted by a server restart")
                    if after is not job:
                        job = after
                        db.execute("UPDATE jobs SET status = ?, body = ? WHERE id = ?", (job["status"], json.dumps(job), job_id))
                return job
            finally:
                db.execute("COMMIT")

    def create(self, *, job_type: str, params: dict[str, Any]) -> dict[str, Any]:
        now = _now()
        job = _moved({"job_id": uuid.uuid4().hex, "type": job_type, "pid": os.getpid(), "created_at": now, "params": params, "result": None, "error": None}, "queued", updated_at=now)
        body = json.dumps(job)
        with self._lock:
            self._open().execute("INSERT INTO jobs VALUES (?, 'queued', ?)", (job["job_id"], body))
        return json.loads(body)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._open().execute("SELECT body FROM jobs WHERE id = ?", (job_id,)).fetchone()
        job = json.loads(row[0]) if row else None
        return job if not job or job["status"] in TERMINAL or _alive(job.get("pid")) else self._change(job_id, lambda j: j)

    def having(self, *status: str) -> list[dict[str, Any]]:
        """Every job, or those in one of these states."""
        with self._lock:
            where = f"WHERE status IN ({','.join('?' * len(status))})" if status else ""
            rows = self._open().execute(f"SELECT body FROM jobs {where} ORDER BY rowid", status).fetchall()  # noqa: S608 only marks
        return [json.loads(r[0]) for r in rows]

    def update(self, job_id: str, *, status: str | None = None, **patch: Any) -> dict[str, Any] | None:
        return self._change(job_id, lambda j: _moved(j, status, **patch) if status else {**j, **patch, "updated_at": _now()})

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        return self.update(job_id, status="cancelled")

    def submit(self, job_id: str, fn: Callable[..., Any], *args: Any) -> Future[Any]:
        future: Future[Any] = Future()
        with self._lock:
            self._waiting.append((job_id, future, lambda: self._run(job_id, fn, *args)))
            self._executor.submit(self._run_next)
        return future

    def _run_next(self) -> None:
        with self._lock:
            _, future, work = self._waiting.pop(0)
        try:
            future.set_result(work())
        except BaseException as exc:  # noqa: BLE001
            future.set_exception(exc)

    def waiting(self) -> list[str]:
        """Jobs not started yet, next one first."""
        with self._lock:
            return [w[0] for w in self._waiting]

    def run_first(self, job_id: str) -> bool:
        """Moves a waiting job to the front of the line."""
        with self._lock:
            i = next((i for i, w in enumerate(self._waiting) if w[0] == job_id), None)
            if i is not None:
                self._waiting.insert(0, self._waiting.pop(i))
            return i is not None

    def _run(self, job_id: str, fn: Callable[..., Any], *args: Any) -> dict[str, Any] | None:
        job = self.update(job_id, status="running")
        if job is None:
            raise KeyError(job_id)
        if job["status"] != "running":  # cancelled while it waited
            return job
        try:
            return self.update(job_id, status="completed", result=fn(*args))
        except Exception as exc:  # noqa: BLE001
            return self.update(job_id, status="failed", error=str(exc)[:500])
