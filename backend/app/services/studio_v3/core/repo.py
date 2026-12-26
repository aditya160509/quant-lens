"""A project as a git repository. The project itself is the working copy, so there is no folder on disk to fall out of step:
its files are read from the app, commits are written straight into a bare repository, and a merge or a switch is put back into the app as new versions."""

from __future__ import annotations

import difflib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path
from threading import RLock
from typing import Any

from app.services.charts import keep
from app.services.portfolio_v2.core.data_loader import BACKEND_DATA

from . import flows, store

ROOT = BACKEND_DATA / "studio_v3" / "git"
POINTS, ASIDE = "refs/atlas/points", "refs/atlas/aside"
_lock = RLock()
_SECRET = [
    ("a private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("an AWS key", r"\bAKIA[0-9A-Z]{16}\b"),
    ("a GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    ("an API key", r"\bsk-[A-Za-z0-9_-]{24,}\b"),
    ("a Slack token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    ("a password or key", r"(?i)\b(?:api_?key|secret|token|password)\b\s*[:=]\s*[\"'][^\"'\s]{16,}[\"']"),
]


class Refused(ValueError):
    """Git, or a rule here, said no; the text says why."""


def _dir(pid: str) -> Path:
    if not re.fullmatch(r"[\w-]{1,64}", pid):
        raise KeyError("There is no such project")
    return ROOT / f"{pid}.git"


def _git(pid: str, *args: str, data: bytes | None = None, ok: tuple[int, ...] = (0,), wait: float = 30) -> bytes:
    """One git command. No hooks, no question at a terminal, and only addresses a person would type."""
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https:ssh" + (":file" if os.environ.get("ATLAS_GIT_FILE") else ""), "LC_ALL": "C", "GIT_SSH_COMMAND": "ssh -oBatchMode=yes -oConnectTimeout=10"}
    try:
        p = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "gc.auto=0", "--git-dir", str(_dir(pid)), *args], input=data, capture_output=True, env=env, timeout=wait, check=False)
    except FileNotFoundError as e:
        raise Refused("Git is not installed on this computer") from e
    except subprocess.TimeoutExpired as e:
        raise Refused("Git took too long and was stopped") from e
    if p.returncode not in ok:
        said = [x for x in p.stderr.decode("utf-8", "replace").splitlines() if x.strip() and not x.startswith(("hint:", "To "))]
        raise Refused(re.sub(r"^(fatal|error): ", "", said[0] if said else f"git {args[0]} failed")[:300])
    return p.stdout


def on(pid: str) -> bool:
    return (_dir(pid) / "HEAD").exists()


def _need(pid: str) -> None:
    if not on(pid):
        raise KeyError("Git is not on for this project")


def _state(pid: str) -> dict[str, Any]:
    try:
        return json.loads((_dir(pid) / "atlas.json").read_text())
    except (OSError, ValueError):
        return {"known": {}, "auto": True}


def _keep_state(pid: str, **more: Any) -> dict[str, Any]:
    s = _state(pid) | more
    tmp = _dir(pid) / "atlas.json.new"
    tmp.write_text(json.dumps(s))
    tmp.replace(_dir(pid) / "atlas.json")
    return s


def _branch_name(name: str) -> str:
    name = re.sub(r"\s+", "-", name.strip())
    if not re.fullmatch(r"[A-Za-z0-9][\w./-]{0,99}", name) or ".." in name or name.endswith((".lock", "/", ".")) or "//" in name:
        raise Refused("A branch name has letters, digits, dots, dashes and slashes")
    return name


def head(pid: str) -> str:
    return _git(pid, "symbolic-ref", "--short", "HEAD").decode().strip()


def _oid(pid: str, ref: str) -> str | None:
    if ref.startswith("-"):
        raise Refused("There is no such commit")
    return _git(pid, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", ok=(0, 1)).decode().strip() or None


def _at(pid: str, ref: str) -> dict[str, str]:
    """All files of a commit."""
    oid = _oid(pid, ref)
    if oid is None:
        return {}
    with tarfile.open(fileobj=io.BytesIO(_git(pid, "archive", "--format=tar", oid))) as t:
        return {m.name: f.read().decode("utf-8", "replace") for m in t.getmembers() if m.isfile() and (f := t.extractfile(m))}


def _who(pid: str) -> str:
    get = lambda k, other: _git(pid, "config", k, ok=(0, 1)).decode().strip() or other
    return f"{get('user.name', 'ATLAS')} <{get('user.email', 'atlas@localhost')}>"


def _write(pid: str, ref: str, files: dict[str, str], message: str, parents: list[str]) -> str:
    """One commit holding exactly these files."""
    out = io.BytesIO()

    def blob(b: bytes) -> None:
        out.write(b"data %d\n" % len(b) + b + b"\n")

    out.write(f"commit {ref}\ncommitter {_who(pid)} {int(time.time())} +0000\n".encode())
    blob(message.encode())
    for n, p in enumerate(parents):
        out.write(f"{'merge' if n else 'from'} {p}\n".encode())
    out.write(b"deleteall\n")
    for path, text in files.items():
        out.write(f"M 100644 inline {json.dumps(path, ensure_ascii=False)}\n".encode())
        blob(text.encode())
    out.write(b"done\n")
    _git(pid, "fast-import", "--quiet", "--done", "--force", data=out.getvalue())
    return _oid(pid, ref) or ""


def _now(pid: str) -> dict[str, str]:
    files, ids = flows.files_of(pid)
    known = _state(pid)["known"]
    # what stands here under another id than in the repository keeps the repository's, so another computer's ids do not show as changes
    back = {v: k for k, v in known.items()}
    doc = json.loads(files["project.json"])
    doc["ids"] = {p: back.get(i, i) for p, i in ids.items()}
    files["project.json"] = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if any(i not in back for i in ids.values()):
        _keep_state(pid, known=known | {i: i for i in ids.values() if i not in back})
    return files


# --- on and off, and what changed ---


def start(pid: str) -> dict[str, Any]:
    keep.one(pid)
    with _lock:
        if not on(pid):
            ROOT.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(_dir(pid))], check=True, capture_output=True)
            _keep_state(pid, known={}, auto=True)
            commit(pid, "First commit")
        return status(pid)


