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

from app.services.charts import alerts, keep

from . import compile as compiler
from . import data, store, strategy_tests
from .spec import Settings, Strategy

STEPS = {"check": "Check the code", "tests": "Tests", "backtest": "Backtest", "optimise": "Optimise", "validate": "Validate", "golden": "Kept numbers", "approve": "Your approval", "agent": "An agent", "flow": "Another workflow"}
JOB = {"backtest": "st01", "optimise": "st02", "validate": "st03"}
SIGNS: dict[str, Callable[[float, float], bool]] = {"above": lambda a, b: a > b, "below": lambda a, b: a < b}
GRADES = "FDCBA"  # a condition reads them as 0 to 4
PATIENCE = 3600
_now: dict[str, dict[str, Any]] = {}  # the run in progress of each workflow
_lock = Lock()
_said: dict[str, bool] = {}  # a person's yes or no to a workflow that waits
DEEP = 5  # workflows inside workflows


def readings(meta: dict[str, Any]) -> dict[str, float]:
    """The numbers of a finished run that a condition can look at."""
    out = {k: float(v) for k, v in (meta.get("metrics") or {}).items() if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)}
    if isinstance(meta.get("total_return"), int | float):
        out["total_return"] = float(meta["total_return"])
    if (g := str((meta.get("grade") or {}).get("grade") or "")[:1]) in GRADES:
        out["grade"] = float(GRADES.index(g))
    return out


def _wait(kid: str, stopped: Callable[[], bool]) -> dict[str, Any]:
    _said.pop(kid, None)
    while not stopped():
        if kid in _said:
            yes = _said.pop(kid)
            return {"ok": yes, "said": "Approved" if yes else "Turned down", "values": {}}
        time.sleep(0.4)
    return {"ok": False, "said": "Stopped", "values": {}}


def answer(kid: str, yes: bool) -> dict[str, Any]:
    run = _now.get(kid)
    if run is None or not any(s["status"] == "running" and s["do"] == "approve" for s in run["steps"]):
        raise ValueError("This workflow is not waiting for an answer")
    _said[kid] = yes
    return {"id": kid, "yes": yes}


def _golden(flow: dict[str, Any], start: Callable, look: Callable, stopped: Callable[[], bool]) -> dict[str, Any]:
    """The run whose numbers were kept, made again with the strategy as it is now."""
    kept = store.kv_get(f"golden:{flow['strategy']}")
    if not kept:
        return {"ok": False, "said": "No numbers are kept yet. Keep those of a run on the Runs page", "values": {}}
    got = _job("backtest", {**kept["payload"], "strategy_id": flow["strategy"], "spec": None, "version": None}, start, look, stopped)
    if not got["ok"]:
        return got
    off = [f"{k.replace('_', ' ')} {got['values'].get(k, math.nan):.4g}, kept {v:.4g}" for k, v in kept["numbers"].items() if not abs(got["values"].get(k, math.nan) - v) <= kept["within"] * max(abs(v), 1e-9)]
    return got | {"ok": not off, "said": "; ".join(off) if off else f"All {len(kept['numbers'])} within {kept['within']:.1%}"}


def keep_numbers(sid: str, meta: dict[str, Any], within: float) -> dict[str, Any]:
    """The numbers of a run that later versions of its strategy must stay near."""
    all_ = readings(meta)
    kept = {"numbers": {k: all_[k] for k in ("total_return", "sharpe", "max_drawdown", "trades", "win_rate") if k in all_}, "within": max(0.0, min(within, 1.0)), "at": time.time(), "job": (meta.get("run") or {}).get("id"),
            "payload": {k: v for k, v in ((meta.get("run") or {}).get("payload") or {}).items() if k not in ("spec", "version", "_actor", "show_holdout", "strategy_id")}}
    store.kv_set(f"golden:{sid}", kept)
    return kept


def gaps(sid: str, spec: Strategy) -> list[dict[str, str]]:
    """What the projects a strategy is in ask for and it does not have."""
    from . import hard, honest

    asked = {m for p in keep.listing("project", True) if sid in p["doc"].get("strategies", []) for m in p["doc"].get("must") or []}
    return hard.lacks(spec, Settings(), sorted(asked), len(honest.ideas(sid))) if asked else []


