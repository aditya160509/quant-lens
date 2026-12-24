"""st01 Backtest."""

from __future__ import annotations

from typing import Any

from ..core import asks, backtest, fields
from .inputs import field, parse, shared_inputs

FEATURE_ID = "st01"
FEATURE_NAME = "Backtest"
INPUTS = [*shared_inputs(),
          field("rule_target", "Profit target", "number", 0.10, "Rule check", min=0.01, max=10),
          field("rule_daily_loss", "Max daily loss", "number", 0.05, "Rule check", min=0.001, max=1),
          field("rule_max_dd", "Max drawdown", "number", 0.10, "Rule check", min=0.01, max=1),
          field("rule_min_days", "Min trading days", "number", 5, "Rule check", min=0)]
OUTPUTS = [
    {"key": "equity_curve", "source": "charts", "render": "lineChart", "label": "Equity and drawdown", "primary": True},
    {"key": "cost_ladder", "source": "charts", "render": "table", "label": "Cost ladder"},
    {"key": "start_dates", "source": "charts", "render": "table", "label": "Start dates"},
    {"key": "exposure", "source": "charts", "render": "lineChart", "label": "Exposure"},
    {"key": "rolling", "source": "charts", "render": "lineChart", "label": "Stability"},
    {"key": "trades", "source": "tables", "render": "table", "label": "Trades"},
    {"key": "carried_by", "source": "tables", "render": "table", "label": "Carried by"},
    {"key": "crises", "source": "tables", "render": "table", "label": "Crisis periods"},
    {"key": "drawdowns", "source": "tables", "render": "table", "label": "Drawdowns"},
    {"key": "per_name", "source": "tables", "render": "table", "label": "Per-name results"},
    {"key": "my_limits", "source": "tables", "render": "table", "label": "My limits"},
    {"key": "limits", "source": "tables", "render": "table", "label": "Limits"},
    {"key": "statistics", "source": "tables", "render": "table", "label": "Statistics"},
    {"key": "conditions", "source": "tables", "render": "table", "label": "Conditions"},
    {"key": "rule_check", "source": "tables", "render": "table", "label": "Rule check"},
    {"key": "side_equity", "source": "charts", "render": "lineChart", "label": "Long and short"},
    {"key": "event_study", "source": "charts", "render": "lineChart", "label": "Entry event study"},
    {"key": "attribution", "source": "tables", "render": "table", "label": "Profit and cost attribution"},
    {"key": "run_settings", "source": "tables", "render": "table", "label": "Run settings"},
    {"key": "holdings", "source": "tables", "render": "table", "label": "Names held"},
    {"key": "years", "source": "tables", "render": "table", "label": "Each year"},
    {"key": "months", "source": "tables", "render": "table", "label": "Months against the benchmark"},
    {"key": "run_ups", "source": "tables", "render": "table", "label": "Rises"},
    {"key": "orders", "source": "tables", "render": "table", "label": "Orders"},
    {"key": "by_regime", "source": "tables", "render": "table", "label": "By market"},
    {"key": "seasonality", "source": "tables", "render": "table", "label": "Calendar months"},
    {"key": "warnings", "source": "tables", "render": "table", "label": "Reasons to doubt it"},
]
OUTPUTS = [{**o, "fields": fields.of(o["key"])} for o in OUTPUTS]
OUTPUTS += [{"key": k, "source": "tables", "render": "table", "label": label, "fields": fields.of(k), "on_page": True} for k, label in asks.LABELS.items()]  # worked out when a card asks


def run(payload: dict[str, Any] | None = None, progress=None) -> dict[str, Any]:
    if (payload or {}).get("imported"):
        from ..core import bring

        out = bring.run(payload or {})
        out["meta"]["strategy"] = {"id": None, "version": None, "name": out["meta"]["spec"]["name"], "hypothesis": "", "regime_claim": "", "notes": ""}
        return out
    spec, settings, sid, version = parse(payload or {})
    out = backtest.run_backtest(spec, settings, progress)
    out["meta"]["strategy"] = {"id": sid, "version": version, "name": spec.name, "hypothesis": spec.hypothesis, "regime_claim": spec.regime_claim, "notes": spec.notes}
    return out
