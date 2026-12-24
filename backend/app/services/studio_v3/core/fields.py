"""What the columns of a validation's outputs mean: the name to print, how to write the number, and the part it plays in a chart. The page, the exports and agents all read this,
so a column is called and formatted the same everywhere."""

from __future__ import annotations

# unit: ratio, pct, money, count, days, p, times, year, date, text, bool. part: x, value, low, high, group, was (the result it is compared with).
COMMON: dict[str, tuple[str, str, str]] = {
    "date": ("Date", "date", "x"), "day": ("Days live", "days", "x"), "year": ("Year", "year", "x"), "run": ("Run", "count", "x"), "path": ("Path", "count", "x"), "split": ("Split", "count", "x"),
    "sharpe": ("Sharpe", "ratio", "value"), "skill": ("Skill Sharpe", "ratio", "value"), "total_return": ("Return", "pct", "value"), "return": ("Return", "pct", "value"), "max_drawdown": ("Worst fall", "pct", "value"),
    "trades": ("Trades", "count", "value"), "names": ("Names", "count", "value"), "days": ("Days", "days", "value"), "runs": ("Runs", "count", "value"), "low": ("Low", "ratio", "low"), "high": ("High", "ratio", "high"), "middle": ("Middle", "ratio", "value"),
    "p": ("p value", "p", "value"), "p_so_far": ("p value so far", "p", "value"), "unseen": ("Unseen", "ratio", "value"), "seen": ("Rest", "ratio", "value"), "result": ("Result", "ratio", "value"), "value": ("Result", "ratio", "value"),
    "average_trade": ("Average trade", "pct", "value"), "worst_fall": ("Worst fall", "pct", "value"), "win_rate": ("Trades won", "pct", "x"), "median": ("Middle return", "pct", "value"), "p5": ("Near worst", "pct", "low"), "p95": ("Near best", "pct", "high"),
    "weight": ("Weight", "pct", "value"), "grade": ("Grade", "text", "group"), "name": ("Name", "text", "group"), "chance": ("Chance", "pct", "value"), "size": ("Size", "times", "x"), "share": ("Share", "pct", "value"), "reason": ("Reason", "text", "group"),
    "break_even": ("Break even", "times", "value"), "multiple": ("Times the costs", "times", "x"), "status": ("Result", "text", "group"), "wfe": ("Skill kept", "pct", "value"), "pass": ("Passes", "bool", "group"), "ok": ("Holds", "bool", "group")}
_PATHS = {"original": ("As tested", "times", "value"), "p50": ("Middle", "times", "value"), "p5": ("Low", "times", "low"), "p95": ("High", "times", "high"), "p25": ("Lower quarter", "times", "low"), "p75": ("Upper quarter", "times", "high"),
          "low_gap": ("Low, against the test", "pct", "low"), "middle_gap": ("Middle, against the test", "pct", "value"), "high_gap": ("High, against the test", "pct", "high")}
