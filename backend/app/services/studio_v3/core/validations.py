"""What is kept about validations: each one's result in brief, sign-offs, the bar for going live, and tests for a trade list from elsewhere."""

from __future__ import annotations

import csv
import io
import math
import time

import numpy as np
import pandas as pd

from app.services.shared import metrics as M

from . import edge, store, verdict
from .validate import fewer_wins, trade_mc

FEATURE = "st03"


def remember(job_id: str, meta: dict) -> None:
    """Called when a validation ends."""
    who = meta.get("strategy") or {}
    if not who.get("id"):
        return
    kept = store.kv_get(f"validations:{who['id']}", [])
    kept.append({"job_id": job_id, "at": time.time(), "version": who.get("version"), "profile": meta["profile"], "grade": meta["grade"]["grade"], "reason": meta["grade"]["reason"], "skill": meta["edge"]["skill_sharpe"], "sharpe": meta["metrics"]["sharpe"],
                 "period": meta["period"], "questions": {q: v["state"] for q, v in meta["grade"]["questions"].items()}, "tests": {t["test"]: [t["status"], t["value"]] for t in meta["tiles"]}})
    store.kv_set(f"validations:{who['id']}", kept[-100:])


def listing(sid: str) -> dict:
    """Newest first, each with the tests that changed since the one before, and the sign-offs."""
    now = store.get(sid)["version"]
    kept = store.kv_get(f"validations:{sid}", [])
    out = []
    for i, v in enumerate(kept):
        before = kept[i - 1]["tests"] if i else {}
        moved = [{"test": verdict.NAMES.get(k, k), "from": before[k][0], "to": s} for k, (s, _) in v["tests"].items() if k in before and before[k][0] != s]
        out.append({**{k: x for k, x in v.items() if k != "tests"}, "changed": moved, "old": v["version"] != now})
    return {"validations": out[::-1], "version": now, "signed": store.kv_get(f"signed:{sid}", [])}


def between(sid: str, first: str, second: str) -> dict:
    """What differs between any two validations of a strategy: every test in both, and the two setups."""
    kept = {v["job_id"]: v for v in store.kv_get(f"validations:{sid}", [])}
    if first not in kept or second not in kept:
        raise KeyError("Unknown validation")
    a, b = kept[first], kept[second]
    rows = [{"test": verdict.NAMES.get(k, k), "unit": verdict.TESTS[k][6] if k in verdict.TESTS else "num", "from": a["tests"].get(k, [None, None]), "to": b["tests"].get(k, [None, None])} for k in dict.fromkeys([*verdict.TESTS, *a["tests"], *b["tests"]]) if k in a["tests"] or k in b["tests"]]
    return {"a": {k: v for k, v in a.items() if k != "tests"}, "b": {k: v for k, v in b.items() if k != "tests"}, "rows": rows}


def sign(sid: str, version: int, name: str, note: str, actor: str) -> dict:
    if actor.startswith("agent"):
        raise ValueError("A sign-off needs a person")
    if not name.strip():
        raise ValueError("Write the name of who signs")
    last = next((v for v in store.kv_get(f"validations:{sid}", [])[::-1] if v["version"] == version), None)
    if last is None:
        raise ValueError(f"Version {version} has not been validated")
    row = {"version": version, "name": name.strip()[:80], "note": note.strip()[:1000], "grade": last["grade"], "job_id": last["job_id"], "at": time.time()}
    store.kv_set(f"signed:{sid}", [*store.kv_get(f"signed:{sid}", []), row])
    store.log(actor, "sign_validation", sid, row)
    return row


def may_go_live(sid: str, version: int) -> str | None:
    """Why this version may not be started on paper, by the reader's own bar; None when it may."""
    need = verdict.policy()["gate"]
    if not need:
        return None
    last = next((v for v in store.kv_get(f"validations:{sid}", [])[::-1] if v["version"] == version), None)
    if last is None:
        return f"Version {version} has not been validated, and grade {need} is needed"
    return None if last["grade"] <= need else f"Version {version} has grade {last['grade']}, and grade {need} is needed"


