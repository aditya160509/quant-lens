"""Your own data, harder tests, what a strategy reads and must have, and running a script over many names."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.api import studio_v3 as studio
from app.services.charts import keep
from app.services.studio_v3.core import backtest, hard, honest, own, repo

router = APIRouter(prefix="/studio-v3", tags=["studio-tools"])


def _do(fn, *a, **k) -> Any:
    try:
        return backtest._clean(fn(*a, **k))
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\"")) from e
    except (ValueError, SyntaxError) as e:
        raise HTTPException(422, str(e)) from e


@router.get("/own")
def tables() -> dict[str, Any]:
    return {"tables": own.listing()}


@router.post("/own/{name}")
async def bring(name: str, request: Request, date: str = "", symbol: str = "", lag: int = 1, keep: int = 63, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """A CSV as the next version of a table; its columns are then fields named own_<table>_<column>."""
    studio._human_only(x_studio_actor, "Bringing in data")
    try:
        text = (await request.body()).decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise HTTPException(422, "Save the file as UTF-8 text first") from e
    return await studio.asyncio.to_thread(_do, own.bring, name, text, date, symbol, lag, keep)


class Change(BaseModel):
    lag: int | None = None
    keep: int | None = None
    version: int | None = None


@router.put("/own/{name}")
def change(name: str, x: Change, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    studio._human_only(x_studio_actor, "Changing data")
    return _do(own.change, name, x.lag, x.keep, x.version)


@router.delete("/own/{name}")
def drop(name: str, x_studio_actor: str | None = Header(None)) -> dict[str, bool]:
    studio._human_only(x_studio_actor, "Removing data")
    _do(own.drop, name)
    return {"ok": True}


@router.get("/most/{n}")
def most_traded(n: int) -> dict[str, Any]:
    """The names traded most, as a list to run a script over."""
    return {"names": backtest._universe(backtest.Settings(top_n=max(1, min(n, 1000))))}


class Draft(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)  # strategy_id or spec, with run settings


@router.post("/build/random-prices")
def random_prices(x: Draft) -> dict[str, Any]:
    spec, settings, _, _ = _do_parse(x.payload)
    return _do(hard.random_prices, spec, settings)


@router.post("/build/reads")
def reads(x: Draft) -> dict[str, Any]:
    spec, settings, _, _ = _do_parse(x.payload)
    return _do(hard.reads, spec, settings)


class Two(BaseModel):
    old: str = Field("", max_length=2_000_000)
    new: str = Field("", max_length=2_000_000)


@router.post("/build/blocks")
def blocks(x: Two) -> dict[str, Any]:
    return {"blocks": repo.blocks(x.old, x.new)}


class Files(BaseModel):
    code: str = ""
    files: dict[str, str] = Field(default_factory=dict)


@router.post("/build/faults")
def faults(x: Files) -> dict[str, Any]:
    """Small faults put in the code one at a time, and the ones no test noticed."""
    return _do(hard.on_purpose, {"main.py": x.code, **x.files})


def _do_parse(payload: dict[str, Any]):
    try:
        return studio.parse_payload(payload)
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(422, str(e).strip("'\"")) from e


@router.get("/projects/{kid}/must")
def must(kid: str) -> dict[str, Any]:
    """What every strategy of a project must have, and which lack it."""
    doc = _do(keep.one, kid)["doc"]
    asked, out = doc.get("must") or [], {}
    for sid in doc.get("strategies", []) if asked else []:
        try:
            spec, settings, _, _ = studio.parse_payload({"strategy_id": sid})
        except KeyError:
            continue
        if gaps := hard.lacks(spec, settings, asked, len(honest.ideas(sid))):
            out[sid] = gaps
    return {"rules": hard.MUST, "asked": asked, "lacks": out}
