"""Studio projects and workflows."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.services.charts import keep
from app.services.studio_v3.core import flows, repo, store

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


class Answer(BaseModel):
    yes: bool


@router.post("/workflows/{kid}/answer")
def answer_workflow(kid: str, a: Answer) -> dict[str, Any]:
    return _do(flows.answer, kid, a.yes)


class Golden(BaseModel):
    job_id: str
    within: float = Field(0.01, ge=0, le=1)


@router.put("/strategies/{sid}/golden")
def keep_numbers(sid: str, g: Golden) -> dict[str, Any]:
    """Numbers a strategy must stay near; the step Kept numbers of a workflow looks after them."""
    return _do(flows.keep_numbers, sid, studio_v3._stored(g.job_id)["meta"], g.within)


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


# --- a project as a git repository ---


class GitAsk(BaseModel):
    """What to do and with what; each step reads only its own fields."""

    do: str
    message: str = Field("", max_length=10_000)
    paths: list[str] | None = None
    parts: dict[str, list[int]] | None = None
    path: str | None = None
    block: int | None = None
    ref: str = "HEAD"
    name: str = ""
    to: str = ""
    what: str = "both"
    url: str | None = None
    chosen: dict[str, str] | None = None
    amend: bool = False
    force: bool = False
    drop: bool = False
    dry: bool = False
    auto: bool = True


GIT = {
    "start": lambda p, a: repo.start(p), "commit": lambda p, a: repo.commit(p, a.message, a.paths, a.parts, a.amend) and repo.status(p), "undo": lambda p, a: repo.undo_commit(p),
    "take-back": lambda p, a: repo.take_back(p, a.path, a.block, a.ref), "point": lambda p, a: repo.point(p, a.name or "Point"), "back-to": lambda p, a: repo.back_to(p, a.ref, a.what),
    "aside": lambda p, a: repo.put_aside(p, a.name), "take-up": lambda p, a: repo.take_up(p, a.ref, a.drop), "branch": lambda p, a: repo.branch(p, a.name, a.ref), "switch": lambda p, a: repo.switch(p, a.name),
    "rename": lambda p, a: repo.rename(p, a.name, a.to), "delete": lambda p, a: repo.delete(p, a.name, a.force), "merge": lambda p, a: repo.merge(p, a.ref, a.chosen, a.dry), "tag": lambda p, a: repo.tag(p, a.name, a.ref, a.drop) or repo.status(p),
    "connect": lambda p, a: repo.connect(p, a.url), "fetch": lambda p, a: repo.fetch(p), "push": lambda p, a: repo.push(p), "auto": lambda p, a: repo.settings(p, a.auto),
}


@router.get("/projects/{kid}/git")
def git_status(kid: str) -> dict[str, Any]:
    return _do(repo.status, kid)


@router.post("/projects/{kid}/git")
def git_do(kid: str, ask: GitAsk) -> dict[str, Any]:
    if ask.do not in GIT:
        raise HTTPException(422, f"Git has no step {ask.do}")
    return _do(GIT[ask.do], kid, ask)


@router.get("/projects/{kid}/git/log")
def git_log(kid: str, limit: int = 100, ref: str | None = None, path: str | None = None) -> dict[str, Any]:
    """Commits with the result of the strategy version each one holds."""
    rows = _do(repo.log, kid, limit, ref, path)
    runs: dict[str, dict[int, Any]] = {}
    for sid in {v["strategy"] for r in rows for v in r["versions"]}:
        try:
            runs[sid] = {t["version"]: t for t in studio_v3.version_timeline(sid)} | {0: store.get(sid)["name"]}
        except (HTTPException, KeyError):
            runs[sid] = {}
    for r in rows:
        r["versions"] = [v | {"name": runs[v["strategy"]].get(0, "")} | {k: (runs[v["strategy"]].get(v["version"]) or {}).get(k) for k in ("sharpe", "total_return")} for v in r["versions"]]
    return {"commits": rows, "branches": repo.branches(kid), **repo.points(kid)}


@router.get("/projects/{kid}/git/file")
def git_file(kid: str, path: str, a: str = "HEAD", b: str | None = None) -> dict[str, Any]:
    return _do(repo.pair, kid, path, a, b)


@router.get("/projects/{kid}/git/between")
def git_between(kid: str, a: str, b: str = "") -> dict[str, Any]:
    return {"changes": _do(repo.changed_in, kid, a, b)}


@router.get("/projects/{kid}/git/blame")
def git_blame(kid: str, path: str) -> dict[str, Any]:
    return {"lines": _do(repo.blame, kid, path)}


class CloneAsk(BaseModel):
    url: str = Field(max_length=500)


@router.post("/projects/clone")
def git_clone(ask: CloneAsk) -> dict[str, Any]:
    return _do(repo.clone, ask.url)


@router.get("/projects/{kid}/git/pull")
def git_pull_request(kid: str, base: str = "main") -> dict[str, Any]:
    """Address of the host's own form for a pull request, filled in with what changed and the results before and after. The person sends it there."""
    st = _do(repo.status, kid)
    m = re.fullmatch(r"(?:https://|(?:ssh://)?git@)(github\.com|gitlab\.com)[:/](.+?)(?:\.git)?/?", st.get("remote") or "")
    if m is None:
        raise HTTPException(422, "Pull requests open for repositories on GitHub and GitLab")
    if st["branch"] == base:
        raise HTTPException(422, f"You are on {base}. Make a branch first")
    latest = lambda ref: {v["strategy"]: v for c in reversed(git_log(kid, 200, ref)["commits"]) for v in c["versions"] if v["sharpe"] is not None}
    old, new = latest(base) if any(b["name"] == base for b in repo.branches(kid)) else {}, latest(st["branch"])
    num = lambda v, k, f: format(v[k], f) if v and v.get(k) is not None else "no run"
    rows = [f"| {v['name']} | {num(old.get(i), 'sharpe', '.2f')} | {num(v, 'sharpe', '.2f')} | {num(old.get(i), 'total_return', '.1%')} | {num(v, 'total_return', '.1%')} |" for i, v in new.items() if v != old.get(i)]
    changes = _do(repo.changed_in, kid, base, st["branch"]) if old or not rows else []
    body = "\n".join([*(f"- {c['path']}: +{c['added']} -{c['removed']}" for c in changes[:40]), *(["", "| Strategy | Sharpe before | after | Return before | after |", "|---|---|---|---|---|", *rows] if rows else [])])
    title = repo.log(kid, 1, st["branch"])[0]["text"].split("\n")[0]
    host, name = m.groups()
    q = urlencode({"quick_pull": 1, "title": title, "body": body} if host == "github.com" else {"merge_request[source_branch]": st["branch"], "merge_request[target_branch]": base, "merge_request[title]": title, "merge_request[description]": body})
    return {"url": f"https://github.com/{name}/compare/{quote(base)}...{quote(st['branch'])}?{q}" if host == "github.com" else f"https://gitlab.com/{name}/-/merge_requests/new?{q}", "body": body}


@router.get("/strategies/{sid}/git")
def git_of_strategy(sid: str) -> dict[str, Any]:
    """The project with git that holds a strategy, its branch and how many files wait to be committed."""
    for p in keep.listing("project", True):
        if sid in p["doc"].get("strategies", []) and repo.on(p["id"]):
            s = repo.status(p["id"])
            return {"project": p["id"], "name": p["name"], "branch": s["branch"], "changes": len(s["changes"]), "ahead": s["ahead"], "behind": s["behind"]}
    return {"project": None}
