"""Workflows: a strategy taken through steps in order, each with conditions that stop it, by hand, on each saved version or once a day. Projects as files."""

from __future__ import annotations

import io
import json
import math
import re
import time
import zipfile
from collections.abc import Callable
from datetime import datetime
from threading import Lock, Thread
from typing import Any
from zoneinfo import ZoneInfo

from app.services.charts import keep

from . import compile as compiler
from . import store, strategy_tests
from .spec import Strategy

STEPS = {"check": "Check the code", "tests": "Tests", "backtest": "Backtest", "optimise": "Optimise", "validate": "Validate"}
JOB = {"backtest": "st01", "optimise": "st02", "validate": "st03"}
SIGNS: dict[str, Callable[[float, float], bool]] = {"above": lambda a, b: a > b, "below": lambda a, b: a < b}
GRADES = "FDCBA"  # a condition reads them as 0 to 4
PATIENCE = 3600
_now: dict[str, dict[str, Any]] = {}  # the run in progress of each workflow
_lock = Lock()


def readings(meta: dict[str, Any]) -> dict[str, float]:
    """The numbers of a finished run that a condition can look at."""
    out = {k: float(v) for k, v in (meta.get("metrics") or {}).items() if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)}
    if isinstance(meta.get("total_return"), int | float):
        out["total_return"] = float(meta["total_return"])
    if (g := str((meta.get("grade") or {}).get("grade") or "")[:1]) in GRADES:
        out["grade"] = float(GRADES.index(g))
    return out


def _step(step: dict[str, Any], flow: dict[str, Any], start: Callable, look: Callable, stopped: Callable[[], bool]) -> dict[str, Any]:
    do, saved = step["do"], store.get(flow["strategy"])
    spec = Strategy(**saved["spec"])
    if do == "check":
        got = compiler.compile_spec(spec)
        bad = [f for f in got.get("findings", []) if f.get("severity") == "error"]
        return {"ok": bool(got["ok"]), "said": bad[0]["message"] if bad else "No problems", "values": {}}
    if do == "tests":
        got = strategy_tests.run(spec.project_files())
        rows = got["tests"]
        lost = [r for r in rows if r.get("status") not in ("passed", "skipped")]
        return {"ok": not lost, "said": f"{len(rows) - len(lost)} of {len(rows)} passed" if rows else "It has no tests", "values": {"passed": len(rows) - len(lost), "failed": len(lost)}}
    job = start(JOB[do], {**(flow.get("settings") or {}), **(step.get("settings") or {}), "strategy_id": flow["strategy"], "spec": None})
    until = time.time() + PATIENCE
    while time.time() < until and not stopped():
        j = look(job)
        if j["status"] == "completed":
            meta = j["result"]["meta"]
            return {"ok": True, "said": meta.get("headline", ""), "values": readings(meta), "job": job}
        if j["status"] in ("failed", "cancelled"):
            return {"ok": False, "said": str(j.get("error") or "It was cancelled"), "values": {}, "job": job}
        time.sleep(0.6)
    return {"ok": False, "said": "Stopped" if stopped() else "It took over an hour", "values": {}, "job": job}


def _through(kid: str, why: str, start: Callable, look: Callable) -> None:
    k = keep.one(kid)
    flow, run = k["doc"], _now[kid]
    for i, step in enumerate(run["steps"]):
        if run.get("stop"):
            break
        step["status"], t0 = "running", time.time()
        try:
            got = _step(step, flow, start, look, lambda: bool(run.get("stop")))
        except Exception as e:  # noqa: BLE001 a step that breaks stops the workflow and says why
            got = {"ok": False, "said": str(getattr(e, "detail", None) or e).strip("'\"")[:400], "values": {}}
        missed = [g for g in step.get("gates") or [] if got["ok"] and not SIGNS[g["when"]](got["values"].get(g["what"], math.nan), float(g["value"]))]
        step |= got | {"status": "stopped" if missed else "passed" if got["ok"] else "failed", "seconds": round(time.time() - t0, 1), "missed": missed}
        if step["status"] != "passed":
            for later in run["steps"][i + 1:]:
                later["status"] = "skipped"
            break
    run["status"] = "passed" if all(s["status"] == "passed" for s in run["steps"]) else next((s["status"] for s in run["steps"] if s["status"] in ("failed", "stopped")), "stopped")
    run["ended"] = time.time()
    k = keep.one(kid)  # read again: it may have been changed while it ran
    keep.save("workflow", k["name"], k["doc"] | {"history": [{x: run[x] for x in ("at", "ended", "why", "version", "status", "steps")}, *k["doc"].get("history", [])][:40]}, kid)
    _now.pop(kid, None)


