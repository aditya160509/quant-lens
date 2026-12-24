"""Finished settings on disk, so a slow sweep survives a restart or a crash (O-136, O-142). One SQLite file, the least used dropped first."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import threading
import time

import numpy as np

from app.services.screener_v2.core.data_loader import BACKEND_DATA

PATH = BACKEND_DATA / "studio_v3" / "settings.sqlite"
MOST = 400_000_000  # bytes


class Shelf:
    def __init__(self):
        self._lock, self._puts = threading.Lock(), 0

    def _open(self) -> sqlite3.Connection:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(PATH, timeout=5)
        con.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, body BLOB, size INTEGER, used REAL)")
        return con

    def get(self, key: tuple) -> dict | None:
        name = hashlib.sha256(repr(key).encode()).hexdigest()
        with self._lock:
            con = self._open()
            try:
                row = con.execute("SELECT body FROM settings WHERE key = ?", (name,)).fetchone()
                if row:
                    con.execute("UPDATE settings SET used = ? WHERE key = ?", (time.time(), name))
                    con.commit()
            finally:
                con.close()
        if not row:
            return None
        with np.load(io.BytesIO(row[0]), allow_pickle=False) as z:
            return {**json.loads(str(z["rest"])), "returns": z["returns"], "equity": z["equity"]}

    def put(self, key: tuple, cell: dict) -> None:
        body = io.BytesIO()
        np.savez_compressed(body, returns=cell["returns"], equity=cell["equity"], rest=np.array(json.dumps({k: cell[k] for k in ("m", "oos", "trades")})))
        with self._lock:
            con = self._open()
            try:
                con.execute("INSERT OR REPLACE INTO settings VALUES (?,?,?,?)", (hashlib.sha256(repr(key).encode()).hexdigest(), body.getvalue(), body.tell(), time.time()))
                self._puts += 1
                if self._puts % 200 == 0:
                    over = (con.execute("SELECT SUM(size) FROM settings").fetchone()[0] or 0) - MOST
                    for name, size in con.execute("SELECT key, size FROM settings ORDER BY used").fetchall() if over > 0 else []:
                        con.execute("DELETE FROM settings WHERE key = ?", (name,))
                        over -= size
                        if over <= 0:
                            break
                con.commit()
            finally:
                con.close()
