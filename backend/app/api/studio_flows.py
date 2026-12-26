"""Studio projects and workflows."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from app.services.studio_v3.core import flows

from . import studio_v3

router = APIRouter(prefix="/studio-v3", tags=["studio"])


def _start(feature: str, payload: dict[str, Any]) -> str:
    return studio_v3.create_job(feature, studio_v3.FeatureRequest(payload=payload), None)["job_id"]


flows.keep_time(_start, studio_v3.job_status)


def _do(fn, *a) -> Any:
    try:
        return fn(*a)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/workflows")
def workflows() -> dict[str, Any]:
    return {"workflows": flows.listing(), "steps": flows.STEPS}


@router.post("/workflows/{kid}/run")
def run_workflow(kid: str) -> dict[str, Any]:
    return _do(flows.go, kid, "hand", _start, studio_v3.job_status)


@router.post("/workflows/{kid}/stop")
def stop_workflow(kid: str) -> dict[str, str]:
    flows.stop(kid)
    return {"id": kid}


@router.get("/projects/{kid}/files.zip")
def project_files(kid: str) -> Response:
    return Response(_do(flows.pack, kid), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="project.zip"'})


@router.post("/projects/files")
async def project_from_files(request: Request) -> dict[str, Any]:
    data = await request.body()
    from fastapi.concurrency import run_in_threadpool

    return await run_in_threadpool(_do, flows.unpack, data)
