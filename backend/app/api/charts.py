"""The chart page: bars, names, facts, what is saved and alerts."""

from __future__ import annotations

from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.services.charts import alerts, bars, facts, keep, names, python, yahoo

router = APIRouter(prefix="/charts/v1", tags=["charts"])


async def _do(fn, *args, **k) -> Any:
    try:
        return await run_in_threadpool(fn, *args, **k)
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]) if e.args else "Not found") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/bars")
async def get_bars(symbol: str = Query(max_length=120), tf: str = "D", session: str = Query("regular", pattern="^(regular|extended|all)$"), adjusted: bool = True, start: int | None = None, end: int | None = None, limit: int | None = Query(None, ge=1, le=200_000)) -> Response:
    """Bars as columns, the times in UTC milliseconds: when each opened, or the day itself from a day up."""

    def work() -> bytes:
        import orjson

        t = bars.get(symbol, tf, session, adjusted, start, end, limit)
        x = {k[0]: t[k].to_numpy() for k in ("open", "high", "low", "close", "volume")}
        size = np.abs(x["c"]).max() if len(t) else 1
        digits = 2 if size >= 1000 else 4 if size >= 1 else 8
        return orjson.dumps({"t": t["time"].to_numpy(np.int64), **{k: np.round(v.astype(np.float64), digits if k != "v" else 2) for k, v in x.items()}}, option=orjson.OPT_SERIALIZE_NUMPY)

    return Response(await _do(work), media_type="application/json")


@router.get("/about")
async def about(symbol: str = Query(max_length=120)) -> dict[str, Any]:
    """What a chart must know of a name before it draws it: zone, hours, precision, kind."""

    def work() -> dict[str, Any]:
        parts = names.terms(symbol)
        one = len(parts) == 1 and parts[0].kind == "name"
        first = next((t.text for t in parts if t.kind == "name"), "")
        said, kind = names.label(first) if one else (symbol.upper(), "formula")
        line = first.startswith(names.LINES)
        if not line and one and not yahoo.about(first) and names.ours(first) is None:
            yahoo.bars(first, "1d")
            said, kind = names.label(first)
        h = bars.hours(first)
        clock = lambda m: f"{m // 60:02d}{m % 60:02d}"
        price = float(bars.get(symbol, "D", limit=1)["close"].iloc[-1])
        return {"symbol": first if one else symbol.upper(), "name": said, "kind": kind, "zone": h.zone, "session": "24x7" if h.always else f"{clock(h.opens)}-{clock(h.closes)}", "extended": None if h.always or (h.first, h.last) == (h.opens, h.closes) else f"{clock(h.first)}-{clock(h.last)}", "currency": yahoo.about(first).get("currency") or (names.world()[first][2] if first in names.world() else "USD"), "exchange": yahoo.about(first).get("fullExchangeName", ""), "tick": 0.0001 if abs(price) < 5 and kind in ("money", "formula", "factor") else 0.01, "daily_only": line, "one_value": line, "no_volume": line or not one or kind in ("money", "index"), "sector": facts.market.sector_of().get(names.ours(first) or "", "")}

    return await _do(work)


@router.get("/windows")
async def get_windows(symbol: str, start: int, end: int, session: str = "regular") -> dict[str, Any]:
    return {"windows": await _do(bars.windows, names.clean(symbol), start, end, session)}


@router.get("/search")
async def search(q: str = Query("", max_length=60), kind: str = "", limit: int = Query(40, ge=1, le=200)) -> dict[str, Any]:
    return {"names": await _do(names.search, q, kind, limit), "kinds": names.KINDS}


@router.get("/names")
async def all_names() -> dict[str, Any]:
    """Every name with prices here, for a search that answers as it is typed."""
    return {"names": await _do(names.everything)}


@router.get("/details")
async def details(symbol: str = Query(max_length=120)) -> dict[str, Any]:
    return await _do(facts.details, names.clean(symbol))


class Asked(BaseModel):
    symbols: list[str] = Field(max_length=300)


