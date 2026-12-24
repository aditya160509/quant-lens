"""Finished sweeps as things to keep: the list of them, whether they still hold, what they cost in luck, taking them out and bringing others in.

The search itself is in optimise.py; nothing here changes how a sweep is run or scored.
"""

from __future__ import annotations

import csv
import hashlib
import io
import itertools
import json
import math
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..features.inputs import parse
from . import backtest, data, engine, goals, optimise, store
from .spec import Settings, Strategy

FEATURE = "st02"
GAP_S, STEPS = 120, 60  # tries closer together than this are one sitting; most sittings drawn
AHEAD, POINTS = 41, 96  # settings worked out for one parameter; points in each equity line


# --- the list ------------------------------------------------------------------------------------------------


def rules_hash(spec: Strategy) -> str:
    """The strategy without its parameter values, so keeping the setting a sweep chose does not make that sweep look out of date."""
    return spec.model_copy(update={"params": {}}).hash()


def digest(stored: dict, data_version: str | None = None) -> dict:
    """What the list shows of one stored sweep, small enough to keep beside it."""
    m, plat = stored["meta"], stored["meta"].get("plateau") or {}
    use = plat.get("centre") if plat.get("status") == "plateau" else plat.get("best")
    names = m.get("parameters") or []
    cell = next((c for c in stored["tables"]["cells"] if use and all(c.get(n) == use[n] for n in names)), {})
    return {"method": m.get("method_label") or m.get("method"), "goal": m.get("objective_label"), "ranges": m.get("ranges") or {}, "tried": m.get("cells"), "setting": use, "score": plat.get("centre_score") if plat.get("status") == "plateau" else plat.get("best_score"),
            "sharpe": cell.get("sharpe"), "unseen_sharpe": cell.get("unseen_sharpe"), "unseen_from": m.get("unseen_from"), "period": m.get("period"), "rule": (m.get("choice") or {}).get("rule_label"), "limits": m.get("limits") or [],
            "source": m.get("source"), "rules": rules_hash(Strategy(**m["spec"])) if m.get("spec") else None, "costs": (m.get("settings") or {}).get("costs"), "data_version": data_version}


def changed(d: dict, payload: dict | None, spec: Strategy, version: str) -> list[str]:
    """What is no longer as it was when this sweep ran."""
    if d.get("source"):
        return []
    out = []
    if d["rules"] and d["rules"] != rules_hash(spec):
        out.append("rules")
    if d["data_version"] and d["data_version"] != version:
        out.append("prices")
    try:
        now = parse({**(payload or {}), "spec": spec.model_dump(), "params": None})[1].costs.model_dump()
    except (ValueError, TypeError, KeyError):
        now = None
    if now and d["costs"] and now != d["costs"]:
        out.append("costs")
    return out


def listing(sid: str, folder: Path, job) -> list[dict]:
    """Every sweep of a strategy, newest first. `job(id)` gives the stored job, whose data version is not in the result."""
    with store.db() as con:
        rows = con.execute("SELECT job_id, version, created FROM runs WHERE strategy_id = ? AND feature = ? ORDER BY created DESC LIMIT 300", (sid, FEATURE)).fetchall()
    kept = store.kv_get(f"sweeps:{sid}", {})
    spec, version, out, new = Strategy(**store.get(sid)["spec"]), data.data_version(), [], False
    for r in rows:
        jid = r["job_id"]
        if jid not in kept:
            path = folder / f"{jid}.json"
            if not path.is_file():
                continue
            stored = json.loads(path.read_text())
            kept[jid] = {**digest(stored, ((job(jid) or {}).get("params") or {}).get("data_version")), "payload": {k: v for k, v in ((stored["meta"].get("run") or {}).get("payload") or {}).items() if k not in ("spec", "_actor")}}
            new = True
        d = kept[jid]
        out.append({"job_id": jid, "version": r["version"], "at": r["created"], **{k: v for k, v in d.items() if k not in ("payload", "rules", "costs")}, "changed": changed(d, d["payload"], spec, version)})
    if new:
        store.kv_set(f"sweeps:{sid}", kept)
    return out


