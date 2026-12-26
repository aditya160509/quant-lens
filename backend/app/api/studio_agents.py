"""Agents: threads, what they did, what waits for a yes, taking or refusing their work, and the address their tools live at."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.studio_v3.core import agents, backtest, store

router = APIRouter(prefix="/studio-v3/agents", tags=["studio-agents"])
agents.start = lambda feature, payload, actor: studio.create_job(feature, studio.FeatureRequest(payload=payload), actor)["job_id"]
agents.look = studio.job_status
agents.wake()


def _do(fn, *a, **k) -> Any:
    try:
        return backtest._clean(fn(*a, **k))
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e)) from e


def _person(actor: str | None) -> None:
    if studio._actor(actor).startswith("agent"):
        raise HTTPException(403, "Only a person can do this")


@router.get("")
def overview() -> dict[str, Any]:
    if agents.off():
        return {"off": True, "threads": []}
    return backtest._clean({"off": False, "threads": agents.listing(), "agents": [{"id": k, "name": v, "here": k == "atlas" or any(c["id"] == k and c["here"] for c in agents.computer())} for k, v in agents.AGENTS.items()], "roles": agents.roles(), "own_roles": list(store.kv_get("agents:roles", {})), "cutoff": store.kv_get("agents:cutoff", {})})


@router.get("/computer")
def computer() -> dict[str, Any]:
    return {"found": agents.computer(), "tools": [{"name": k, "kind": v[0], "what": v[1]} for k, v in agents.TOOLS.items()], "outside": [{"name": k, "what": v[0]} for k, v in studio.TOOLS.items()]}


class New(BaseModel):
    text: str = Field(max_length=20_000)
    strategy: str
    project: str | None = None
    agents: list[str] = Field(default_factory=lambda: ["atlas"], min_length=1, max_length=6)
    role: str = ""
    mode: Literal["ask", "plan", "do"] = "do"
    freedom: Literal["ask", "edits", "safe", "all"] = "safe"
    model: str = ""
    goal: dict[str, Any] | None = None
    limits: dict[str, int] | None = None
    blind: bool = False


@router.post("")
def new(x: New, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """One thread, or the same task given to several agents, which then stand side by side."""
    _person(x_studio_actor)
    group = agents.uuid.uuid4().hex[:8] if len(x.agents) > 1 else None
    made = [_do(agents.make, x.text, x.strategy, x.project, a, x.role, x.mode, x.freedom, x.model, x.goal, x.limits, None, x.blind, group) for a in x.agents]
    return {"threads": [m["id"] for m in made]}


class Switch(BaseModel):
    off: bool | None = None
    cutoff: dict[str, str] | None = None
    roles: dict[str, dict[str, str]] | None = None


@router.put("/settings")
def settings(x: Switch, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _person(x_studio_actor)
    if x.off is not None:
        store.kv_set("agents:off", x.off)
        if x.off:
            for t in list(agents._live):
                agents.stop(t)
    if x.cutoff is not None:
        store.kv_set("agents:cutoff", {k: v[:10] for k, v in x.cutoff.items() if k in agents.AGENTS and v})
    if x.roles is not None:
        store.kv_set("agents:roles", {k[:40]: {"name": v["name"][:60], "text": v["text"][:8000]} for k, v in x.roles.items() if v.get("name") and v.get("text")})
    return overview()


@router.get("/{tid}")
def thread(tid: str, after: int = 0) -> dict[str, Any]:
    t = _do(agents.one, tid)
    return backtest._clean({"thread": {k: v for k, v in t.items() if k not in ("base", "work", "session")} | {"changed": t["work"] != t["base"]}, **agents.events(tid, after)})


class Say(BaseModel):
    text: str = Field(max_length=20_000)
    now: bool = False


@router.post("/{tid}/say")
def say(tid: str, x: Say, x_studio_actor: str | None = Header(None)) -> dict[str, str]:
    _person(x_studio_actor)
    return {"status": _do(agents.send, tid, x.text, x.now)["status"]}


class Reply(BaseModel):
    event: int
    said: Any = None
    always: bool = False


@router.post("/{tid}/answer")
def answer(tid: str, x: Reply, x_studio_actor: str | None = Header(None)) -> dict[str, bool]:
    _person(x_studio_actor)
    _do(agents.answer, tid, x.event, x.said, x.always)
    return {"ok": True}


@router.post("/{tid}/stop")
def stop(tid: str) -> dict[str, bool]:
    _do(agents.stop, tid)
    return {"ok": True}


class Edit(BaseModel):
    title: str | None = Field(None, max_length=120)
    mode: Literal["ask", "plan", "do"] | None = None
    freedom: Literal["ask", "edits", "safe", "all"] | None = None
    rules: dict[str, Literal["free", "ask", "never"]] | None = None
    role: str | None = None
    agent: str | None = None
    model: str | None = Field(None, max_length=60)
    goal: dict[str, Any] | None = None
    limits: dict[str, int] | None = None
    queue: list[dict[str, str]] | None = Field(None, max_length=50)
    settled: float | None = None
    until: float | None = None
    pinned: bool | None = None
    blind: bool | None = None


@router.put("/{tid}")
def edit(tid: str, x: Edit, x_studio_actor: str | None = Header(None)) -> dict[str, bool]:
    _person(x_studio_actor)
    given = {k: getattr(x, k) for k in x.model_fields_set}
    if given.get("agent") not in (None, *agents.AGENTS) or given.get("role") and given["role"] not in agents.roles():
        raise HTTPException(422, "That agent or role is not known")
    if "agent" in given:
        given["session"] = None  # the next one starts from the state of the work and what the thread says
    _do(agents.change, tid, **given)
    return {"ok": True}


@router.get("/{tid}/changes")
def changes(tid: str) -> dict[str, Any]:
    return _do(agents.changes, tid)


class Drop(BaseModel):
    path: str
    block: int | None = None


@router.post("/{tid}/drop")
def drop(tid: str, x: Drop, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _person(x_studio_actor)
    return _do(agents.drop, tid, x.path, x.block)


@router.post("/{tid}/take")
def take(tid: str, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    _person(x_studio_actor)
    return _do(agents.take, tid)


class Back(BaseModel):
    event: int
    talk: bool = False


@router.post("/{tid}/back")
def back(tid: str, x: Back, x_studio_actor: str | None = Header(None)) -> dict[str, bool]:
    _person(x_studio_actor)
    _do(agents.back, tid, x.event, x.talk)
    return {"ok": True}


@router.delete("/{tid}")
def forget(tid: str, x_studio_actor: str | None = Header(None)) -> dict[str, bool]:
    _person(x_studio_actor)
    _do(agents.forget, tid)
    return {"ok": True}


@router.post("/mcp/{key}")
async def tools(key: str, request: Request) -> Any:
    """The tools of one thread, at an address that lives only while its agent works."""
    body = await request.json()
    rid, method, params, tid = body.get("id"), body.get("method"), body.get("params") or {}, agents._keys.get(key)
    if tid is None:
        raise HTTPException(404, "Nothing here")
    if rid is None:
        return Response(status_code=202)
    ok = lambda r: {"jsonrpc": "2.0", "id": rid, "result": r}
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion") or "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "atlas", "version": "1"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [{"name": k, "description": v[1], "inputSchema": {"type": "object", "properties": v[2]}} for k, v in agents.TOOLS.items()]})
    if method != "tools/call":
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
    try:
        out = await asyncio.to_thread(agents.call, tid, str(params.get("name")), params.get("arguments") or {})
        return ok({"content": [{"type": "text", "text": json.dumps(backtest._clean(out), default=str)}], "isError": False})
    except agents.Halted:
        return ok({"content": [{"type": "text", "text": "The person stopped this turn. End now."}], "isError": True})
    except (ValueError, KeyError, TypeError) as e:
        return ok({"content": [{"type": "text", "text": str(e)[:2000]}], "isError": True})
