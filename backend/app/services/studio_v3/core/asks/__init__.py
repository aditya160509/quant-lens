"""Questions asked of a finished backtest, one at a time, each with its own settings. A card on the page asks one; so does an agent. Every answer trades or reads the run's own
strategy, names, dates and costs, never opens the hold-out, and gives rows that can be drawn, exported and used in Python like any other output."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from ..backtest import Refusal
from ..options import Answer, Opt
from ..spec import Settings, Strategy
from ..tryout import tested
from . import draws, money, skill, when, why

ASKS: dict[str, tuple[tuple[Opt, ...], Callable[..., Answer]]] = {**why.ASKS, **money.ASKS, **when.ASKS, **skill.ASKS, **draws.ASKS}


# what each question gives back, by output
HOLDS: dict[str, tuple[str, ...]] = {
    "rules": ("rule_value",), "entry_value": ("entry_groups", "entry_points", "entry_range"), "separators": ("separators",), "skipped": ("skipped_groups", "skipped", "random_picks"), "between": ("made_by", "made_line"), "day": ("book_day", "fills_day", "reads_day"),
    "inside": ("trade_path", "edge_ratio"), "exit_map": ("exit_map",), "timing": ("timing",), "sizes": ("account_sizes",), "orders": ("order_sizes",), "fills": ("fill_prices", "fill_lines"), "sizing": ("sizing", "sizing_lines"), "overlay": ("overlay", "overlay_levels"),
    "cashflow": ("cashflow", "withdrawals"), "after_tax": ("after_tax", "tax_years"), "rebalance": ("rebalance_days", "rebalance_lines"), "periods": ("stretches", "stretch_lines"), "when": ("when_true", "when_line"), "calendar": ("calendar_days",), "ranges": ("stat_ranges",),
    "decisions": ("decision_skill",), "after_exit": ("after_exit", "after_lines"), "life": ("trade_life", "life_years"), "bets": ("bet_sizes",), "capture": ("capture",), "sides": ("random_sides",), "two_values": ("two_values",), "claim": ("claim_path", "claim_events"),
    "copies": ("copy_band", "copy_ranges", "copies"), "fork": ("fork_line", "fork_trades"), "choices": ("day_choices",), "doubtful": ("doubtful_trades", "doubtful_days", "doubtful_line"), "before_after": ("before_after", "split_line"), "limits": ("limit_use", "limit_breaches", "limit_line"),
    "room": ("room_years",), "short_costs": ("short_names", "short_line"), "blend": ("blend_line", "blend_settings")}
LABELS = {"rule_value": "What each rule adds", "entry_groups": "Trades by a value at entry", "entry_points": "Value at entry, each trade", "entry_range": "Account within the range", "separators": "What separates winners", "skipped_groups": "Signals taken and left behind", "skipped": "Signals left behind", "random_picks": "Random picks", "made_by": "Profit between two dates",
          "made_line": "Between two dates", "book_day": "Book on one day", "fills_day": "Fills on one day", "reads_day": "Rules on one day", "trade_path": "Inside the average trade", "edge_ratio": "Edge ratio", "exit_map": "Stops against targets", "timing": "Trade timing", "account_sizes": "Results by account size", "order_sizes": "Orders against volume",
          "fill_prices": "Other fills", "fill_lines": "Other fills, account", "sizing": "Other ways to size", "sizing_lines": "Other ways to size, account", "overlay": "At another size", "overlay_levels": "More or less of it", "cashflow": "Money in and out", "withdrawals": "Yearly spending it could pay", "after_tax": "After fees and tax", "tax_years": "Tax by year",
          "rebalance_days": "Rebalance day", "rebalance_lines": "Rebalance day, account", "stretches": "Named periods", "stretch_lines": "Named periods, day by day", "when_true": "While a condition holds", "when_line": "Condition over time", "calendar_days": "Calendar effects", "stat_ranges": "Range of each statistic",
          "decision_skill": "Skill by decision", "after_exit": "After the exit", "after_lines": "After the exit, day by day", "trade_life": "Life of a trade", "life_years": "Ended at the peak, by year", "bet_sizes": "Trades by size", "capture": "From signal to profit", "random_sides": "Sides dealt at random", "two_values": "Two values at entry", "claim_path": "After a condition", "claim_events": "Days a condition held",
          "copy_band": "Copies of the run", "copy_ranges": "Range of the copies", "copies": "Each copy", "fork_line": "Without one trade", "fork_trades": "Trades changed by leaving one out", "day_choices": "Choices on one day", "doubtful_trades": "Trades on doubtful prices", "doubtful_days": "Doubtful prices", "doubtful_line": "Without doubtful trades", "before_after": "Before and after a date", "split_line": "Account before and after",
          "limit_use": "Use of each limit", "limit_breaches": "Limits broken", "limit_line": "Limits through the run", "room_years": "Room by year", "short_names": "Cost of being short", "short_line": "Shorts charged by name", "blend_line": "Settings around it, together", "blend_settings": "Settings around it"}
OUTPUTS = list(LABELS)


def read(key: str, given: dict | None) -> dict[str, Any]:
    return {o.key: o.read((given or {}).get(o.key), {}) for o in ASKS[key][0]}


def described() -> dict[str, list[dict]]:
    return {k: [o.shown({}) for o in opts] for k, (opts, _) in ASKS.items()}


TRADES = frozenset({"rules", "skipped", "sizes", "fills", "sizing", "rebalance", "capture", "claim", "copies", "fork", "choices", "short_costs", "blend"})  # questions that trade the rule again


CLOSED = frozenset({"entry_value", "separators", "skipped", "inside", "exit_map", "timing", "fills", "decisions", "after_exit", "life", "bets", "capture", "sides", "two_values", "before_after"})  # questions about trades that have ended


def ask(result: dict, key: str, given: dict | None) -> dict[str, Any]:
    """The answer to one question about a stored run."""
    began, o = time.perf_counter(), read(key, given)
    m = result["meta"]
    if m.get("imported"):
        from .. import bring

        if key in TRADES:
            raise Refusal("This record came from a file, so there is no rule to trade again.", ["build the strategy in Studio to ask this"])
        case = bring.case(m["run"]["payload"])
    else:
        case = tested(Strategy(**m["spec"]), Settings(**m["settings"]), (m.get("strategy") or {}).get("id"))
    if key in CLOSED and not len(case.closed):
        raise Refusal("No trade has closed.", ["an imported line of returns holds no trades"])
    a = ASKS[key][1](case, o, result)
    return {"tables": a.tables, "charts": a.charts, "detail": a.detail, "options": o, "took": round(time.perf_counter() - began, 2)}