def repeat(stored: dict, budget_s: float = 60) -> dict:
    """The sweep's settings run again from raw prices, on its own rules and settings, and every figure compared.

    Straight through the engine: no remembered result is read, and the order a search happened to take, which saved versions can change, does not matter.
    """
    m = stored["meta"]
    if m.get("source"):
        raise ValueError("This sweep came from a file, so there is nothing to run again")
    spec, settings, names = Strategy(**m["spec"]), Settings(**m["settings"]), m["parameters"]
    t0, prep = time.perf_counter(), optimise._prepared(settings)
    dates, cost = prep.panel.dates, float(m["costs"]) if isinstance(m.get("costs"), (int, float)) else 1.0
    at = lambda day, otherwise: int(dates.searchsorted(pd.Timestamp(day))) if day else otherwise
    frame, ends = goals.Frame(dates, at(m.get("scored_from"), 0), at(m.get("unseen_from"), len(dates)), prep.benchmark), optimise._month_ends(dates)
    whole = [c for c in stored["tables"]["cells"] if not str(c.get("excluded") or "").startswith(("failed", "dropped"))]

    def same(c: dict) -> bool | None:
        if time.perf_counter() - t0 > budget_s:
            return None
        got = optimise._score(spec, prep, settings, {n: c[n] for n in names}, frame, ends, cost)
        pairs = [(c.get(k), got["m"][k]) for k in goals.BASIC] + [(c.get(k), (got["oos"] or {}).get(v)) for k, v in (("unseen_sharpe", "sharpe"), ("unseen_return", "total_return")) if k in c]
        return all(a == b or (a is not None and b is not None and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)) for a, b in pairs)

    with ThreadPoolExecutor(optimise._workers(spec)) as pool:  # best first, so a slow strategy proves the settings that matter
        done = [r for r in pool.map(same, whole) if r is not None]
    return {"match": bool(done) and all(done), "repeated": len(done), "differ": done.count(False), "cells": len(whole), "run_hash": m["run_hash"], "result_hash": m["result_hash"], "seconds": round(time.perf_counter() - t0, 2)}


# --- luck over all tries (O-137) ------------------------------------------------------------------------------


