"""HTTP access to validations: the reader's bars, history, sign-off, tests of the grade, many at once, and trade lists from elsewhere. It stands beside studio_v3 and shares its jobs and results."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3.core import (
    backtest,
    booktest,
    portfolio,
    rounds,
    store,
    suite,
    tryout,
    validate,
    validations,
    verdict,
)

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
def get_policy(profile: str = "quick") -> dict[str, Any]:
    """The bars in use, every test with its own, what each check lets the reader set, and how often the grade was measured to be wrong."""
    return {"policy": verdict.policy(), "settings": suite.described(profile), "measured": verdict.MEASURED["rates"], "questions": verdict.QUESTIONS, "tests": [{"key": k, "name": n, "question": q, "decides": d, "good": g, "warn": w, "up": up, "unit": u} for k, (n, q, d, g, w, up, u) in verdict.TESTS.items()]}


class Ask(BaseModel):
    payload: dict[str, Any]
    options: dict[str, Any] = Field(default_factory=dict)


class Policy(BaseModel):
    bars: dict[str, tuple[float, float]] = Field(default_factory=dict)
    decides: dict[str, bool] = Field(default_factory=dict)
    off: list[str] = Field(default_factory=list)
    gate: Literal["A", "B", "C", "D"] | None = None
    holdout: float = Field(0, ge=0, le=0.5)
    options: dict[str, dict[str, Any]] = Field(default_factory=dict)


@router.put("/validation/policy")
def put_policy(new: Policy, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    if studio._actor(x_studio_actor).startswith("agent"):
        raise HTTPException(403, "The bars are changed by a person")
    return _asked(verdict.save_policy, new.model_dump())


@router.put("/validation/options/{key}")
def put_options(key: str, given: dict[str, Any], x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Settings of one check for every validation from now on; an empty body puts back the start values."""
    if studio._actor(x_studio_actor).startswith("agent"):
        raise HTTPException(403, "The settings of a test are changed by a person")
    return _asked(verdict.save_options, key, given)


@router.post("/validation/check/{key}")
def check(key: str, request: Ask) -> dict[str, Any]:
    """One test of a validated run with the settings given, answered alone."""
    if key not in suite.CHECKS:
        raise HTTPException(404, f"There is no check called {key}")
    spec, settings, sid, _ = _asked_plain(request.payload)
    return _asked(suite.ask, spec, settings, key, request.options, sid, str(request.payload.get("profile") or "quick"))


@router.get("/strategies/{sid}/validations")
def history(sid: str) -> dict[str, Any]:
    return _asked(validations.listing, sid)


@router.get("/strategies/{sid}/validations/between")
def between(sid: str, first: str, second: str) -> dict[str, Any]:
    return _asked(validations.between, sid, first, second)


class Sign(BaseModel):
    version: int
    name: str
    note: str = ""