def _step(step: dict[str, Any], flow: dict[str, Any], start: Callable, look: Callable, stopped: Callable[[], bool], kid: str = "", deep: int = 0) -> dict[str, Any]:
    do = step["do"]
    if do == "approve":
        return _wait(kid, stopped)
    if do == "agent":
        from . import agents

        t = agents.make(step.get("text") or "Check it and say what is wrong with it", flow["strategy"], None, step.get("agent") or "atlas", step.get("role") or "", "do", step.get("freedom") or "safe")
        while (now := agents.one(t["id"]))["status"] != "idle" or now["queue"]:
            if stopped():
                agents.stop(t["id"])
                return {"ok": False, "said": "Stopped", "values": {}}
            time.sleep(0.5)
        said = next((e["text"] for e in reversed(agents.events(t["id"])["events"]) if e["kind"] == "text"), "")
        return {"ok": not now.get("error"), "said": (now.get("error") or said)[:300], "values": {k: v for k, v in ((now.get("proof") or {}).get("after") or {}).items() if v is not None}, "thread": t["id"]}
    if do == "golden":
        return _golden(flow, start, look, stopped)
    if do == "flow":
        inner = keep.one(step.get("flow") or "")
        if deep >= DEEP:
            return {"ok": False, "said": "Too many workflows inside one another", "values": {}}
        for s in inner["doc"]["steps"]:
            got = _step(s, inner["doc"], start, look, stopped, kid, deep + 1)
            if not got["ok"] or (missed := _missed(s, got)):
                return {"ok": False, "said": f"{inner['name']}, {STEPS[s['do']].lower()}: {got['said'] if not got['ok'] else missed[0]['what'].replace('_', ' ') + ' missed its condition'}", "values": {}}
        return {"ok": True, "said": f"{inner['name']} passed", "values": {}}
    saved = store.get(flow["strategy"])
    spec = Strategy(**saved["spec"])
    if do == "check":
        got = compiler.compile_spec(spec)
        bad = [f for f in got.get("findings", []) if f.get("severity") == "error"]
        broken = [] if bad else gaps(flow["strategy"], spec)
        return {"ok": bool(got["ok"]) and not broken, "said": bad[0]["message"] if bad else "Missing: " + "; ".join(x["text"].lower() for x in broken) if broken else "No problems", "values": {}}
    if do == "tests":
        got = strategy_tests.run(spec.project_files())
        rows = got["tests"]
        lost = [r for r in rows if r.get("status") not in ("passed", "skipped")]
        return {"ok": not lost, "said": f"{len(rows) - len(lost)} of {len(rows)} passed" if rows else "It has no tests", "values": {"passed": len(rows) - len(lost), "failed": len(lost)}}
    return _job(do, {**(flow.get("settings") or {}), **(step.get("settings") or {}), "strategy_id": flow["strategy"], "spec": None}, start, look, stopped)


def _missed(step: dict[str, Any], got: dict[str, Any]) -> list[dict[str, Any]]:
    return [g for g in step.get("gates") or [] if got["ok"] and not SIGNS[g["when"]](got["values"].get(g["what"], math.nan), float(g["value"]))]


def _job(do: str, payload: dict[str, Any], start: Callable, look: Callable, stopped: Callable[[], bool]) -> dict[str, Any]:
    job = start(JOB[do], payload)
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
            got = _step(step, flow, start, look, lambda: bool(run.get("stop")), kid)
        except Exception as e:  # noqa: BLE001 a step that breaks stops the workflow and says why
            got = {"ok": False, "said": str(getattr(e, "detail", None) or e).strip("'\"")[:400], "values": {}}
        missed = _missed(step, got)
        step |= got | {"status": "stopped" if missed else "passed" if got["ok"] else "failed", "seconds": round(time.time() - t0, 1), "missed": missed}
        if step["status"] != "passed":
            for later in run["steps"][i + 1:]:
                later["status"] = "skipped"
            break
    run["status"] = "passed" if all(s["status"] == "passed" for s in run["steps"]) else next((s["status"] for s in run["steps"] if s["status"] in ("failed", "stopped")), "stopped")
    run["ended"] = time.time()
    k = keep.one(kid)  # read again: it may have been changed while it ran
    keep.save("workflow", k["name"], k["doc"] | {"history": [{x: run[x] for x in ("at", "ended", "why", "version", "data", "status", "steps")}, *k["doc"].get("history", [])][:40]}, kid)
    _now.pop(kid, None)


