"""Research: projects, data, studies, the library and the paper, under /api/labs/research."""

from __future__ import annotations

import io
import json
import re
import secrets
import sys
import time
import zipfile
from importlib.metadata import version
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.services.research import studies
from app.services.research.desk import advice, classes, cleaning, commands, examples, extras, figures, handing, judge, library, store, work, writing

router = APIRouter(prefix="/labs/research", tags=["research"])
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
SHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _do(fn: Any, *args: Any, **k: Any) -> Any:
    """Off the event loop. What the reader can mend is 422, what is not there is 404."""
    try:
        return await run_in_threadpool(fn, *args, **k)
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]) if e.args else "Not found") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


def _file(data: bytes, kind: str, name: str = "") -> Response:
    safe = re.sub(r"[^\w .()-]", "", name).strip()[:80] or "file"
    return Response(data, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{safe}"'} if name else {"Cache-Control": "no-store"})


# --- what can be done ---------------------------------------------------------


@router.get("/studies")
def all_studies() -> dict[str, Any]:
    return {"studies": studies.manifest(), "goals": [{"id": k, "said": v} for k, v in advice.GOALS], "alarms": extras.alarms(), "examples": [dict(zip(("id", "name", "about", "data"), e, strict=True)) for e in examples.LIST], "shelf": work.SHELF, "templates": [{"id": k, "name": v["name"]} for k, v in writing.TEMPLATES.items()]}


@router.get("/styles")
async def citation_styles(q: str = Query("", max_length=80)) -> dict[str, Any]:
    words = q.lower().split()
    got = await _do(writing.styles)
    hits = [s for s in got if all(w in f"{s[0]} {s[1]}".lower() for w in words)]
    return {"styles": [{"id": i, "name": n} for i, n in sorted(hits, key=lambda s: len(s[1]))[:40]]}


# --- projects -------------------------------------------------------------------


class NewProject(BaseModel):
    name: str = Field(max_length=120)
    kind: Literal["college", "thesis", "article", "quick"] = "college"


class ProjectChange(BaseModel):
    name: str | None = Field(None, max_length=120)
    kind: Literal["college", "thesis", "article", "quick"] | None = None
    state: dict[str, Any] | None = None


def _project(id: str) -> dict[str, Any]:
    p = store.one("projects", id)
    tables = [{"id": t["id"], "name": t["name"], "source": t["source"], "rows": len(store.frame(t["id"])[0].df), "created": t["created"]} for t in store.rows("SELECT * FROM tables WHERE project = ? ORDER BY created", id)]
    words = store.rows("SELECT words FROM versions WHERE project = ? ORDER BY at DESC LIMIT 1", id)
    return {**p, "tables": tables, "runs": work.listed(id), "words": words[0]["words"] if words else 0, "refs": store.rows("SELECT COUNT(*) AS n FROM refs WHERE project = ?", id)[0]["n"], "next": advice.next_step(p), "diary": store.rows("SELECT what, said, place, at FROM diary WHERE project = ? ORDER BY at DESC LIMIT 60", id), "comments": store.rows("SELECT * FROM comments WHERE project = ? ORDER BY at", id), "groups": classes.of(id), "links": store.rows("SELECT token, role, name, created, seen FROM links WHERE project = ? ORDER BY created", id)}


@router.get("/projects")
async def projects() -> dict[str, Any]:
    return {"projects": await _do(store.projects)}


@router.post("/projects")
async def new_project(body: NewProject) -> dict[str, Any]:
    return await _do(store.create, body.name, body.kind)


@router.post("/example")
async def example(which: Literal["survey", "events", "factor", "policy"] = "survey") -> dict[str, Any]:
    return await _do(examples.make, which)


@router.get("/projects/{id}")
async def project(id: str) -> dict[str, Any]:
    return await _do(_project, id)


@router.patch("/projects/{id}")
async def change_project(id: str, body: ProjectChange) -> dict[str, Any]:
    def go() -> dict[str, Any]:
        p = store.one("projects", id)
        new = {k: v for k, v in body.model_dump(exclude_none=True).items() if k != "state"}
        if body.state is not None:
            new["state"] = {k: v for k, v in {**p["state"], **body.state}.items() if v is not None}
            if len(json.dumps(new["state"])) > 400_000:
                raise ValueError("That is too much to keep in one project")
        if new:
            store.change("projects", id, **new, updated=time.time())
        return store.one("projects", id)

    return await _do(go)


@router.delete("/projects/{id}")
async def drop_project(id: str) -> dict[str, Any]:
    await _do(store.remove_project, id)
    return {"ok": True}


# --- data ----------------------------------------------------------------------------


@router.post("/projects/{id}/tables")
async def add_table(id: str, file: UploadFile, sheet: str | None = Query(None, max_length=80)) -> dict[str, Any]:
    data = await file.read()
    t = await _do(store.add_file, id, file.filename or "data.csv", data, sheet)
    return await _do(work.view, t["id"])


class Pasted(BaseModel):
    text: str = Field(max_length=5_000_000)
    name: str = Field("Pasted", max_length=80)


@router.post("/projects/{id}/paste")
async def paste(id: str, body: Pasted) -> dict[str, Any]:
    t = await _do(store.add_file, id, f"{body.name}.csv", body.text.encode())
    return await _do(work.view, t["id"])


class Taken(BaseModel):
    id: str = Field(max_length=30)
    names: list[str] = Field([], max_length=400)
    since: str = Field("", max_length=10)
    freq: Literal["day", "month", "quarter", "year"] = "month"


@router.post("/projects/{id}/shelf")
async def take(id: str, body: Taken) -> dict[str, Any]:
    t = await _do(work.shelf, id, body.id, body.names, body.since, body.freq)
    return await _do(work.view, t["id"])


@router.get("/tables/{id}")
async def table(id: str) -> dict[str, Any]:
    return await _do(work.view, id)


@router.get("/tables/{id}/rows")
async def table_rows(id: str, start: int = Query(0, ge=0), n: int = Query(100, ge=1, le=1000), sort: str = "", down: bool = False, find: str = Query("", max_length=80), only: str = Query("", max_length=4000)) -> dict[str, Any]:
    return await _do(work.page, id, start, n, sort, down, find, [int(x) for x in only.split(",") if x.isdigit()] if only else None)


class Steps(BaseModel):
    steps: list[dict[str, Any]] = Field(max_length=300)


@router.put("/tables/{id}/steps")
async def set_steps(id: str, body: Steps) -> dict[str, Any]:
    def go() -> dict[str, Any]:
        t = store.one("tables", id)
        shut = lambda steps: [s for s in steps if s.get("op") == "seal" and not s.get("off")]  # noqa: E731
        if len(shut(body.steps)) < len(shut(t["steps"])):
            store.tell(t["project"], "sealed", "The seal was taken off without a signed claim. The rows are now like all others", id)
        store.change("tables", id, steps=[{k: v for k, v in s.items() if k != "did"} for s in body.steps])
        v = work.view(id)
        last = v["steps"][-1] if v["steps"] else None
        store.tell(t["project"], "clean", last["did"].get("said") or "Changed a step" if last else "All cleaning steps taken out", id)
        return v

    return await _do(go)


class TableChange(BaseModel):
    name: str = Field(max_length=120)


@router.patch("/tables/{id}")
async def rename_table(id: str, body: TableChange) -> dict[str, Any]:
    await _do(store.one, "tables", id)
    await _do(store.change, "tables", id, name=body.name)
    return await _do(work.view, id)


@router.delete("/tables/{id}")
async def drop_table(id: str) -> dict[str, Any]:
    await _do(store.remove_table, id)
    return {"ok": True}


def _code(id: str) -> str:
    """The cleaning as a script that runs without us."""
    t = store.one("tables", id)
    _, log = store.frame(id)
    f, name = "read_excel" if t["file"].endswith("xlsx") else "read_csv", f"{t['name']}{t['file'][t['file'].rfind('.'):]}" if t["file"] else f"{t['name']}.csv"
    names = {v["label"]: k for k, v in t["info"].items()}
    lines = ["import numpy as np", "import pandas as pd", "", f"df = pd.{f}({name!r})", f"df = df.rename(columns={json.dumps(names, ensure_ascii=False, indent=4)})", ""]
    for s in log:
        if s.get("code"):
            lines += [f"# {s['said']}", s["code"], ""]
    return "\n".join(lines)


@router.get("/tables/{id}/file")
async def table_file(id: str, kind: Literal["csv", "xlsx", "py", "dta", "parquet", "codebook", "madeup"] = Query("csv", alias="as")) -> Response:
    def go() -> Response:
        t = store.one("tables", id)
        if kind == "py":
            return _file(_code(id).encode(), "text/x-python", f"{t['name']}.py")
        if kind == "madeup":
            return _file(handing.same_shape(id).to_csv(index=False).encode(), "text/csv", f"{t['name']}, made up.csv")
        df, out = store.frame(id)[0].df, io.BytesIO()
        if kind == "codebook":
            extras.codebook(id).to_excel(out, index=False, engine="xlsxwriter")
            return _file(out.getvalue(), SHEET, f"{t['name']}, code book.xlsx")
        if kind == "csv":
            return _file(df.to_csv(index=False).encode(), "text/csv", f"{t['name']}.csv")
        if kind == "xlsx":
            df.to_excel(out, index=False, engine="xlsxwriter")
            return _file(out.getvalue(), SHEET, f"{t['name']}.xlsx")
        if kind == "parquet":
            df.to_parquet(out, index=False)
            return _file(out.getvalue(), "application/octet-stream", f"{t['name']}.parquet")
        labels = {c: str(m.get("label") or c)[:80] for c, m in store.frame(id)[0].info.items()}
        df.assign(**{c: df[c].astype(object).where(df[c].notna(), "").astype(str) for c in df.select_dtypes(["string", "object"])}).rename(columns=lambda c: c[:32]).to_stata(out, write_index=False, version=118, variable_labels={c[:32]: v for c, v in labels.items()})
        return _file(out.getvalue(), "application/octet-stream", f"{t['name']}.dta")

    return await _do(go)


class Which(BaseModel):
    goal: str = Field(max_length=20)
    main: str | None = None
    others: list[str] = Field([], max_length=200)


@router.post("/tables/{id}/which")
async def which(id: str, body: Which) -> dict[str, Any]:
    return await _do(lambda: advice.which(store.frame(id)[0], body.goal, body.main, body.others))


# --- runs --------------------------------------------------------------------------------


class Go(BaseModel):
    study: str = Field(max_length=60)
    table: str | None = None
    options: dict[str, Any] = {}
    keep: bool = True


@router.post("/projects/{id}/runs")
async def run(id: str, body: Go) -> dict[str, Any]:
    return await _do(work.go, id, body.study, body.table, body.options, body.keep)


@router.get("/runs/{id}")
async def one_run(id: str) -> dict[str, Any]:
    return await _do(lambda: work.shown(store.one("runs", id)))


class Side(BaseModel):
    runs: list[str] = Field(min_length=2, max_length=10)


@router.post("/projects/{id}/side")
async def side(id: str, body: Side) -> dict[str, Any]:
    return await _do(extras.side_by_side, id, body.runs)


class Lines(BaseModel):
    text: str = Field(max_length=200_000)


class Near(BaseModel):
    col: str
    table: str
    other: str


@router.post("/tables/{id}/near")
async def near_names(id: str, body: Near) -> dict[str, Any]:
    """Names of two tables that are written differently: the sure ones, and those that want a yes or a no."""

    def go() -> dict[str, Any]:
        a, b = store.frame(id)[0], store.frame(body.table)[0]
        return cleaning.near(a.need(body.col)[body.col], b.need(body.other)[body.other])

    return await _do(go)


@router.post("/tables/{id}/commands")
async def run_commands(id: str, body: Lines) -> dict[str, Any]:
    """Stata or SPSS lines run on a copy of the table."""
    return {"lines": await _do(lambda: commands.run(body.text, store.frame(id)[0]))}


class RunChange(BaseModel):
    title: str | None = Field(None, max_length=200)
    note: str | None = Field(None, max_length=4000)
    mark: Literal["", "check", "control", "mistake", "main"] | None = None


@router.patch("/runs/{id}")
async def change_run(id: str, body: RunChange) -> dict[str, Any]:
    def go() -> dict[str, Any]:
        store.one("runs", id)
        if new := body.model_dump(exclude_none=True):
            store.change("runs", id, **new)
        return work.shown(store.one("runs", id))

    return await _do(go)


@router.get("/runs/{id}/code")
async def run_code(id: str) -> Response:
    """The script of this result with the files it reads."""

    def go() -> Response:
        r, buf = store.one("runs", id), io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for k, v in work.package(r).items():
                z.writestr(k, v)
        return _file(buf.getvalue(), "application/zip", f"{r['study']}, code and data.zip")

    return await _do(go)


@router.post("/runs/{id}/again")
async def run_again(id: str) -> dict[str, Any]:
    return await _do(work.again, id)


@router.post("/projects/{id}/again")
async def all_again(id: str) -> dict[str, Any]:
    """Everything that is out of date, run on the data as it is now, and every number that moved."""

    def go() -> dict[str, Any]:
        moved, failed = [], []
        for r in work.listed(id):
            if not r["stale"] or not r["table"]:
                continue
            try:
                got = work.again(r["id"])
                moved.append({"id": r["id"], "question": r["title"] or r["question"], "moved": got["moved"], "said": got["answer"]["said"]})
            except (ValueError, KeyError) as e:
                failed.append({"id": r["id"], "question": r["title"] or r["question"], "why": str(e)})
        return {"runs": moved, "failed": failed}

    return await _do(go)


@router.post("/runs/{id}/stress")
async def stress(id: str) -> dict[str, Any]:
    """The same question asked in other sensible ways, and with the answers shuffled."""
    return await _do(lambda: judge.stress(store.one("runs", id)))


@router.get("/runs/{id}/sealed")
async def sealed(id: str) -> dict[str, Any]:
    return await _do(lambda: judge.sealed(store.one("runs", id)))


@router.post("/runs/{id}/sealed")
async def open_sealed(id: str) -> dict[str, Any]:
    """One signed claim on the rows that were put away. Once."""
    return await _do(lambda: judge.open_sealed(store.one("runs", id)))


@router.get("/projects/{id}/tries")
async def tries(id: str) -> dict[str, Any]:
    return await _do(judge.tries, id)


@router.get("/projects/{id}/questions")
async def questions(id: str) -> dict[str, Any]:
    return {"questions": await _do(judge.questions, id)}


@router.get("/projects/{id}/paragraphs")
async def paragraphs(id: str) -> dict[str, Any]:
    return await _do(judge.paragraphs, id)


@router.get("/projects/{id}/search")
async def search_all(id: str, q: str = Query(min_length=2, max_length=120)) -> dict[str, Any]:
    return {"found": await _do(handing.search, id, q)}


@router.get("/projects/{id}/statements")
async def statements(id: str) -> dict[str, Any]:
    return {"statements": await _do(handing.statements, id)}


@router.get("/projects/{id}/plan.docx")
async def plan_file(id: str, study: str, style: Literal["osf", "aea"] = "osf") -> Response:
    return await _do(lambda: _file(handing.plan(id, study, style), WORD, f"Plan, {style.upper()}.docx"))


class Letter(BaseModel):
    text: str = Field(min_length=10, max_length=120_000)


@router.post("/projects/{id}/referee")
async def referee(id: str, body: Letter) -> dict[str, Any]:
    """A letter of comments as separate points, added to those already here."""

    def go() -> dict[str, Any]:
        p = store.one("projects", id)
        have = p["state"].get("referee") or []
        old = {(r["who"], r["text"]) for r in have}
        rows = [*have, *({"id": store.new_id(), **r} for r in handing.split_letter(body.text) if (r["who"], r["text"]) not in old)]
        store.change("projects", id, state={**p["state"], "referee": rows})
        return {"rows": rows}

    return await _do(go)


@router.get("/projects/{id}/referee.docx")
async def referee_file(id: str) -> Response:
    return await _do(lambda: _file(handing.answers(id), WORD, "Answers to the comments.docx"))


@router.get("/tables/{id}/sees")
async def sees(id: str) -> dict[str, Any]:
    return await _do(judge.sees, id)


def _part(id: str, part: str, where: str) -> dict[str, Any]:
    got = next((x for x in store.one("runs", id)["answer"][where] if x["id"] == part), None)
    if not got:
        raise KeyError("This run has no such part")
    return got


@router.get("/runs/{id}/chart/{part}")
async def chart_file(id: str, part: str, kind: Literal["svg", "png", "pdf"] = Query("svg", alias="as"), save: bool = False) -> Response:
    def go() -> Response:
        c = _part(id, part, "charts")
        return _file(figures.draw(c, kind), {"svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf"}[kind], f"{c['title']}.{kind}" if save else "")

    return await _do(go)


@router.get("/runs/{id}/table/{part}")
async def table_part(id: str, part: str, kind: Literal["csv", "xlsx", "docx", "tex"] = Query("xlsx", alias="as"), stars: bool = True, under: Literal["se", "t"] = "se", hide: list[str] = Query([]), sort: str = "", down: bool = False) -> Response:
    def go() -> Response:
        t = _part(id, part, "tables")
        t = {**t, "cols": [c for c in t["cols"] if c["key"] not in hide]}
        if sort:
            foot = next((i for i, r in enumerate(t["rows"]) if r.get("_foot") or r.get("_total")), len(t["rows"]))
            have, none = [r for r in t["rows"][:foot] if r.get(sort) is not None], [r for r in t["rows"][:foot] if r.get(sort) is None]
            t["rows"] = [*sorted(have, key=lambda r: r[sort] if isinstance(r[sort], (int, float)) else str(r[sort]), reverse=down), *none, *t["rows"][foot:]]
        rows = [[c["label"] for c in t["cols"]], *figures.grid(t, stars, under)]
        if kind == "csv":
            import csv

            out = io.StringIO()
            csv.writer(out).writerows(rows)
            return _file(out.getvalue().encode("utf-8-sig"), "text/csv", f"{t['title']}.csv")
        if kind == "xlsx":
            import xlsxwriter

            buf = io.BytesIO()
            wb = xlsxwriter.Workbook(buf, {"in_memory": True, "strings_to_formulas": False})
            ws, bold, plain = wb.add_worksheet("Table"), wb.add_format({"bold": True, "top": 1, "bottom": 1, "font_name": "Times New Roman"}), wb.add_format({"font_name": "Times New Roman"})
            ws.write(0, 0, t["title"], wb.add_format({"bold": True, "font_name": "Times New Roman"}))
            for i, r in enumerate(rows):
                for j, v in enumerate(r):
                    n = re.fullmatch(r"-?[\d,]*\.?\d+", v)
                    ws.write(i + 2, j, float(v.replace(",", "")) if n and i else v, bold if i == 0 else wb.add_format({"font_name": "Times New Roman", "num_format": f"#,##0.{'0' * len(v.partition('.')[2])}" if "." in v else "#,##0"}) if n else plain)
            if t.get("note"):
                ws.write(len(rows) + 3, 0, f"Note. {t['note']}", plain)
            ws.set_column(0, 0, max(12, min(50, max(len(r[0]) for r in rows))))
            wb.close()
            return _file(buf.getvalue(), SHEET, f"{t['title']}.xlsx")
        doc = {"type": "doc", "content": [{"type": "exhibit", "attrs": {"run": id, "part": f"table:{part}", "stars": stars, "under": under}}]}
        p = writing.settle(doc, {"template": "article", "spacing": 1.0}, lambda _: work.shown(store.one("runs", id)), {})
        if kind == "docx":
            return _file(writing.docx(p), WORD, f"{t['title']}.docx")
        src = writing.tex(p)[0]
        return _file(src[src.index("\\begin{table}") : src.index("\\end{table}") + 11].encode(), "text/x-tex", f"{t['title']}.tex")

    return await _do(go)


# --- the paper --------------------------------------------------------------------------------


class Written(BaseModel):
    doc: dict[str, Any]
    setup: dict[str, Any] = {}
    seen: float | None = None


@router.get("/projects/{id}/paper")
async def get_paper(id: str) -> dict[str, Any]:
    return await _do(work.paper, id)


@router.put("/projects/{id}/paper")
async def put_paper(id: str, body: Written) -> dict[str, Any]:
    if len(json.dumps(body.doc)) > 8_000_000:
        raise HTTPException(413, "The paper is too large to save. Put pictures in as files")
    return await _do(work.save_paper, id, body.doc, body.setup, body.seen)


@router.post("/projects/{id}/paper/leave")
async def leave_paper(id: str, body: Written) -> dict[str, Any]:
    """The last words, sent while the window closes."""
    return await _do(work.save_paper, id, body.doc, body.setup, body.seen)


@router.get("/projects/{id}/paper/versions")
async def versions(id: str) -> dict[str, Any]:
    return {"versions": await _do(store.rows, "SELECT id, words, at FROM versions WHERE project = ? ORDER BY at DESC LIMIT 200", id)}


@router.post("/projects/{id}/paper/versions/{version}")
async def go_back(id: str, version: int) -> dict[str, Any]:
    def go() -> dict[str, Any]:
        got = store.rows("SELECT doc FROM versions WHERE project = ? AND id = ?", id, version)
        if not got:
            raise KeyError("This version is not here")
        work.save_paper(id, got[0]["doc"], work.paper(id)["setup"])
        return work.paper(id)

    return await _do(go)


@router.post("/projects/{id}/paper/word")
async def bring_word(id: str, file: UploadFile) -> dict[str, Any]:
    """A Word file in place of the paper. The paper as it was stays among the earlier versions."""
    data = await file.read()

    def go() -> dict[str, Any]:
        doc, old = extras.from_word(data), work.paper(id)
        work.save_paper(id, old["doc"], old["setup"])
        store.run_sql("UPDATE versions SET at = at - 301 WHERE project = ? AND id = (SELECT MAX(id) FROM versions WHERE project = ?)", id, id)
        said = doc.pop("said", [])
        work.save_paper(id, doc, old["setup"])
        for c in said:
            _comment(id, Said(text=(f"On \"{c['place']}\": " if c["place"] else "") + c["text"][:3800], who=c["who"][:60]))
        return {**work.paper(id), "said": len(said)}

    return await _do(go)


class Outline(BaseModel):
    template: Literal["college", "thesis", "article", "blind", "plain"]


@router.post("/outline")
async def new_outline(body: Outline) -> dict[str, Any]:
    return work.outline({"blind": "article"}.get(body.template, body.template))


@router.get("/projects/{id}/paper.{kind}")
async def paper_file(id: str, kind: Literal["pdf", "docx", "tex", "pptx", "poster"], save: bool = False) -> Response:
    def go() -> Response:
        if kind == "poster":
            return _file(handing.poster(id), "application/vnd.openxmlformats-officedocument.presentationml.presentation", f"{store.one('projects', id)['name']}, poster.pptx")
        if kind == "pptx":
            return _file(extras.slides(id), "application/vnd.openxmlformats-officedocument.presentationml.presentation", f"{store.one('projects', id)['name']}, slides.pptx")
        p = work.settled(id)
        name = str(p.setup.get("title") or "Paper")
        if kind == "pdf":
            return _file(writing.pdf(p), "application/pdf", f"{name}.pdf" if save else "")
        if kind == "docx":
            return _file(writing.docx(p), WORD, f"{name}.docx")
        src, art = writing.tex(p)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("paper.tex", src)
            for k, v in art.items():
                z.writestr(k, v)
        return _file(buf.getvalue(), "application/zip", f"{name}, LaTeX.zip")

    return await _do(go)


@router.get("/projects/{id}/paper/look")
async def look(id: str) -> dict[str, Any]:
    """What is wrong with the paper, in words, and how its exhibits are numbered."""

    def go() -> dict[str, Any]:
        p = work.settled(id)
        return {"notes": [*p.notes, *handing.looked(id, p)], "words": p.words(), "exhibits": [{"label": b.label, "caption": b.caption} for b in p.body if b.kind in ("table", "figure")]}

    return await _do(go)


@router.get("/projects/{id}/paper/pages")
async def paper_pages(id: str) -> dict[str, Any]:
    mark, got = await _do(work.pages, id)
    return {"mark": mark, "pages": len(got)}


@router.get("/projects/{id}/paper/pages/{mark}/{n}.png")
async def paper_page(id: str, mark: str, n: int) -> Response:
    got = work.kept(mark)
    now = mark
    if got is None:  # set again after a restart, or once the paper has moved on
        now, got = await _do(work.pages, id)
    if not 0 <= n < len(got):
        raise HTTPException(404, "There is no such page")
    return Response(got[n], media_type="image/png", headers={"Cache-Control": "private, max-age=86400" if now == mark else "no-store"})


class Chapter(BaseModel):
    table: str
    questions: list[str] = Field([], max_length=200)
    aims: list[dict[str, Any]] = Field([], max_length=60)
    replace: bool = False


@router.post("/projects/{id}/chapter")
async def write_chapter(id: str, body: Chapter) -> dict[str, Any]:
    return await _do(work.chapter, id, body.table, body.questions, body.aims, body.replace)


@router.get("/projects/{id}/zip")
async def everything(id: str, fixed: bool = False) -> Response:
    """The whole project as plain files that open without us. `fixed` adds a date, the fingerprint of every file, and how to cite it."""

    def go() -> Response:
        p, files = store.one("projects", id), _everything(id)
        if fixed:
            files = handing.seal_files(id, files)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for k, v in files.items():
                z.writestr(k, v)
        return _file(buf.getvalue(), "application/zip", f"{p['name']}{f', fixed {time.strftime('%Y-%m-%d')}' if fixed else ''}.zip")

    return await _do(go)


CHECK = '''"""Runs every script in this package in its own folder and looks for its main number in what it prints."""
import re
import subprocess
import sys

TESTS = @@
bad = 0
for folder, what, value in TESTS:
    out = subprocess.run([sys.executable, "run.py"], cwd=folder, capture_output=True, text=True)
    seen = [float(x) for x in re.findall(r"-?\\d+\\.?\\d*(?:e[-+]?\\d+)?", out.stdout)]
    ok = any(abs(abs(x) - abs(value)) <= max(0.006 * abs(value), 0.00051) for x in seen)
    state = "same" if ok else "did not run" if out.returncode else "ran, number not printed"
    bad += bool(out.returncode)
    print(f"{state:25} {folder}  {what} = {value:.4g}")
sys.exit(bad > 0)
'''


def _everything(id: str) -> dict[str, bytes]:
    p, files = store.one("projects", id), {}
    put = lambda k, v: files.__setitem__(k, v.encode() if isinstance(v, str) else v)  # noqa: E731
    readme, made, tests = [f"# {p['name']}", "", "| File | What it is |", "|---|---|"], [], []
    for t in store.rows("SELECT * FROM tables WHERE project = ?", id):
        name = re.sub(r"[^\w -]", "", t["name"]).strip() or t["id"]
        if t["file"]:
            put(f"data/raw/{name}{t['file'][t['file'].rfind('.'):]}", (store.ROOT / "files" / t["file"]).read_bytes())
        put(f"data/{name}, cleaned.csv", store.frame(t["id"])[0].df.to_csv(index=False))
        put(f"code/{name}.py", _code(t["id"]))
        readme += [f"| data/raw/{name} | The file as it came |", f"| data/{name}, cleaned.csv | After the steps in code/{name}.py |"]
    for i, r in enumerate(reversed(store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created DESC", id))):
        v, a = work.shown(r), r["answer"]
        head = f"# {v['question']}\n# {v['method']}\n# Settings: {json.dumps(r['options'], ensure_ascii=False)}\n# {a['write']}\n\n"
        try:
            parts = work.package(r)
        except (KeyError, ValueError):  # made from other results, or the data has changed since
            parts = {"run.py": head + a["code"] + "\n"}
        for k, x in parts.items():
            put(f"code/results/{i + 1:02d}_{r['study']}/{k}", x)
        made.append(f"| code/results/{i + 1:02d}_{r['study']} | {v['name'].replace('|', ',')} | {', '.join(f'{i + 1:02d}_{t["id"]}' for t in a['tables'])} | {r['seconds']:.1f} |")
        if f := next((a["facts"][k] for k in judge.FIRST if isinstance(a["facts"].get(k, {}).get("value"), (int, float))), None):
            tests.append((f"code/results/{i + 1:02d}_{r['study']}", f["label"], f["value"]))
        for t in a["tables"]:
            put(f"tables/{i + 1:02d}_{t['id']}.csv", "\n".join(",".join(f'"{c}"' for c in row) for row in [[c["label"] for c in t["cols"]], *figures.grid(t)]))
    try:
        paper = work.settled(id)
        put("paper/paper.pdf", writing.pdf(paper))
        put("paper/paper.docx", writing.docx(paper))
        src, art = writing.tex(paper)
        put("paper/latex/paper.tex", src)
        for k, v in art.items():
            put(f"paper/latex/{k}", v)
    except ValueError as e:
        put("paper/not made.txt", str(e))
    put("check.py", CHECK.replace("@@", json.dumps(tests, ensure_ascii=False, indent=1)))
    put("requirements.txt", "\n".join(f"{k}=={version(k)}" for k in ("pandas", "numpy", "scipy", "statsmodels", "linearmodels", "pyfixest", "scikit-learn", "semopy", "matplotlib")) + "\n")
    readme += ["| code/results | One folder for each result: its script and the data it reads |", "| tables | Every table as CSV |", "| paper | PDF, Word and LaTeX |", "| check.py | Runs every script and looks for its main number |", "| requirements.txt | The versions used |"]
    readme += ["", "## To run it", "", f"Python {sys.version_info.major}.{sys.version_info.minor}. Then `pip install -r requirements.txt` and `python check.py`. Draws by chance start from fixed seeds written in the scripts.", "", "## Which script makes which table", "", "| Script | Result | Tables | Seconds here |", "|---|---|---|---|", *made, ""]
    put("README.md", "\n".join(readme))
    return files


# --- showing it to someone -----------------------------------------------------------------------


class NewLink(BaseModel):
    role: Literal["read", "comment"] = "comment"
    name: str = Field("", max_length=80)


@router.post("/projects/{id}/links")
async def new_link(id: str, body: NewLink) -> dict[str, Any]:
    def go() -> dict[str, Any]:
        p = store.one("projects", id)
        link = {"token": secrets.token_urlsafe(18), "project": id, "role": body.role, "name": body.name, "created": time.time(), "seen": 0}
        store.put("links", link)
        store.change("projects", id, state={**p["state"], "shown": True})
        return link

    return await _do(go)


@router.delete("/links/{token}")
async def close_link(token: str) -> dict[str, Any]:
    await _do(store.run_sql, "DELETE FROM links WHERE token = ?", token)
    return {"ok": True}


def _open(token: str) -> dict[str, Any]:
    got = store.rows("SELECT * FROM links WHERE token = ?", token)
    if not got:
        raise KeyError("This link is closed")
    return got[0]


@router.get("/open/{token}")
async def opened(token: str) -> dict[str, Any]:
    """What a supervisor sees: the paper, each result with how it was made, and the comments. No data is given."""

    def go() -> dict[str, Any]:
        link = _open(token)
        id = link["project"]
        p = store.one("projects", id)
        since = link["seen"] or 0
        store.run_sql("UPDATE links SET seen = ? WHERE token = ?", time.time(), token)
        runs = [{**work.shown(r), "options": r["options"]} for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", id)]
        steps = [{"id": t["id"], "columns": [{"key": c, "label": store.frame(t["id"])[0].label(c), "kind": store.frame(t["id"])[0].kind(c)} for c in store.frame(t["id"])[0].df], "name": t["name"], "rows": len(store.frame(t["id"])[0].df), "steps": [s["said"] for s in store.frame(t["id"])[1] if s.get("said")]} for t in store.rows("SELECT * FROM tables WHERE project = ?", id)]
        return {"name": p["name"], "role": link["role"], "runs": runs, "data": steps, "notes": work.settled(id).notes, "comments": store.rows("SELECT * FROM comments WHERE project = ? ORDER BY at", id), "changed": store.rows("SELECT what, said, at FROM diary WHERE project = ? AND at > ? ORDER BY at DESC LIMIT 40", id, since)}

    return await _do(go)


@router.get("/open/{token}/pages")
async def opened_pages(token: str) -> dict[str, Any]:
    mark, got = await _do(lambda: work.pages(_open(token)["project"]))
    return {"mark": mark, "pages": len(got)}


@router.get("/open/{token}/pages/{mark}/{n}.png")
async def opened_page(token: str, mark: str, n: int) -> Response:
    project = (await _do(_open, token))["project"]
    return await paper_page(project, mark, n)


@router.get("/open/{token}/paper.pdf")
async def opened_paper(token: str) -> Response:
    return await _do(lambda: _file(writing.pdf(work.settled(_open(token)["project"])), "application/pdf", "paper.pdf"))


class Try(BaseModel):
    options: dict[str, Any]


@router.post("/open/{token}/try/{run}")
async def try_opened(token: str, run: str, body: Try) -> dict[str, Any]:
    """A reader turns a setting and sees the answer move. Nothing is kept, and only studies that answer at once can be turned."""

    def go() -> dict[str, Any]:
        r = store.one("runs", run)
        if r["project"] != _open(token)["project"] or r["study"] not in studies.STUDIES:
            raise KeyError("This result is not here")
        if r["seconds"] > 3:
            raise studies.Cannot("This one takes too long to turn here")
        return studies.run(r["study"], store.frame(r["tab"])[0] if r["tab"] else None, body.options)

    return await _do(go)


class Said(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    place: str = Field("", max_length=120)
    who: str = Field("", max_length=60)


def _comment(project: str, body: Said) -> dict[str, Any]:
    c = {"id": store.new_id(), "project": project, "place": body.place, "who": body.who.strip() or "Guest", "text": body.text, "done": 0, "at": time.time()}
    store.put("comments", c)
    return c


@router.post("/open/{token}/comments")
async def say(token: str, body: Said) -> dict[str, Any]:
    def go() -> dict[str, Any]:
        link = _open(token)
        if link["role"] != "comment":
            raise ValueError("This link is for reading only")
        return _comment(link["project"], body)

    return await _do(go)


@router.post("/projects/{id}/comments")
async def say_own(id: str, body: Said) -> dict[str, Any]:
    await _do(store.one, "projects", id)
    return await _do(_comment, id, body)


@router.patch("/comments/{id}")
async def settle_comment(id: str, done: bool = True) -> dict[str, Any]:
    await _do(store.change, "comments", id, done=int(done))
    return {"ok": True}


# --- the library -------------------------------------------------------------------------------------


@router.get("/projects/{id}/refs")
async def refs(id: str) -> dict[str, Any]:
    return {"refs": await _do(library.listed, id)}


@router.get("/papers")
async def find_paper(q: str = Query(min_length=2, max_length=400)) -> dict[str, Any]:
    return {"found": await _do(library.find, q)}


@router.get("/papers/{alex}/{way}")
async def near_paper(alex: str, way: Literal["cited", "citing", "like"]) -> dict[str, Any]:
    if not re.fullmatch(r"W\d{3,14}", alex):
        raise HTTPException(422, "This is not a paper of the open record")
    return {"found": await _do(library.around, alex, way)}


class NewRef(BaseModel):
    csl: dict[str, Any]
    about: dict[str, Any] = {}
    why: str = Field("", max_length=600)


@router.post("/projects/{id}/refs")
async def add_ref(id: str, body: NewRef) -> dict[str, Any]:
    if not str(body.csl.get("title") or "").strip():
        raise HTTPException(422, "A paper needs a title")
    return await _do(library.add, id, body.csl, body.about, {"why": body.why} if body.why else None)


@router.post("/projects/{id}/refs/file")
async def add_ref_file(id: str, file: UploadFile, to: str | None = Query(None, max_length=20)) -> dict[str, Any]:
    """A PDF becomes a paper; a file of references brings all of them."""
    data, name = await file.read(), file.filename or ""
    if len(data) > 60 * 1024 * 1024:
        raise HTTPException(413, "The file is larger than 60 MB")
    if name.lower().endswith(".pdf") or data[:5] == b"%PDF-":
        return {"ref": await _do(library.attach, id, data, name, to)}
    return await _do(library.bring, id, name, data)


@router.get("/projects/{id}/refs/search")
async def search_refs(id: str, q: str = Query(min_length=2, max_length=200)) -> dict[str, Any]:
    return {"found": await _do(library.search, id, q)}


@router.get("/projects/{id}/refs/fresh")
async def fresh_refs(id: str, days: int = Query(30, ge=7, le=365)) -> dict[str, Any]:
    return {"found": await _do(library.fresh, id, days)}


@router.post("/projects/{id}/refs/check")
async def check_refs(id: str) -> dict[str, Any]:
    return {"refs": await _do(library.check, id)}


@router.get("/projects/{id}/refs.bib")
async def refs_bib(id: str) -> Response:
    return _file((await _do(library.bib, id)).encode(), "text/x-bibtex", "library.bib")


class RefChange(BaseModel):
    mine: dict[str, Any] | None = None
    csl: dict[str, Any] | None = None


@router.patch("/refs/{id}")
async def change_ref(id: str, body: RefChange) -> dict[str, Any]:
    if len(json.dumps(body.model_dump())) > 600_000:
        raise HTTPException(413, "That is too much for one paper")
    return await _do(library.change, id, body.mine, body.csl)


@router.delete("/refs/{id}")
async def drop_ref(id: str) -> dict[str, Any]:
    await _do(library.remove, id)
    return {"ok": True}


@router.post("/refs/{id}/free")
async def free_copy(id: str) -> dict[str, Any]:
    return await _do(library.fetch_free, id)


@router.get("/refs/{id}/pdf")
async def ref_pdf(id: str) -> Response:
    def go() -> Response:
        r = store.one("refs", id)
        if not r["file"]:
            raise KeyError("This paper has no PDF yet")
        return Response((store.ROOT / "library" / r["file"]).read_bytes(), media_type="application/pdf")

    return await _do(go)


# --- classes and supervisors ---------------------------------------------------------------------------


class NewGroup(BaseModel):
    name: str = Field(max_length=120)
    task: str = Field("", max_length=4000)
    exercise: bool = False


@router.post("/projects/{id}/groups")
async def new_group(id: str, body: NewGroup) -> dict[str, Any]:
    return await _do(classes.make, id, body.name, body.task, body.exercise)


@router.get("/join/{code}")
async def look_group(code: str) -> dict[str, Any]:
    return await _do(classes.look, code)


class Join(BaseModel):
    who: str = Field(max_length=80)
    project: str | None = None


@router.post("/join/{code}")
async def join_group(code: str, body: Join) -> dict[str, Any]:
    return await _do(classes.join, code, body.who, body.project)


@router.get("/groups/{secret}")
async def group_board(secret: str) -> dict[str, Any]:
    return await _do(classes.board, secret)
