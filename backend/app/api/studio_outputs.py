"""A finished run's outputs as data, and the reader's cards: charts, boards, order and templates. The page and agents use the same routes, so a chart either of them makes is the other's too."""

from __future__ import annotations

import csv
import io
import json
import re
import time
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3.core import store, strategy_tests
from app.services.studio_v3.registry import get_feature

router = APIRouter(prefix="/studio-v3")
PARTS = ("configs", "templates", "lens", "prefs", "pins", "settings", "portfolio", "portfolio_pages", "portfolio_views", "factors_common", "notes")  # what a browser keeps about cards
MOST = 4_000_000
KINDS = ("line", "area", "step", "stacked", "calendar", "bars", "hbars", "rank", "dumbbell", "ranges", "waterfall", "radar", "histogram", "box", "violin", "dots", "scatter", "heatmap", "treemap", "pivot", "table")


def _run(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (path := studio.RESULTS_DIR / f"{job_id}.json").is_file():
        raise HTTPException(404, "Unknown run")
    return json.loads(path.read_text())


def _tables(run: dict[str, Any]) -> dict[str, list[dict]]:
    """Every output that holds rows; a table wins over a chart of the same name."""
    return {k: v for part in ("charts", "tables") for k, v in (run.get(part) or {}).items() if isinstance(v, list) and v and isinstance(v[0], dict)}


@router.get("/jobs/{job_id}/outputs")
def outputs(job_id: str) -> list[dict[str, Any]]:
    """What a run holds: each output with its rows counted, its columns and what they mean."""
    run = _run(job_id)
    try:
        known = {o["key"]: o for o in get_feature(str(run.get("feature_id"))).OUTPUTS}
    except KeyError:
        known = {}
    return [{"key": k, "title": known.get(k, {}).get("label") or k.replace("_", " ").capitalize(), "rows": len(rows), "columns": list(dict.fromkeys(c for r in rows[:200] for c in r)), "fields": known.get(k, {}).get("fields") or {}} for k, rows in _tables(run).items()]


@router.get("/jobs/{job_id}/outputs/{key}")
def output(job_id: str, key: str, format: Literal["json", "csv", "xlsx"] = "json") -> Response:
    rows = _tables(_run(job_id)).get(key)
    if rows is None:
        raise HTTPException(404, f"The run has no output called {key}")
    if format == "json":
        return Response(json.dumps(rows), media_type="application/json")
    name = f'attachment; filename="{re.sub(r"[^A-Za-z0-9_-]", "_", key)}.{format}"'
    flat = [{k: json.dumps(v) if isinstance(v, dict | list) else v for k, v in r.items()} for r in rows]
    if format == "csv":
        text = io.StringIO()
        out = csv.DictWriter(text, list(dict.fromkeys(c for r in flat for c in r)))
        out.writeheader()
        out.writerows([{k: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" and v[:1] else v for k, v in r.items()} for r in flat])  # a spreadsheet must not run a cell
        return Response(text.getvalue(), media_type="text/csv", headers={"Content-Disposition": name})
    import pandas as pd

    book = io.BytesIO()
    pd.DataFrame(flat).to_excel(book, index=False, engine="xlsxwriter", sheet_name=key[:31])
    return Response(book.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": name})


class Script(BaseModel):
    code: str = Field(max_length=100_000)


@router.post("/jobs/{job_id}/outputs/python")
def python_output(job_id: str, script: Script) -> dict[str, Any]:
    """Runs a script on the run's tables in the sandbox: `tables["edge"]` is a DataFrame, and the last line is the answer."""
    return strategy_tests.on_tables(script.code, _tables(_run(job_id)))


def _kept() -> dict[str, dict[str, Any]]:
    return store.kv_get("cards", {}) or {}


@router.get("/cards")
def cards() -> dict[str, dict[str, Any]]:
    """The reader's cards by part, each with when it was last changed."""
    return _kept()


@router.put("/cards")
def put_cards(parts: dict[str, Any]) -> dict[str, float]:
    """Replaces the parts given and leaves the rest. Returns when each was changed."""
    if strange := set(parts) - set(PARTS):
        raise HTTPException(422, f"Cards have {', '.join(PARTS)}, not {', '.join(sorted(strange))}")
    if len(json.dumps(parts)) > MOST:
        raise HTTPException(413, "Cards are limited to 4 MB")
    now, kept = time.time(), _kept()
    store.kv_set("cards", {**kept, **{k: {"value": v, "at": now} for k, v in parts.items()}})
    return dict.fromkeys(parts, now)


class Chart(BaseModel):
    job_id: str
    title: str = Field("", max_length=120)
    span: Literal[4, 6, 8, 12] = 6
    config: dict[str, Any]


@router.post("/cards/boards/{board}")
def add_chart(board: str, chart: Chart, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Makes a chart of a run and puts it on a board, made if it is new. `config`: {kind, source, x, ys, group, …} as the page keeps it."""
    run, c = _run(chart.job_id), dict(chart.config)
    tables = _tables(run)
    if c.get("kind") not in KINDS:
        raise HTTPException(422, f"kind is one of {', '.join(KINDS)}")
    if c.get("source") not in tables:
        raise HTTPException(422, f"source is one of {', '.join(tables)}")
    known = {k for r in tables[c["source"]][:200] for k in r} | {f.get("name") for f in c.get("formulas") or []}
    if strange := [k for k in [c.get("x"), c.get("group"), *(c.get("ys") or [])] if k and k not in known and " @ " not in k]:
        raise HTTPException(422, f"{c['source']} has no column {', '.join(strange)}; it has {', '.join(sorted(k for k in known if k))}")
    card, kept = f"own:{uuid.uuid4().hex[:10]}", _kept()
    part = lambda k, empty: (kept.get(k) or {}).get("value") or empty
    pin = {"featureId": run["feature_id"], "card": card, "jobId": chart.job_id, "at": int(time.time() * 1000), "board": board.strip()[:60] or "Board", "span": chart.span}
    if chart.title:
        c["style"] = {**(c.get("style") or {}), "title": None}
        c["name"] = chart.title
    put_cards({"configs": {**part("configs", {}), f"{run['feature_id']}:{card}:": c}, "pins": [*part("pins", []), pin]})
    store.log(studio._actor(x_studio_actor), "add_chart", None, {"board": board, "card": card, "job": chart.job_id})
    return {"board": pin["board"], "card": card, "path": f"/studio/{ {'st01': 'backtest', 'st02': 'optimise', 'st03': 'validate', 'st05': 'live'}.get(run['feature_id'], 'validate')}?run={chart.job_id}&tab=board:{pin['board']}"}
