"""A finished backtest asked, compared, named, exported and brought in from elsewhere. The page and agents use the same routes."""

from __future__ import annotations

import hashlib
import io
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3.core import (
    against,
    asks,
    backtest,
    bring,
    data,
    desk,
    fields,
    store,
)
from app.services.studio_v3.core.spec import Settings

router = APIRouter(prefix="/studio-v3")


@router.get("/asks")
def every_question() -> dict[str, Any]:
    """Every question with its settings and what its answer's columns mean."""
    return {"settings": asks.described(), "outputs": {k: fields.of(k) for k in asks.OUTPUTS}, "held": asks.HOLDS}


class Ask(BaseModel):
    options: dict[str, Any] = Field(default_factory=dict)


@router.post("/jobs/{job_id}/ask/{key}")
def ask(job_id: str, key: str, request: Ask, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """One question of a finished backtest. It trades the run's own strategy on its own names, dates and costs, and never reads the hold-out."""
    if key not in asks.ASKS:
        raise HTTPException(404, f"There is no question called {key}")
    run = studio._stored(job_id)
    if run.get("feature_id") != "st01":
        raise HTTPException(422, "Only a backtest can be asked")
    out = studio._asked(asks.ask, run, key, request.options)
    tried, sid = out["detail"].pop("_try", None), (run["meta"].get("strategy") or {}).get("id")
    if tried and sid:  # an idea tested on this data counts as a try, whether or not it became a strategy
        code = hashlib.sha256(f"{tried['rule']}:{run['meta']['run_hash']}".encode()).hexdigest()[:16]
        store.record_trial(sid, code, studio._actor(x_studio_actor), "claim", tried["sharpe"], tried["returns"])
    return out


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
    return {"baseline": desk.baseline(sid), "runs": [{**r, **notes.get(r["job_id"], {})} for r in rows if (studio.RESULTS_DIR / f"{r['job_id']}.json").is_file()]}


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


# --- across runs --------------------------------------------------------------------------------------------------


@router.get("/strategies/{sid}/next-try")
def next_try(sid: str, years: float = 10) -> dict[str, Any]:
    """The Sharpe the next run of this strategy needs before it counts, given every try already made on it."""
    return studio._asked(desk.next_try, sid, min(max(years, 0.5), 100))


class Baseline(BaseModel):
    job_id: str = Field("", max_length=80)


@router.put("/strategies/{sid}/baseline")
def set_baseline(sid: str, request: Baseline) -> dict[str, Any]:
    """The run every later one is measured against. Empty clears it."""
    if request.job_id:
        studio._stored(request.job_id)
    return {"baseline": desk.baseline(sid, request.job_id)}


@router.get("/jobs/{job_id}/change")
def change(job_id: str) -> dict[str, Any]:
    """What this run says about the change made since the baseline: it holds, it is noise, or it is probably luck."""
    run = studio._stored(job_id)
    sid = (run["meta"].get("strategy") or {}).get("id")
    base = desk.baseline(sid) if sid else None
    if not base or base == job_id or not (studio.RESULTS_DIR / f"{base}.json").is_file():
        return {"baseline": base, "verdict": None}
    return {"baseline": base, **studio._asked(desk.verdict, run, studio._stored(base))}


@router.get("/rules/memory")
def rule_memory() -> dict[str, Any]:
    """What each kind of rule added every time it went in or came out, over all strategies."""
    return backtest._clean(desk.memory(list(studio.RESULTS_DIR.glob("*.json"))))


@router.get("/jobs/{job_id}/followed")
def followed(job_id: str) -> dict[str, Any]:
    """Every saved version of the run's strategy on the days since it was saved, with the run's settings."""
    m = studio._stored(job_id)["meta"]
    sid = (m.get("strategy") or {}).get("id")
    if not sid:
        raise HTTPException(422, "Save the strategy first: versions are what is followed.")
    return studio._asked(desk.followed, sid, Settings(**m["settings"]))


@router.post("/jobs/{job_id}/moved")
def moved(job_id: str) -> dict[str, Any]:
    """The same run on today's prices: what its numbers became, and through which trades."""
    old = studio._stored(job_id)
    if old.get("feature_id") != "st01" or old["meta"].get("imported"):
        raise HTTPException(422, "Only a backtest made here can be made again")
    payload = {k: v for k, v in (old["meta"].get("run") or {}).get("payload", {}).items() if k not in ("show_holdout", "_actor")}
    return studio._asked(lambda: desk.moved(old, studio.run_feature("st01", payload)))


class Fills(BaseModel):
    text: str = Field(max_length=bring.MAX_TEXT)


@router.put("/jobs/{job_id}/fills")
def put_fills(job_id: str, request: Fills) -> dict[str, Any]:
    """The broker's executions, kept with the run. Empty text takes them away."""
    run = studio._stored(job_id)
    if not request.text.strip():
        store.kv_set(f"fills:{job_id}", None)
        return {"rows": []}
    out = studio._asked(desk.reality, run, request.text)
    store.kv_set(f"fills:{job_id}", request.text)
    return out


@router.get("/jobs/{job_id}/fills")
def get_fills(job_id: str) -> dict[str, Any]:
    text = store.kv_get(f"fills:{job_id}")
    return studio._asked(desk.reality, studio._stored(job_id), text) if text else {"rows": []}


@router.get("/jobs/{job_id}/questions")
def questions(job_id: str) -> dict[str, Any]:
    """An investor's questions about a backtest, answered from the run; the reader's own answers win."""
    own = (store.kv_get("answers", {}) or {}).get(job_id, {})
    return {"rows": [{**r, "own": own.get(r["question"])} for r in studio._asked(desk.questions, studio._stored(job_id))]}


class Said(BaseModel):
    question: str = Field(max_length=300)
    answer: str = Field("", max_length=4000)


@router.put("/jobs/{job_id}/questions")
def answer(job_id: str, said: Said) -> dict[str, Any]:
    studio._stored(job_id)
    kept = store.kv_get("answers", {}) or {}
    mine = {k: v for k, v in {**kept.get(job_id, {}), said.question: said.answer.strip()}.items() if v}
    store.kv_set("answers", {**kept, job_id: mine})
    return mine


@router.get("/jobs/{job_id}/python.zip")
def python_files(job_id: str) -> Response:
    """Returns, fills and daily positions, ready for quantstats and pyfolio."""
    try:
        body = desk.python_files(studio._stored(job_id))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(body, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="backtest-{job_id[:8]}-python.zip"'})
