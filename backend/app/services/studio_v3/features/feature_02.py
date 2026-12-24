"""st02 Optimise."""

from __future__ import annotations

from typing import Any

from ..core import backtest, choose, goals, optimise, pasts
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
          field("custom", "Formula", "text", "sharpe + cagr / abs(max_drawdown)", "Search", depends_on={"field": "objective", "values": ["custom"]}),
          field("mix", "Mix", "json", {"sharpe": 2, "max_drawdown": 1, "worst_year": 1}, "Search", statistics=goals.CATALOG, **_mix),
          field("limits", "Limits", "text", "", "Search", statistics=goals.CATALOG),
          field("method", "Search", "select", "auto", "Search", options=list(optimise.METHODS), labels=optimise.METHODS),
          field("max_cells", "Settings to try", "number", 200, "Search", min=4, max=5000),
          field("unseen", "Kept unseen", "number", 0.3, "Search", min=0, max=0.6),
          field("tests", "Also test on", "multiselect", [], "Other pasts", options=list(pasts.TESTS), labels={k: v[0] for k, v in pasts.TESTS.items()}),
          field("copies", "Random copies of each", "number", 20, "Other pasts", min=5, max=100),
          field("rule", "Choose by", "select", "plateau", "Advanced", options=list(choose.RULES), labels=choose.RULES),
          field("prefer", "When settings are close, take", "select", "score", "Advanced", options=list(optimise.PREFER), labels={k: v[0] for k, v in optimise.PREFER.items()}),
          field("close", "Close means within", "number", 0.03, "Advanced", min=0, max=0.3),
          field("stress", "Costs during the search, times", "number", 1, "Advanced", min=0, max=5),
          field("half_life", "Half-life for recent years", "number", 3, "Advanced", min=0.5, max=10, unit="years"),
          field("same_dates", "Score every setting on the same dates", "boolean", True, "Advanced"),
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


def run(payload: dict[str, Any] | None = None, progress=None) -> dict[str, Any]:
    payload = payload or {}
    spec, settings, sid, version = parse(payload)
    number = lambda key, default: float(payload[key]) if payload.get(key) not in (None, "") else default
    known = lambda key: payload[key] if isinstance(payload.get(key), dict) else None
    out = optimise.run_optimise(spec, settings, str(payload.get("method") or "auto"), str(payload.get("objective") or "sharpe"), int(number("max_cells", 200)),
                                progress, getattr(progress, "cancelled", lambda: False), custom=str(payload.get("custom") or ""), link=str(payload.get("link") or ""), limit=str(payload.get("limits") or ""),
                                mix={k: float(v) for k, v in (known("mix") or {}).items()}, radius=int(number("radius", 1)), budget_s=number("budget_s", 0), unseen=min(0.6, max(0.0, number("unseen", 0))),
                                patience=int(number("patience", 0)), space=known("space"), rule=str(payload.get("rule") or "plateau"), same_dates=payload.get("same_dates", True) is not False,
                                costs=max(0.0, number("stress", 1)), half_life=number("half_life", 3), prefer=str(payload.get("prefer") or "score"), close=number("close", 0.03),
                                tests=[str(t) for t in payload.get("tests") or []], copies=max(2, min(200, int(number("copies", 20)))))
    out["meta"]["strategy"] = {"id": sid, "version": version, "name": spec.name, "hypothesis": spec.hypothesis, "regime_claim": spec.regime_claim, "notes": spec.notes}
    trials = out.pop("_trials")
    out = backtest._clean(out)
    out["_trials"] = trials
    return out
