"""What waits for a person, across every project: finished and failed runs, workflows that stopped, alerts, git, stale work and tasks that are due. Each can be settled or put off."""

from __future__ import annotations

import time
import uuid

from app.services.charts import alerts, keep

from . import agents, flows, repo, store
from .runs import KINDS

DAYS = 14
STATE = "needs:state"


def items(cards: list[dict], attention: list[dict], jobs: list[dict]) -> list[dict]:
    """Newest first. An item's id names the event, so the same thing happening again is a new item."""
    since, out = time.time() - DAYS * 86400, []

    def add(kid: str, kind: str, at: float, tone: str, text: str, detail: str = "", href: str = "", **more) -> None:
        out.append({"id": kid, "kind": kind, "at": at, "tone": tone, "text": text, "detail": detail, "href": href, **more})

    names, latest = {s["id"]: s["name"] for s in cards}, {s["id"]: s["version"] for s in cards}
    page = {"st01": "backtest", "st02": "optimise", "st03": "validate", "st05": "live"}
    seen: set[tuple] = set()  # only the last run of a kind speaks for a strategy
    for r in store.recent_runs(200):
        what = (r["strategy_id"], r["feature"])
        if r["at"] >= since and what not in seen and (r["strategy_id"] is None or r["strategy_id"] in names):
            add(f"run:{r['job_id']}", "run", r["at"], "up", f"{names.get(r['strategy_id'], 'Unsaved strategy')}: {KINDS.get(r['feature'], 'run').lower()} finished", r.get("headline") or "", f"/studio/{page.get(r['feature'], 'backtest')}?run={r['job_id']}", job_id=r["job_id"], strategy_id=r["strategy_id"])
            seen.add(what)
    told: set[tuple] = set()
    for j in jobs:
        what = (j["strategy_id"], j["feature"])
        first, told = what not in told, told | {what}
        if j["at"] >= since and j["status"] == "failed" and first and (j["strategy_id"] is None or j["strategy_id"] in names):
            add(f"job:{j['job_id']}", "failed", j["at"], "down", f"{names.get(j['strategy_id'], 'Unsaved strategy')}: {KINDS.get(j['feature'], 'run').lower()} failed", j["error"] or "", job_id=j["job_id"], strategy_id=j["strategy_id"], retry=True)
    for k in keep.listing("workflow", whole=True):
        if (now := flows._now.get(k["id"])) and any(s["status"] == "running" and s["do"] == "approve" for s in now["steps"]):
            add(f"ask:{k['id']}:{now['at']:.0f}", "approve", time.time(), "warn", f"{k['name']} waits for your approval", next((s["said"] for s in reversed(now["steps"]) if s.get("said")), ""), "/studio/projects", flow=k["id"])
        for h in k["doc"].get("history", [])[:5]:
            if h["status"] != "passed" and h["ended"] >= since:
                step = next((s for s in h["steps"] if s["status"] in ("failed", "stopped")), {})
                add(f"flow:{k['id']}:{h['at']:.0f}", "failed", h["ended"], "down", f"{k['name']}: workflow stopped", step.get("said") or "", "/studio/projects")
    for t in agents.listing() if not agents.off() else []:
        if t["waits"]:
            add(f"agent:{t['id']}:{t['updated']:.0f}", "approve", t["updated"], "warn", f"{t['title']}: an agent waits for you", "", f"/studio/agents?thread={t['id']}", strategy_id=t["strategy"])
        elif t["status"] == "idle" and t["changed"] and not t["settled"] and t["updated"] >= since:
            add(f"agent:{t['id']}:{t['updated']:.0f}", "agent", t["updated"], "up", f"{t['title']}: ready to look at", "", f"/studio/agents?thread={t['id']}", strategy_id=t["strategy"])
    for a in alerts.log():
        if a["at"] >= since:
            add(f"alert:{a['id']}:{a['at']:.0f}", "alert", a["at"], "warn", f"{a.get('symbol') or 'Alert'}: {a['said']}", "", f"/studio/chart?symbol={a.get('symbol', '')}")
    for p in keep.listing("project"):
        if repo.on(p["id"]):
            s = repo.status(p["id"])
            if s["behind"]:
                add(f"git:{p['id']}:{s['behind']}", "git", p["updated"], "warn", f"{p['name']}: {s['behind']} commits to pull", f"On {s['branch']}", f"/studio/projects?project={p['id']}&tab=changes")
    for a in attention:
        if a["kind"] != "failed_run" and a["kind"] != "alert":
            add(f"{a['kind']}:{a['strategy_id'] or ''}:{latest.get(a['strategy_id']) or a['text']}", a["kind"], 0, "down" if a["tone"] == "red" else "warn", a["text"], "", a["action"]["href"], strategy_id=a["strategy_id"])
    for t in tasks():
        if not t["done"] and t["due"] and t["due"] <= time.time() + 86400:
            add(f"task:{t['id']}", "task", t["due"], "warn", t["text"], "Overdue" if t["due"] < time.time() - 86400 else "Due", t.get("href") or "")
    state, now = store.kv_get(STATE, {}), time.time()
    for x in out:
        mine = state.get(x["id"], {})
        x["state"] = "done" if mine.get("done") else "later" if mine.get("until", 0) > now else "open"
        x["until"] = mine.get("until")
    return sorted(out, key=lambda x: (-(x["tone"] == "down"), -x["at"]))


def settle(ids: list[str], done: bool = True, until: float | None = None) -> None:
    state, now = store.kv_get(STATE, {}), time.time()
    for i in ids:
        if done or until:
            state[i] = {"at": now, **({"done": True} if done else {"until": until})}
        else:
            state.pop(i, None)
    store.kv_set(STATE, {k: v for k, v in state.items() if v.get("at", 0) > now - 90 * 86400 or v.get("until", 0) > now})


def tasks() -> list[dict]:
    return store.kv_get("tasks", [])


def task(text: str = "", due: float | None = None, href: str = "", tid: str | None = None, done: bool | None = None, drop: bool = False) -> list[dict]:
    """Writes a new task, or changes the one named."""
    kept = tasks()
    if tid is None:
        if not text.strip():
            raise ValueError("Say what to do")
        kept = [*kept, {"id": uuid.uuid4().hex[:12], "text": text.strip()[:500], "due": due, "href": href if href.startswith("/") else "", "at": time.time(), "done": None}]
    elif all(t["id"] != tid for t in kept):
        raise KeyError("That task is gone")
    else:
        kept = [t for t in kept if t["id"] != tid] if drop else [t | {k: v for k, v in (("text", text.strip()[:500] or t["text"]), ("due", due if due is not None else t["due"]), ("done", t["done"] if done is None else time.time() if done else None))} if t["id"] == tid else t for t in kept]
    store.kv_set("tasks", kept[-500:])
    return kept
