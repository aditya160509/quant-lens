"""st02 Optimise."""

from __future__ import annotations

import json
import re
from typing import Any

from ..core import backtest, choose, goals, levers, live, optimise, pasts, search, store
from ..core.spec import Strategy
from . import feature_01
from .inputs import field, parse, shared_inputs

FEATURE_ID = "st02"
FEATURE_NAME = "Optimise"
_shared = shared_inputs()
_split = next(i for i, f in enumerate(_shared) if f["group"] != "Strategy")
_mix = {"depends_on": {"field": "objective", "values": ["mix"]}}
INPUTS = [*_shared[:_split],
          field("space", "Ranges", "json", None, "Strategy"),
          field("link", "Rules between parameters", "text", "", "Strategy"),
          field("objective", "Goal", "select", "sharpe", "Search", options=list(goals.OBJECTIVES), statistics=goals.CATALOG),
          field("custom", "Formula", "text", "sharpe + cagr / abs(max_drawdown)", "Search", statistics=goals.CATALOG, depends_on={"field": "objective", "values": ["custom"]}),
          field("mix", "Mix", "json", {"sharpe": 2, "max_drawdown": 1, "worst_year": 1}, "Search", statistics=goals.CATALOG, **_mix),
          field("limits", "Limits", "text", "", "Search", statistics=goals.CATALOG),
          field("method", "Search", "select", "auto", "Search", options=list(optimise.METHODS), labels=optimise.METHODS),
          field("max_cells", "Settings to try", "number", 200, "Search", min=4, max=100_000),
          field("unseen", "Kept unseen", "number", 0.3, "Search", min=0, max=0.6),
          field("tests", "Also test on", "multiselect", [], "Other pasts", options=list(pasts.TESTS), labels={k: v[0] for k, v in pasts.TESTS.items()}),
          field("copies", "Random copies of each", "number", 20, "Other pasts", min=5, max=100),
          field("low", "Near worst means the lowest", "number", 10, "Other pasts", min=1, max=50, unit="%"),
          field("grade", "Validate the first picks", "number", 0, "Other pasts", min=0, max=5),
          field("then", "Afterwards", "select", "", "Other pasts", options=["", "validate", "paper"], labels={"": "Nothing", "validate": "Validate the pick", "paper": "Validate it, then paper trade"}),
          field("rule", "Choose by", "select", "plateau", "Advanced", options=list(choose.RULES), labels=choose.RULES),
          field("prefer", "When settings are close, take", "select", "score", "Advanced", options=list(optimise.PREFER), labels={k: v[0] for k, v in optimise.PREFER.items()}),
          field("close", "Close means within", "number", 0.03, "Advanced", min=0, max=0.3),
          field("stress", "Costs during the search, times", "number", 1, "Advanced", min=0, max=5),
          field("half_life", "Half-life for recent years", "number", 3, "Advanced", min=0.5, max=10, unit="years"),
          field("same_dates", "Score every setting on the same dates", "boolean", True, "Advanced"),
          field("gap", "Sessions between choosing and trading", "number", 0, "Advanced", min=0, max=60),
          field("held", "Strategies already held", "text", "", "Advanced"),
          field("detrend", "Score without the market's drift", "boolean", False, "Advanced"),
          field("starts", "Separate starts of the search", "number", 1, "Method", min=1, max=5),
          field("population", "Settings per generation", "number", 0, "Method", min=0, max=500),
          field("mutation", "Chance a value mutates", "number", 0, "Method", min=0, max=1),
          field("warmup", "Random tries first", "number", 0, "Method", min=0, max=500),
          field("explore", "Explore against refine", "number", 1, "Method", min=0, max=5),
          field("enough", "Stop when little is left to gain", "boolean", False, "Advanced"),
          field("cores", "Cores at most", "number", 0, "Advanced", min=0, max=16),
          field("patience", "Stop after this many without a better one", "number", 0, "Advanced", min=0, max=5000),
          field("budget_s", "Time budget", "number", 0, "Advanced", min=0, max=3600, unit="s"),
          field("radius", "Neighbourhood", "number", 1, "Advanced", min=1, max=5, unit="steps"),
          *_shared[_split:],
          *[{**f, "group": "Account rules"} for f in feature_01.INPUTS if f["key"].startswith("rule_")]]
OUTPUTS = [
    {"key": "heatmap", "source": "charts", "render": "table", "label": "Map", "primary": True},
    {"key": "top_sets", "source": "tables", "render": "table", "label": "Top sets"},
    {"key": "importance", "source": "tables", "render": "table", "label": "What matters"},
    {"key": "pareto", "source": "tables", "render": "table", "label": "Trade-offs"},
    {"key": "cells", "source": "tables", "render": "table", "label": "All cells"},
    {"key": "spread", "source": "charts", "render": "lineChart", "label": "Spread"},
    {"key": "stability", "source": "tables", "render": "table", "label": "Stability"},
    {"key": "warnings", "source": "tables", "render": "table", "label": "Warnings"},
    {"key": "walk", "source": "charts", "render": "lineChart", "label": "Walk-forward"},
    {"key": "forward_windows", "source": "tables", "render": "table", "label": "Walk-forward windows"},
]


