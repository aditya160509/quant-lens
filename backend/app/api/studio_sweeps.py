"""HTTP access to finished sweeps. It stands beside studio_v3 and shares its jobs, results and errors."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3 import client
from app.services.studio_v3.core import backtest, data, store, sweeps
from app.services.studio_v3.core.spec import Strategy

router = APIRouter(prefix="/studio-v3")


def _stored(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (path := studio.RESULTS_DIR / f"{job_id}.json").is_file():
        raise HTTPException(404, "Unknown run")
    stored = json.loads(path.read_text())
    if stored.get("feature_id") != sweeps.FEATURE:
        raise HTTPException(422, "That run is not a sweep")
    return stored


def _asked(answer, *args) -> Any:
    try:
        return backtest._clean(answer(*args))
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


def _data_version(job_id: str) -> str | None:
    return ((studio.JOBS.get(job_id) or {}).get("params") or {}).get("data_version")


@router.get("/strategies/{sid}/sweeps")
def list_sweeps(sid: str) -> dict[str, Any]:
    return {"sweeps": _asked(sweeps.listing, sid, studio.RESULTS_DIR, studio.JOBS.get), "data_version": data.data_version()}


@router.get("/strategies/{sid}/tries")
def tries_over_time(sid: str) -> dict[str, Any]:
    studio._known(store.get, sid)
    return {"tries": _asked(sweeps.tries, sid)}


@router.get("/strategies/{sid}/chosen")
def chosen_settings(sid: str) -> dict[str, Any]:
    """Version number: why its setting was taken from a sweep."""
    return store.kv_get(f"chosen:{sid}", {})


class ChosenRequest(BaseModel):
    params: dict[str, float]
    version: int = Field(ge=1)


@router.post("/sweeps/{job_id}/chosen")
def record_choice(job_id: str, request: ChosenRequest, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    stored = _stored(job_id)
    sid = (stored["meta"].get("strategy") or {}).get("id")
    if not sid:
        raise HTTPException(422, "This sweep belongs to no saved strategy")
    studio._known(store.get, sid, request.version)
    note = _asked(sweeps.keep_why, sid, request.version, job_id, stored, request.params)
    store.log(studio._actor(x_studio_actor), "choose_setting", sid, {"version": request.version, "job_id": job_id})
    return note


@router.post("/sweeps/{job_id}/repeat")
def repeat_sweep(job_id: str) -> dict[str, Any]:
    out = _asked(sweeps.repeat, _stored(job_id))
    return {**out, "prices_changed": (v := _data_version(job_id)) is not None and v != data.data_version()}


class TradesRequest(BaseModel):
    a: dict[str, float]
    b: dict[str, float]


@router.post("/sweeps/{job_id}/trades")
def differing_trades(job_id: str, request: TradesRequest) -> dict[str, Any]:
    return _asked(sweeps.differing_trades, _stored(job_id), request.a, request.b)


class AheadRequest(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)  # as for a backtest: strategy_id or spec, and the settings
    parameter: str
    values: list[float] = Field(min_length=1, max_length=400)


@router.post("/sweeps/ahead")
def one_parameter(request: AheadRequest) -> dict[str, Any]:
    return _asked(sweeps.ahead, request.payload, request.parameter, request.values)


@router.get("/sweeps/{job_id}/export")
def export_sweep(job_id: str, format: Literal["xlsx", "parquet", "json"] = "xlsx") -> Response:
    stored = _stored(job_id)
    try:
        body, media = sweeps.export(stored, format, _data_version(job_id))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    name = re.sub(r"\W+", "-", (stored["meta"].get("strategy") or {}).get("name") or "sweep", flags=re.ASCII).strip("-").lower() or "sweep"
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}-sweep.{format}"'})


@router.post("/sweeps/import")
async def import_results(request: Request, name: str, strategy_id: str | None = None, less_is_better: bool = False, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """The file is the request body. The answer is a finished job, so the page opens it like any sweep."""
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > sweeps.MOST_BYTES:
            raise HTTPException(413, "The file is larger than 30 MB")
        chunks.append(chunk)
    saved = studio._known(store.get, strategy_id) if strategy_id else None
    result = _asked(sweeps.bring_in, b"".join(chunks), name, {"id": strategy_id, "version": saved["latest"], "name": saved["name"]} if saved else None, less_is_better, frozenset(Strategy(**saved["spec"]).values()) if saved else frozenset())
    payload = {"strategy_id": strategy_id} if strategy_id else {}
    job = studio.JOBS.create(job_type=f"studio_v3_{sweeps.FEATURE}", params={"feature_id": sweeps.FEATURE, "payload": payload, "file": name[:120]})
    result = studio._finish(job["job_id"], sweeps.FEATURE, payload, result, studio._actor(x_studio_actor))
    result["meta"]["run"] = {"id": job["job_id"], "feature_id": sweeps.FEATURE}  # no payload: there is nothing to run again
    studio.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (studio.RESULTS_DIR / f"{job['job_id']}.json").write_text(json.dumps(result, allow_nan=False))
    studio.JOBS.update(job["job_id"], status="completed", result={"result_file": f"{job['job_id']}.json"})
    return {"job_id": job["job_id"], "headline": result["meta"]["headline"]}


@router.get("/client.py")
def python_client() -> Response:
    """The Python client as one file to save beside a notebook."""
    return Response(Path(client.__file__).read_text(), media_type="text/x-python", headers={"Content-Disposition": 'attachment; filename="atlas_studio.py"'})
