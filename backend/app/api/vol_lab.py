"""Volatility: its pages, one card at a time, and what they can be about. The same shape as the API of Factors."""

from __future__ import annotations

from threading import Lock, Thread
from typing import Any

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.api.page_jobs import page_jobs
from app.services.studio.jobs import JobStore
from app.services.vol_lab import pages, send, words
from app.services.vol_lab.core import chains, files, forecast, panel

router = APIRouter(prefix="/labs/volatility/v3", tags=["volatility"])
JOBS = JobStore(path=files.KEPT / "jobs.json")
RESULTS = files.KEPT / "results"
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


def _here(page: str, payload: dict[str, Any]) -> None:
    c = pages.Ctx(page, payload)
    if page in ("name", "size", "events"):
        _ = c.s  # a name that is not here is said before anything runs


page_jobs(router, pages, JOBS, RESULTS, _do, _here)