def go(kid: str, why: str, start: Callable, look: Callable) -> dict[str, Any]:
    flow = keep.one(kid)["doc"]
    if not flow.get("steps"):
        raise ValueError("This workflow has no steps")
    if any(s.get("do") == "flow" and s.get("flow") == kid for s in flow["steps"]):
        raise ValueError("A workflow cannot run itself")
    for s in flow["steps"]:
        if s.get("do") not in STEPS or any(g.get("when") not in SIGNS for g in s.get("gates") or []):
            raise ValueError("A step or condition here is not one that can be run")
    version = store.get(flow["strategy"])["version"]
    with _lock:
        if kid in _now:
            raise ValueError("This workflow is running already")
        _now[kid] = {"at": time.time(), "why": why, "version": version, "data": data.data_version(), "status": "running", "steps": [{x: s.get(x) for x in ("do", "gates", "settings", "flow", "text", "agent", "role", "freedom")} | {"status": "waiting"} for s in flow["steps"]]}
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
    if on.get("kind") == "data":  # new prices came in since the last run, or since it was set up
        return "data" if data.data_version() != (last.get("data") or on.get("data")) else None
    if on.get("kind") == "alert":
        return "alert" if any(a["id"] == on.get("alert") and a["at"] > max(float(last.get("at") or 0), float(on.get("since") or 0)) for a in alerts.log()) else None
    if on.get("kind") == "after":
        try:
            other = (keep.one(on.get("flow") or "")["doc"].get("history") or [{}])[0]
        except KeyError:
            return None
        return "after" if other.get("status") == "passed" and other["ended"] > max(float(last.get("at") or 0), float(on.get("since") or 0)) else None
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
                    if k["id"] in _now or (k["doc"].get("trigger") or {}).get("kind") not in ("save", "day", "data", "alert", "after"):
                        continue
                    on = k["doc"]["trigger"]
                    if on["kind"] == "data" and not on.get("data") and not k["doc"].get("history"):  # from the prices held when it was set up
                        keep.save("workflow", k["name"], k["doc"] | {"trigger": on | {"data": data.data_version()}}, k["id"])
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


KIND = {"scripts": "script", "layouts": "layout", "workflows": "workflow"}


def files_of(kid: str) -> tuple[dict[str, str], dict[str, str]]:
    """A project as plain files with steady names, and which item each folder or file stands for."""
    k = keep.one(kid)
    doc, out, ids, called = k["doc"], {}, {}, {}
    if doc.get("notes"):
        out["NOTES.md"] = doc["notes"].rstrip() + "\n"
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
        ids[f"strategies/{d}"] = sid
        out[f"strategies/{d}/strategy.json"] = json.dumps({x: v for x, v in spec.items() if x not in ("code", "files")}, indent=2, sort_keys=True) + "\n"
        for name, text in sorted(Strategy(**spec).project_files().items()):
            out[f"strategies/{d}/{name}"] = text
    for kind in KIND:
        used = set()
        for one in doc.get(kind, []):
            if (x := _kept(one)) is None:
                continue
            body, file = x["doc"], _slug(x["name"], used)
            called[f"{kind}/{file}"], ids[f"{kind}/{file}"] = x["name"], one
            if kind == "scripts":
                out[f"{kind}/{file}.{'py' if body.get('lang') == 'python' else 'pine'}"] = body.get("source", "")
            else:
                plain = {a: b for a, b in body.items() if a not in ("history", "strategy")} | ({"strategy": folder_of.get(body.get("strategy"), "")} if kind == "workflows" else {})
                out[f"{kind}/{file}.json"] = json.dumps(plain, indent=2, sort_keys=True) + "\n"
    out["project.json"] = json.dumps({"name": k["name"], "kind": "studio project", "version": 2, "names": called, "ids": ids, **{x: doc[x] for x in ("ideas", "log", "must", "rules") if doc.get(x)}}, indent=2, sort_keys=True) + "\n"
    return out, ids