@router.post("/strategies/{sid}/sign")
def sign(sid: str, request: Sign, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    return _asked(validations.sign, sid, request.version, request.name, request.note, studio._actor(x_studio_actor))


class Worlds(BaseModel):
    payload: dict[str, Any]
    edge: Literal["none", "small", "clear"] = "none"
    worlds: int = Field(20, ge=5, le=200)


@router.post("/validation/test-grade")
def test_grade(request: Worlds) -> dict[str, Any]:
    """Grades the same rule on made markets, without an edge or with one planted. The answer is in the job's result."""
    spec, settings, *_ = _asked_plain(request.payload)
    return _job("studio_v3_test_grade", {"payload": request.payload, "worlds": request.worlds, "edge": request.edge, "policy": verdict.policy()}, lambda tell: validate.grade_the_grade(spec, settings, request.worlds, None, tell, request.edge))


def _job(kind: str, params: dict[str, Any], work) -> dict[str, Any]:
    """Queues `work(tell)`; /validation/work/{job_id} has its progress and result."""
    job = studio.JOBS.create(job_type=kind, params=params)
    jid = job["job_id"]

    def tell(message: str, percent: float) -> None:
        studio.JOBS.update(jid, progress={"percent": percent, "message": message})

    tell.cancelled = lambda: (studio.JOBS.get(jid) or {}).get("status") == "cancelled"  # type: ignore[attr-defined]
    if job["status"] == "queued":
        studio.JOBS.submit(jid, lambda: backtest._clean(work(tell)))
    return {"job_id": jid}


def _asked_plain(payload: dict[str, Any]):
    """(strategy, settings, id, version), with at least the hold-out the reader's bars ask for, so no question reads a sealed day."""
    try:
        spec, settings, sid, version = studio.parse_payload(payload)
        return spec, settings.model_copy(update={"holdout": max(settings.holdout, verdict.policy()["holdout"])}), sid, version
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/validation/work/{job_id}")
def work(job_id: str) -> dict[str, Any]:
    """A grade check, a set of rounds or a strategy set under way, and its result."""
    job = studio.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown run")
    p = job.get("progress") or {}
    return {"status": job["status"], "progress": p.get("percent"), "message": p.get("message"), "result": job.get("result"), "error": job.get("error")}


@router.post("/validation/ask/{kind}")
def ask(kind: Literal["shock", "markets", "money", "challenge", "versus"], request: Ask) -> dict[str, Any]:
    """One question about a validated run, answered at once: see core/tryout.py."""
    spec, settings, *_ = _asked_plain(request.payload)
    return _asked(tryout.ASK[kind], spec, settings, request.options)


@router.get("/validation/kept")
def kept() -> dict[str, Any]:
    """The reader's own shocks, markets, challenge rules and plans of rounds."""
    return {**{k: tryout.own(k) for k in tryout.KINDS}, "rounds": rounds.kept_plans(), "statistics": list(rounds.KNOWN)}


@router.post("/validation/places")
def places(request: Ask) -> list[dict[str, Any]]:
    """Ready markets for this run."""
    return _asked(tryout.places, _asked_plain(request.payload)[1])


@router.put("/validation/kept/{kind}")
def keep(kind: Literal["shocks", "markets", "challenges", "rounds", "tests"], item: dict[str, Any]) -> list[dict[str, Any]]:
    if kind == "rounds":
        _asked(rounds.checked, item.get("rounds") or [])
    return _asked(tryout.keep, kind, item)


@router.delete("/validation/kept/{kind}/{name}")
def forget(kind: Literal["shocks", "markets", "challenges", "rounds", "tests"], name: str) -> list[dict[str, Any]]:
    return tryout.forget(kind, name)


class Rounds(BaseModel):
    payload: dict[str, Any]
    rounds: list[dict[str, Any]] = Field(min_length=1, max_length=8)
    settings: int = Field(16, ge=0, le=300)
    strategies: list[str] = Field(default_factory=list, max_length=60)


@router.post("/validation/rounds")
def start_rounds(request: Rounds, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Settings of the strategy and other saved ones put through rounds; see core/rounds.py."""
    spec, settings, sid, _ = _asked_plain(request.payload)
    _asked(rounds.checked, request.rounds)
    actor = studio._actor(x_studio_actor)
    return _job("studio_v3_rounds", request.model_dump(), lambda tell: rounds.run(spec, settings, sid, request.rounds, request.settings, request.strategies, actor, tell))


class Set(BaseModel):
    payload: dict[str, Any]
    strategies: list[str] = Field(min_length=2, max_length=12)
    method: str = "equal"
    weights: dict[str, float] = Field(default_factory=dict)
    limits: dict[str, float] = Field(default_factory=dict)


@router.post("/validation/set")
def start_set(request: Set) -> dict[str, Any]:
    """The verdict for several strategies held together."""
    _, settings, *_ = _asked_plain(request.payload)
    members = _asked_members(request.strategies)
    if request.method != "fixed" and request.method not in portfolio.METHODS:
        raise HTTPException(422, f"The method is one of {', '.join(portfolio.METHODS)}, fixed")
    versions = [v for _, v, _ in members]
    return _job("studio_v3_set", {**request.model_dump(), "versions": versions, "policy": verdict.policy()}, lambda tell: booktest.run(members, settings, request.method, request.weights, str(request.payload.get("profile") or "quick"), None, tell, request.limits))


def _asked_members(ids: list[str]):
    try:
        return portfolio.members_from(list(dict.fromkeys(ids)))
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc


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
