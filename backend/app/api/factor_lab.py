"""Factors: published and our own, the pages about them, and one question at a time for a card or an agent. The same shape as Portfolio's API."""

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

from app.services.factor_lab import pages, send, words
from app.services.factor_lab.core import build, ideas, library, market, mine, published
from app.services.portfolio_v2.core.data_loader import BACKEND_DATA
from app.services.studio.jobs import JobStore
from app.services.studio_v3.core import formula as studio_formula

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
    except ideas.Frozen as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


def _within(payload: dict[str, Any], fn) -> Any:
    """Run with the names and days the settings name."""
    with market.looking(pages.seen_through(payload)):
        return fn()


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
        rows += [{**x, "paper": "Yours", "ours": False, "ready": True} for x in mine.listing()] if where == "usa" else []
        for k in published.factors(where):
            a = pages.about(k)
            rows.append({"key": k, "name": a["name"], "theme": a["theme"], "paper": published.short(a["paper"], a["year"]), "ours": False, "ready": True})
        want = q.lower().split()
        return [r for r in rows if all(w in f"{r['name']} {r['theme']} {r['paper']} {r['key']}".lower() for w in want)]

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


@router.post("/today", response_class=PlainTextResponse)
async def today(body: Idea) -> PlainTextResponse:
    """The day in words."""
    return PlainTextResponse(await _do(words.today, body.payload or {}), media_type="text/markdown")


@router.post("/mcp")
async def mcp(body: dict[str, Any]) -> dict[str, Any]:
    """The same numbers for assistants, read only (Model Context Protocol over stateless HTTP)."""
    return await _do(words.rpc, body)


@router.get("/names")
async def names() -> dict[str, Any]:
    """Every share with prices here, with its company."""

    def look() -> list[list[str]]:
        known = market.known_names()
        return [[market.label(n), known.get(n, ("",))[0]] for n in market.market().names]

    return {"names": await _do(look)}


@router.get("/sectors")
async def sectors() -> dict[str, Any]:
    return {"sectors": await _do(lambda: market.market().sector_names)}


# --- factors of the reader's own --------------------------------------------


class Idea(BaseModel):
    name: str | None = Field(None, max_length=80)
    payload: dict[str, Any] | None = None


@router.get("/ideas")
async def listing() -> dict[str, Any]:
    return {"ideas": await _do(ideas.listing)}


@router.post("/ideas")
async def create_idea(body: Idea) -> dict[str, Any]:
    return await _do(ideas.create, body.name or "", body.payload or {}, str((body.payload or {}).get("idea") or ideas.NEW))


@router.get("/ideas/{iid}")
async def idea(iid: str) -> dict[str, Any]:
    return await _do(ideas.get, iid)


@router.put("/ideas/{iid}")
async def save_idea(iid: str, body: Idea) -> dict[str, Any]:
    return await _do(ideas.save, iid, body.payload, body.name)


@router.post("/ideas/{iid}/freeze")
async def freeze(iid: str) -> dict[str, Any]:
    """Follow it from today on days that have not happened yet. It cannot be edited after."""
    return await _do(ideas.freeze, iid)


@router.delete("/ideas/{iid}")
async def trash_idea(iid: str) -> dict[str, str]:
    await _do(ideas.trash, iid)
    return {"id": iid}


@router.post("/ideas/{iid}/restore")
async def restore_idea(iid: str) -> dict[str, str]:
    await _do(ideas.trash, iid, True)
    return {"id": iid}


@router.post("/fresh")
async def fresh() -> dict[str, str]:
    """A new idea starts with no tries counted."""
    await _do(ideas.fresh)
    return {"status": "ok"}


@router.get("/files")
async def kept_files() -> dict[str, Any]:
    return {"files": await _do(ideas.files)}


@router.post("/files")
async def upload(file: UploadFile) -> dict[str, Any]:
    """Scores by name and date, or one factor's returns, in CSV or Excel."""
    data = await file.read()

    def keep() -> dict[str, Any]:
        return ideas.keep_file(file.filename or "Scores", ideas.read_file(data, set(market.market().names)))

    return await _do(keep)


@router.delete("/files/{fid}")
async def drop_file(fid: str) -> dict[str, str]:
    await _do(ideas.drop_file, fid)
    return {"status": "ok"}


@router.get("/formula")
def formula_words() -> dict[str, Any]:
    """The words of Studio's language, for the formula field."""
    return {"fields": list(studio_formula.FIELDS), "functions": list(studio_formula.OPERATORS)}


@router.post("/model/{what}", response_class=PlainTextResponse)
async def model_table(what: str, body: Idea) -> PlainTextResponse:
    """A table of the risk model: exposures, covariance, own or returns."""
    from app.services.factor_lab.pages import model

    text = await _do(lambda: _within(body.payload or {}, lambda: model.table(pages.Ctx("risk", body.payload or {}), what)))
    return PlainTextResponse(text, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{what}.csv"'})


class Lines(BaseModel):
    rules: list[dict[str, Any]] = Field(max_length=50)


@router.put("/alerts")
async def set_alerts(body: Lines) -> dict[str, Any]:
    """The lines the reader wants to hear about."""
    from app.services.factor_lab.pages import watch

    return {"rules": await _do(lambda: ideas.kv("alerts", watch.checked(body.rules)))}


class Found(BaseModel):
    payload: dict[str, Any] = {}
    factor: int = Field(ge=1, le=30)
    name: str = Field("", max_length=80)


@router.post("/hidden")
async def keep_hidden(body: Found) -> dict[str, str]:
    """Keep a hidden factor, to be used like a named one on every page and in the other labs."""
    from app.services.factor_lab.pages import unnamed

    return await _do(lambda: _within(body.payload, lambda: unnamed.keep(pages.Ctx("hidden", body.payload), body.factor - 1, body.name)))


@router.delete("/hidden/{key}")
async def drop_hidden(key: str) -> dict[str, str]:
    await _do(mine.drop, key)
    return {"status": "ok"}


class Send(BaseModel):
    to: str = Field(pattern="^(portfolio|screener|studio|research|risk)$")
    name: str = Field("", max_length=80)
    payload: dict[str, Any] = {}
    mix: bool = False  # the payload is Combine's: its factors, by the ones built here
    count: int = Field(500, ge=1, le=500)


@router.post("/send")
async def send_to(body: Send) -> dict[str, Any]:
    """Hand the factor to another lab. Gives back where it opens and what was sent."""
    name = body.name.strip() or "My factor"

    def go() -> dict[str, Any]:
        if body.to == "risk":
            return send.risk_model(body.payload)
        if body.mix:
            from app.services.factor_lab.pages import mixing

            keys, w = mixing.mine(pages.Ctx("combine", body.payload))
            body.payload = {"view": body.payload.get("view"), "parts": ", ".join(f"{k} {v:g}" for k, v in zip(keys, w, strict=True))}
        if body.to == "portfolio":
            return send.to_portfolio(body.payload, name, body.count)
        if body.to == "screener":
            return send.to_screener(body.payload, name)
        if body.to == "studio":
            return send.to_studio(body.payload, name)
        from app.api.research_v2 import UPLOAD_DIR

        return send.to_research(body.payload, UPLOAD_DIR)

    return await _do(_within, body.payload, go)


@router.post("/scores", response_class=PlainTextResponse)
async def scores_file(body: Send) -> PlainTextResponse:
    return PlainTextResponse(await _do(lambda: _within(body.payload, lambda: send.scores_csv(body.payload))), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="scores.csv"'})