def tries(sid: str) -> list[dict]:
    """After each sitting, and along a long one: tries so far, the best Sharpe found, and the Sharpe that many tries of nothing would reach."""
    with store.db() as con:
        rows = con.execute("SELECT kind, sharpe, returns, created FROM trials WHERE strategy_id = ? ORDER BY created, rowid", (sid,)).fetchall()
    if not rows:
        return []
    returns, sharpes = [np.array(json.loads(r["returns"])) for r in rows], [r["sharpe"] for r in rows]
    ends = [i for i in range(len(rows)) if i + 1 == len(rows) or rows[i + 1]["created"] - rows[i]["created"] > GAP_S or rows[i + 1]["kind"] != rows[i]["kind"]]
    ends = [ends[i] for i in np.unique(np.linspace(0, len(ends) - 1, STEPS).astype(int))]
    ends = sorted({*ends, *(np.geomspace(1, len(rows), STEPS // 2).astype(int) - 1).tolist()})  # one long sweep is many tries, not one point
    out, effective, luck = [], 0.0, None
    for i in ends:
        n, recent = i + 1, returns[max(0, i - 299): i + 1]
        known = np.array([s for s in sharpes[:n] if s is not None])
        # Both are estimates that wobble from one sitting to the next; another try can never make luck smaller, so neither may fall.
        effective = max(effective, min(store.effective_trials(recent) * n / len(recent), n))
        months = int(np.median([len(r) for r in recent]))
        bar = optimise._hurdle(effective, known, max(60, months * 21))
        luck = bar if luck is None else max(luck, bar or 0.0)
        out.append({"tries": n, "at": rows[i]["created"], "kind": rows[i]["kind"], "effective": round(effective, 1), "best": float(known.max()) if len(known) else None, "luck": luck})
    return out


# --- why a setting was kept (O-152) -----------------------------------------------------------------------------


def keep_why(sid: str, version: int, job_id: str, stored: dict, params: dict[str, float]) -> dict:
    """Written from the stored sweep, never from what the browser says."""
    m = stored["meta"]
    cell = next((c for c in stored["tables"]["cells"] if all(c.get(n) == params.get(n) for n in m["parameters"])), {})
    picks = (m.get("choice") or {}).get("picks") or []
    rule = next((p["way"] for p in picks if p.get("setting") and all(p["setting"].get(n) == params.get(n) for n in m["parameters"])), "Picked by hand")
    note = {"job_id": job_id, "setting": {n: params[n] for n in m["parameters"] if n in params}, "rule": rule, "goal": m["objective_label"], "score": cell.get("score"), "sharpe": cell.get("sharpe"), "unseen_sharpe": cell.get("unseen_sharpe"), "tries": m["cells"], "at": pd.Timestamp.now("UTC").timestamp()}
    all_ = store.kv_get(f"chosen:{sid}", {})
    store.kv_set(f"chosen:{sid}", {**all_, str(version): note})
    return note


# --- runs on request: trades that differ, one parameter worked out ahead ---------------------------------------------------


def _ran(payload: dict, params: dict[str, float], cost_multiple: float = 1.0):
    spec, settings, _, _ = parse({**payload, "params": params})
    prep = backtest.prepare(settings)
    return backtest.simulate(spec, prep, settings, cost_multiple=cost_multiple), prep


def differing_trades(stored: dict, a: dict[str, float], b: dict[str, float], most: int = 400) -> dict:
    """The trades only one of two settings made. A trade is the same when the name, side, entry and exit day are."""
    m = stored["meta"]
    payload = {**((m.get("run") or {}).get("payload") or {}), "spec": m["spec"]}
    multiple = float(m["costs"]) if isinstance(m.get("costs"), (int, float)) else 1.0
    sides = []
    for params in (a, b):
        r, prep = _ran(payload, params, multiple)
        sides.append({(t["symbol"], t["side"], t["entry_date"], t["exit_date"]): t for t in backtest.trades_table(r, prep.panel)})
    x, y = sides
    keep = ("symbol", "side", "entry_date", "exit_date", "return", "pnl", "bars", "exit_reason")
    rows = [{"in": label, **{k: t[k] for k in keep}} for label, own, other in (("a", x, y), ("b", y, x)) for key, t in own.items() if key not in other]
    total = lambda label: {"trades": sum(r["in"] == label for r in rows), "pnl": float(sum(r["pnl"] for r in rows if r["in"] == label))}
    return {"same": len(x.keys() & y.keys()), "a": total("a"), "b": total("b"), "rows": sorted(rows, key=lambda r: -abs(r["pnl"]))[:most]}


def ahead(payload: dict, parameter: str, values: list[float]) -> dict:
    """One parameter moved on its own: the statistics and equity line of every value, so a slider can move without waiting.
    `years` in the payload counts only the last of them, the way Build's preview does: earlier prices warm the look-backs up."""
    base, settings, sid, _ = parse(payload)
    known = base.parameter_definitions()
    if parameter not in known:
        raise ValueError(f"The strategy has no parameter {parameter}")
    now = float(known[parameter].value)
    values = sorted({float(v) for v in values if math.isfinite(v)} | {now})
    if len(values) > AHEAD:
        values = sorted({values[i] for i in np.linspace(0, len(values) - 1, AHEAD - 1).astype(int)} | {now})
    prep = optimise._prepared(settings)
    dates = prep.panel.dates
    lo = max(0, int(dates.searchsorted(dates[-1] - pd.DateOffset(days=int(365 * float(payload["years"])))))) if payload.get("years") else 0
    frame, ends = goals.Frame(dates, lo, len(dates), prep.benchmark), optimise._month_ends(dates)
    key = (base.hash(), settings.hash(), data.data_version(), engine.ENGINE_VERSION)
    held = {k: float(p.value) for k, p in known.items()}
    at = np.unique(np.linspace(lo, len(dates) - 1, POINTS).astype(int))

    def one(v: float) -> dict:
        c = optimise._cell(base, prep, settings, key, {**held, parameter: v}, frame, ends)
        return {"cell": c, "row": {"value": v, **{k: c["m"][k] for k in goals.BASIC}, "v": [round(float(x), 4) for x in c["equity"][at] / c["equity"][lo]]}}

    with ThreadPoolExecutor(optimise._workers(base)) as pool:
        got = list(pool.map(one, values))
    if sid:  # looking at a value is a try, whatever the button was called
        for v, g in zip(values, got, strict=True):
            store.record_trial(sid, hashlib.sha256(f"{base.hash()}:{settings.hash()}:{parameter}={v:g}".encode()).hexdigest()[:16], "human", "curve", g["cell"]["m"]["sharpe"], g["cell"]["returns"])
    return {"parameter": parameter, "now": now, "dates": [str(dates[i].date()) for i in at], "rows": [g["row"] for g in got], "statistics": {k: [goals.CATALOG[k][0], goals.CATALOG[k][2], goals.CATALOG[k][3]] for k in goals.BASIC}}


# --- out: Excel, Parquet, JSON (O-156) ----------------------------------------------------------------------------


def setup_of(stored: dict, data_version: str | None) -> dict[str, Any]:
    m = stored["meta"]
    return {"strategy": (m.get("strategy") or {}).get("name"), "version": (m.get("strategy") or {}).get("version"), "goal": m.get("objective_label"), "method": m.get("method_label") or m.get("method"), "tried": m.get("cells"), "period": m.get("period"), "unseen_from": m.get("unseen_from"),
            "ranges": m.get("ranges"), "chosen": (m.get("plateau") or {}).get("centre"), "luck_alone": m.get("hurdle"), "data_version": data_version, "run_hash": m.get("run_hash"), "result_hash": m.get("result_hash"), "settings": m.get("settings"), "payload": {k: v for k, v in ((m.get("run") or {}).get("payload") or {}).items() if k != "_actor"}, "rules": m.get("spec")}


def export(stored: dict, kind: str, data_version: str | None) -> tuple[bytes, str]:
    """(file, media type). The setup and data version travel inside every format."""
    setup, cells = setup_of(stored, data_version), stored["tables"]["cells"]
    m = stored["meta"]
    first = [*m["parameters"], "score"]
    cols = [*first, *(k for k in dict.fromkeys(k for c in cells for k in c) if k not in first)]
    curves = {str(c["trial"]): c["v"] for c in stored["charts"].get("curves") or []}
    if kind == "json":
        return json.dumps({"setup": setup, "settings": cells, "equity": {"dates": m.get("curve_dates") or [], "by_trial": curves}}).encode(), "application/json"
    frame = pd.DataFrame(cells, columns=cols)
    if kind == "parquet":
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pa.Table.from_pandas(frame, preserve_index=False)
        out = io.BytesIO()
        pq.write_table(table.replace_schema_metadata({**(table.schema.metadata or {}), b"setup": json.dumps(setup).encode()}), out)
        return out.getvalue(), "application/vnd.apache.parquet"
    if kind != "xlsx":
        raise ValueError("Formats are xlsx, parquet and json")
    import xlsxwriter

    out = io.BytesIO()
    with xlsxwriter.Workbook(out, {"in_memory": True, "nan_inf_to_errors": True, "strings_to_formulas": False}) as book:
        bold, label = book.add_format({"bold": True}), {k: v[0] for k, v in (m.get("statistics") or {}).items()}
        units = {"pct": book.add_format({"num_format": "0.0%"}), "num": book.add_format({"num_format": "0.00"}), "int": book.add_format({"num_format": "0"})}
        sheet = book.add_worksheet("Settings")
        for j, c in enumerate(cols):
            sheet.write_string(0, j, m["objective_label"] if c == "score" else label.get(c, c.replace("_", " ").capitalize() if c not in m["parameters"] else c), bold)
            sheet.set_column(j, j, 13, units.get((m.get("statistics") or {}).get(c, [None, ""])[1]))
        for i, row in enumerate(cells, 1):
            for j, c in enumerate(cols):
                if row.get(c) is not None:
                    sheet.write(i, j, row[c])
        sheet.freeze_panes(1, len(m["parameters"]))
        sheet.autofilter(0, 0, len(cells), len(cols) - 1)
        about = book.add_worksheet("Setup")
        about.set_column(0, 0, 18)
        about.set_column(1, 1, 90)
        for i, (k, v) in enumerate(setup.items()):
            about.write_string(i, 0, k.replace("_", " ").capitalize(), bold)
            about.write_string(i, 1, v if isinstance(v, str) else json.dumps(v)[:32_000])
        if curves:
            lines, best = book.add_worksheet("Equity"), list(curves.items())[:200]
            lines.write_row(0, 0, ["Date", *(f"Trial {t}" for t, _ in best)], bold)
            lines.write_column(1, 0, m["curve_dates"])
            for j, (_, v) in enumerate(best, 1):
                lines.write_column(1, j, v)
    return out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# --- in: results files from other programs (O-158) ---------------------------------------------------------------------

MOST_ROWS, MOST_BYTES = 20_000, 30_000_000
# our key: (label, unit, more is better, headers it goes by, as a fall). Headers are compared as lower-case letters, digits and %.
COLUMNS: dict[str, tuple[str, str, bool, tuple[str, ...]]] = {
    "sharpe": ("Sharpe", "num", True, ("sharpe", "sharperatio")), "sortino": ("Sortino", "num", True, ("sortino", "sortinoratio")), "profit_factor": ("Profit factor", "num", True, ("profitfactor", "pf")),
    "recovery": ("Return over worst fall", "num", True, ("recoveryfactor",)), "total_return": ("Total return", "pct", True, ("netprofit%", "totalreturn", "totalreturn%", "return%", "profit%", "netprofitpercent", "roi%", "return")),
    "cagr": ("CAGR", "pct", True, ("cagr", "cagr%", "annualreturn%")), "max_drawdown": ("Max drawdown", "pct", True, ("equitydd%", "maxdrawdown%", "drawdown%", "maxdd%", "maxequitydrawdown%", "balancedd%")),
    "win_rate": ("Win rate", "pct", True, ("winrate", "winrate%", "percentprofitable", "%profitable", "profitable%", "profittrades%")),
    "trades": ("Trades", "int", True, ("trades", "totaltrades", "totaloftrades", "totalclosedtrades", "closedtrades", "ofthetrades")),
    "net_profit": ("Net profit", "num", True, ("profit", "netprofit", "totalnetprofit", "netprofitusd")), "money_fall": ("Worst fall in money", "num", True, ("maxdrawdown", "drawdown", "equitydd", "maxdrawdownusd")),
    "average_trade": ("Average trade", "num", True, ("expectedpayoff", "avgtrade", "averagetrade", "avgtradeusd")), "unseen_result": ("Unseen result", "num", True, ("forwardresult",)),
}
SCORES = ("result", "backresult", "value", "values0", "performance", "objective", "fitness", "score")
SKIP = re.compile(r"^(pass|number|trial|trialid|id|rank|state|symbol|instrument|period|custom|unnamed.*|datetime.*|duration|systemattrs.*|userattrs.*|intermediate.*|)$")
_key = lambda h: re.sub(r"[^a-z0-9%]", "", str(h).lower())


def _number(text: Any, comma: bool = False) -> float | None:
    """1,234.5 / 12.3% / $1.2 / true; None when it is not a number."""
    s = str(text).strip().replace("\u2212", "-").replace("\u00a0", "")
    if s.lower() in ("true", "false"):
        return float(s.lower() == "true")
    if re.fullmatch(r"\(.*\)", s):  # accountants' minus
        s = "-" + s[1:-1]
    share = s.endswith("%")
    s = re.sub(r"[%$€£\s]|USD|EUR", "", s)
    s = s.replace(".", "").replace(",", ".") if comma else s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return (v / 100 if share else v) if math.isfinite(v) else None


def read_table(raw: bytes) -> tuple[list[str], list[list[str]], bool]:
    """Headers and rows of a CSV file or a MetaTrader workbook, and whether it writes decimals with a comma."""
    if len(raw) > MOST_BYTES:
        raise ValueError("The file is larger than 30 MB")
    text = next(t for t in (_decode(raw, e) for e in ("utf-8-sig", "utf-16", "latin-1")) if t is not None).strip()
    if not text:
        raise ValueError("The file is empty")
    if text.startswith("<"):
        if re.search(r"<!(DOCTYPE|ENTITY)", text, re.IGNORECASE):
            raise ValueError("The file declares entities, which are not read")
        try:
            tree = ET.fromstring(text.encode())
        except ET.ParseError as exc:
            raise ValueError(f"The XML is broken: {exc}") from exc
        rows = [["".join(d.itertext()) for d in r.iter() if d.tag.endswith("}Data") or d.tag == "Data"] for r in tree.iter() if r.tag.endswith("}Row") or r.tag == "Row"]
        rows = [r for r in rows if len(r) > 1]
        comma = False
    else:
        first = text.splitlines()[0]
        mark = max(";\t,", key=first.count)
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=mark) if any(c.strip() for c in r)]
        comma = mark == ";" and any(re.fullmatch(r"-?\d+,\d+%?", c.strip()) for r in rows[1:20] for c in r)
    if len(rows) < 2:
        raise ValueError("The file has no rows of results")
    if len(rows) > MOST_ROWS + 1:
        raise ValueError(f"The file has over {MOST_ROWS:,} rows")
    return [h.strip() for h in rows[0]], rows[1:], comma


def _decode(raw: bytes, encoding: str) -> str | None:
    if encoding == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return None
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError:
        return None


def bring_in(raw: bytes, name: str, strategy: dict | None = None, less_is_better: bool = False, own: frozenset[str] = frozenset()) -> dict:
    """A results file from TradingView, MetaTrader 5, NinjaTrader or Optuna as a sweep the page can read. It has no equity lines, so what needs them says so."""
    heads, rows, comma = read_table(raw)
    keys = [_key(h) for h in heads]
    kind = "Optuna" if any(h.startswith("params_") for h in heads) else "MetaTrader 5" if "expectedpayoff" in keys or "equitydd%" in keys else "NinjaTrader" if "parameters" in keys else "TradingView" if any("netprofit" in k for k in keys) else "a file"
    column = lambda i: [r[i] if i < len(r) else "" for r in rows]
    cells: list[dict] = [{"trial": i + 1, "excluded": None} for i in range(len(rows))]
    stats, params, ignored, score, score_label = {}, [], [], None, ""
    for i, (h, k) in enumerate(zip(heads, keys, strict=True)):
        known = next((key for key, spec in COLUMNS.items() if k in spec[3] and key not in stats), None)
        if k == "parameters":  # NinjaTrader: "10 (Fast) 25 (Slow)"
            for c, text in zip(cells, column(i), strict=True):
                for v, n in re.findall(r"(-?[\d.,]+|true|false)\s*\(([^)]+)\)", text, re.IGNORECASE):
                    c[_name(n)] = _number(v, comma)
            params += [n for n in dict.fromkeys(n for c in cells for n in c if n not in ("trial", "excluded")) if n not in params]
            continue
        if k == "state":
            for c, s in zip(cells, column(i), strict=True):
                if s.strip().upper() not in ("COMPLETE", "TRIALSTATE.COMPLETE", ""):
                    c["excluded"] = f"{s.strip().lower()} in {kind}"
            continue
        values = [_number(v, comma) for v in column(i)]
        if h.startswith("params_"):
            known, k = None, "params"
        elif k in SCORES and score is None:
            score, score_label = values, "Result" if k in ("result", "backresult") else "Objective" if k in ("value", "values0") else h
            continue
        elif SKIP.match(k):
            continue
        if known:
            _, unit, _, _ = COLUMNS[known]
            typed = any("%" in str(v) for v in column(i)[:20])
            if unit == "pct" and not typed and ("%" in h or "percent" in k or (known == "win_rate" and max((v for v in values if v is not None), default=0) > 1)):
                values = [None if v is None else v / 100 for v in values]
            if known in ("max_drawdown", "money_fall"):
                values = [None if v is None else -abs(v) for v in values]
            stats[known] = COLUMNS[known][:3]
            for c, v in zip(cells, values, strict=True):
                c[known] = v
        elif all(v is None for v in values):
            ignored.append(h)
        else:
            n = _name(h.removeprefix("params_"))
            params.append(n)
            for c, v in zip(cells, values, strict=True):
                c[n] = v
    varied = [n for n in params if len({c.get(n) for c in cells if c.get(n) is not None}) > 1]
    if not varied:
        raise ValueError("No column of the file looks like a parameter that was changed")
    if score is None:
        lead = next((k for k in ("sharpe", "profit_factor", "total_return", "net_profit") if k in stats), None)
        if lead is None:
            raise ValueError("No column of the file looks like a result, such as Sharpe, profit factor or net profit")
        score, score_label = [c[lead] for c in cells], COLUMNS[lead][0]
    else:
        lead = "result"
    sign = -1 if less_is_better else 1
    for c, v in zip(cells, score, strict=True):
        c["score"] = None if v is None or c["excluded"] else sign * v
        if v is None and not c["excluded"]:
            c["excluded"] = "no result in the file"
    whole = [c for c in cells if all(c.get(n) is not None for n in varied)]
    ranges = {n: _range([c[n] for c in whole]) for n in varied}
    for c in cells:
        for k in ("sharpe", "cagr", "max_drawdown", "profit_factor", "total_return", "win_rate", "trades"):
            c.setdefault(k, None)
    plat = optimise.plateau(whole, varied, ranges)
    for c in whole:
        c["robust"] = None if c["score"] is None or c.get("neighbourhood") is None else bool(c["score"] > 0 and c["neighbourhood"] >= 0.7 * c["score"])
    ranked = sorted(whole, key=lambda c: -(c["score"] if c["score"] is not None else -1e18))
    stab = optimise.stability(whole, varied, ranges, plat.get("centre") or {})
    label = f"{score_label}, less is better" if less_is_better else score_label
    warnings = optimise._warnings(plat, ranges, whole, 0.0)
    if ignored:
        warnings.append({"level": "low", "warning": f"Not read: {', '.join(ignored[:6])}", "detail": "These columns hold words, not numbers."})
    digest_ = hashlib.sha256(raw).hexdigest()[:16]
    best = f"{label} {plat['best_score']:.2f}" if plat.get("best_score") is not None else plat.get("reason", "")
    return {"feature_id": FEATURE, "status": "ok", "summary_cards": [{"label": "Cells", "value": len(whole)}],
            "charts": {"heatmap": [{"x": c[varied[0]], "y": c[varied[1]] if len(varied) > 1 else 0.0, "value": c["score"], "neighbourhood": c.get("neighbourhood")} for c in whole], "spread": [], "walk": [], "by_year": [], "curves": []},
            "tables": {"cells": ranked, "top_sets": ranked[:20], "stability": [{"score": v} for v in (stab or {}).get("scores", [])], "importance": optimise.importance(whole, varied), "pareto": optimise.pareto(whole), "warnings": warnings, "forward_windows": []},
            "meta": {"headline": f"{len(whole)} settings from {kind}: best {best}", "plateau": plat, "parameters": varied, "ranges": {k: list(v) for k, v in ranges.items()}, "objective": lead, "objective_label": label, "method": "file", "method_label": kind, "cells": len(whole),
                     "stability": {k: v for k, v in (stab or {}).items() if k != "scores"} or None, "spread_labels": [], "choice": {"status": "skipped", "reason": "a results file has no equity lines"}, "pasts": None, "curve_dates": [], "trial_cost": {"raw": len(whole), "effective": None}, "excluded": {}, "removed": {},
                     "limits": [], "statistics": {k: list(v) for k, v in stats.items()}, "together": optimise.interactions(whole, varied), "stopped_early": None, "cached": 0, "seconds": 0, "cores": 0, "hurdle": None, "unseen_from": None, "forward": {"status": "skipped", "reason": "a results file has no equity lines"}, "dropped": 0,
                     "total_return": ranked[0]["total_return"], "metrics": {"sharpe": ranked[0]["sharpe"], "trades": ranked[0]["trades"] or 0}, "run_hash": digest_, "result_hash": digest_, "source": {"program": kind, "file": name[:120], "matches": set(varied) <= own}, "verdict_chip": "not validated",
                     "strategy": strategy or {"id": None, "version": None, "name": Path(name).stem[:80]}}}


def _name(text: str) -> str:
    n = re.sub(r"\W+", "_", text.strip()).strip("_").lower() or "parameter"
    return f"p_{n}" if n[0].isdigit() or n in ("trial", "score", "excluded", *COLUMNS) else n


def _range(values: list[float]) -> tuple[float, float, float | None]:
    """Lowest, highest and the step, when the values stand on one."""
    v = sorted(set(values))
    step = min(b - a for a, b in itertools.pairwise(v)) if len(v) > 1 else None
    even = step and all(abs((x - v[0]) / step - round((x - v[0]) / step)) < 1e-6 for x in v)
    return v[0], v[-1] if v[-1] > v[0] else v[0] + 1, float(f"{step:.10g}") if even else None
