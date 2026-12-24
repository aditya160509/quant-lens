"""Shared run inputs (PAGES §0.1) as manifest fields, and the flat payload -> (Strategy, Settings) mapping."""

from __future__ import annotations

from typing import Any

from ..core import levers, store
from ..core.spec import Costs, Settings, Strategy


def field(key: str, label: str, type: str, default: Any, group: str, **extra) -> dict:
    return {"key": key, "label": label, "type": type, "default": default, "group": group, **extra}


COST_PROFILES = {
    "US retail": {"commission_bps": 1.0, "slippage_bps": 2.0, "borrow_bps": 50.0},
    "US per share": {"commission_bps": 0.0, "commission_share": 0.005, "commission_min": 1.0, "slippage_bps": 2.0, "borrow_bps": 50.0},
    "Small caps": {"commission_bps": 1.0, "slippage_bps": 10.0, "slippage_range": 0.05, "borrow_bps": 300.0},
    "By order size": {"commission_bps": 0.5, "slippage_bps": 0.0, "spread": 0.5, "impact": 1.0, "borrow_bps": 50.0},
    "Crypto taker": {"commission_bps": 10.0, "slippage_bps": 5.0, "borrow_bps": 0.0},
    "Zero (costs off)": {"commission_bps": 0.0, "slippage_bps": 0.0, "borrow_bps": 0.0, "financing_bps": 0.0},
    "Custom": {},
}
CUSTOM = {"depends_on": {"field": "cost_profile", "values": ["Custom"]}}  # a named profile sets these itself


def shared_inputs() -> list[dict]:
    return [
        field("strategy_id", "Strategy", "text", None, "Strategy"),
        field("version", "Version", "number", None, "Strategy", min=1),
        field("spec", "Draft", "json", None, "Strategy"),
        field("symbols", "Symbols", "ticker_list", None, "Universe"),
        field("top_n", "Top names by liquidity", "number", 100, "Universe", min=1, max=5000),
        field("start", "From", "date", None, "Period"),
        field("end", "To", "date", None, "Period"),
        field("holdout", "Hold-out share", "number", 0.2, "Period", min=0, max=0.5),
        field("fill", "Fill", "select", "next_open", "Fill", options=["next_open", "next_close", "next_average", "same_close"]),
        field("target_first", "Target before stop in one day", "boolean", False, "Fill"),
        field("cost_profile", "Cost profile", "select", "US retail", "Costs", options=list(COST_PROFILES)),
        field("commission_bps", "Commission", "number", 1.0, "Costs", min=0, max=500, unit="bp", **CUSTOM),
        field("commission_share", "Commission per share", "number", 0.0, "Costs", min=0, max=10, unit="$", **CUSTOM),
        field("commission_min", "Minimum commission", "number", 0.0, "Costs", min=0, max=1000, unit="$ an order", **CUSTOM),
        field("slippage_bps", "Slippage", "number", 2.0, "Costs", min=0, max=500, unit="bp", **CUSTOM),
        field("slippage_range", "Slippage, share of the day's range", "number", 0.0, "Costs", min=0, max=1, **CUSTOM),
        field("spread", "Share of the spread paid", "number", 0.0, "Costs", min=0, max=2, **CUSTOM),
        field("impact", "Price impact", "number", 0.0, "Costs", min=0, max=10, unit="× volatility", **CUSTOM),
        field("borrow_bps", "Borrow", "number", 50.0, "Costs", min=0, max=5000, unit="bp a year", **CUSTOM),
        field("financing_bps", "Interest on borrowed cash", "number", 500.0, "Costs", min=0, max=5000, unit="bp a year", **CUSTOM),
        field("volume_cap", "Volume cap", "number", 0.0, "Costs", min=0, max=1),
        field("delist_haircut", "Delisting haircut", "number", 0.0, "Delisting", min=0, max=1),
        field("capital", "Starting capital", "number", 100000, "Capital", min=1),
        field("leverage", "Leverage cap", "number", 1.0, "Capital", min=0.1, max=10),
        field("cash_bps", "Interest on idle cash", "number", 0.0, "Capital", min=0, max=2000, unit="bp a year"),
        field("lot", "Whole lots of", "number", 0, "Capital", min=0, max=100000, unit="shares"),
        field("benchmark_mode", "Compare with", "select", "ticker", "Benchmark", options=["ticker", "equal_weight", "cash", "mix", "strategy"]),
        field("benchmark", "Symbol", "ticker", "SPY", "Benchmark", depends_on={"field": "benchmark_mode", "values": ["ticker"]}),
        field("benchmark_mix", "Mix", "text", "SPY 60, AGG 40", "Benchmark", depends_on={"field": "benchmark_mode", "values": ["mix"]}),
        field("benchmark_strategy", "Strategy to beat", "text", None, "Benchmark", depends_on={"field": "benchmark_mode", "values": ["strategy"]}),
    ]


def parse(payload: dict[str, Any]) -> tuple[Strategy, Settings, str | None, int | None]:
    """(spec, settings, strategy id, version). A posted `spec` (the open draft) wins over the saved version."""
    payload = {k: v for k, v in (payload or {}).items() if v is not None and v != ""}
    sid, version = payload.get("strategy_id"), payload.get("version")
    if payload.get("spec"):
        spec = Strategy(**payload["spec"])
    elif sid:
        saved = store.get(str(sid), int(version) if version else None)
        spec, version = Strategy(**saved["spec"]), saved["version"]
    else:
        raise ValueError("Pick a strategy")
    if isinstance(payload.get("params"), dict):  # one setting of a sweep, run without changing the saved strategy
        spec = levers.written(spec, {k: float(v) for k, v in payload["params"].items()})
    profile = COST_PROFILES.get(str(payload.get("cost_profile") or "Custom"), {})
    cost_keys = ("commission_bps", "slippage_bps", "borrow_bps", "volume_cap", "commission_share", "commission_min", "slippage_range", "financing_bps", "spread", "impact")
    costs = Costs(profile=str(payload.get("cost_profile") or "Custom"), **{**{k: payload[k] for k in cost_keys if k in payload}, **profile})
    symbols = payload.get("symbols") or []
    if isinstance(symbols, str):
        symbols = [s for s in symbols.replace(",", " ").split() if s]
    keys = ("top_n", "start", "end", "holdout", "fill", "delist_haircut", "capital", "leverage", "cash_bps", "lot", "target_first", "benchmark", "benchmark_mode", "benchmark_mix", "seed",
            "rule_target", "rule_daily_loss", "rule_max_dd", "rule_min_days")
    return spec, Settings(symbols=list(symbols), costs=costs, benchmark_strategy=str(payload.get("benchmark_strategy") or ""), **{k: payload[k] for k in keys if k in payload}), sid, int(version) if version else None
