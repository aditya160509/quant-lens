"""What Factors, Portfolio and Volatility share: a page runs as a job, and a card, or a few, can be asked alone with other settings."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from concurrent.futures import TimeoutError as Waited
from pathlib import Path
from types import ModuleType
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.services.studio.jobs import JobStore

QUICK = 2.5  # seconds a page is waited for, so that its first look is the answer


class Ask(BaseModel):
    page: str = Field(max_length=40)
    payload: dict[str, Any] = {}
    options: dict[str, Any] = {}


class Look(BaseModel):
    page: str = Field(max_length=40)
    payload: dict[str, Any] = {}
    cards: list[str] = Field(min_length=1, max_length=40)


def keep(path: Path, result: dict[str, Any]) -> dict[str, str]:
    """A result written whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    draft.replace(path)
    return {"result_file": path.name}


def with_result(said: dict[str, Any], path: Path) -> Response:
    """`said` and the kept result under `result`. It is JSON already, so it is passed on as it is."""
    return Response(f'{json.dumps(said, default=str)[:-1]}, "result": {path.read_text(encoding="utf-8")}}}', media_type="application/json")


def page_jobs(router: APIRouter, pages: ModuleType, jobs: JobStore, results: Path, do: Callable[..., Awaitable[Any]], check: Callable[[str, dict[str, Any]], Any]) -> None:
    """Adds the routes. `check` raises for settings that cannot run, before anything starts."""

    def execute(job_id: str, page: str, payload: dict[str, Any]) -> dict[str, str]:
        def progress(name: str, percent: float) -> None:
            if (jobs.update(job_id, progress={"percent": percent, "message": name}) or {}).get("status") == "cancelled":
                raise ValueError("Cancelled")

        result = pages.run(page, payload, progress)
        result["meta"]["run"]["id"] = job_id
        return keep(results / f"{job_id}.json", result)

    @router.post("/feature/{feature_id}/jobs")
    async def create_job(feature_id: str, request: dict[str, Any]) -> dict[str, Any]:
        payload = request.get("payload", request)
        if not isinstance(payload, dict) or len(json.dumps(payload)) > 100_000:
            raise HTTPException(422, "The settings are not an object, or are too long")

        def start() -> dict[str, Any]:
            page = pages.page_of(feature_id)
            check(page, payload)
            job = jobs.create(job_type=feature_id, params={"feature_id": feature_id, "payload": payload})
            try:
                jobs.submit(job["job_id"], execute, job["job_id"], page, payload).result(QUICK)
            except Waited:
                pass
            return jobs.get(job["job_id"]) or job

        job = await do(start)
        return {"job_id": job["job_id"], "status": job["status"], "feature_id": feature_id}

    @router.get("/jobs/{job_id}")
    def job_status(job_id: str) -> Any:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (job := jobs.get(job_id)):
            raise HTTPException(404, "Unknown job")
        said = {key: job[key] for key in ("job_id", "status", "progress", "error", "created_at", "updated_at")}
        if job["status"] != "completed":
            return said
        path = results / job["result"]["result_file"]
        if not path.is_file():
            raise HTTPException(404, "This run is no longer kept")
        return with_result(said, path)

    @router.post("/jobs/{job_id}/cancel")
    def cancel(job_id: str) -> dict[str, Any]:
        if not (job := jobs.cancel(job_id)):
            raise HTTPException(404, "Unknown job")
        return {"job_id": job_id, "status": job["status"]}

    @router.post("/ask/{card}")
    async def ask(card: str, request: Ask) -> dict[str, Any]:
        """One card of a page, with the page's settings in `payload` and its own in `options`."""
        if card not in pages.CARDS or pages.CARDS[card].page != request.page:
            raise HTTPException(404, f"There is no card called {card} on {request.page}")
        return await do(lambda: pages.answer(pages.Ctx(request.page, request.payload), card, request.options))

    @router.post("/look")
    async def look_at(request: Look) -> dict[str, Any]:
        """Some cards of one page answered together, for a page the reader put together."""
        if request.page not in pages.PAGES or any(k not in pages.CARDS or pages.CARDS[k].page != request.page for k in request.cards):
            raise HTTPException(404, "There is no such card")
        return await do(pages.run, request.page, request.payload, None, request.cards)