_DATE, _GAIN = ("exit", "close date", "closed", "date", "time"), ("net p&l", "net profit", "profit", "p&l", "pnl", "return", "result")


def _amount(text: str) -> float | None:
    """A number as programs and brokers write it: 1,234.50, 1.234,50, (12), 2.5%."""
    t = "".join(ch for ch in text.strip().replace("\u2212", "-") if ch not in "$€£ \xa0")
    share, t = t.endswith("%"), t.rstrip("%")
    if t.startswith("(") and t.endswith(")"):
        t = "-" + t[1:-1]
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", "") if t.count(",") > 1 or len(t.rsplit(",", 1)[1]) == 3 else t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return (v / 100 if share else v) if math.isfinite(v) else None


def read_trades(text: str) -> tuple[pd.DataFrame, str]:
    """(date, gain) rows from a pasted or uploaded list, and the column the gain came from. Without a header the last number on each line is the gain."""
    lines = [x for x in text.lstrip("\ufeff").splitlines() if x.strip()]
    if len(lines) < 2:
        raise ValueError("Paste one trade on each line")
    cut = max("\t;,", key=lines[0].count)
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=cut)) if lines[0].count(cut) else [[x] for x in lines]
    head = [c.strip().lower() for c in rows[0]]
    named = not any(_amount(c) is not None for c in rows[0])
    gain = next((i for want in _GAIN for i, c in enumerate(head) if want in c and "cum" not in c and "run" not in c), None) if named else None
    when = next((i for want in _DATE for i, c in enumerate(head) if want in c), None) if named else None
    body, kind = rows[1:] if named else rows, next((i for i, c in enumerate(head) if c == "type"), None) if named else None
    if named and gain is None:
        raise ValueError(f"No column of profits found. The columns are {', '.join(head[:12])}")
    out = []
    for r in body:
        if kind is not None and kind < len(r) and "entry" in r[kind].lower():
            continue  # TradingView lists each trade twice
        v = _amount(r[gain]) if gain is not None and gain < len(r) else next((a for c in reversed(r) if (a := _amount(c)) is not None), None) if gain is None else None
        if v is None:
            continue
        text_day = r[when] if when is not None and when < len(r) else r[0] if not named and len(r) > 1 else ""
        out.append((pd.to_datetime(text_day, errors="coerce") if text_day else pd.NaT, v))
    if len(out) < 10:
        raise ValueError(f"{len(out)} trades could be read; 10 are needed")
    d = pd.DataFrame(out, columns=["date", "gain"])
    if d["date"].notna().all():
        d = d.sort_values("date", kind="stable").reset_index(drop=True)
    return d, head[gain] if gain is not None else "last number on each line"


