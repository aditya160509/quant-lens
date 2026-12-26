"""A class with an exercise, or the students of one supervisor: join by a code, seen together on one page."""

from __future__ import annotations

import math
import secrets
import shutil
import time
from typing import Any

from . import advice, store, work


def make(project: str, name: str, task: str, exercise: bool) -> dict[str, Any]:
    """With `exercise`, everyone who joins gets a copy of this project's data and paper outline. Without it, they bring their own."""
    store.one("projects", project)
    g = {"code": "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8)), "secret": secrets.token_urlsafe(18), "name": name.strip()[:120] or "My class", "task": task[:4000], "project": project, "exercise": int(exercise), "created": time.time()}
    store.put("groups", g)
    return g


def of(project: str) -> list[dict[str, Any]]:
    return store.rows("SELECT * FROM groups WHERE project = ? ORDER BY created", project)


def look(code: str) -> dict[str, Any]:
    """What someone sees before joining. Never the owner's key."""
    g = store.rows("SELECT * FROM groups WHERE code = ?", code.strip().upper())
    if not g:
        raise KeyError("No class has this code")
    return {k: g[0][k] for k in ("code", "name", "task", "exercise")}


def join(code: str, who: str, project: str | None) -> dict[str, Any]:
    g = store.rows("SELECT * FROM groups WHERE code = ?", code.strip().upper())
    if not g:
        raise KeyError("No class has this code")
    g, who = g[0], who.strip()[:80]
    if not who:
        raise ValueError("Write your name, so that your teacher knows whose work it is")
    if project:
        p = store.one("projects", project)
    else:
        p = store.create(g["name"], store.one("projects", g["project"])["kind"], task=g["task"])
        if g["exercise"]:
            for t in store.rows("SELECT * FROM tables WHERE project = ? ORDER BY created", g["project"]):
                new = {**t, "id": store.new_id(), "project": p["id"], "steps": [s for s in t["steps"] if s.get("why") == "read"], "created": time.time()}
                shutil.copyfile(store._path(t["id"]), store._path(new["id"]))
                store.put("tables", new)
    store.change("projects", p["id"], state={**p["state"], "group": {"code": g["code"], "who": who, "name": g["name"]}})
    store.tell(p["id"], "class", f"Joined {g['name']} as {who}")
    return store.one("projects", p["id"])


def _same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Every number of the teacher's run is in the student's, to four figures."""
    for k, f in a.items():
        x, y = f["value"], b.get(k, {}).get("value")
        if isinstance(x, (int, float)):
            if not isinstance(y, (int, float)) or not math.isclose(x, y, rel_tol=1e-4, abs_tol=1e-9):
                return False
        elif x != y:
            return False
    return bool(a)


def board(secret: str) -> dict[str, Any]:
    """All of them on one page: what changed, what waits, and in an exercise which results agree with the teacher's own."""
    g = store.rows("SELECT * FROM groups WHERE secret = ?", secret)
    if not g:
        raise KeyError("This page is closed")
    g, out = g[0], []
    key = [r for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", g["project"]) if r["mark"] not in ("mistake", "check")] if g["exercise"] else []
    for p in store.rows("SELECT * FROM projects ORDER BY updated DESC"):
        m = p["state"].get("group") or {}
        if m.get("code") != g["code"] or p["id"] == g["project"]:
            continue
        link = store.rows("SELECT * FROM links WHERE project = ? AND name = ?", p["id"], f"class {g['code']}")
        if not link:
            link = [{"token": secrets.token_urlsafe(18), "project": p["id"], "role": "comment", "name": f"class {g['code']}", "created": time.time(), "seen": 0}]
            store.put("links", link[0])
        seen, runs = link[0]["seen"] or 0, store.rows("SELECT study, answer, created FROM runs WHERE project = ?", p["id"])
        words = store.rows("SELECT words FROM versions WHERE project = ? ORDER BY at DESC LIMIT 1", p["id"])
        news = store.rows("SELECT said, at FROM diary WHERE project = ? AND at > ? ORDER BY at DESC", p["id"], seen)
        out.append({"id": p["id"], "who": m.get("who"), "title": p["name"], "updated": p["updated"], "runs": len(runs), "words": words[0]["words"] if words else 0, "open": link[0]["token"], "seen": seen, "news": len(news), "last": news[0]["said"] if news else "", "waits": len(store.rows("SELECT id FROM comments WHERE project = ? AND done = 0", p["id"])), "asks": bool(p["state"].get("handed")), "next": advice.next_step(p)["said"],
                    "right": [any(r["study"] == k["study"] and _same(k["answer"]["facts"], r["answer"]["facts"]) for r in runs) for k in key]})
    return {"name": g["name"], "code": g["code"], "task": g["task"], "exercise": bool(g["exercise"]), "key": [{"study": r["study"], "name": work.shown(r)["name"]} for r in key], "members": sorted(out, key=lambda x: (not x["asks"], -x["news"], x["who"] or ""))}
