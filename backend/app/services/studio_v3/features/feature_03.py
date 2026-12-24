"""st03 Validate."""

from __future__ import annotations

from typing import Any

from ..core import backtest, validate
from .inputs import field, parse, shared_inputs

FEATURE_ID = "st03"
FEATURE_NAME = "Validate"
INPUTS = [*shared_inputs(),
          field("profile", "Profile", "select", "quick", "Validation", options=["quick", "standard", "full"]),
          field("show_holdout", "Open the hold-out", "boolean", False, "Validation"),
          field("anchored", "Walk-forward from the first day", "boolean", False, "Validation"),
          field("purge", "Gap at each cut", "number", 5, "Validation"),
          field("reopt", "Choose again each window", "boolean", True, "Validation"),
          field("volume_cap", "Most of a day's volume", "number", 0.01, "Validation"),
          field("sims", "Simulations", "number", 1000, "Validation", min=1, max=100000),
          field("seed", "Seed", "number", 7, "Validation")]
OUTPUTS = [{"key": k, "source": src, "render": "lineChart" if src == "charts" else "table", "label": label, **({"primary": True} if k == "tiles" else {})} for k, src, label in (
    ("tiles", "tables", "Tests"), ("verdict", "tables", "Verdict"), ("edge", "charts", "Skill and market"), ("vs_random", "charts", "Random entries"), ("mcpt", "tables", "Shuffled prices"), ("search", "tables", "Same search on shuffled prices"),
    ("lottery", "charts", "Luck"), ("luck", "tables", "Luck measures"), ("walk_forward", "charts", "Walk-forward"), ("windows", "tables", "Windows"), ("wf_matrix", "tables", "Walk-forward matrix"), ("splits", "tables", "Random unseen parts"), ("folds", "tables", "Folds"),
    ("cpcv", "tables", "Recombined paths"), ("cpcv_paths", "charts", "Recombined paths, equity"), ("pbo_logits", "charts", "Overfitting"), ("pbo_pairs", "tables", "Winner before and after"),
    ("noise", "charts", "Altered prices"), ("noise_runs", "tables", "Altered prices, runs"), ("redrawn", "charts", "Redrawn history"), ("parameters", "tables", "Nearby settings"), ("nudge", "tables", "Settings nudged"), ("sensitivity", "tables", "One setting at a time"), ("cost_sweep", "tables", "Costs"), ("execution", "tables", "Execution"),
    ("exits", "tables", "Exits moved"), ("mc_trades", "tables", "Trades reordered"), ("regimes", "tables", "Market states"), ("years", "tables", "Years"), ("unseen", "tables", "Halves of the names"), ("related", "tables", "Other names"), ("markets", "tables", "Your markets"), ("shocks", "tables", "Shocks"), ("shifted", "tables", "Later starts"),
    ("breaking", "tables", "What breaks it"), ("concentration", "tables", "What it hangs on"), ("data", "tables", "Price data"), ("sanity", "tables", "Look-ahead"), ("peers", "tables", "Saved strategies"), ("holdout", "charts", "Hold-out"))]


def run(payload: dict[str, Any] | None = None, progress=None) -> dict[str, Any]:
    payload = payload or {}
    spec, settings, sid, version = parse(payload)
    out = validate.run_validate(spec, settings, sid, version, str(payload.get("profile") or "quick"), payload.get("weights"), bool(payload.get("show_holdout")),
                                str(payload.get("_actor") or "human"), progress,
                                bool(payload.get("anchored")), int(payload.get("purge", 5) or 0), payload.get("reopt", True) is not False, float(payload.get("volume_cap", 0.01) or 0), int(payload.get("sims") or 1000))
    out["meta"]["strategy"] = {"id": sid, "version": version, "name": spec.name, "hypothesis": spec.hypothesis, "regime_claim": spec.regime_claim, "notes": spec.notes}
    return backtest._clean(out)
