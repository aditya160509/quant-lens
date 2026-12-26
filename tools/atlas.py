#!/usr/bin/env python3
"""ATLAS from a terminal. One file, nothing to install: Python 3.10 or newer.

  atlas list                        strategies, with their last result
  atlas get NAME [folder]           a strategy as files you can edit
  atlas push [folder]               save what changed there as a new version
  atlas check [folder]              problems in the code, without saving
  atlas test [folder]               run its tests
  atlas run NAME [--top 100] [--from 2015-01-01] [--symbols AAPL,MSFT]
  atlas sweep NAME | atlas validate NAME
  atlas runs [NAME]                 the last runs
  atlas own TABLE file.csv          bring in data of your own
  atlas agent NAME "what to do"     start an agent, watch it, answer it

ATLAS_URL is where it runs, http://127.0.0.1:8000 unless set."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

URL = os.environ.get("ATLAS_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/studio-v3"
TTY = sys.stdout.isatty()


def ask(method: str, path: str, body: object = None, raw: bytes | None = None) -> dict:
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(URL + path, data, {"content-type": "text/csv" if raw is not None else "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            d = json.load(e).get("detail")
        except ValueError:
            d = e.reason
        sys.exit(d.get("reason") or d.get("message") or str(d) if isinstance(d, dict) else str(d))
    except urllib.error.URLError as e:
        sys.exit(f"ATLAS does not answer at {URL}: {e.reason}")


def find(name: str) -> dict:
    all_ = ask("GET", "/strategies")["strategies"]
    hit = [s for s in all_ if s["id"] == name or s["name"].lower() == name.lower()] or [s for s in all_ if name.lower() in s["name"].lower()]
    if len(hit) != 1:
        sys.exit(f"Which one? {', '.join(s['name'] for s in hit)}" if hit else f"There is no strategy {name}")
    return hit[0]


def pct(v: float | None) -> str:
    return "" if v is None else f"{v * 100:+.1f}%"


def folder(path: str) -> tuple[Path, dict, dict]:
    d = Path(path)
    if not (d / "strategy.json").is_file():
        sys.exit(f"{d.resolve()} holds no strategy.json. Get a strategy first")
    rules = json.loads((d / "strategy.json").read_text())
    files = {p.name: p.read_text() for p in sorted(d.glob("*.py")) if p.name != "main.py"} | ({"README.md": (d / "README.md").read_text()} if (d / "README.md").is_file() else {})
    main = d / "main.py"
    mark = json.loads((d / ".atlas").read_text()) if (d / ".atlas").is_file() else {}
    return d, {**rules, "code": main.read_text() if main.is_file() else "", "files": files}, mark


def follow(feature: str, payload: dict) -> dict:
    job = ask("POST", f"/feature/{feature}/jobs", {"payload": payload})["job_id"]
    while True:
        j = ask("GET", f"/jobs/{job}")
        if j["status"] in ("completed", "failed", "cancelled"):
            break
        if TTY:
            p = j.get("progress") or {}
            print(f"\r{p.get('percent', 0):3.0f}%  {str(p.get('message', ''))[:50]:<50}", end="", flush=True)
        time.sleep(0.4)
    if TTY:
        print("\r" + " " * 60 + "\r", end="")
    if j["status"] != "completed":
        sys.exit(j.get("error") or j["status"])
    print(j["result"]["meta"]["headline"])
    return j["result"]


def do_list(a) -> None:
    for s in ask("GET", "/strategies")["strategies"]:
        r = s.get("last_run") or {}
        sharpe = "" if r.get("sharpe") is None else format(r["sharpe"], ".2f")
        print(f"{s['name'][:38]:<38}  v{s['version']:<3} {s.get('status', ''):<11} {sharpe:>5}  {pct(r.get('total_return')):>10}")


def do_get(a) -> None:
    s = find(a.name)
    full = ask("GET", f"/strategies/{s['id']}")
    spec = full["spec"]
    d = Path(a.folder or re.sub(r"[^A-Za-z0-9]+", "-", s["name"]).strip("-"))
    if d.exists() and any(d.iterdir()) and not (d / ".atlas").is_file():
        sys.exit(f"{d} is not empty")
    d.mkdir(parents=True, exist_ok=True)
    (d / "strategy.json").write_text(json.dumps({k: v for k, v in spec.items() if k not in ("code", "files")}, indent=2, sort_keys=True) + "\n")
    for n, t in {**({"main.py": spec["code"]} if spec["code"] else {}), **spec["files"]}.items():
        if Path(n).name == n:  # a name from the server never leaves the folder
            (d / n).write_text(t)
    (d / ".atlas").write_text(json.dumps({"id": s["id"], "version": full["version"]}))
    print(f"{s['name']} v{full['version']} is in {d}")


def do_push(a) -> None:
    d, spec, mark = folder(a.folder)
    if not mark:
        made = ask("POST", "/strategies", {"spec": spec})
        (d / ".atlas").write_text(json.dumps({"id": made["id"], "version": 1}))
        return print(f"Made {spec['name']}")
    now = ask("GET", f"/strategies/{mark['id']}")
    if now["version"] != mark["version"] and not a.force:
        sys.exit(f"It is at v{now['version']} there and v{mark['version']} here. Get it again, or push with --force")
    v = ask("PUT", f"/strategies/{mark['id']}", {"spec": spec})["version"]
    (d / ".atlas").write_text(json.dumps({**mark, "version": v}))
    print("Nothing changed" if v == now["version"] else f"Saved as v{v}")


def do_check(a) -> None:
    _, spec, _ = folder(a.folder)
    got = ask("POST", "/compile", {"spec": spec})
    for f in got["findings"]:
        print(f"{f['severity']}: {f['role']} line {f['line']}: {f['message']}")
    print("No problems" if got["ok"] else "It has problems")
    sys.exit(0 if got["ok"] else 1)


def do_test(a) -> None:
    _, spec, _ = folder(a.folder)
    rows = ask("POST", "/build/test", {"code": spec["code"], "files": spec["files"]})["tests"]
    for t in rows:
        print(f"{t['status']:<7} {t['file']} {t['name']}{': ' + t['message'] if t.get('message') else ''}")
    bad = sum(t["status"] != "passed" for t in rows)
    print(f"{len(rows) - bad} of {len(rows)} passed" if rows else "There are no tests")
    sys.exit(1 if bad else 0)


def payload(a) -> dict:
    out = {"strategy_id": find(a.name)["id"]}
    if a.symbols:
        out["symbols"] = [s for s in a.symbols.upper().split(",") if s]
    return out | ({"top_n": a.top} if a.top else {}) | ({"start": a.start} if a.start else {})


def do_run(a) -> None:
    r = follow("st01", payload(a))
    for w in r["tables"]["warnings"]:
        if w["level"] != "low":
            print(f"  {w['level']}: {w['warning']}. {w.get('fix') or w['detail']}")


def do_sweep(a) -> None:
    m = follow("st02", payload(a))["meta"]
    if m.get("answer"):
        print(m["answer"]["text"])


def do_validate(a) -> None:
    m = follow("st03", payload(a))["meta"]
    print(f"Grade {m['grade']['grade']}: {m['grade']['reason']}")


def do_runs(a) -> None:
    q = f"&strategy={find(a.name)['id']}" if a.name else ""
    for r in ask("GET", f"/runs/table?limit=30{q}")["rows"]:
        print(f"{time.strftime('%d %b %H:%M', time.localtime(r['at']))}  {r['kind']:<10} {(r['name'] or 'Unsaved')[:28]:<28} {r.get('headline') or ''}")


def do_own(a) -> None:
    t = ask("POST", f"/own/{urllib.parse.quote(a.table)}?lag={a.lag}", raw=Path(a.file).read_bytes())
    print(f"{t['rows']:,} rows, {t['from']} to {t['to']}. Fields: {', '.join(t['fields'])}")
    for d in t["doubts"]:
        print(f"  {d}")


def do_agent(a) -> None:
    t = ask("POST", "/agents", {"text": a.text, "strategy": find(a.name)["id"], "agents": [a.agent], "mode": a.mode, "freedom": a.freedom})["threads"][0]
    seen, rev = set(), 0
    while True:
        r = ask("GET", f"/agents/{t}?after={rev}")
        rev = r["rev"]
        for e in r["events"]:
            waits = e.get("state") == "waiting"
            if waits and (e["id"], "asked") not in seen:
                seen.add((e["id"], "asked"))
                if e["kind"] == "question":
                    said: object = input(f"\n{e['text']} {e.get('options') or ''}\n> ")
                else:
                    print(f"\n{e.get('text') or e.get('label')}")
                    yes = input("Go ahead? [y/N] ").strip().lower() == "y"
                    said = {"yes": yes} if e["kind"] == "plan" else yes
                ask("POST", f"/agents/{t}/answer", {"event": e["id"], "said": said})
            elif e["id"] not in seen and not waits and e.get("state") != "running":
                seen.add(e["id"])
                if e["kind"] == "step":
                    print(f"  {e['label']}{': ' + e['said'] if e.get('said') else ''}")
                elif e["kind"] in ("text", "note"):
                    print(f"\n{e['text']}")
        if r["thread"]["status"] == "idle" and not r["thread"]["queue"] and not r["events"]:
            break
        time.sleep(0.5)
    if r["thread"]["changed"] and TTY and input("\nSave its changes as a version? [y/N] ").strip().lower() == "y":
        v = ask("POST", f"/agents/{t}/take")["version"]
        print(f"Saved as v{v}")


def main() -> None:
    p = argparse.ArgumentParser(prog="atlas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="do", required=True, metavar="command")
    s.add_parser("list")
    for n in ("push", "check", "test"):
        s.add_parser(n).add_argument("folder", nargs="?", default=".")
    s.choices["push"].add_argument("--force", action="store_true")
    g = s.add_parser("get")
    g.add_argument("name")
    g.add_argument("folder", nargs="?")
    for n in ("run", "sweep", "validate"):
        c = s.add_parser(n)
        c.add_argument("name")
        c.add_argument("--top", type=int)
        c.add_argument("--from", dest="start")
        c.add_argument("--symbols")
    s.add_parser("runs").add_argument("name", nargs="?")
    o = s.add_parser("own")
    o.add_argument("table")
    o.add_argument("file")
    o.add_argument("--lag", type=int, default=1)
    c = s.add_parser("agent")
    c.add_argument("name")
    c.add_argument("text")
    c.add_argument("--agent", default="atlas")
    c.add_argument("--mode", default="do", choices=["ask", "plan", "do"])
    c.add_argument("--freedom", default="safe", choices=["ask", "edits", "safe", "all"])
    a = p.parse_args()
    globals()[f"do_{a.do}"](a)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(130)