def go(kid: str, why: str, start: Callable, look: Callable) -> dict[str, Any]:
    flow = keep.one(kid)["doc"]
    if not flow.get("steps"):
        raise ValueError("This workflow has no steps")
    for s in flow["steps"]:
        if s.get("do") not in STEPS or any(g.get("when") not in SIGNS for g in s.get("gates") or []):
            raise ValueError("A step or condition here is not one that can be run")
    version = store.get(flow["strategy"])["version"]
    with _lock:
        if kid in _now:
            raise ValueError("This workflow is running already")
        _now[kid] = {"at": time.time(), "why": why, "version": version, "status": "running", "steps": [{x: s.get(x) for x in ("do", "gates", "settings")} | {"status": "waiting"} for s in flow["steps"]]}
    Thread(target=_through, args=(kid, why, start, look), daemon=True).start()
    return _now[kid]


def stop(kid: str) -> None:
    if kid in _now:
        _now[kid]["stop"] = True


def listing() -> list[dict[str, Any]]:
    return [k | {"now": _now.get(k["id"])} for k in keep.listing("workflow", whole=True)]


def due(flow: dict[str, Any], now: datetime, version: int) -> str | None:
    """Why a workflow should start now, if it should."""
    on, last = flow.get("trigger") or {}, (flow.get("history") or [{}])[0]
    if not flow.get("on", True):
        return None
    if on.get("kind") == "save":
        return "saved" if version > max(int(last.get("version") or 0), int(on.get("from") or 0)) else None
    if on.get("kind") == "day":
        there = now.astimezone(ZoneInfo(on.get("zone") or "America/New_York"))
        before = datetime.fromtimestamp(last["at"], there.tzinfo).date() if last.get("at") else None
        return "time" if there.strftime("%H:%M") >= str(on.get("time") or "18:00") and before != there.date() and (there.weekday() < 5 or on.get("weekends")) else None
    return None


def keep_time(start: Callable, look: Callable) -> None:
    """Starts what is due, looking every half minute for as long as the server runs."""
    def loop() -> None:
        while True:
            time.sleep(30)
            try:
                for k in keep.listing("workflow", whole=True):
                    if k["id"] in _now or (k["doc"].get("trigger") or {}).get("kind") not in ("save", "day"):
                        continue
                    if why := due(k["doc"], datetime.now(ZoneInfo("UTC")), store.get(k["doc"]["strategy"])["version"]):
                        go(k["id"], why, start, look)
            except Exception:  # noqa: BLE001, S112 one broken workflow must not stop the clock for the others
                continue

    Thread(target=loop, daemon=True, name="workflows").start()


# --- a project as files -------------------------------------------------------


def _slug(name: str, used: set[str]) -> str:
    base = re.sub(r"[^\w.-]+", "-", name).strip("-.") or "item"
    out, n = base, 2
    while out.lower() in used:
        out, n = f"{base}-{n}", n + 1
    used.add(out.lower())
    return out


def _kept(kid: str) -> dict[str, Any] | None:
    try:
        return keep.one(kid)
    except KeyError:
        return None