@router.post("/quotes")
async def quotes(body: Asked) -> dict[str, Any]:
    return {"rows": await _do(facts.quotes, body.symbols)}


@router.get("/events")
async def events(symbol: str = Query(max_length=120), start: int = 0, end: int = 4_102_444_800_000) -> dict[str, Any]:
    return {"events": await _do(facts.events, names.clean(symbol), start, end)}


@router.get("/calendar")
async def calendar(symbols: str = Query("", max_length=4000), days: int = Query(45, ge=1, le=120)) -> dict[str, Any]:
    return {"rows": await _do(facts.calendar, [s for s in symbols.split(",") if s], days)}


@router.get("/figure")
async def figure(symbol: str = Query(max_length=60), what: str = Query(max_length=40)) -> dict[str, Any]:
    """A company figure through time, from the day each value was known."""
    return await _do(facts.figure, names.clean(symbol), what)


@router.get("/figures")
def figures() -> dict[str, Any]:
    return {"figures": facts.COMPANY | facts.RATIOS}


class Script(BaseModel):
    source: str = Field(max_length=200_000)
    symbol: str = Field(max_length=120)
    tf: str = Field("D", max_length=8)
    session: str = Field("regular", pattern="^(regular|extended|all)$")
    adjusted: bool = True
    inputs: dict[str, bool | int | float | str] = Field(default_factory=dict)
    limit: int = Field(5000, ge=2, le=20_000)
    end: int | None = None


@router.post("/python")
async def python_script(body: Script) -> dict[str, Any]:
    """Runs a Python script on a symbol's bars and says what it drew."""
    return await _do(python.run, body.source, body.symbol, body.tf, body.session, body.adjusted, body.inputs, body.limit, body.end)


@router.post("/python/check")
def python_check(body: Script) -> dict[str, Any]:
    return python.wrong(body.source) or {"ok": True}


# --- what is saved ------------------------------------------------------------


class Kept(BaseModel):
    name: str = Field("Untitled", max_length=120)
    doc: dict[str, Any]
    note: str = Field("", max_length=200)


@router.get("/kept/{kind}")
async def listing(kind: str, whole: bool = False) -> dict[str, Any]:
    return {"kept": await _do(keep.listing, kind, whole)}


@router.post("/kept/{kind}")
async def make(kind: str, body: Kept) -> dict[str, Any]:
    return await _do(keep.save, kind, body.name, body.doc, None, body.note)


@router.put("/kept/{kind}/{kid}")
async def save(kind: str, kid: str, body: Kept) -> dict[str, Any]:
    if not kid.replace("-", "").isalnum() or len(kid) > 40:
        raise HTTPException(422, "This id cannot be used")
    return await _do(keep.save, kind, body.name, body.doc, kid, body.note)


@router.get("/one/{kid}")
async def one(kid: str) -> dict[str, Any]:
    return await _do(keep.one, kid)


@router.get("/one/{kid}/versions")
async def versions(kid: str) -> dict[str, Any]:
    return {"versions": await _do(keep.versions, kid)}


@router.delete("/one/{kid}")
async def drop(kid: str) -> dict[str, str]:
    await _do(keep.drop, kid)
    return {"id": kid}


@router.post("/one/{kid}/back")
async def back(kid: str) -> dict[str, Any]:
    return await _do(keep.back, kid)


# --- alerts -------------------------------------------------------------------


@router.get("/alerts")
async def alert_list() -> dict[str, Any]:
    """Every alert and what has fired. Asking also looks at the prices, at most once a minute."""
    return await _do(alerts.look)


class Fired(BaseModel):
    price: float | None = None
    said: str = Field("", max_length=400)


@router.post("/alerts/{kid}/fired")
async def fired(kid: str, body: Fired) -> dict[str, Any]:
    """An alert on a study, a script or a drawing, which only the open chart can see, has gone off there."""
    return await _do(alerts.fire, kid, body.price, body.said)


@router.delete("/alerts/log")
async def clear_log() -> dict[str, str]:
    await _do(alerts.clear)
    return {"status": "ok"}
