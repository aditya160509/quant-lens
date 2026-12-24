"""st03 Validate."""

from __future__ import annotations

from typing import Any

from ..core import backtest, fields, validate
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
OUTPUTS = [{"key": k, "source": src, "render": "lineChart" if src == "charts" else "table", "label": label, "fields": fields.of(k), **({"primary": True} if k == "tiles" else {})} for src, keys in {
    "tables": {"tiles": "Tests", "verdict": "Verdict", "mcpt": "Shuffled prices", "search": "Shuffled prices, whole search", "vs_random": "Random entries", "lottery": "Best Sharpe by luck", "luck": "Luck measures", "windows": "Walk-forward windows", "wf_matrix": "Walk-forward matrix",
               "splits": "Random out-of-sample", "folds": "Each fifth held back", "cpcv": "Cross-validation Sharpes", "pbo_pairs": "Winner before and after", "power": "Statistical power", "concentration": "Concentration", "skill_years": "Skill by year", "noise_runs": "Altered prices, each run",
               "redrawn_runs": "Redrawn history, each run", "parameters": "Every combination", "nudge": "Parameters nudged", "sensitivity": "One parameter at a time", "pair": "Two parameters together", "cost_sweep": "Costs", "execution": "Fills", "exits": "Exits moved", "stops": "Stops moved", "fewer_wins": "Fewer wins",
               "mc_trades": "Trades reordered", "mc_runs": "Trades reordered, each run", "regimes": "Market regimes", "years": "Years", "unseen": "Halves of the names", "related": "Next names by size", "other_markets": "Your markets", "shocks": "Shocks", "shifted": "Later starts", "breaking": "Breaking points",
               "data": "Data quality", "sanity": "Look-ahead", "alarm": "Expected range", "peers": "Saved strategies", "invariants": "Broken invariants"},
    "charts": {"edge": "Skill and market", "walk_forward": "Walk-forward", "cpcv_paths": "Cross-validation paths", "power_years": "Power by years of history", "noise": "Altered price history", "redrawn": "Redrawn price history", "shock_lines": "Account around each shock", "expected": "Expected live performance", "holdout": "Hold-out"}}.items() for k, label in keys.items()]
# Worked out on the page, card by card; listed so their columns read the same as the rest.
OUTPUTS += [{"key": k, "source": "tables", "render": "table", "label": label, "fields": fields.of(k), "on_page": True} for k, label in {
    "accuracy": "Grade accuracy", "money": "Size and the chance of the fall", "money_paths": "Paths at that size", "money_years": "Falls by year", "shock": "Around the shock", "shock_dates": "Each date tried", "challenge": "Challenge by size", "challenge_ends": "How tries end",
    "challenge_paths": "Every try", "markets": "Other markets", "market_names": "Each name alone", "versus": "Against each strategy", "versus_lines": "All strategies", "rounds": "Candidates", "rounds_left": "Left after each round", "set": "Combined portfolio", "set_members": "Members",
    "set_together": "Members move together", "set_tests": "Tests of the set", "many": "Other strategies", "validations": "Validations", "trade_list": "Trade list", "trade_list_tests": "Tests of the list"}.items()]


def run(payload: dict[str, Any] | None = None, progress=None) -> dict[str, Any]:
    payload = payload or {}
    spec, settings, sid, version = parse(payload)
    out = validate.run_validate(spec, settings, sid, version, str(payload.get("profile") or "quick"), payload.get("weights"), bool(payload.get("show_holdout")),
                                str(payload.get("_actor") or "human"), progress,
                                bool(payload.get("anchored")), int(payload.get("purge", 5) or 0), payload.get("reopt", True) is not False, float(payload.get("volume_cap", 0.01) or 0), int(payload.get("sims") or 1000))
    out["meta"]["strategy"] = {"id": sid, "version": version, "name": spec.name, "hypothesis": spec.hypothesis, "regime_claim": spec.regime_claim, "notes": spec.notes}
    return backtest._clean(out)
