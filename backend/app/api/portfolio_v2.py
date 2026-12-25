"""Portfolio: saved portfolios, the pages about them, and one question at a time for a card or an agent.

`GET /features` lists every page with its settings, its outputs, what each column means and the settings of each card. A page runs as a job; `POST /ask/{card}` answers one card with other settings."""

from __future__ import annotations

import json
import re
from concurrent.futures import TimeoutError as Waited
from datetime import date
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field, ValidationError

from app.services.portfolio_v2 import pages, record, service, takeaway
from app.services.portfolio_v2.core import figures, importer, panel, store
from app.services.portfolio_v2.core.data_loader import BACKEND_DATA
from app.services.portfolio_v2.pages import measures as own_measures
from app.services.portfolio_v2.pages import overview as overview_page
from app.services.portfolio_v2.pages.overview import remember
from app.services.studio.jobs import JobStore
from app.services.studio_v3.core.backtest import Refusal

router = APIRouter(prefix="/labs/portfolio/v2", tags=["portfolio-v2"])
JOBS = JobStore(path=BACKEND_DATA / "portfolio_v2/jobs.json")
RESULTS = BACKEND_DATA / "portfolio_v2/results"
QUICK = 2.5  # seconds a page is waited for, so that its first look is the answer


async def _do(fn, *args, **k) -> Any:
    """Run off the event loop, with what the reader can mend as 422 and what is not there as 404."""
    try:
        return await run_in_threadpool(fn, *args, **k)
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]) if e.args else "Not found") from e
    except store.Changed as e:
        raise HTTPException(409, str(e)) from e
    except ValidationError as e:
        first = e.errors()[0]
        raise HTTPException(422, f"{'.'.join(map(str, first['loc']))}: {first['msg']}") from e
    except (ValueError, Refusal) as e:
        raise HTTPException(422, str(e)) from e


# --- pages ------------------------------------------------------------------


@router.get("/features")
def features() -> dict[str, Any]:
    return {"status": "ok", "features": pages.manifest()}


@router.get("/symbols")
def symbols(q: str = Query("", max_length=80), limit: int = Query(25, ge=1, le=100)) -> dict[str, Any]:
    return {"status": "ok", "symbols": service.search(q, limit)}


def _execute(job_id: str, page: str, payload: dict[str, Any]) -> dict[str, str]:
    def progress(name: str, percent: float) -> None:
        if (JOBS.get(job_id) or {}).get("status") == "cancelled":
            raise ValueError("Cancelled")
        JOBS.update(job_id, progress={"percent": percent, "message": name})

    result = pages.run(page, payload, progress)
    result["meta"]["run"]["id"] = job_id
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{job_id}.json"
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(result, allow_nan=False))
    draft.replace(path)
    return {"result_file": path.name}


@router.post("/feature/{feature_id}/jobs")
async def create_job(feature_id: str, request: dict[str, Any]) -> dict[str, Any]:
    payload = request.get("payload", request)
    if not isinstance(payload, dict) or len(json.dumps(payload)) > 100_000:
        raise HTTPException(422, "The settings are not an object, or are too long")

    def start() -> dict[str, Any]:
        page = pages.page_of(feature_id)
        panel.saved(str(payload.get("portfolio_id") or ""))
        job = JOBS.create(job_type=feature_id, params={"feature_id": feature_id, "payload": payload})
        done = JOBS.submit(job["job_id"], _execute, job["job_id"], page, payload)
        try:
            done.result(QUICK)
        except Waited:
            pass
        return JOBS.get(job["job_id"]) or job

    job = await _do(start)
    return {"job_id": job["job_id"], "status": job["status"], "feature_id": feature_id}


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id) or not (job := JOBS.get(job_id)):
        raise HTTPException(404, "Unknown job")
    out = {key: job[key] for key in ("job_id", "status", "progress", "error", "created_at", "updated_at")}
    if job["status"] == "completed":
        path = RESULTS / job["result"]["result_file"]
        if not path.is_file():
            raise HTTPException(404, "This run is no longer kept")
        out["result"] = json.loads(path.read_text())
    return out


@router.post("/jobs/{job_id}/cancel")
def cancel(job_id: str) -> dict[str, Any]:
    if not (job := JOBS.cancel(job_id)):
        raise HTTPException(404, "Unknown job")
    return {"job_id": job_id, "status": job["status"]}


class Ask(BaseModel):
    page: str = Field(max_length=40)
    payload: dict[str, Any] = {}
    options: dict[str, Any] = {}


