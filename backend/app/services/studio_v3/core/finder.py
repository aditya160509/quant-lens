"""Rule finder (B-118): try combinations of entries, filters and exits, choose on the first part of the period and judge on the rest.

Nothing here is a recommendation: the more rules are tried, the better the best one looks by luck, so every result is shown against the Sharpe
that luck alone would reach over as many independent tries and against simply holding the names, and every candidate is a trial for the ledger.
"""

from __future__ import annotations

import hashlib
import time

import numpy as np
import pandas as pd

from app.services.research_v2.core.ledger_math import deflated_sharpe_hurdle
from app.services.shared import metrics as M

from . import compile as C
from . import engine
from .backtest import Refusal, prepare, simulate
from .honest import random_search
from .spec import Settings, Strategy
from .store import effective_trials

ENTRIES: dict[str, list[str]] = {
    "Trend": [f"close > sma(close, {n})" for n in (50, 100, 200)] + [f"ema(close, {a}) > ema(close, {b})" for a, b in ((10, 50), (20, 100), (50, 200))],
    "Breakout": [f"close >= highest(close, {n})" for n in (20, 55, 120, 252)] + [f"close > sma(close, {n}) + 2 * std(close, {n})" for n in (20, 50)],
    "Dip": [f"rsi(close, 2) < {n}" for n in (5, 10, 20)] + [f"rsi(close, 14) < {n}" for n in (30, 40)] + [f"close < sma(close, 20) - {k} * std(close, 20)" for k in (1.5, 2, 2.5)],
    "Momentum": [f"roc(close, {n}) > 0" for n in (63, 126, 252)] + [f"rank(roc(close, {n})) > {q}" for n in (126, 252) for q in (0.8, 0.9)],
    "Volume": [f"(close > delay(close, 1)) & (volume > {k} * sma(volume, 20))" for k in (1.5, 2, 3)],
}
FILTERS = ["", "close > sma(close, 200)", "market > sma(market, 200)", "std(returns, 20) < sma(std(returns, 20), 100)"]
EXITS: list[tuple[str, dict]] = [
    ("close < sma(close, 20)", {}), ("close < sma(close, 50)", {}), ("rsi(close, 2) > 70", {}), ("", {"time_stop": 5}), ("", {"time_stop": 20}), ("", {"time_stop": 60}),
    ("", {"trail": 0.1}), ("", {"stop_atr": 3.0, "time_stop": 60}), ("", {"stop": 0.05, "target": 0.1}),
]


def candidates(base: Strategy, n: int, seed: int, families: list[str] | None = None, keep: str | None = None) -> list[dict]:
    """Up to `n` distinct rules, families taking turns so no style crowds the others out. `keep` holds this strategy's own entry or exit still."""
    rng = np.random.default_rng(seed)
    if keep == "entry" and not base.entry_long.strip():
        raise Refusal("There is no entry to keep.", ["write an entry first", "or search entries and exits"])
    entries = {"Yours": [base.entry_long]} if keep == "entry" else {k: v for k, v in ENTRIES.items() if not families or k in families}
    if not entries:
        raise Refusal("No entry family is selected.", [f"choose from {', '.join(ENTRIES)}"])
    exits = [(base.exit_long, base.exits.model_dump())] if keep == "exit" else EXITS
    decks = []
    for family, rules in entries.items():
        deck = [{"family": family, "entry": e if not f else f"({e}) & ({f})", "exit": x, "exits": stops} for e in rules for f in FILTERS for x, stops in exits]
        rng.shuffle(deck)
        decks.append(deck)
    out: list[dict] = []
    while len(out) < n and any(decks):
        for deck in decks:
            if deck and len(out) < n:
                out.append(deck.pop())
    return out


def _sharpe(equity: np.ndarray) -> float | None:
    returns = np.diff(equity) / equity[:-1]
    spread = returns.std(ddof=1) if len(returns) > 2 else 0.0
    return float(returns.mean() / spread * np.sqrt(M.ANN)) if spread > 0 else None


