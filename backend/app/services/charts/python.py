"""Runs a Python script for the chart: checked by the rules of Build, in the same sandbox, on the bars the chart shows."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np

from app.services.studio_v3.core import pycode, strategy_tests

from . import bars

KIT = str(Path(__file__).with_name("kit.py"))


def wrong(source: str) -> dict[str, Any] | None:
    p = pycode.check(source, {}, modules={strategy_tests.RESEARCH, strategy_tests.FIXTURE}, entry=False)
    return {"ok": False, "error": {"message": p[0]["message"], "line": p[0]["line"], "col": p[0].get("column", 0) + 1, "end": p[0].get("end_column", 0) + 1}} if p else None


def run(source: str, symbol: str, tf: str, session: str = "regular", adjusted: bool = True, inputs: dict[str, Any] | None = None, limit: int = 5000, end: int | None = None) -> dict[str, Any]:
    if (bad := wrong(source)) is not None:
        return bad
    t0 = time.perf_counter()
    t = bars.get(symbol, tf, session, adjusted, None, end, limit)
    job = {"kit": KIT, "symbol": symbol, "tf": tf, "inputs": inputs or {}, "bars": {"t": t["time"].to_numpy(np.int64).tolist(), **{k[0]: [None if not np.isfinite(v) else float(v) for v in t[k].to_numpy(float)] for k in ("open", "high", "low", "close", "volume")}}}
    part = {"index": 0, "line": 1, "end": len(source.splitlines()) or 1}
    got = strategy_tests._child({"files": {"main.py": source}, "fixture": strategy_tests.FIXTURE, "cells": {"file": "main.py", "parts": [part], "only": True, "bars": {}, "chart": job}}, [])
    row, drawn = (got[0] if got else {"error": "The script stopped"}), next((g for g in got if g.get("ok")), None)
    if row.get("error") or drawn is None:
        said = str(row.get("error") or "The script stopped")
        return {"ok": False, "error": {"message": said.removeprefix("ValueError: "), "line": row.get("error_line") or 1, "col": 1, "end": 1}}
    last = int(t["time"].iloc[-1])
    return drawn | {"ms": round((time.perf_counter() - t0) * 1000, 1), "logs": [{"level": "info", "text": x, "bar": len(t) - 1, "time": last, "line": 1} for x in (row.get("stdout") or "").splitlines()[-2000:]]}