@router.post("/ask/{card}")
async def ask(card: str, request: Ask) -> dict[str, Any]:
    """One card of a page, with the page's settings in `payload` and its own in `options`."""
    if card not in pages.CARDS or pages.CARDS[card].page != request.page:
        raise HTTPException(404, f"There is no card called {card} on {request.page}")
    return await _do(lambda: pages.answer(pages.Ctx(request.page, request.payload), card, request.options))


class Look(Ask):
    cards: list[str] = Field(min_length=1, max_length=40)


@router.post("/look")
async def look_at(request: Look) -> dict[str, Any]:
    """Some cards of one page, answered together as a run of that page would, for a page the reader put together."""
    if request.page not in pages.PAGES or any(k not in pages.CARDS or pages.CARDS[k].page != request.page for k in request.cards):
        raise HTTPException(404, "There is no such card")
    return await _do(pages.run, request.page, request.payload, None, request.cards)


class Shared(BaseModel):
    name: str = Field(max_length=80)
    page: dict[str, Any]
    groups: list[dict[str, Any]] = Field(min_length=1, max_length=20)
    days: int | None = Field(None, ge=1, le=3650)


@router.get("/shares")
async def shares() -> dict[str, Any]:
    """The links that are open."""
    return {"shares": await _do(lambda: store.kv("shares") or {})}


@router.post("/shares")
async def share(body: Shared) -> dict[str, Any]:
    """Keep a page behind a link as it is now, every sum a share of the portfolio."""
    if len(json.dumps(body.page)) > 1_500_000:
        raise HTTPException(413, "The page is too large to share")
    return await _do(takeaway.share, body.name, body.groups, body.page, body.days)


@router.get("/shares/{token}")
async def shared(token: str) -> dict[str, Any]:
    return await _do(takeaway.shared, token)


@router.delete("/shares/{token}")
async def unshare(token: str) -> dict[str, Any]:
    return await _do(takeaway.unshare, token)


class Presets(BaseModel):
    cost: float | None = Field(None, ge=0, le=200)
    rate_short: float | None = Field(None, ge=0, le=0.7)
    rate_long: float | None = Field(None, ge=0, le=0.7)
    lots: str | None = Field(None, pattern="^(fifo|highest|least_tax)$")
    window: int | None = Field(None, ge=120, le=5000)
    estimator: str | None = Field(None, max_length=40)
    inflation: float | None = Field(None, ge=-0.05, le=0.2)
    fee: float | None = Field(None, ge=0, le=0.05)
    benchmark: str | None = Field(None, max_length=80)
    band: float | None = Field(None, gt=0, le=1)
    holding: float | None = Field(None, gt=0, le=10)


@router.get("/presets")
async def presets() -> dict[str, Any]:
    """Where the reader's settings start on every page, and what a new portfolio starts with."""
    return {"presets": await _do(lambda: store.kv("presets") or {})}


@router.put("/presets")
async def set_presets(body: Presets) -> dict[str, Any]:
    return {"presets": await _do(lambda: store.kv("presets", body.model_dump(exclude_none=True)))}


# --- saved portfolios -------------------------------------------------------


@router.get("/portfolios")
async def listing(trashed: bool = False) -> dict[str, Any]:
    await _do(service.bring_books)
    return {"portfolios": await _do(service.cards, trashed)}


@router.get("/everything")
async def everything(ids: str | None = Query(None, max_length=4000)) -> dict[str, Any]:
    """Every portfolio, those that need the reader first, and what they come to together. `ids`, joined by commas, are the ones added up."""
    return await _do(overview_page.everything, None if ids is None else [x for x in ids.split(",") if x])


@router.post("/portfolios/from-run/{job_id}")
async def from_run(job_id: str) -> dict[str, Any]:
    """Opens what an old link to Studio's Portfolio pointed at."""
    return await _do(service.from_run, job_id)


@router.post("/portfolios")
async def create(doc: store.Portfolio) -> dict[str, Any]:
    return await _do(service.create, doc)


@router.get("/portfolios/{pid}")
async def get(pid: str) -> dict[str, Any]:
    def named() -> dict[str, Any]:
        p = panel.saved(pid)
        return p | {"names": {h["ref"]: panel.label(h["ref"]) for h in p["holdings"]}, "benchmark_name": panel.label(p["benchmark"])}

    return await _do(named)


