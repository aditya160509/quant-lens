"""Volatility: its pages, one card at a time, and what they can be about. The same shape as the API of Factors."""

from __future__ import annotations

import json
import re
from concurrent.futures import TimeoutError as Waited
from threading import Lock, Thread
from typing import Any

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.services.studio.jobs import JobStore
from app.services.vol_lab import pages, send, words
from app.services.vol_lab.core import chains, files, forecast, panel

router = APIRouter(prefix="/labs/volatility/v3", tags=["volatility"])
JOBS = JobStore(path=files.KEPT / "jobs.json")
RESULTS = files.KEPT / "results"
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
    """Works out every market's forecasts and each page as it opens the first time, so that nobody waits for them."""
    if _WARM.acquire(blocking=False):
        try:
            for f in panel.FAMILIES:
                try:
                    forecast.forecasts(f)
                except ValueError:
                    pass  # not downloaded: the pages say so
            for page in pages.PAGES:
                try:
                    pages.run(page, {})
                except ValueError:
                    pass
        finally:
            _WARM.release()


@router.get("/features")
def features() -> dict[str, Any]:
    Thread(target=_warm, daemon=True).start()
    return {"status": "ok", "features": pages.manifest(), "common": pages.common()}


@router.get("/names")
async def names(q: str = Query("", max_length=80), limit: int = Query(30, ge=1, le=10_000)) -> dict[str, Any]:
    """Names that can be opened, those spelled like the question first."""

    def look() -> list[dict[str, str]]:
        want, out = q.strip().lower(), []
        for alias, (family, n) in panel.everywhere().items():
            p = panel.panel(family)
            said = p.label(n)
            if want and want not in alias.lower() and want not in said.lower() and want not in n.lower():
                continue
            rank = 0 if alias.lower() == want else 1 if alias.lower().startswith(want) or n.lower().startswith(want) else 2 if said.lower().startswith(want) else 3
            out.append((rank, -float(p.dollars[-20:, p.at[n]].mean()) if family == "share" else 0, {"name": n, "said": said, "family": panel.FAMILIES[family]}))
        seen, rows = set(), []
        for _, _, r in sorted(out, key=lambda x: x[:2]):
            if r["name"] not in seen:
                seen.add(r["name"])
                rows.append(r)
        return rows[:limit]

    return {"names": await _do(look)}


@router.get("/lists")
async def lists() -> dict[str, Any]:
    """Universes kept in the Screener, for the Screen page."""
    from app.services.screener_v2.core.state import list_universes

    return {"lists": [{"id": u["universe_id"], "name": u["name"], "count": u["count"]} for u in await _do(list_universes)]}


@router.get("/chains")
async def chain_list() -> dict[str, Any]:
    """Every name with options here, and the reader's own files."""
    return {"chains": await _do(chains.listing)}


@router.post("/chains")
async def bring(file: UploadFile) -> dict[str, Any]:
    """Keeps a chain from a CSV or Excel file and says which rows could not be used."""
    raw = await file.read(20_000_001)
    if len(raw) > 20_000_000:
        raise HTTPException(413, "The file is larger than 20 MB")
    return await _do(chains.bring, raw, file.filename or "options")


@router.delete("/chains/{key}")
async def drop(key: str) -> dict[str, str]:
    await _do(chains.drop, key)
    return {"key": key}


class Say(BaseModel):
    payload: dict[str, Any] = {}


@router.post("/today", response_class=PlainTextResponse)
async def today(body: Say) -> PlainTextResponse:
    """The day in words."""
    return PlainTextResponse(await _do(words.today, body.payload), media_type="text/markdown")


@router.post("/mcp")
async def mcp(body: dict[str, Any]) -> dict[str, Any]:
    """The same numbers for assistants, read only (Model Context Protocol over stateless HTTP)."""
    return await _do(words.rpc, body)


class Send(BaseModel):
    to: str = Field("screener", pattern="^(screener|studio|portfolio)$")
    payload: dict[str, Any] = {}
    name: str = Field("Volatility", max_length=80)
    pick: str = Field("loud", pattern="^(loud|quiet|all)$")


@router.post("/send")
async def send_to(body: Send) -> dict[str, Any]:
    """Keeps the names of the Screen page as a universe of the Screener, or hands the rule of Size to Studio or Portfolio."""
    if body.to != "screener":
        return await _do(send.to_studio if body.to == "studio" else send.to_portfolio, body.payload)
    return await _do(send.to_screener, body.payload, body.name.strip() or "Volatility", body.pick)


@router.get("/files")
def downloads() -> dict[str, Any]:
    return {"files": files.log()}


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
        c = pages.Ctx(page, payload)
        if page in ("name", "size", "events"):
            _ = c.s  # a name that is not here is said before anything runs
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


class Look(BaseModel):
    page: str = Field(max_length=20)
    payload: dict[str, Any] = {}
    cards: list[str] = Field(min_length=1, max_length=40)


@router.post("/look")
async def look_at(request: Look) -> dict[str, Any]:
    """Some cards of one page answered together, for a page the reader put together."""
    if request.page not in pages.PAGES or any(k not in pages.CARDS or pages.CARDS[k].page != request.page for k in request.cards):
        raise HTTPException(404, "There is no such card")
    return await _do(pages.run, request.page, request.payload, None, request.cards)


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
