"""A finished backtest asked, compared, named, exported and brought in from elsewhere. The page and agents use the same routes."""

from __future__ import annotations

import io
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3.core import against, asks, bring, data, fields, store

router = APIRouter(prefix="/studio-v3")


@router.get("/asks")
def questions() -> dict[str, Any]:
    """Every question with its settings and what its answer's columns mean."""
    return {"settings": asks.described(), "outputs": {k: fields.of(k) for k in asks.OUTPUTS}, "held": asks.HOLDS}


class Ask(BaseModel):
    options: dict[str, Any] = Field(default_factory=dict)


@router.post("/jobs/{job_id}/ask/{key}")
def ask(job_id: str, key: str, request: Ask) -> dict[str, Any]:
    """One question of a finished backtest. It trades the run's own strategy on its own names, dates and costs, and never reads the hold-out."""
    if key not in asks.ASKS:
        raise HTTPException(404, f"There is no question called {key}")
    run = studio._stored(job_id)
    if run.get("feature_id") != "st01":
        raise HTTPException(422, "Only a backtest can be asked")
    return studio._asked(asks.ask, run, key, request.options)


@router.get("/jobs/{job_id}/against/{other}")
def compare(job_id: str, other: str) -> dict[str, Any]:
    """Two runs side by side: settings that differ, every statistic, and the trades that only one of them has."""
    a, b = studio._stored(job_id), studio._stored(other)
    if {a.get("feature_id"), b.get("feature_id")} != {"st01"}:
        raise HTTPException(422, "Only two backtests can be compared")
    return studio._asked(against.compare, a, b)


@router.get("/strategies/{sid}/runs")
def history(sid: str, limit: int = 200) -> dict[str, Any]:
    """Every kept backtest of a strategy, newest first, with the reader's name, note and star. `sid` "imported" lists the records brought in from files."""
    notes = store.kv_get("run_notes", {}) or {}
    rows = store.runs_of(None if sid == "imported" else sid, "st01", min(max(limit, 1), 1000))
    return {"runs": [{**r, **notes.get(r["job_id"], {})} for r in rows if (studio.RESULTS_DIR / f"{r['job_id']}.json").is_file()]}


class Note(BaseModel):
    name: str | None = Field(None, max_length=120)
    note: str | None = Field(None, max_length=4000)
    star: bool | None = None


@router.get("/jobs/{job_id}/note")
def note_of(job_id: str) -> dict[str, Any]:
    return (store.kv_get("run_notes", {}) or {}).get(job_id, {})


@router.put("/jobs/{job_id}/note")
def annotate(job_id: str, note: Note) -> dict[str, Any]:
    """The reader's name, note and star for a run. Fields left out stay; empty ones are cleared."""
    studio._stored(job_id)
    notes = store.kv_get("run_notes", {}) or {}
    kept = {**notes.get(job_id, {}), **note.model_dump(exclude_none=True)}
    kept = {k: v for k, v in kept.items() if v}
    store.kv_set("run_notes", {**{k: v for k, v in notes.items() if k != job_id}, **({job_id: kept} if kept else {})})
    return kept


@router.get("/jobs/{job_id}/workbook.xlsx")
def workbook(job_id: str) -> Response:
    """The whole run as one Excel file: the statistics and settings first, then a sheet for every output."""
    import pandas as pd

    run = studio._stored(job_id)
    m, book = run["meta"], io.BytesIO()
    tables = {k: v for part in ("tables", "charts") for k, v in (run.get(part) or {}).items() if isinstance(v, list) and v and isinstance(v[0], dict)}
    first = [k for k in ("statistics", "run_settings", "trades", "equity_curve", "years") if k in tables]
    with pd.ExcelWriter(book, engine="xlsxwriter", engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}}) as out:
        about = [("Run", m["headline"]), ("Strategy", m["strategy"]["name"]), ("Version", m["strategy"]["version"]), ("From", m["period"][0]), ("To", m["period"][1]), ("Run hash", m["run_hash"]), ("Result hash", m["result_hash"])]
        pd.DataFrame(about, columns=["", " "]).to_excel(out, index=False, sheet_name="Run")
        out.sheets["Run"].set_column(0, 0, 16)
        out.sheets["Run"].set_column(1, 1, 80)
        for k in [*first, *(k for k in tables if k not in first)]:
            known = fields.of(k)
            frame = pd.DataFrame([{c: str(v) if isinstance(v, dict | list) else v for c, v in r.items()} for r in tables[k][:1_000_000]])
            shown = {c: known[c]["label"] if c in known else c.replace("_", " ").capitalize() for c in frame.columns}
            frame = frame.rename(columns=shown if len(set(shown.values())) == len(shown) else {})
            sheet = k.replace("_", " ").capitalize()[:31]
            frame.to_excel(out, index=False, sheet_name=sheet)
            out.sheets[sheet].freeze_panes(1, 1)
            for i, c in enumerate(tables[k][0]):
                unit = known.get(c, {}).get("unit")
                style = {"pct": "0.0%", "money": "#,##0", "price": "#,##0.00", "ratio": "0.00", "times": "0.00"}.get(unit or "")
                out.sheets[sheet].set_column(i, i, 14, out.book.add_format({"num_format": style}) if style else None)
    return Response(book.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="backtest-{job_id[:8]}.xlsx"'})


class Record(BaseModel):
    text: str = Field(max_length=bring.MAX_TEXT)
    name: str = Field("Imported record", max_length=120)
    symbol: str = Field("", max_length=20)
    capital: float = Field(100_000, gt=0, le=1e12)
    benchmark: str = Field("SPY", max_length=20)


def _read(record: Record):
    try:
        return bring.read(record.text, record.symbol)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/backtest/import")
def bring_in(record: Record, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """A trade list or a line of returns from another tool, opened on the Backtest page. The file is read here first, so a bad one says why at once."""
    kind, rows = _read(record)
    payload = {"imported": {"text": record.text, "name": record.name, "symbol": record.symbol}, "capital": record.capital, "benchmark": record.benchmark}
    actor = studio._actor(x_studio_actor)
    job = studio.JOBS.create(job_type="studio_v3_st01", params={"feature_id": "st01", "payload": payload, "data_version": data.data_version()})
    if job["status"] == "queued":
        studio.JOBS.submit(job["job_id"], studio._execute, job["job_id"], "st01", {**payload, "_actor": actor}, actor)
    return {"job_id": job["job_id"], "status": job["status"], "kind": kind, "rows": len(rows)}