@router.put("/portfolios/{pid}")
async def save(pid: str, doc: store.Portfolio, seen: float | None = None) -> dict[str, Any]:
    return await _do(service.save, pid, doc, seen)


@router.delete("/portfolios/{pid}")
async def trash(pid: str) -> dict[str, str]:
    await _do(store.trash, pid)
    return {"id": pid}


@router.post("/portfolios/{pid}/restore")
async def restore(pid: str) -> dict[str, str]:
    await _do(store.trash, pid, True)
    return {"id": pid}


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.post("/portfolios/{pid}/copy")
async def copy(pid: str, to: Name) -> dict[str, Any]:
    return await _do(lambda: store.create(store.Portfolio(**(store.get(pid) | {"name": to.name}))))


@router.get("/portfolios/{pid}/overview")
async def overview(pid: str, draft: str = Query("", max_length=8000), slice: str = Query("", max_length=8000), against_all: str = Query("", max_length=80), since: str = Query("", max_length=10), until: str = Query("", max_length=10), as_of: str = Query("", max_length=10)) -> dict[str, Any]:
    """`draft` is a JSON object of weights being tried, `slice` one of what to show: {"group": ["Shares"], "age": ["long"]}."""

    def look() -> dict[str, Any]:
        out = pages.run("overview", {"portfolio_id": pid, "draft": draft, "slice": slice, "against_all": against_all, "since": since, "until": until, "as_of": as_of})
        if not (draft or slice or against_all or since or until or as_of):
            remember(pages.Ctx("overview", {"portfolio_id": pid}))
        return out

    return await _do(look)