def find(base: Strategy, settings: Settings, n: int = 200, *, split: float = 0.7, families: list[str] | None = None, keep: str | None = None, min_trades: int = 20,
         budget_s: float = 25.0) -> dict:
    tried = candidates(base, n, settings.seed, families, keep)
    started = time.perf_counter()
    prep = prepare(settings)
    dates = prep.panel.dates
    cut = int(len(dates) * split)
    if cut < 252 or len(dates) - cut < 126:
        raise Refusal("The period is too short to hold back unseen data.", ["use at least three years"])
    rows, returns, kept = [], [], []
    for rule in tried:
        if time.perf_counter() - started > budget_s:
            break
        spec = Strategy(entry_long=rule["entry"], exit_long=rule["exit"], exits=rule["exits"], params=base.params, sizing=base.sizing, risk=base.risk)
        r = simulate(spec, prep, settings, sig=C.signals(spec, prep.sig_bars, dates))
        opened = r.trades[:, engine.T_ENTRY_BAR] if len(r.trades) else np.zeros(0)
        seen, unseen = int((opened < cut).sum()), int((opened >= cut).sum())
        returns.append(pd.Series(r.equity, index=dates).resample("ME").last().pct_change().dropna().to_numpy())
        peak = np.maximum.accumulate(r.equity)
        kept.append(r.trades)
        rows.append({**rule, "hash": spec.hash(), "sharpe": _sharpe(r.equity[:cut + 1]), "unseen_sharpe": _sharpe(r.equity[cut:]), "trades": seen, "unseen_trades": unseen,
                     "total_return": float(r.equity[-1] / settings.capital - 1), "max_drawdown": float((r.equity / peak - 1).min())})
    trials = [{"hash": hashlib.sha256(f"find:{row['hash']}:{settings.hash()}".encode()).hexdigest()[:16], "sharpe": row["sharpe"], "returns": ret} for row, ret in zip(rows, returns, strict=True)]
    moves = prep.panel.close[1:] / prep.panel.close[:-1] - 1
    traded = np.isfinite(moves)
    hold = np.cumprod(np.append(1.0, 1 + np.where(traded, moves, 0).sum(1) / np.maximum(traded.sum(1), 1)))  # every name, equal weight, no costs
    held, held_unseen = _sharpe(hold[:cut + 1]), _sharpe(hold[cut:])
    # Long-only rules all follow the market; independent tries are counted on what is left after it.
    market = pd.Series(hold, index=dates).resample("ME").last().pct_change().dropna().to_numpy()
    effective = effective_trials([r - market[-len(r):] for r in returns])
    scored = [row["sharpe"] for row in rows if row["sharpe"] is not None and row["trades"] >= min_trades]
    # The best of this many tries drawn from the same pool, if none of them had any edge over the pool's average.
    luck = float(np.mean(scored) + deflated_sharpe_hurdle(max(2, round(effective)), float(np.var(scored, ddof=1)))) if len(scored) > 2 else None
    top = max((i for i, row in enumerate(rows) if row["trades"] >= min_trades and row["sharpe"] is not None), key=lambda i: rows[i]["sharpe"], default=None)
    blind = None if top is None else random_search(kept[top], prep.panel.close, effective, 0, cut, settings.seed)
    for row in rows:
        row["enough"] = row["trades"] >= min_trades
        row["held_up"] = bool(row["enough"] and luck is not None and row["sharpe"] is not None and row["sharpe"] > max(luck, held or 0) and (row["unseen_sharpe"] or 0) > max(held_unseen or 0, 0))
    rows.sort(key=lambda row: (row["enough"], row["sharpe"] if row["sharpe"] is not None else -np.inf), reverse=True)
    return {"rows": rows, "tried": len(rows), "asked": len(tried), "effective": effective, "luck_sharpe": luck, "random": blind, "hold_sharpe": held, "hold_unseen_sharpe": held_unseen, "split_date": str(dates[cut].date()),
            "period": [str(dates[0].date()), str(dates[-1].date())], "names": len(prep.panel.symbols), "seconds": round(time.perf_counter() - started, 1), "_trials": trials}
