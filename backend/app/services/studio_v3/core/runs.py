"""Every run as one row: its settings, numbers and record; several side by side; and which came from which."""

from __future__ import annotations

import difflib
import json
import platform
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import data, engine, store
from .spec import Settings
from .workspace import _origin

KINDS = {"st01": "Backtest", "st02": "Sweep", "st03": "Validation", "st05": "Paper"}
MOST = 10


@lru_cache(maxsize=1)
def libraries() -> dict[str, str]:
    import numba
    import scipy

    return {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "numba": numba.__version__, "scipy": scipy.__version__}


def made_with() -> dict[str, str]:
    """What a run needs to come out the same again."""
    return {"engine": engine.ENGINE_VERSION, "data": data.data_version(), **libraries()}


def _flat(d: dict, at: str = "") -> dict:
    out = {}
    for k, v in d.items():
        out |= _flat(v, f"{at}{k}.") if isinstance(v, dict) else {f"{at}{k}": ", ".join(map(str, v)) if isinstance(v, list) else v}
    return out


def facts(result: dict, size: int = 0) -> dict:
    """The part of a run's record a table is made of."""
    m = result["meta"]
    run, spec = m.get("run") or {}, m.get("spec") or {}
    params = {k: (v.get("value") if isinstance(v, dict) else v) for k, v in (spec.get("params") or {}).items()} | ((run.get("payload") or {}).get("params") or {})
    doubts = result.get("tables", {}).get("warnings") or []
    grade = m.get("grade")
    return {"settings": _flat(m["settings"]) if m.get("settings") else {}, "params": params, "metrics": {k: v for k, v in {**(m.get("metrics") or {}), "total_return": m.get("total_return")}.items() if v is None or isinstance(v, (int, float))},
            "seconds": m.get("seconds"), "size": size, "period": m.get("period"), "grade": grade.get("grade") if isinstance(grade, dict) else grade, "faults": sum(w.get("level") == "high" for w in doubts), "doubts": len(doubts),
            "tries": (m.get("trial_cost") or {}).get("raw") or 1, "actor": m.get("actor"), "made_with": m.get("made_with") or {k: m[v] for k, v in (("engine", "engine_version"), ("data", "data_version")) if m.get(v)}}


def table(folder: Path, strategies: list[str] | None = None, limit: int = 500) -> list[dict]:
    """Runs newest first, with every setting and number. What a run's file says is read once and kept."""
    where, args = "WHERE (s.archived IS NULL OR s.archived != 2)", []
    if strategies is not None:
        where, args = f"WHERE r.strategy_id IN ({','.join('?' * len(strategies))})", list(strategies)
    with store.db() as con:
        rows = con.execute(f"SELECT r.*, s.name, f.facts FROM runs r LEFT JOIN strategies s ON s.id = r.strategy_id LEFT JOIN run_facts f ON f.job_id = r.job_id {where} ORDER BY r.created DESC LIMIT ?", (*args, limit)).fetchall()
    new, out = [], []
    marks = store.kv_get("runs:marks", {})
    for r in rows:
        got = json.loads(r["facts"]) if r["facts"] else None
        path = folder / f"{r['job_id']}.json"
        if got is None and path.is_file():
            got = facts(json.loads(path.read_text()), path.stat().st_size)
            new.append((r["job_id"], json.dumps(got)))
        said = json.loads(r["summary"])
        out.append({"job_id": r["job_id"], "strategy_id": r["strategy_id"], "name": r["name"], "version": r["version"], "feature": r["feature"], "kind": KINDS.get(r["feature"], r["feature"]), "at": r["created"], "spark": said.get("spark") or [], "headline": said.get("headline"),
                    "open": path.is_file(), **(got or {"metrics": {k: said.get(k) for k in ("sharpe", "total_return", "trades")}, "settings": {}, "params": {}}), **marks.get(r["job_id"], {})})
    if new:
        with store.db() as con:
            con.executemany("INSERT OR REPLACE INTO run_facts VALUES (?,?)", new)
    return out


def mark(job_id: str, **what) -> dict:
    """A name, a note, a pin or tags on a run."""
    marks = store.kv_get("runs:marks", {})
    marks[job_id] = {k: v for k, v in {**marks.get(job_id, {}), **what}.items() if v}
    if not marks[job_id]:
        del marks[job_id]
    store.kv_set("runs:marks", marks)
    return marks.get(job_id, {})


def _text(spec: dict) -> dict[str, str]:
    """A strategy as files: its Python, and its rules and settings as lines."""
    code = {"main.py": spec["code"]} if (spec.get("code") or "").strip() else {}
    rules = [f"{k} = {v}" for k, v in sorted(_flat({k: v for k, v in spec.items() if k not in ("code", "files", "blocks", "tree", "groups", "name")}).items()) if v not in (None, "", 0, 0.0, False)]
    return {**code, **(spec.get("files") or {}), "rules": "\n".join(rules) + "\n"}


def _trades(rows: list[dict]) -> set[tuple]:
    return {(t.get("symbol"), t.get("entry_date"), t.get("side")) for t in rows}


