"""HTTP access to validations: the reader's bars, history, sign-off, tests of the grade, many at once, and trade lists from elsewhere. It stands beside studio_v3 and shares its jobs and results."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3.core import backtest, store, validate, validations, verdict

router = APIRouter(prefix="/studio-v3")


def _asked(answer, *args) -> Any:
    try:
        return backtest._clean(answer(*args))
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except backtest.Refusal as exc:
        raise HTTPException(422, exc.reason) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/validation/policy")
def get_policy() -> dict[str, Any]:
    """The bars in use, and every test with its own."""
    return {"policy": verdict.policy(), "questions": verdict.QUESTIONS, "tests": [{"key": k, "name": n, "question": q, "decides": d, "good": g, "warn": w, "up": up, "unit": u} for k, (n, q, d, g, w, up, u) in verdict.TESTS.items()]}


class Policy(BaseModel):
    bars: dict[str, tuple[float, float]] = Field(default_factory=dict)
    decides: dict[str, bool] = Field(default_factory=dict)
    off: list[str] = Field(default_factory=list)
    gate: Literal["A", "B", "C", "D"] | None = None
    holdout: float = Field(0, ge=0, le=0.5)


@router.put("/validation/policy")
def put_policy(new: Policy, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    if studio._actor(x_studio_actor).startswith("agent"):
        raise HTTPException(403, "The bars are changed by a person")
    return _asked(verdict.save_policy, new.model_dump())


@router.get("/strategies/{sid}/validations")
def history(sid: str) -> dict[str, Any]:
    return _asked(validations.listing, sid)


class Sign(BaseModel):
    version: int
    name: str
    note: str = ""


@router.post("/strategies/{sid}/sign")
def sign(sid: str, request: Sign, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    return _asked(validations.sign, sid, request.version, request.name, request.note, studio._actor(x_studio_actor))


class Worlds(BaseModel):
    payload: dict[str, Any]
    worlds: int = Field(20, ge=5, le=200)


@router.post("/validation/test-grade")
def test_grade(request: Worlds) -> dict[str, Any]:
    """Grades the same rule on shuffled prices, where it cannot have skill. The answer is in the job's result."""
    spec, settings, *_ = _asked_plain(request.payload)
    job = studio.JOBS.create(job_type="studio_v3_test_grade", params={"payload": request.payload, "worlds": request.worlds, "policy": verdict.policy()})
    jid = job["job_id"]

    def tell(message: str, percent: float) -> None:
        studio.JOBS.update(jid, progress={"percent": percent, "message": message})

    tell.cancelled = lambda: (studio.JOBS.get(jid) or {}).get("status") == "cancelled"  # type: ignore[attr-defined]
    if job["status"] == "queued":
        studio.JOBS.submit(jid, validate.grade_the_grade, spec, settings, request.worlds, None, tell)
    return {"job_id": jid}


def _asked_plain(payload: dict[str, Any]):
    try:
        return studio.parse_payload(payload)
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/validation/test-grade/{job_id}")
def tested_grade(job_id: str) -> dict[str, Any]:
    job = studio.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown run")
    return {"status": job["status"], "progress": (job.get("progress") or {}).get("percent"), "result": job.get("result"), "error": job.get("error")}


class Many(BaseModel):
    strategies: list[str] = Field(min_length=1, max_length=60)
    payload: dict[str, Any] = Field(default_factory=dict)


@router.post("/validation/many")
def validate_many(request: Many, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """The same validation for each strategy, queued; each can be opened."""
    out = []
    for sid in request.strategies:
        name = _asked(store.get, sid)["name"]
        try:
            out.append({"name": name, **studio.create_job("st03", studio.FeatureRequest(payload={**{k: v for k, v in request.payload.items() if k not in ("spec", "version", "show_holdout")}, "strategy_id": sid}), x_studio_actor)})
        except HTTPException as exc:
            out.append({"name": name, "status": "refused", "reason": str(exc.detail)})
    return {"runs": out}


@router.get("/validation/many")
def many_status(ids: str) -> list[dict[str, Any]]:
    out = []
    for jid in ids.split(",")[:80]:
        job = studio.JOBS.get(jid) if re.fullmatch(r"[A-Za-z0-9_-]+", jid) else None
        if not job:
            out.append({"job_id": jid, "status": "missing"})
            continue
        sid = ((job.get("params") or {}).get("payload") or {}).get("strategy_id")
        found = next((v for v in store.kv_get(f"validations:{sid}", []) if v["job_id"] == jid), None)
        out.append({"job_id": jid, "status": job["status"], "progress": (job.get("progress") or {}).get("percent"), "reason": job.get("error"), **({k: found[k] for k in ("grade", "skill", "sharpe", "questions")} | {"why": found["reason"]} if found else {})})
    return out


class Trades(BaseModel):
    text: str = Field(max_length=5_000_000)
    capital: float = Field(100_000, gt=0)
    tries: int = Field(1, ge=1, le=1_000_000)


@router.post("/validation/trades")
def check_trades(request: Trades) -> dict[str, Any]:
    """Tests for a list of trades made anywhere: a paste, or a TradingView, MetaTrader or broker file."""
    return _asked(validations.outside, request.text, request.capital, request.tries)


@router.get("/validation/{job_id}/export")
def export(job_id: str, format: Literal["xlsx", "json"] = "xlsx") -> Response:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (path := studio.RESULTS_DIR / f"{job_id}.json").is_file():
        raise HTTPException(404, "Unknown run")
    stored = json.loads(path.read_text())
    if stored.get("feature_id") != validations.FEATURE:
        raise HTTPException(422, "That run is not a validation")
    kind = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "json": "application/json"}[format]
    return Response(validations.export(stored, format), media_type=kind, headers={"Content-Disposition": f'attachment; filename="validation-{job_id[:8]}.{format}"'})
