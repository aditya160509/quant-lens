"""A small database of one lab, opened for a few statements and closed again."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


@contextmanager
def opened(path: Path, schema: str, lock: Any) -> Iterator[sqlite3.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock:
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        try:
            con.executescript(schema)
            yield con
            con.commit()
        finally:
            con.close()
