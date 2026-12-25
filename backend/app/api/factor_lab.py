"""Factors: published and our own, the pages about them, and one question at a time for a card or an agent. The same shape as Portfolio's API."""

from __future__ import annotations

import json
import re
from concurrent.futures import TimeoutError as Waited
from threading import Lock, Thread
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.services.factor_lab import pages
from app.services.factor_lab.core import build, library, market, published
from app.services.portfolio_v2.core.data_loader import BACKEND_DATA
from app.services.studio.jobs import JobStore

router = APIRouter(prefix="/labs/factors/v3", tags=["factors"])
JOBS = JobStore(path=BACKEND_DATA / "factor_lab/jobs.json")
RESULTS = BACKEND_DATA / "factor_lab/results"
QUICK = 2.5  # seconds a page is waited for, so that its first look is the answer
_WARM = Lock()


async def _do(fn, *args, **k) -> Any:
    try:
        return await run_in_threadpool(fn, *args, **k)
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]) if e.args else "Not found") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


def _warm() -> None:
    """Read the market and build every factor the usual way, so that the first page does not wait for it."""
    if _WARM.acquire(blocking=False):
        try:
            build.build(pages.Ctx("now", {}).usable, pages.Ctx("now", {}).recipe)
        except ValueError:
            pass  # no prices here: the pages say so
        finally:
            _WARM.release()


@router.get("/features")
def features() -> dict[str, Any]:
    Thread(target=_warm, daemon=True).start()
    return {"status": "ok", "features": pages.manifest()}


@router.get("/factors")
async def factors(q: str = Query("", max_length=80), where: str = Query("usa", pattern="^(usa|india)$")) -> dict[str, Any]:
    """Every factor that can be opened: ours first, then the published ones."""

    def look() -> list[dict[str, Any]]:
        usable = set(pages.Ctx("now", {}).usable)
        rows = [{"key": k, "name": f.name, "theme": f.theme, "paper": published.short(f.paper, f.year), "ours": True, "ready": k in usable} for k, f in library.ALL.items()] if where == "usa" else []
        for k in published.factors(where):
            a = pages.about(k)
            rows.append({"key": k, "name": a["name"], "theme": a["theme"], "paper": published.short(a["paper"], a["year"]), "ours": False, "ready": True})
        words = q.lower().split()
        return [r for r in rows if all(w in f"{r['name']} {r['theme']} {r['paper']} {r['key']}".lower() for w in words)]

    return {"factors": await _do(look), "files": published.log()}


@router.get("/factors/{key}")
async def factor(key: str) -> dict[str, Any]:
    return await _do(pages.about, key)


def _execute(job_id: str, page: str, payload: dict[str, Any]) -> dict[str, str]:
    def progress(name: str, percent: float) -> None:
        if (JOBS.get(job_id) or {}).get("status") == "cancelled":
            raise ValueError("Cancelled")
        JOBS.update(job_id, progress={"percent": percent, "message": name})

    result = pages.run(page, payload, progress)
    result["meta"]["run"]["id"] = job_id
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{job_id}.json"
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(result, allow_nan=False))
    draft.replace(path)
    return {"result_file": path.name}


@router.post("/feature/{feature_id}/jobs")
async def create_job(feature_id: str, request: dict[str, Any]) -> dict[str, Any]:
    payload = request.get("payload", request)
    if not isinstance(payload, dict) or len(json.dumps(payload)) > 100_000:
        raise HTTPException(422, "The settings are not an object, or are too long")

    def start() -> dict[str, Any]:
        page = pages.page_of(feature_id)
        pages.about(pages.Ctx(page, payload).key)
        job = JOBS.create(job_type=feature_id, params={"feature_id": feature_id, "payload": payload})
        try:
            JOBS.submit(job["job_id"], _execute, job["job_id"], page, payload).result(QUICK)
        except Waited:
            pass
        return JOBS.get(job["job_id"]) or job

    job = await _do(start)
    return {"job_id": job["job_id"], "status": job["status"], "feature_id": feature_id}


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (job := JOBS.get(job_id)):
        raise HTTPException(404, "Unknown job")
    out = {key: job[key] for key in ("job_id", "status", "progress", "error", "created_at", "updated_at")}
    if job["status"] == "completed":
        path = RESULTS / job["result"]["result_file"]
        if not path.is_file():
            raise HTTPException(404, "This run is no longer kept")
        out["result"] = json.loads(path.read_text())
    return out


@router.post("/jobs/{job_id}/cancel")
def cancel(job_id: str) -> dict[str, Any]:
    if not (job := JOBS.cancel(job_id)):
        raise HTTPException(404, "Unknown job")
    return {"job_id": job_id, "status": job["status"]}


class Ask(BaseModel):
    page: str = Field(max_length=40)
    payload: dict[str, Any] = {}
    options: dict[str, Any] = {}


@router.post("/ask/{card}")
async def ask(card: str, request: Ask) -> dict[str, Any]:
    """One card of a page, with the page's settings in `payload` and its own in `options`."""
    if card not in pages.CARDS or pages.CARDS[card].page != request.page:
        raise HTTPException(404, f"There is no card called {card} on {request.page}")
    return await _do(lambda: pages.answer(pages.Ctx(request.page, request.payload), card, request.options))


@router.get("/sectors")
async def sectors() -> dict[str, Any]:
    return {"sectors": await _do(lambda: market.market().sector_names)}