def blocks(old: str, new: str) -> list[dict[str, Any]]:
    """The places where two texts differ, each with its lines on both sides."""
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    return [{"from": i1, "to": i2, "new_from": j1, "new_to": j2, "old": "".join(a[i1:i2]), "new": "".join(b[j1:j2])} for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal"]


def _between(a: dict[str, str], b: dict[str, str]) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(a.keys() | b.keys()):
        if a.get(path) == b.get(path):
            continue
        parts = blocks(a.get(path, ""), b.get(path, ""))
        rows.append({"path": path, "how": "new" if path not in a else "gone" if path not in b else "changed", "added": sum(p["new"].count("\n") for p in parts), "removed": sum(p["old"].count("\n") for p in parts)})
    return rows


def status(pid: str) -> dict[str, Any]:
    if not on(pid):
        return {"on": False}
    with _lock:
        name, s = head(pid), _state(pid)
        url = _git(pid, "config", "remote.origin.url", ok=(0, 1)).decode().strip()
        ahead = behind = None
        if url and _oid(pid, f"refs/remotes/origin/{name}"):
            behind, ahead = (int(x) for x in _git(pid, "rev-list", "--left-right", "--count", f"refs/remotes/origin/{name}...refs/heads/{name}").split())
        return {"on": True, "branch": name, "changes": _between(_at(pid, "HEAD"), _now(pid)), "remote": url or None, "ahead": ahead, "behind": behind, "auto": s.get("auto", True), "folder": str(_dir(pid))}


def pair(pid: str, path: str, a: str = "HEAD", b: str | None = None) -> dict[str, Any]:
    """A file on both sides; without `b` the second side is what stands in the app now."""
    _need(pid)
    old, new = _at(pid, a).get(path, ""), (_at(pid, b) if b else _now(pid)).get(path, "")
    return {"path": path, "old": old, "new": new, "blocks": blocks(old, new)}


def _mix(old: str, new: str, take: set[int]) -> str:
    """The old text with only the chosen blocks of the new one."""
    lines, out, at = old.splitlines(keepends=True), [], 0
    for n, p in enumerate(blocks(old, new)):
        out += lines[at:p["from"]]
        out.append(p["new"] if n in take else p["old"])
        at = p["to"]
    return "".join(out + lines[at:])


def secrets(files: dict[str, str]) -> list[dict[str, Any]]:
    return [{"path": p, "line": n, "what": what} for p, t in files.items() for n, l in enumerate(t.splitlines(), 1) for what, rule in _SECRET if re.search(rule, l)][:50]


def commit(pid: str, message: str, paths: list[str] | None = None, parts: dict[str, list[int]] | None = None, amend: bool = False) -> dict[str, Any]:
    """Commits all that changed, some files, or some blocks of a file."""
    _need(pid)
    with _lock:
        ref, was = f"refs/heads/{head(pid)}", _oid(pid, "HEAD")
        base, now = _at(pid, "HEAD") if was else {}, _now(pid)
        if paths is None and parts is None:
            files = now
        else:
            files = dict(base)
            for p in paths or []:
                if p in now:
                    files[p] = now[p]
                else:
                    files.pop(p, None)
            for p, take in (parts or {}).items():
                files[p] = _mix(base.get(p, ""), now.get(p, ""), set(take))
        if was and files == base and not amend:
            raise Refused("Nothing has changed")
        if found := secrets({p: t for p, t in files.items() if t != base.get(p)}):
            raise Refused(f"{found[0]['path']} line {found[0]['line']} looks like it holds {found[0]['what']}. Take it out first")
        parents = [was] if was else []
        if amend and was:
            parents = _git(pid, "rev-list", "--parents", "-n", "1", was).decode().split()[1:]
            _point(pid, "Before the last commit was changed", was)
            _git(pid, "update-ref", "-d", ref)
        moved = _trailers(base, files)
        return {"id": _write(pid, ref, files, message.strip() or "Changes" if amend and not moved else f"{message.strip() or 'Changes'}{moved}", parents)}


def _trailers(base: dict[str, str], files: dict[str, str]) -> str:
    """Which version of which strategy a commit holds, so that its results can be found."""
    ids, out = json.loads(files["project.json"]).get("ids", {}) if "project.json" in files else {}, []
    for d, sid in ids.items():
        if d.startswith("strategies/") and any(base.get(p) != t for p, t in files.items() if p.startswith(d + "/")):
            try:
                out.append(f"Atlas-Version: {sid} {store.get(sid)['version']}")
            except KeyError:
                continue
    return "\n\n" + "\n".join(out) if out else ""


def undo_commit(pid: str) -> dict[str, Any]:
    """Takes the last commit back; what it held stays in the app as changes."""
    _need(pid)
    with _lock:
        was = _oid(pid, "HEAD")
        before = _oid(pid, "HEAD~1")
        if before is None:
            raise Refused("This is the first commit")
        if (r := _oid(pid, f"refs/remotes/origin/{head(pid)}")) and _inside(pid, was, r):
            raise Refused("This commit is on the remote already")
        _point(pid, "Before the last commit was taken back", was)
        _git(pid, "update-ref", f"refs/heads/{head(pid)}", before)
        return status(pid)


def _inside(pid: str, a: str, b: str) -> bool:
    return not _git(pid, "rev-list", "-n", "1", a, f"^{b}").strip()


def _put(pid: str, files: dict[str, str], actor: str = "human") -> dict[str, Any]:
    """Makes the app hold these files."""
    known = _state(pid)["known"]
    project, here = flows.bring(files, actor, pid, known)
    theirs = json.loads(files["project.json"]).get("ids", {})
    _keep_state(pid, known={k: v for k, v in known.items() if v not in here.values()} | {theirs.get(p, i): i for p, i in here.items()})
    return project


def take_back(pid: str, path: str | None = None, block: int | None = None, ref: str = "HEAD") -> dict[str, Any]:
    """Returns a block, a file or everything to how a commit had it. What was there is kept as a point."""
    _need(pid)
    with _lock:
        old, now = _at(pid, ref), _now(pid)
        point(pid, f"Before {path or 'everything'} was taken back")
        if path is None:
            files = old
        else:
            files = dict(now)
            text = old.get(path)
            if block is not None:
                text = _mix(old.get(path, ""), now.get(path, ""), {n for n in range(len(blocks(old.get(path, ""), now.get(path, "")))) if n != block})
            if text is None:
                files.pop(path, None)
            else:
                files[path] = text
        _put(pid, files)
        return status(pid)


# --- points to go back to, and work put aside ---


def _point(pid: str, name: str, oid: str) -> None:
    _git(pid, "update-ref", f"{POINTS}/{time.time_ns()}", oid)
    _keep_state(pid, points=(_state(pid).get("points") or {}) | {oid: name})


def point(pid: str, name: str, group: str = POINTS) -> dict[str, Any]:
    """Keeps how the project stands now, outside the history of its branches."""
    _need(pid)
    with _lock:
        was, ref = _oid(pid, "HEAD"), f"{group}/{time.time_ns()}"
        oid = _write(pid, ref, _now(pid), name[:200], [was] if was else [])
        old = _refs(pid, group)[60:]
        for r in old:
            _git(pid, "update-ref", "-d", r["ref"])
        return {"id": oid, "name": name}


def _refs(pid: str, group: str) -> list[dict[str, Any]]:
    named = _state(pid).get("points") or {}
    rows = _git(pid, "for-each-ref", "--sort=-refname", "--format=%(refname)%09%(objectname)%09%(subject)", group).decode().splitlines()
    return [{"ref": r, "id": o, "name": named.get(o, s), "at": int(r.rsplit("/", 1)[1]) / 1e9} for r, o, s in (x.split("\t", 2) for x in rows)]


def points(pid: str) -> dict[str, Any]:
    _need(pid)
    return {"points": _refs(pid, POINTS), "aside": _refs(pid, ASIDE)}


def back_to(pid: str, oid: str, what: str = "both") -> dict[str, Any]:
    """Goes back to a point: the code, the settings, or both."""
    _need(pid)
    with _lock:
        then, now = _at(pid, oid), _now(pid)
        if not then:
            raise Refused("There is no such point")
        point(pid, "Before going back")
        settings = lambda p: p.endswith((".json", ".md"))
        files = then if what == "both" else {p: t for p, t in now.items() if settings(p) != (what == "settings")} | {p: t for p, t in then.items() if settings(p) == (what == "settings")}
        files["project.json"] = then["project.json"] if what == "both" else now["project.json"]
        _put(pid, files)
        return status(pid)


def put_aside(pid: str, name: str = "") -> dict[str, Any]:
    _need(pid)
    with _lock:
        if not status(pid)["changes"]:
            raise Refused("Nothing has changed")
        point(pid, name or f"Work on {head(pid)}", ASIDE)
        _put(pid, _at(pid, "HEAD"))
        return status(pid)


def take_up(pid: str, oid: str, drop: bool = False) -> dict[str, Any]:
    """Puts work that was set aside back on what stands now."""
    _need(pid)
    with _lock:
        row = next((r for r in _refs(pid, ASIDE) if r["id"] == oid), None)
        if row is None:
            raise Refused("This work is not here any more")
        if not drop:
            base, theirs = _at(pid, f"{oid}~1"), _at(pid, oid)
            got = _three(*_aligned(base, _now(pid), theirs))
            if got["conflicts"]:
                raise Refused(f"{got['conflicts'][0]['path']} was changed since. Commit or take back that change first")
            _put(pid, got["files"])
        _git(pid, "update-ref", "-d", row["ref"])
        return status(pid)


# --- history and branches ---


def log(pid: str, limit: int = 100, ref: str | None = None, path: str | None = None) -> list[dict[str, Any]]:
    _need(pid)
    if ref and _oid(pid, ref) is None:
        raise Refused("There is no such branch")
    args = ["log", f"-n{min(limit, 1000)}", "--date-order", "--format=%H%x1f%P%x1f%at%x1f%an%x1f%D%x1f%B%x1e", *([ref] if ref else ["--branches", "--tags", "--remotes", "HEAD"])]
    rows = []
    for x in _git(pid, *args, *(["--", path] if path else [])).decode("utf-8", "replace").split("\x1e"):
        if not x.strip():
            continue
        oid, parents, at, who, names, body = x.strip("\n").split("\x1f", 5)
        versions = [{"strategy": a, "version": int(b)} for a, b in re.findall(r"^Atlas-Version: (\S+) (\d+)$", body, re.MULTILINE)]
        rows.append({"id": oid, "parents": parents.split(), "at": int(at), "who": who, "names": [n.replace("HEAD -> ", "") for n in names.split(", ") if n and n != "HEAD"], "text": re.sub(r"\n*^Atlas-Version: .*$", "", body, flags=re.MULTILINE).strip(), "versions": versions})
    return rows


def changed_in(pid: str, a: str, b: str) -> list[dict[str, Any]]:
    _need(pid)
    return _between(_at(pid, a), _at(pid, b) if b else _now(pid))


def branches(pid: str) -> list[dict[str, Any]]:
    _need(pid)
    now = head(pid)
    rows = _git(pid, "for-each-ref", "--sort=-committerdate", "--format=%(refname)%09%(objectname)%09%(committerdate:unix)%09%(subject)", "refs/heads", "refs/remotes").decode().splitlines()
    out = []
    for r, o, at, s in (x.split("\t", 3) for x in rows):
        name = r.split("/", 2)[2]
        if name.endswith("/HEAD"):
            continue
        out.append({"name": name, "far": r.startswith("refs/remotes"), "id": o, "at": int(at), "text": s, "now": r == f"refs/heads/{now}"})
    return out


def branch(pid: str, name: str, start_at: str = "HEAD") -> dict[str, Any]:
    _need(pid)
    with _lock:
        name = _branch_name(name)
        if _oid(pid, f"refs/heads/{name}"):
            raise Refused(f"{name} is there already")
        oid = _oid(pid, start_at)
        if oid is None:
            raise Refused("There is no such commit")
        _git(pid, "update-ref", f"refs/heads/{name}", oid)
        if start_at == "HEAD":  # what is not committed yet comes along
            _git(pid, "symbolic-ref", "HEAD", f"refs/heads/{name}")
            return status(pid)
        return switch(pid, name)


def switch(pid: str, name: str) -> dict[str, Any]:
    _need(pid)
    with _lock:
        if name.startswith("origin/") and not _oid(pid, f"refs/heads/{name[7:]}"):
            _git(pid, "update-ref", f"refs/heads/{_branch_name(name[7:])}", _oid(pid, f"refs/remotes/{name}") or "")
            name = name[7:]
        if not _oid(pid, f"refs/heads/{name}"):
            raise Refused(f"There is no branch {name}")
        if status(pid)["changes"]:
            raise Refused("Commit your changes or put them aside first")
        files = _at(pid, f"refs/heads/{name}")
        _git(pid, "symbolic-ref", "HEAD", f"refs/heads/{name}")
        _put(pid, files)
        return status(pid)


def rename(pid: str, old: str, new: str) -> dict[str, Any]:
    _need(pid)
    _git(pid, "branch", "-m", _branch_name(old), _branch_name(new))
    return status(pid)


def delete(pid: str, name: str, force: bool = False) -> dict[str, Any]:
    _need(pid)
    with _lock:
        oid = _oid(pid, f"refs/heads/{_branch_name(name)}")
        if name == head(pid) or oid is None:
            raise Refused("Switch to another branch first" if oid else "There is no such branch")
        if not force and not _inside(pid, oid, "HEAD"):
            raise Refused(f"{name} has commits that are nowhere else")
        _point(pid, f"Branch {name}, before it was deleted", oid)
        _git(pid, "update-ref", "-d", f"refs/heads/{name}")
        return status(pid)


def tag(pid: str, name: str, ref: str = "HEAD", drop: bool = False) -> None:
    _need(pid)
    name = _branch_name(name)
    if drop:
        _git(pid, "tag", "-d", name)
    else:
        _git(pid, "tag", name, _oid(pid, ref) or "")


def blame(pid: str, path: str) -> list[dict[str, Any]]:
    """Who last changed each line, with the commit."""
    _need(pid)
    out, seen = [], {}
    oid = None
    for l in _git(pid, "blame", "--porcelain", "HEAD", "--", path).decode("utf-8", "replace").split("\n"):
        if m := re.match(r"^([0-9a-f]{40}) \d+ (\d+)", l):
            oid = m[1]
            seen.setdefault(oid, {"id": oid})
        elif oid and l.startswith("\t"):
            out.append({"line": len(out) + 1, **seen[oid]})
        elif oid and " " in l:
            k, v = l.split(" ", 1)
            if k in ("author", "author-time", "summary"):
                seen[oid][{"author": "who", "author-time": "at", "summary": "text"}[k]] = int(v) if k == "author-time" else v
    return out


# --- merging ---


def _json3(base: Any, a: Any, b: Any) -> tuple[Any, bool]:
    """Two changes of one set of settings joined key by key; false when both changed the same one."""
    if a == b or b == base:
        return a, True
    if a == base:
        return b, True
    if isinstance(a, dict) and isinstance(b, dict):
        old, out, fine, gone = base if isinstance(base, dict) else {}, {}, True, object()
        for k in dict.fromkeys([*a, *b]):
            v, ok = _json3(old.get(k, gone), a.get(k, gone), b.get(k, gone))
            fine &= ok
            if v is not gone:
                out[k] = v
        return out, fine
    return a, False


def _three(base: dict[str, str], ours: dict[str, str], theirs: dict[str, str], chosen: dict[str, str] | None = None) -> dict[str, Any]:
    files, conflicts, chosen = {}, [], chosen or {}
    for p in sorted(base.keys() | ours.keys() | theirs.keys()):
        o, a, b = base.get(p), ours.get(p), theirs.get(p)
        if p in chosen:
            files[p] = chosen[p]
        elif a == b or b == o:
            if a is not None:
                files[p] = a
        elif a == o:
            if b is not None:
                files[p] = b
        elif a is None or b is None:
            conflicts.append({"path": p, "base": o or "", "ours": a or "", "theirs": b or "", "gone": "ours" if a is None else "theirs", "parts": [{"ours": a or "", "theirs": b or "", "base": o or ""}]})
        else:
            if p.endswith(".json"):
                try:
                    got, fine = _json3(json.loads(o or "{}"), json.loads(a), json.loads(b))
                except ValueError:
                    fine = False
                if fine:
                    files[p] = json.dumps(got, indent=2, sort_keys=True) + "\n"
                    continue
            parts = _merge_text(o or "", a, b)
            if all(isinstance(x, str) for x in parts):
                files[p] = "".join(parts)
            else:
                conflicts.append({"path": p, "base": o or "", "ours": a, "theirs": b, "gone": None, "parts": parts})
    return {"files": files, "conflicts": conflicts}


def _merge_text(base: str, ours: str, theirs: str) -> list[Any]:
    """Text that both sides agree on, and between it the places where they do not."""
    with tempfile.TemporaryDirectory() as d:
        for n, t in (("a", ours), ("o", base), ("b", theirs)):
            Path(d, n).write_text(t)
        out = subprocess.run(["git", "merge-file", "-p", "--diff3", "--marker-size=23", "a", "o", "b"], cwd=d, capture_output=True, text=True, check=False).stdout
    parts: list[Any] = [""]
    where, at = None, {}
    for l in out.splitlines(keepends=True):
        mark = next((c for c in "<|=>" if l.startswith(c * 23)), None)
        if mark == "<":
            where, at = "ours", {"ours": "", "base": "", "theirs": ""}
        elif mark == "|":
            where = "base"
        elif mark == "=" and where:
            where = "theirs"
        elif mark == ">":
            parts += [at, ""]
            where = None
        elif where:
            at[where] += l
        else:
            parts[-1] += l
    return [p for p in parts if p != ""]


def _aligned(*sides: dict[str, str]) -> list[dict[str, str]]:
    """The three sides of a merge with each item under one name: a new name given on one side holds for all."""
    heads = [json.loads(x.get("project.json") or "{}") for x in sides]
    at = [{i: p for p, i in (h.get("ids") or {}).items()} for h in heads]
    final = {i: (at[2].get(i) if at[1].get(i) in (None, at[0].get(i)) else at[1][i]) or at[1].get(i) or at[0].get(i) for i in {k for a in at for k in a}}
    out = []
    for files, h, mine in zip(sides, heads, at, strict=True):
        new = {p: final[i] for i, p in mine.items() if final[i] and final[i] != p}
        if not new:
            out.append(files)
            continue

        def to(path: str, new: dict[str, str] = new) -> str:
            stem = "/".join(path.split("/")[:2])
            bare, dot, end = stem.rpartition(".")
            return new[stem] + path[len(stem):] if stem in new else new[bare] + dot + end if bare in new else path

        moved = {to(p): t for p, t in files.items()}
        h |= {k: {new.get(p, p): v for p, v in (h.get(k) or {}).items()} for k in ("ids", "names")}
        out.append(moved | {"project.json": json.dumps(h, indent=2, sort_keys=True) + "\n"})
    return out


def merge(pid: str, ref: str, chosen: dict[str, str] | None = None, dry: bool = False) -> dict[str, Any]:
    """Joins another branch into this one. With places that both changed, it answers with them and changes nothing until each is settled."""
    _need(pid)
    with _lock:
        mine, other = _oid(pid, "HEAD"), _oid(pid, ref)
        if other is None or mine is None:
            raise Refused(f"There is no branch {ref}")
        if _inside(pid, other, mine):
            return {"done": True, "text": "Nothing new", "conflicts": []}
        if not dry and status(pid)["changes"]:
            raise Refused("Commit your changes or put them aside first")
        old = _git(pid, "merge-base", mine, other, ok=(0, 1)).decode().split()
        base, theirs = _at(pid, old[0]) if old else {}, _at(pid, other)
        if old and old[0] == mine:
            files, conflicts = theirs, []
        else:
            got = _three(*_aligned(base, _at(pid, "HEAD"), theirs), chosen)
            files, conflicts = got["files"], got["conflicts"]
        if conflicts or dry:
            return {"done": False, "conflicts": conflicts, "changes": _between(_at(pid, "HEAD"), files), "commits": [c for c in log(pid, 50, other) if not _inside(pid, c["id"], mine)]}
        point(pid, f"Before {ref} was merged")
        name = f"refs/heads/{head(pid)}"
        if old and old[0] == mine:
            _git(pid, "update-ref", name, other)
        else:
            _write(pid, name, files, f"Merge {ref} into {head(pid)}", [mine, other])
        _put(pid, files)
        return {"done": True, "text": f"{ref} is merged", "conflicts": []}


# --- the remote ---


def connect(pid: str, url: str | None) -> dict[str, Any]:
    """Where the project is pushed to. Git signs in as it does in this computer's terminal; no key is asked for or kept here."""
    _need(pid)
    _git(pid, "remote", "remove", "origin", ok=(0, 2, 128))
    if url:
        url = url.strip()
        if re.match(r"https://[^/]*:[^/]*@", url):
            raise Refused("Leave the password out of the address")
        if not re.fullmatch(r"(https://[\w.-]+(:\d+)?/[\w./~-]+|(ssh://)?[\w.-]+@[\w.-]+[:/][\w./~-]+)", url) and not (url.startswith("file:///") and os.environ.get("ATLAS_GIT_FILE")):
            raise Refused("An address looks like https://github.com/you/project.git or git@github.com:you/project.git")
        _git(pid, "remote", "add", "origin", url)
    return status(pid)


def fetch(pid: str) -> dict[str, Any]:
    """What is new on the remote, before any of it is taken in."""
    _need(pid)
    _git(pid, "fetch", "--prune", "--tags", "origin", wait=120)
    name = head(pid)
    far = f"refs/remotes/origin/{name}"
    return status(pid) | {"incoming": merge(pid, far, dry=True) if _oid(pid, far) else None}


def push(pid: str, tags: bool = True) -> dict[str, Any]:
    _need(pid)
    name = head(pid)
    if found := secrets(_at(pid, "HEAD")):
        raise Refused(f"{found[0]['path']} line {found[0]['line']} looks like it holds {found[0]['what']}. Take it out first")
    try:
        _git(pid, "push", *(["--tags"] if tags else []), "origin", f"refs/heads/{name}:refs/heads/{name}", wait=120)
    except Refused as e:
        if "rejected" in str(e) or "failed to push" in str(e):
            raise Refused("The remote has commits that are not here. Pull first") from e
        raise
    _git(pid, "fetch", "origin", wait=120)
    return status(pid)


def clone(url: str, actor: str = "human") -> dict[str, Any]:
    """A project from a repository."""
    made = keep.save("project", "Project", {"strategies": [], "scripts": [], "layouts": [], "workflows": [], "notes": ""})
    pid = made["id"]
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(_dir(pid))], check=True, capture_output=True)
        _keep_state(pid, known={}, auto=True)
        connect(pid, url)
        _git(pid, "fetch", "--tags", "origin", wait=300)
        far = [b["name"] for b in branches(pid) if b["far"]]
        lead = next((n for n in ("origin/main", "origin/master") if n in far), far[0] if far else None)
        if lead is None:
            raise Refused("This repository is empty. Make a project here and push it there")
        files = _at(pid, f"refs/remotes/{lead}")
        if "project.json" not in files:
            raise Refused("There is no project.json in this repository, so it is not a project of ours")
        _git(pid, "update-ref", f"refs/heads/{lead[7:]}", _oid(pid, f"refs/remotes/{lead}") or "")
        _git(pid, "symbolic-ref", "HEAD", f"refs/heads/{lead[7:]}")
        return _put(pid, files, actor)
    except Exception:
        import shutil

        shutil.rmtree(_dir(pid), ignore_errors=True)
        keep.drop(pid)
        raise


def saved(sid: str, note: str = "") -> None:
    """Called after a strategy got a new version: every project that holds it and commits by itself does so."""
    for p in keep.listing("project", True):
        if sid in p["doc"].get("strategies", []) and on(p["id"]) and _state(p["id"]).get("auto", True):
            s = store.get(sid)
            try:
                commit(p["id"], note or f"{s['name']} version {s['version']}")
            except Refused:
                continue


def settings(pid: str, auto: bool) -> dict[str, Any]:
    _need(pid)
    _keep_state(pid, auto=auto)
    return status(pid)