def outside(text: str, capital: float = 100_000, tries: int = 1, seed: int = 7) -> dict:
    """The tests that need only trades. The market cannot be taken out, so the answer says so and never exceeds what trades alone can show."""
    d, column = read_trades(text)
    gain = d["gain"].to_numpy(float)
    if np.abs(gain).max() < 1:  # shares, not money
        gain = gain * capital
    n, dated = len(gain), bool(d["date"].notna().all())
    years = max((d["date"].iloc[-1] - d["date"].iloc[0]).days / 365.25, 0.1) if dated else n / 100
    per_year = n / years
    p = edge.p_above_zero(gain, lags=min(5, n // 5))[1]
    each = float(gain.mean() / gain.std(ddof=1)) if gain.std(ddof=1) > 0 else 0.0
    from scipy.stats import norm

    luck = float(norm.ppf(1 - 1 / max(tries, 1)) * (1 - 0.5772) + 0.5772 * norm.ppf(1 - 1 / (max(tries, 1) * math.e))) / math.sqrt(n) if tries > 1 else 0.0  # the best mean over deviation that many tries reach by chance
    real = M.psr(gain, benchmark_sharpe=luck * math.sqrt(252))
    mc = {m: trade_mc(gain, np.zeros(n), capital, m, 5000, seed, years) for m in ("shuffle", "resample")}
    e = capital + np.cumsum(gain)
    top = np.maximum.accumulate(np.r_[capital, e])[1:]
    best = np.sort(gain)[::-1]
    half = n // 2
    tests = [("More than chance", p, p <= 0.05, p <= 0.15, f"the average trade is above zero with p {p:.3f}" if p >= 0.001 else "the average trade is above zero with p below 0.001"), ("After every try", real, (real or 0) >= 0.95, (real or 0) >= 0.8, f"a {real or 0:.0%} chance the gain is real after {tries:,} {'try' if tries == 1 else 'tries'}"),
             ("Both halves pay", float(min(gain[:half].sum(), gain[half:].sum())), min(gain[:half].sum(), gain[half:].sum()) > 0, max(gain[:half].sum(), gain[half:].sum()) > 0, f"the first half made {gain[:half].sum():,.0f}, the second {gain[half:].sum():,.0f}"),
             ("Without the best trades", float(gain.sum() - best[: max(1, n // 50)].sum()), gain.sum() - best[: max(1, n // 50)].sum() > 0, gain.sum() - best[0] > 0, f"without the best 2% of trades {gain.sum() - best[: max(1, n // 50)].sum():,.0f} is left"),
             ("Drawn again", float(np.percentile(mc["resample"]["ret"], 5)), np.percentile(mc["resample"]["ret"], 5) > 0, np.percentile(mc["resample"]["ret"], 20) > 0, f"near worst, the same trades drawn again return {np.percentile(mc['resample']['ret'], 5):.1%}"), ("Enough trades", float(n), n >= 100, n >= 30, f"{n:,} trades")]
    rows = [{"name": a, "value": b, "status": "pass" if good else "warn" if fair else "fail", "finding": f} for a, b, good, fair, f in tests]
    state = {r["name"]: r["status"] for r in rows}
    grade = "F" if gain.sum() <= 0 else "D" if state["More than chance"] == "fail" else "C" if state["After every try"] != "pass" or n < 30 or state["More than chance"] == "warn" else "B"
    reason = next((r["finding"] for r in rows if r["status"] == "fail"), next((r["finding"] for r in rows if r["status"] == "warn"), "trades alone cannot show whether the market did it, so B is the most a list can reach"))
    step = max(1, n // 400)
    return {"grade": grade, "reason": reason, "column": column, "trades": n, "years": years if dated else None, "tests": rows, "equity": [{"trade": i + 1, "equity": float(e[i])} for i in range(0, n, step)],
            "stats": {"total": float(gain.sum()), "win_rate": float((gain > 0).mean()), "average": float(gain.mean()), "sharpe": each * math.sqrt(per_year) if dated else None, "max_drawdown": float(((e - top) / top).min()), "drawdown_95": float(-np.percentile(mc["shuffle"]["dd"], 95))}, "fewer_wins": fewer_wins(gain, capital, seed)}


def export(stored: dict, kind: str) -> bytes:
    """Every table of a validation, with its setup."""
    m = stored["meta"]
    about = {"strategy": (m.get("strategy") or {}).get("name"), "version": (m.get("strategy") or {}).get("version"), "grade": m["grade"]["grade"], "reason": m["grade"]["reason"], "profile": m["profile"], "from": m["period"][0], "to": m["period"][1], "seed": m["seed"], "simulations": m["sims"], "run": m["run_hash"], "data": str((m.get("freshness") or {}).get("data_version") or "")}
    if kind == "json":
        import json

        return json.dumps({"about": about, "settings": m["settings"], "spec": m["spec"], "tables": stored["tables"], "charts": stored["charts"]}, indent=1).encode()
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="xlsxwriter") as book:
        pd.DataFrame(about.items(), columns=["what", "value"]).to_excel(book, sheet_name="About", index=False)
        used = {"about"}
        for name, rows in {**stored["tables"], **{f"{k} line": v for k, v in stored["charts"].items()}}.items():
            if rows and isinstance(rows[0], dict):
                sheet = name.replace("_", " ").capitalize()[:31]
                if sheet.lower() not in used:
                    used.add(sheet.lower())
                    pd.DataFrame([{k: v if not isinstance(v, (dict, list)) else str(v) for k, v in r.items()} for r in rows]).to_excel(book, sheet_name=sheet, index=False)
    return out.getvalue()