def compare(folder: Path, ids: list[str]) -> dict:
    """Two to ten runs: what differs between them, and their accounts from the first day they share."""
    ids = list(dict.fromkeys(ids))
    if not 2 <= len(ids) <= MOST:
        raise ValueError(f"Choose 2 to {MOST} runs")
    got = {}
    for i in ids:
        path = folder / f"{Path(i).name}.json"
        if not path.is_file():
            raise KeyError(f"The result of run {i[:8]} is gone")
        got[i] = json.loads(path.read_text())
    f = {i: facts(r) for i, r in got.items()}
    usual = _flat(Settings().model_dump())  # a run made before a setting existed ran with its usual value
    for x in f.values():
        x["settings"] = {**usual, **x["settings"]}

    def rows(part: str) -> list[dict]:
        names = list(dict.fromkeys(k for i in ids for k in f[i][part]))
        return [{"name": k, "values": [f[i][part].get(k) for i in ids]} for k in names]

    differs = lambda rs: [r for r in rs if any(v != r["values"][0] for v in r["values"])]
    curves = {i: r["charts"].get("equity_curve") or [] for i, r in got.items()}
    lines = pd.DataFrame({i: pd.Series([x["strategy"] for x in c], index=[x["date"] for x in c]) for i, c in curves.items() if c}).sort_index().ffill().dropna()
    if len(lines):
        lines = lines / lines.iloc[0]
    step = max(1, len(lines) // 800)
    moves = lines.pct_change().dropna()
    texts = {i: _text(r["meta"].get("spec") or {}) for i, r in got.items()}
    first, code = texts[ids[0]], []
    for i in ids[1:]:
        for n in sorted({*first, *texts[i]}):
            a, b = first.get(n, ""), texts[i].get(n, "")
            if a != b:
                code.append({"run": i, "file": n, "old": a, "new": b, "blocks": blocks(a, b)})
    trades = {i: r["tables"].get("trades") or [] for i, r in got.items()}

    def part(i: str) -> dict | None:
        """The first entry only one of the two made."""
        odd = _trades(trades[ids[0]]) ^ _trades(trades[i])
        one = min((t for t in odd if t[1]), key=lambda t: (t[1], t[0]), default=None)
        return {"symbol": one[0], "date": one[1], "side": one[2], "by": "first" if one in _trades(trades[ids[0]]) else "this"} if one else None

    base = _trades(trades[ids[0]])
    return {"ids": ids, "runs": [{"job_id": i, "name": (got[i]["meta"].get("strategy") or {}).get("name"), "version": (got[i]["meta"].get("strategy") or {}).get("version"), "kind": KINDS.get(got[i]["feature_id"]), **store.kv_get("runs:marks", {}).get(i, {})} for i in ids],
            "settings": differs(rows("settings")), "params": differs(rows("params")), "made_with": differs(rows("made_with")), "metrics": differs(rows("metrics")), "same": sum(len(rows(k)) - len(differs(rows(k))) for k in ("settings", "params")),
            "lines": [{"date": str(d), **{i: round(float(v), 5) for i, v in r.items()}} for d, r in lines.iloc[::step].iterrows()], "drawn": list(lines.columns),
            "together": [[round(float(x), 3) if np.isfinite(x) else None for x in row] for row in moves.corr().to_numpy()] if len(moves) > 2 else [],
            "code": code, "trades": [{"run": i, "all": len(trades[i]), "shared": len(base & _trades(trades[i])), "only": len(_trades(trades[i]) - base), "parts": part(i)} for i in ids]}


def blocks(old: str, new: str) -> list[dict]:
    a, b = old.splitlines(True), new.splitlines(True)
    return [{"from": i, "to": j, "new_from": k, "new_to": m, "old": "".join(a[i:j]), "new": "".join(b[k:m])} for tag, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal"]


def tree(strategies: list[str] | None = None) -> list[dict]:
    """Strategies and their versions as a family: what each came from, the tries spent on it and the best it reached."""
    out = []
    with store.db() as con:
        names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM strategies").fetchall()}
        gone = {r["id"] for r in con.execute("SELECT id FROM strategies WHERE archived = 2").fetchall()}
        wanted = set(names) - gone if strategies is None else set(strategies) & set(names)
        versions = con.execute("SELECT strategy_id, version, hash, actor, created FROM versions ORDER BY strategy_id, version").fetchall()
        runs = con.execute("SELECT strategy_id, version, feature, job_id, summary, created FROM runs ORDER BY created").fetchall()
        tried = con.execute("SELECT strategy_id, created FROM trials").fetchall()
    origin = {sid: _origin(sid) for sid in wanted}
    for sid in list(wanted):  # a copy's parents belong to its family
        while (o := origin.get(sid)) and o[0] in names and o[0] not in origin:
            origin[o[0]] = _origin(o[0])
            sid = o[0]
    times: dict[str, list[float]] = {}
    for t in tried:
        times.setdefault(t["strategy_id"], []).append(t["created"])
    for sid, came in origin.items():
        mine = [v for v in versions if v["strategy_id"] == sid]
        for k, v in enumerate(mine):
            at, end = v["created"], mine[k + 1]["created"] if k + 1 < len(mine) else float("inf")
            own = [json.loads(r["summary"]) | {"job_id": r["job_id"], "feature": r["feature"]} for r in runs if r["strategy_id"] == sid and r["version"] == v["version"]]
            tests = [r for r in own if r["feature"] == "st01" and r.get("sharpe") is not None]
            best = max(tests, key=lambda r: r["sharpe"], default=None)
            parent = [sid, mine[k - 1]["version"]] if k else list(came) if came and came[0] in names else None
            out.append({"strategy": sid, "name": names[sid], "version": v["version"], "at": at, "actor": v["actor"], "parent": parent, "runs": len(own), "tries": sum((at <= x or k == 0) and x < end for x in times.get(sid, [])),
                        "sharpe": best["sharpe"] if best else None, "total_return": best["total_return"] if best else None, "job_id": best["job_id"] if best else None})
    return out