def _chain(payload: dict[str, Any], spec: Strategy, sid: str | None, meta: dict) -> list[dict]:
    """What happened after the search (O-149). Each step needs the one before it, and the first that fails ends it."""
    choice = meta["choice"]
    if choice["status"] != "ok":
        return [{"step": "Search", "ok": False, "note": choice["reason"]}]
    verdict = choice["verdict"]
    out = [{"step": "Search", "ok": verdict["state"] != "lost", "note": verdict["text"]}]
    if out[-1]["ok"]:
        g = meta["grades"][0]
        out.append({"step": "Validate", "ok": g["grade"] in ("A", "B"), "note": f"Grade {g['grade']}. {g['reason']}"})
    if out[-1]["ok"] and payload["then"] == "paper":
        actor = str(payload.get("_actor") or "human")
        if not sid or actor.startswith("agent"):
            out.append({"step": "Paper trade", "ok": False, "note": "needs a saved strategy" if not sid else "needs a person to start it"})
        else:
            pick = levers.written(spec, meta["grades"][0]["setting"])
            try:
                v = store.save_version(sid, pick, actor)["version"]
            except store.VersionLocked as exc:
                out.append({"step": "Paper trade", "ok": False, "note": str(exc)})
            else:
                live.freeze(sid, v, None, actor)
                out.append({"step": "Paper trade", "ok": True, "note": f"Version {v} started"})
    return out


def _known_settings(sid: str | None, spec: Strategy) -> list[dict[str, float]]:
    """The values the strategy had in its last versions, tried first (O-59)."""
    if not sid:
        return []
    saved = store.get(sid)
    names, out = list(spec.values()), []
    for v in range(saved["version"], max(0, saved["version"] - 8), -1):
        try:
            values = Strategy(**store.get(sid, v)["spec"]).values()
        except (KeyError, ValueError):
            continue
        if set(values) == set(names) and values not in out:
            out.append({k: float(x) for k, x in values.items()})
    return out


def _earlier(job_id: Any) -> list[tuple[dict[str, float], float | None]]:
    """The settings of a finished sweep, to carry on from it (O-135)."""
    if not job_id:
        return []
    path = store.DB_PATH.parent / "results" / f"{job_id}.json"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", str(job_id)) or not path.is_file():
        raise ValueError("That sweep is no longer stored")
    result = json.loads(path.read_text())
    names = result["meta"]["parameters"]
    return [({n: float(c[n]) for n in names}, c["score"]) for c in result["tables"]["cells"] if not str(c.get("excluded")).startswith("dropped")]


def _held(ids: Any) -> list[Strategy]:
    return [Strategy(**store.get(i)["spec"]) for i in (ids if isinstance(ids, list) else str(ids or "").replace(",", " ").split())]


def run(payload: dict[str, Any] | None = None, progress=None) -> dict[str, Any]:
    payload = payload or {}
    spec, settings, sid, version = parse(payload)
    number = lambda key, default: float(payload[key]) if payload.get(key) not in (None, "") else default
    known = lambda key: payload[key] if isinstance(payload.get(key), dict) else None
    how = search.How(first=_known_settings(sid, spec), prior=_earlier(payload.get("from_run")), population=int(number("population", 0)), mutation=number("mutation", 0), warmup=int(number("warmup", 0)), explore=number("explore", 1))
    looked = f"unseen:{sid}"
    before = store.kv_get(looked, []) if sid else []
    out = optimise.run_optimise(spec, settings, str(payload.get("method") or "auto"), str(payload.get("objective") or "sharpe"), int(number("max_cells", 200)),
                                progress, getattr(progress, "cancelled", lambda: False), custom=str(payload.get("custom") or ""), link=str(payload.get("link") or ""), limit=str(payload.get("limits") or ""),
                                mix={k: float(v) for k, v in (known("mix") or {}).items()}, radius=int(number("radius", 1)), budget_s=number("budget_s", 0), unseen=min(0.6, max(0.0, number("unseen", 0))),
                                patience=int(number("patience", 0)), space=known("space"), rule=str(payload.get("rule") or "plateau"), same_dates=payload.get("same_dates", True) is not False,
                                costs=max(0.0, number("stress", 1)), half_life=number("half_life", 3), prefer=str(payload.get("prefer") or "score"), close=number("close", 0.03),
                                tests=[str(t) for t in payload.get("tests") or []], copies=max(2, min(200, int(number("copies", 20)))),
                                how=how, starts=int(number("starts", 1)), enough=payload.get("enough") is True, detrend=payload.get("detrend") is True, held=_held(payload.get("held")), gap=int(number("gap", 0)),
                                low=number("low", 10), cores=int(number("cores", 0)), grade=max(int(number("grade", 0)), 1 if payload.get("then") else 0), paused=getattr(progress, "paused", lambda: False), seen_before=len(before))
    if payload.get("then"):
        out["meta"]["chain"] = _chain(payload, spec, sid, out["meta"])
    if sid and out["meta"]["unseen_from"]:
        store.kv_set(looked, [*before, {"from": out["meta"]["unseen_from"], "run": out["meta"]["run_hash"]}][-200:])
    out["meta"]["strategy"] = {"id": sid, "version": version, "name": spec.name, "hypothesis": spec.hypothesis, "regime_claim": spec.regime_claim, "notes": spec.notes}
    trials = out.pop("_trials")
    out = backtest._clean(out)
    out["_trials"] = trials
    return out
