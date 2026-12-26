"""Every run in one table, runs side by side, where they came from, the queue's history, what waits for a person, and tasks."""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.charts import keep
from app.services.studio_v3.core import backtest, limits, needs, runs, store, tables
from app.services.studio_v3.core import home as home_rules

router = APIRouter(prefix="/studio-v3", tags=["studio-runs"])


def _do(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


def _of(project: str | None, strategy: str | None) -> list[str] | None:
    return [strategy] if strategy else _do(keep.one, project)["doc"].get("strategies", []) if project else None


@router.get("/runs/table")
def table(project: str | None = None, strategy: str | None = None, limit: int = 500) -> dict[str, Any]:
    return backtest._clean({"rows": runs.table(studio.RESULTS_DIR, _of(project, strategy), min(limit, 5000))})


@router.get("/runs/tree")
def tree(project: str | None = None, strategy: str | None = None) -> dict[str, Any]:
    return {"rows": runs.tree(_of(project, strategy))}


class Side(BaseModel):
    ids: list[str] = Field(max_length=runs.MOST)


@router.post("/runs/compare")
def compare(side: Side) -> dict[str, Any]:
    return backtest._clean(_do(runs.compare, studio.RESULTS_DIR, side.ids))


class Mark(BaseModel):
    label: str | None = Field(None, max_length=120)
    note: str | None = Field(None, max_length=4000)
    pinned: bool | None = None
    tags: list[str] | None = Field(None, max_length=20)


@router.put("/runs/{job_id}/mark")
def mark(job_id: str, m: Mark) -> dict[str, Any]:
    return runs.mark(job_id, **m.model_dump(exclude_none=True))


def _jobs() -> list[dict[str, Any]]:
    out = []
    for j in list(studio.JOBS._jobs.values()):
        p = j.get("params") or {}
        if p.get("feature_id"):
            began = next((e["at"] for e in j.get("events", []) if e["status"] == "running"), None)
            at = dt.datetime.fromisoformat(j["updated_at"])
            out.append({"job_id": j["job_id"], "status": j["status"], "feature": p["feature_id"], "kind": runs.KINDS.get(p["feature_id"], p["feature_id"]), "strategy_id": (p.get("payload") or {}).get("strategy_id"), "error": j.get("error"), "at": at.timestamp(),
                        "seconds": round((at - dt.datetime.fromisoformat(began)).total_seconds(), 1) if began and j["status"] in ("completed", "failed", "cancelled") else None})
    return sorted(out, key=lambda j: -j["at"])


@router.get("/queue/past")
def past(limit: int = 100) -> dict[str, Any]:
    """Runs that ended, with how long each took."""
    names = {s["id"]: s["name"] for s in store.list_strategies()}
    return {"rows": [j | {"name": names.get(j["strategy_id"], "Unsaved strategy" if not j["strategy_id"] else "Deleted strategy")} for j in _jobs() if j["status"] in ("completed", "failed", "cancelled")][:limit]}


def _again(payload: dict[str, Any], feature: str, actor: str | None) -> dict[str, Any]:
    return studio.create_job(feature, studio.FeatureRequest(payload={k: v for k, v in payload.items() if k not in ("show_holdout", "_actor")}), actor)


@router.post("/queue/{job_id}/retry")
def retry(job_id: str, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    j = studio.JOBS.get(job_id)
    if j is None:
        raise HTTPException(404, "That run is gone")
    return _again(j["params"]["payload"], j["params"]["feature_id"], x_studio_actor)


@router.post("/runs/{job_id}/again")
def again(job_id: str, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """The run made again from its record alone: the strategy and settings written in it, not those saved today."""
    m = studio._stored(job_id)["meta"]
    run = m.get("run") or {}
    if not run.get("feature_id"):
        raise HTTPException(422, "This record came from a file, so there is nothing to run")
    own = {k: v for k, v in (run.get("payload") or {}).items() if k not in ("spec", "version")}
    return _again({**own, **({"version": m["strategy"]["version"]} if (m.get("strategy") or {}).get("version") and not run["payload"].get("spec") else {"spec": m["spec"]} if m.get("spec") else {})}, run["feature_id"], x_studio_actor)


@router.get("/log")
def log(q: str = "", actor: str = "", action: str = "", limit: int = 1000) -> dict[str, Any]:
    """Who and what changed each thing, newest first."""
    names = {s["id"]: s["name"] for s in [*store.list_strategies(True), *store.list_trash()]}
    rows = [r | {"name": names.get(r["strategy_id"])} for r in store.actor_log(None, 20_000)]
    said = lambda r: f"{r['name'] or ''} {r['action']} {r['actor']} {r['detail']}".lower()
    return {"rows": [r for r in rows if (not actor or r["actor"] == actor) and (not action or r["action"] == action) and q.lower() in said(r)][:limit], "actors": sorted({r["actor"] for r in rows}), "actions": sorted({r["action"] for r in rows})}


# --- any table ---


class Look(BaseModel):
    source: str = Field(max_length=300)
    steps: list[dict[str, Any]] = Field(default_factory=list, max_length=40)
    offset: int = Field(0, ge=0)
    limit: int = Field(100, ge=1, le=1000)


@router.get("/tables")
def sources() -> dict[str, Any]:
    return {"sources": tables.sources(studio.RESULTS_DIR)}


@router.post("/tables")
def look(x: Look) -> dict[str, Any]:
    """Rows of any table after steps of filter, sort, group and new columns, with a picture of each column and the same steps as Python."""
    return backtest._clean(_do(tables.look, studio.RESULTS_DIR, x.source, x.steps, x.offset, x.limit))


# --- what waits for a person ---


@router.get("/needs")
def needed() -> dict[str, Any]:
    cards, fresh = store.list_strategies(), limits.freshness()
    return {"items": needs.items(cards, home_rules.attention(cards, {}, fresh), _jobs())}


class Settle(BaseModel):
    ids: list[str] = Field(max_length=500)
    done: bool = True
    until: float | None = None


@router.post("/needs")
def settle(s: Settle) -> dict[str, Any]:
    needs.settle(s.ids, s.done and s.until is None, s.until)
    return needed()


class Task(BaseModel):
    text: str = Field("", max_length=500)
    due: float | None = None
    href: str = Field("", max_length=300)
    done: bool | None = None


@router.get("/tasks")
def tasks() -> dict[str, Any]:
    return {"tasks": needs.tasks()}


@router.post("/tasks")
def add_task(t: Task) -> dict[str, Any]:
    return {"tasks": _do(needs.task, t.text, t.due, t.href)}


@router.put("/tasks/{tid}")
def change_task(tid: str, t: Task) -> dict[str, Any]:
    return {"tasks": _do(needs.task, t.text, t.due, tid=tid, done=t.done)}


@router.delete("/tasks/{tid}")
def drop_task(tid: str) -> dict[str, Any]:
    return {"tasks": _do(needs.task, tid=tid, drop=True)}