def pack(kid: str) -> bytes:
    """Those files as a zip that is the same each time, so that a git client shows what changed."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, text in files_of(kid)[0].items():
            z.writestr(zipfile.ZipInfo(path, (2000, 1, 1, 0, 0, 0)), text)
    return buf.getvalue()


def bring(files: dict[str, str], actor: str = "human", onto: str | None = None, known: dict[str, str] | None = None) -> tuple[dict[str, Any], dict[str, str]]:
    """Puts such files into a new project, or onto one that is here: what changed is saved as a new version, what is new is made, what is gone leaves the project and is kept.
    `known` tells which item a name in the files' own list of ids stands for here. Workflows that start by themselves come in paused when they are new."""
    if "project.json" not in files:
        raise ValueError("There is no project.json in these files")
    head = json.loads(files["project.json"])
    called, theirs, known = head.get("names") or {}, head.get("ids") or {}, known or {}
    doc: dict[str, Any] = {"strategies": [], "scripts": [], "layouts": [], "workflows": [], "notes": files.get("NOTES.md", ""), **{x: head[x] for x in ("ideas", "log", "must") if isinstance(head.get(x), list)}, **({"rules": head["rules"]} if isinstance(head.get("rules"), str) else {})}
    here: dict[str, str] = {}
    made: dict[str, str] = {}

    def mine(path: str) -> str | None:
        return known.get(theirs.get(path, "")) if onto else None

    for d in sorted({n.split("/")[1] for n in files if n.startswith("strategies/") and n.count("/") >= 2}):
        root = f"strategies/{d}/"
        own = {n[len(root):]: t for n, t in files.items() if n.startswith(root) and not n.endswith("strategy.json")}
        spec = Strategy(**{**(json.loads(files[root + "strategy.json"]) if root + "strategy.json" in files else {"name": d}), "code": own.pop("main.py", ""), "files": own})
        sid = mine(f"strategies/{d}")
        if sid:
            try:
                now = Strategy(**store.get(sid)["spec"])
            except KeyError:
                sid = None
            else:
                if now.model_dump() != spec.model_dump():
                    store.save_version(sid, spec, actor)
        sid = sid or store.create(spec, actor)["id"]
        doc["strategies"].append(sid)
        here[f"strategies/{d}"] = made[d] = sid
    for n in sorted(files):
        m = re.fullmatch(r"(scripts|layouts|workflows)/([^/]+)\.(pine|py|json)", n)
        if not m:
            continue
        kind, file, end = m.groups()
        path, text = f"{kind}/{file}", files[n]
        name, had = str(called.get(path) or file), mine(path)
        old = _kept(had) if had else None
        if kind == "scripts" and end != "json":
            body = {"source": text, "title": name, "type": "strategy" if re.search(r"^\s*strategy\s*\(", text, re.MULTILINE) else "indicator", "lines": text.count("\n") + 1} | ({"lang": "python"} if end == "py" else {})
            same = old is not None and old["doc"].get("source") == text
        elif kind == "layouts" and end == "json":
            body = json.loads(text)
            same = old is not None and old["doc"] == body
        elif kind == "workflows" and end == "json" and (body := json.loads(text)).get("strategy") in made:
            when = body.get("trigger") or {"kind": "hand"}
            body |= {"strategy": made[body["strategy"]]}
            if old is None:
                body |= {"trigger": when | ({"from": 1} if when.get("kind") == "save" else {}), "on": when.get("kind", "hand") == "hand"}
            else:
                body["history"] = old["doc"].get("history", [])
            same = old is not None and {a: b for a, b in old["doc"].items() if a != "history"} == {a: b for a, b in body.items() if a != "history"}
        else:
            continue
        one = had if old is not None and same and old["name"] == name else keep.save(KIND[kind], name, body, had if old is not None else None)["id"]
        doc[kind].append(one)
        here[path] = one
    if onto:
        now = keep.one(onto)
        return keep.save("project", head.get("name") or now["name"], now["doc"] | doc, onto), here
    return keep.save("project", head.get("name") or "Project", doc), here


def unpack(data: bytes, actor: str = "human") -> dict[str, Any]:
    """Makes a project from a zip of such files; nothing here is replaced."""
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
    return bring({n[len(top):]: z.read(n).decode("utf-8") for n in names if n.startswith(top)}, actor)[0]