@router.get("/portfolios/{pid}/file", response_class=PlainTextResponse)
async def file(pid: str) -> PlainTextResponse:
    text, name = await _do(service.exported, pid), re.sub(r"[^A-Za-z0-9 _-]+", "", (await _do(panel.saved, pid))["name"]).strip() or "portfolio"
    return PlainTextResponse(text, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


class Trades(BaseModel):
    trades: list[store.Trade] = Field(max_length=20_000)


@router.get("/portfolios/{pid}/workbook")
async def workbook(pid: str) -> Response:
    """An Excel file with formulas in it."""
    return Response(await _do(takeaway.workbook, pid), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="portfolio.xlsx"'})


@router.get("/portfolios/{pid}/text", response_class=PlainTextResponse)
async def text(pid: str, sums: bool = False) -> str:
    """The portfolio in plain words, for an assistant. Without `sums` nothing says how much money there is."""
    return await _do(takeaway.plain, pid, sums)


@router.post("/portfolios/{pid}/trades")
async def add_trades(pid: str, body: Trades) -> dict[str, Any]:
    return await _do(service.add_trades, pid, body.trades)


class Targets(BaseModel):
    targets: dict[str, float] = Field(max_length=500)
    cash: float | None = None


@router.post("/portfolios/{pid}/targets")
async def targets(pid: str, body: Targets) -> dict[str, Any]:
    return await _do(service.set_targets, pid, body.targets, body.cash)


class Order(BaseModel):
    ref: str = Field(max_length=80)
    shares: float = Field(allow_inf_nan=False)  # below zero is sold
    price: float = Field(gt=0, allow_inf_nan=False)


class Done(BaseModel):
    orders: list[Order] = Field(max_length=500)
    cost: float = Field(0, ge=0, allow_inf_nan=False)
    money: float = Field(0, allow_inf_nan=False)


@router.post("/portfolios/{pid}/done")
async def done(pid: str, body: Done) -> dict[str, Any]:
    return await _do(service.mark_done, pid, [o.model_dump() for o in body.orders], body.cost, body.money)


class PaperStart(BaseModel):
    since: date | None = None


@router.get("/portfolios/{pid}/steps")
async def steps(pid: str) -> dict[str, int]:
    """How many changes can be undone and brought back."""
    return await _do(store.steps, pid)


@router.post("/portfolios/{pid}/undo")
async def undo(pid: str) -> dict[str, Any]:
    return await _do(store.undo, pid)


@router.post("/portfolios/{pid}/redo")
async def redo(pid: str) -> dict[str, Any]:
    return await _do(store.redo, pid)


@router.get("/portfolios/{pid}/problems")
async def problems(pid: str) -> dict[str, Any]:
    """What does not add up in the record of trades, each with a way to mend it."""
    return {"problems": await _do(record.problems, pid)}


@router.post("/portfolios/{pid}/mend")
async def mend(pid: str, fix: dict[str, Any]) -> dict[str, Any]:
    """Apply the `fix` of one of the problems."""
    return await _do(record.mend, pid, fix)


class Happened(BaseModel):
    kind: str = Field(pattern="^(split|merge|spin|move)$")
    ref: str = Field(max_length=80)
    date: date
    ratio: float = Field(1, gt=0, le=1000)
    into: str = Field("", max_length=80)
    cash: float = Field(0, ge=0, le=1e6)
    part: float = Field(0, ge=0, lt=1)
    account: str = Field("", max_length=60)
    to: str = Field("", max_length=60)
    shares: float = Field(0, ge=0, le=1e12)


@router.post("/portfolios/{pid}/happened")
async def happened(pid: str, body: Happened) -> dict[str, Any]:
    """A split, a merger, a spin-off, or shares moved between accounts. Cost and buying day are kept."""
    more = body.model_dump(exclude={"kind", "ref", "date"})
    return await _do(lambda: record.happened(pid, body.kind, body.ref, body.date, **more))


@router.put("/portfolios/{pid}/views/{ref}")
async def set_view(pid: str, ref: str, view: store.View | None = None) -> dict[str, Any]:
    """What the reader expects of a holding. An empty body forgets it."""
    return await _do(service.set_view, pid, ref, view)


class Said(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/portfolios/{pid}/decisions")
async def decide(pid: str, request: Said) -> dict[str, Any]:
    """Write down a decision, with the portfolio as it is now."""
    return await _do(service.decide, pid, request.text)


@router.delete("/portfolios/{pid}/decisions/{did}")
async def forget_decision(pid: str, did: str) -> dict[str, Any]:
    return await _do(service.forget_decision, pid, did)


@router.post("/portfolios/{pid}/paper")
async def start_paper(pid: str, body: PaperStart, x_studio_actor: str | None = Header(None)) -> dict[str, Any]:
    """Follow a portfolio on paper from a day on. As in Studio, an agent cannot start one."""
    if (x_studio_actor or "").startswith("agent"):
        raise HTTPException(403, "Starting on paper needs a person's click")
    return await _do(service.start_paper, pid, body.since)


@router.delete("/portfolios/{pid}/paper")
async def stop_paper(pid: str) -> dict[str, Any]:
    return await _do(service.stop_paper, pid)


# --- import, series, scenarios ----------------------------------------------


class Pasted(BaseModel):
    text: str = Field(max_length=importer.MAX_BYTES)
    reading: str | None = Field(None, pattern="^(shares|value|weight)$")
    columns: dict[str, int] | None = None  # what each column is, by its place from 0
    names: dict[str, str] | None = None  # tickers for names the file uses
    account: str | None = Field(None, max_length=60)


@router.post("/import/text")
async def import_text(body: Pasted) -> dict[str, Any]:
    """How pasted text would be read. Nothing is saved."""
    return await _do(service.preview, body.text, body.reading, body.columns, body.names, body.account)


class Lesson(BaseModel):
    shape: str = Field(pattern="^[0-9a-f]{16}$")
    columns: dict[str, int] | None = None
    names: dict[str, str] = Field(default_factory=dict, max_length=2000)
    account: str | None = Field(None, max_length=60)


@router.post("/import/teach")
async def import_teach(body: Lesson) -> dict[str, Any]:
    """Remember what the columns and names of a file mean, for the next one like it."""
    return await _do(service.teach, body.shape, body.columns, body.names, body.account)


@router.post("/import/file")
async def import_file(upload: UploadFile, reading: str | None = Query(None, pattern="^(shares|value|weight)$"), how: str = Query("{}", max_length=20_000)) -> dict[str, Any]:
    """The same for a file. `how` is a JSON object with the columns, names and account of `/import/text`."""
    raw = await upload.read(importer.MAX_BYTES + 1)
    if len(raw) > importer.MAX_BYTES:
        raise HTTPException(413, "Files go up to 5 MB")
    try:
        more = Pasted(text="", **json.loads(how))
    except (ValueError, TypeError) as e:
        raise HTTPException(422, "Could not read what the columns are") from e
    return await _do(service.preview, raw, reading, more.columns, more.names, more.account)


@router.get("/templates")
def templates() -> dict[str, Any]:
    return {"templates": store.templates(panel.known())}


class Series(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    dates: list[str] = Field(min_length=20, max_length=30_000)
    returns: list[float] = Field(min_length=20, max_length=30_000)


@router.get("/series")
async def series() -> dict[str, Any]:
    return {"series": await _do(store.all_series)}


@router.post("/series")
async def add_series(body: Series) -> dict[str, Any]:
    if len(body.dates) != len(body.returns):
        raise HTTPException(422, "Every date needs a return")
    return await _do(store.add_series, body.name, body.dates, body.returns)


class Made(BaseModel):
    ref: str = Field(min_length=1, max_length=80)
    name: str = Field("", max_length=80)
    times: float = Field(1, ge=-5, le=10)
    fee: float = Field(0, ge=0, le=0.2)
    borrow: float = Field(0.015, ge=0, le=0.2)
    most: float | None = Field(None, gt=0, le=1)
    least: float | None = Field(None, lt=0, ge=-1)
    lag: int = Field(0, ge=0, le=252)
    before: str = Field("", max_length=80)
    save: bool = False


@router.post("/series/made")
async def make_series(body: Made) -> dict[str, Any]:
    """A line changed before use. Without `save` it only says what would come out."""

    def make() -> dict[str, Any]:
        got = service.made_line(body.ref, times=body.times, fee=body.fee, borrow=body.borrow, most=body.most, least=body.least, lag=body.lag, before=body.before)
        dates, returns = got.pop("dates"), got.pop("returns")
        return got | (store.add_series(body.name.strip() or f"{panel.label(body.ref)}, changed", dates, returns) if body.save else {})

    return await _do(make)


class Scenario(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    shocks: dict[str, float] = Field(min_length=1, max_length=100)
    follow: bool = True
    level: float = Field(0, ge=0, lt=1)


class Inside(BaseModel):
    text: str = Field("", max_length=200_000)


@router.get("/inside")
async def inside() -> dict[str, Any]:
    """What the reader says each fund holds."""
    return {"inside": await _do(lambda: store.kv("inside") or {})}


@router.put("/inside/{ref}")
async def set_inside(ref: str, body: Inside) -> dict[str, Any]:
    """Names and shares of what a fund holds, a line each. Empty text forgets them."""
    return {"inside": await _do(service.set_inside, ref, body.text)}


@router.get("/measures")
async def measures() -> dict[str, Any]:
    """The reader's own measures, and every figure and operator a formula may use."""
    return await _do(lambda: {"measures": [m.model_dump() for m in own_measures.kept()], "words": own_measures.words(), "operators": list(figures.OPERATORS)})


class Try(BaseModel):
    portfolio_id: str = Field(max_length=80)
    measure: store.Measure


@router.post("/measures/try")
async def try_measure(request: Try) -> dict[str, Any]:
    """What a formula gives for a portfolio and each of its holdings, with nothing saved."""
    return await _do(lambda: own_measures.attempt(pages.Ctx("overview", {"portfolio_id": request.portfolio_id}), request.measure))


@router.put("/measures/{name}")
async def keep_measure(name: str, measure: store.Measure) -> dict[str, Any]:
    """Keep a measure under a name, in place of the one that had it."""

    def keep() -> dict[str, Any]:
        own_measures.fits(measure)
        now = [m.model_dump() for m in own_measures.kept()]
        at = next((i for i, m in enumerate(now) if m["name"] == name), len(now))
        if at == len(now) and len(now) >= 50:
            raise ValueError("At most 50 measures")
        if any(m["name"] == measure.name for i, m in enumerate(now) if i != at):
            raise ValueError("Another measure has that name")
        now[at : at + 1] = [measure.model_dump()]
        return {"measures": store.kv("measures", now)}

    return await _do(keep)


@router.delete("/measures/{name}")
async def forget_measure(name: str) -> dict[str, Any]:
    return await _do(lambda: {"measures": store.kv("measures", [m.model_dump() for m in own_measures.kept() if m.name != name])})


@router.put("/scenarios")
async def keep_scenario(body: Scenario) -> dict[str, Any]:
    def keep() -> dict[str, Any]:
        kept = [k for k in store.kv("scenarios") or [] if k["name"] != body.name]
        store.kv("scenarios", [*kept[-49:], body.model_dump()])
        return {"scenarios": store.kv("scenarios")}

    return await _do(keep)


@router.delete("/scenarios/{name}")
async def forget_scenario(name: str) -> dict[str, Any]:
    return await _do(lambda: {"scenarios": store.kv("scenarios", [k for k in store.kv("scenarios") or [] if k["name"] != name])})