def pack(kid: str) -> bytes:
    """Plain files with steady names, so that a git client shows what changed."""
    k, buf = keep.one(kid), io.BytesIO()
    doc = k["doc"]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        put = lambda path, text: z.writestr(zipfile.ZipInfo(path, (2000, 1, 1, 0, 0, 0)), text)
        called: dict[str, str] = {}
        if doc.get("notes"):
            put("NOTES.md", doc["notes"].rstrip() + "\n")
        used: set[str] = set()
        folder_of: dict[str, str] = {}
        # A workflow brings its strategy along, also one the project does not list.
        needed = [w["doc"].get("strategy") for one in doc.get("workflows", []) if (w := _kept(one))]
        for sid in dict.fromkeys([*doc.get("strategies", []), *filter(None, needed)]):
            try:
                s = store.get(sid)
            except KeyError:
                continue
            spec, d = dict(s["spec"]), _slug(s["name"], used)
            folder_of[sid] = d
            files = Strategy(**spec).project_files()
            put(f"strategies/{d}/strategy.json", json.dumps({x: v for x, v in spec.items() if x not in ("code", "files")}, indent=2, sort_keys=True) + "\n")
            for name, text in sorted(files.items()):
                put(f"strategies/{d}/{name}", text)
        for kind, folder in (("scripts", "scripts"), ("layouts", "layouts"), ("workflows", "workflows")):
            used = set()
            for one in doc.get(kind, []):
                try:
                    x = keep.one(one)
                except KeyError:
                    continue
                body = x["doc"]
                file = _slug(x["name"], used)
                called[f"{folder}/{file}"] = x["name"]
                if kind == "scripts":
                    put(f"{folder}/{file}.{'py' if body.get('lang') == 'python' else 'pine'}", body.get("source", ""))
                else:
                    out = {a: b for a, b in body.items() if a not in ("history", "strategy")} | ({"strategy": folder_of.get(body.get("strategy"), "")} if kind == "workflows" else {})
                    put(f"{folder}/{file}.json", json.dumps(out, indent=2, sort_keys=True) + "\n")
        put("project.json", json.dumps({"name": k["name"], "kind": "studio project", "version": 1, "names": called}, indent=2, sort_keys=True) + "\n")
    return buf.getvalue()


def unpack(data: bytes, actor: str = "human") -> dict[str, Any]:
    """Makes a project from such files: new strategies, scripts, layouts and workflows, nothing here replaced. Workflows that start by themselves come in paused."""
    if len(data) > 20_000_000:
        raise ValueError("This file is over 20 MB")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ValueError("This is not a zip file") from e
    if len(z.infolist()) > 2000 or sum(i.file_size for i in z.infolist()) > 60_000_000:
        raise ValueError("There is too much in this file")
    names = [n for n in z.namelist() if not n.endswith("/")]
    top = next((n[: -len("project.json")] for n in sorted(names, key=len) if n.endswith("project.json")), None)
    if top is None:
        raise ValueError("There is no project.json in this file")
    read = lambda n: z.read(n).decode("utf-8")
    inside = [n[len(top):] for n in names if n.startswith(top)]
    doc: dict[str, Any] = {"strategies": [], "scripts": [], "layouts": [], "workflows": [], "notes": read(top + "NOTES.md") if "NOTES.md" in inside else ""}
    head = json.loads(read(top + "project.json"))
    called, ids = head.get("names") or {}, {}
    for d in sorted({n.split("/")[1] for n in inside if n.startswith("strategies/") and n.count("/") >= 2}):
        root = f"strategies/{d}/"
        files = {n[len(root):]: read(top + n) for n in inside if n.startswith(root) and not n.endswith("strategy.json")}
        spec = json.loads(read(top + root + "strategy.json")) if root + "strategy.json" in inside else {"name": d}
        made = store.create(Strategy(**{**spec, "code": files.pop("main.py", ""), "files": files}), actor)
        doc["strategies"].append(made["id"])
        ids[d] = made["id"]
    for n in sorted(inside):
        m = re.fullmatch(r"(scripts|layouts|workflows)/([^/]+)\.(pine|py|json)", n)
        if not m:
            continue
        kind, file, end = m.groups()
        name = str(called.get(f"{kind}/{file}") or file)
        text = read(top + n)
        if kind == "scripts" and end != "json":
            body = {"source": text, "title": name, "type": "strategy" if re.search(r"^\s*strategy\s*\(", text, re.MULTILINE) else "indicator", "lines": text.count("\n") + 1} | ({"lang": "python"} if end == "py" else {})
            doc["scripts"].append(keep.save("script", name, body)["id"])
        elif kind == "layouts" and end == "json":
            doc["layouts"].append(keep.save("layout", name, json.loads(text))["id"])
        elif kind == "workflows" and end == "json" and (w := json.loads(text)).get("strategy") in ids:
            when = w.get("trigger") or {"kind": "hand"}
            w |= {"strategy": ids[w["strategy"]], "trigger": when | ({"from": 1} if when.get("kind") == "save" else {}), "on": when.get("kind", "hand") == "hand"}
            doc["workflows"].append(keep.save("workflow", name, w)["id"])
    return keep.save("project", head.get("name") or "Project", doc)