OWN: dict[str, dict[str, tuple[str, str, str]]] = {
    "tiles": {"name": ("Test", "text", "group"), "question": ("Question", "text", "group"), "value": ("Value", "ratio", "value"), "good": ("Pass bar", "ratio", "was"), "warn": ("Close bar", "ratio", "was"), "threshold": ("Needs", "text", "group"), "finding": ("Finding", "text", "group"), "weight": ("Vote", "ratio", "value")},
    "edge": {"strategy": ("Strategy", "times", "value"), "market": ("Market, same size", "times", "value"), "skill": ("Skill", "times", "value")},
    "mcpt": {"sharpe": ("Skill Sharpe, shuffled", "ratio", "value")}, "search": {"sharpe": ("Best skill Sharpe, shuffled", "ratio", "value")}, "lottery": {"sharpe": ("Best Sharpe by luck", "ratio", "value")},
    "walk_forward": {"oos": ("Strategy", "times", "value"), "skill": ("Skill", "times", "value")}, "windows": {"window": ("Window", "count", "x"), "is_sharpe": ("Before", "ratio", "was"), "oos_sharpe": ("After", "ratio", "value")},
    "wf_matrix": {"windows": ("Windows", "count", "group"), "in_sample_x": ("Earlier part", "times", "x"), "oos_sharpe": ("After", "ratio", "value")}, "folds": {"fold": ("Fifth held back", "count", "x")},
    "cpcv_paths": {"low": ("Low", "times", "low"), "middle": ("Middle", "times", "value"), "high": ("High", "times", "high")}, "pbo_pairs": {"is_sharpe": ("Winner, in the test part", "ratio", "x"), "oos_sharpe": ("Same setting, unseen", "ratio", "value"), "share_beaten": ("Settings it beat, unseen", "pct", "value"), "logit": ("Logit", "ratio", "value")},
    "power": {"true_sharpe": ("True Sharpe", "ratio", "x"), "detected": ("Chance to see it", "pct", "value"), "years_needed": ("Years needed", "count", "value")}, "power_years": {"years": ("Years of history", "count", "x"), "detected": ("Chance to see it", "pct", "value")},
    "concentration": {"without": ("Without", "text", "group"), "left": ("Left", "ratio", "value"), "of": ("Of", "ratio", "was"), "kept": ("Kept", "pct", "value"), "kind": ("Kind", "text", "group"), "unit": ("Unit", "text", "group")}, "skill_years": {"skill": ("Skill", "pct", "value")},
    "noise": _PATHS, "redrawn": _PATHS, "redrawn_runs": {"value": ("Return", "pct", "value")},
    "sensitivity": {"parameter": ("Setting", "text", "group"), "move": ("Moved", "pct", "x"), "value": ("Value", "ratio", "x")}, "pair": {"x_move": ("Across, moved", "pct", "x"), "y_move": ("Up, moved", "pct", "x")},
    "execution": {"case": ("Case", "text", "group")}, "mc_runs": {"method": ("Trades", "text", "group")}, "mc_trades": {"method": ("Trades", "text", "group"), "confidence": ("Sure to, percent", "count", "x"), "final_return": ("Return", "pct", "value")},
    "regimes": {"regime": ("Market", "text", "group")}, "shocks": {"shock": ("Shock", "text", "group"), "worst": ("Deepest loss", "pct", "value"), "days_back": ("Days to win back", "days", "value"), "during": ("Over the shock", "pct", "value"), "was": ("Same days, as tested", "pct", "was")},
    "shock_lines": {"shock": ("Shock", "text", "group"), "tested": ("As tested", "times", "was"), "shocked": ("With the shock", "times", "value")}, "shifted": {"months_later": ("Months later", "count", "x"), "start": ("Start", "date", "group")},
    "unseen": {"half": ("Half", "text", "group")}, "data": {"check": ("Check", "text", "group"), "worst": ("Worst name", "text", "group"), "size": ("How bad", "ratio", "value")}, "sanity": {"check": ("Prices hidden after", "text", "group")},
    "breaking": {"what": ("Change", "text", "group"), "at": ("Breaks at", "text", "group"), "tested_to": ("Tested to", "text", "group")}, "alarm": {"low": ("Stop below", "pct", "low"), "middle": ("Middle", "pct", "value"), "high": ("Near best", "pct", "high")}, "expected": {"low": ("Stop below", "pct", "low"), "middle": ("Middle", "pct", "value"), "high": ("Near best", "pct", "high")},
    "peers": {"together": ("Moves together", "ratio", "value"), "skill_together": ("Skill together", "ratio", "value")}, "holdout": {"actual": ("Hold-out", "times", "value"), "low": ("Low", "times", "low"), "middle": ("Middle", "times", "value"), "high": ("High", "times", "high")},
    # worked out on the page
    "accuracy": {"kind": ("Tested on", "text", "group"), "edge": ("Planted edge", "text", "group"), "markets": ("Markets", "count", "value"), "good": ("Got A or B", "count", "value"), "rate": ("Got A or B", "pct", "value")},
    "money": {"chance": ("Chance of the fall", "pct", "value")}, "money_paths": _PATHS, "challenge": {"net": ("Money a try", "money", "value"), "pass": ("Pass", "pct", "value"), "payout": ("Get a payout", "pct", "value")}, "challenge_paths": {"attempt": ("Attempt", "text", "group"), "day": ("Day", "days", "x"), "balance": ("Account", "pct", "value"), "outcome": ("Outcome", "text", "group")},
    "shock": {"tested": ("As tested", "times", "was"), "shocked": ("With the shock", "times", "value"), "price_tested": ("Prices, as they were", "times", "was"), "price": ("Prices, with the shock", "times", "value")},
    "money_years": {"years": ("Years", "count", "x"), "size": ("Size", "text", "group"), "fall_10": ("Falls 10%", "pct", "value"), "fall_20": ("Falls 20%", "pct", "value"), "fall_30": ("Falls 30%", "pct", "value"), "fall_50": ("Falls 50%", "pct", "value"), "loss": ("Ends down", "pct", "value")},
    "shock_dates": {"on": ("Date", "date", "x"), "worst": ("Deepest loss", "pct", "value"), "during": ("Over the shock", "pct", "value"), "was": ("Same days, as tested", "pct", "was"), "days_back": ("Days to win back", "days", "value")}, "challenge_ends": {"outcome": ("Outcome", "text", "group")}, "market_names": {"symbol": ("Name", "text", "group")},
    "rounds": {"out": ("Out in", "text", "group"), "round": ("Round reached", "count", "value")}, "rounds_left": {"round": ("Round", "text", "group"), "entered": ("Entered", "count", "was"), "left": ("Left", "count", "value")},
    "set": {"set": ("Together", "times", "value"), "market": ("Market, same size", "times", "value"), "skill": ("Skill", "times", "value")}, "set_members": {"without": ("Set without it", "ratio", "value")}, "set_together": {"when": ("When", "text", "group"), "correlation": ("Correlation", "ratio", "value")},
    "versus": {"result": ("Result", "ratio", "value"), "gap": ("Apart", "ratio", "value"), "better": ("Chance it is better", "pct", "value"), "together": ("Moves together", "ratio", "value"), "years": ("Years ahead", "count", "value")}, "validations": {"at": ("When", "date", "x"), "version": ("Version", "count", "x"), "profile": ("Profile", "text", "group")},
    "trade_list": {"trade": ("Trade", "count", "x"), "equity": ("Account", "money", "value")}}


def of(output: str, columns=None) -> dict[str, dict[str, str]]:
    known = {**COMMON, **OWN.get(output, {})}
    return {c: dict(zip(("label", "unit", "part"), known[c], strict=True)) for c in (columns if columns is not None else known) if c in known}
