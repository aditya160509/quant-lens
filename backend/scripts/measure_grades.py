"""How often the validation grade is wrong, measured on markets where the answer is known, and how much each test adds to the others.

    .venv/bin/python scripts/measure_grades.py [markets]     # writes app/services/studio_v3/core/grade_measured.json

Real days are put in random order, so no rule can have skill there; or each name is pushed up or down for about 80 days at a time, so a trend rule does. The rates are shown on Validate."""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.studio_v3.core import booktest, edge, templates, verdict
from app.services.studio_v3.core import validate as V
from app.services.studio_v3.core.spec import Exits, Settings, Strategy

OUT = Path(verdict.__file__).with_name("grade_measured.json")
WHY = "Large funds take weeks to trade, so moves carry on"
P = lambda v, a, b, s: {"value": v, "min": a, "max": b, "step": s}
TREND = Strategy(name="Trend", hypothesis=WHY, entry_long="sma(close, fast) > sma(close, slow)", exit_long="sma(close, fast) < sma(close, slow)", params={"fast": P(5, 3, 15, 3), "slow": P(30, 20, 60, 10)})
DIP = Strategy(name="Dip", hypothesis=WHY, entry_long="rsi(close, n) < lo", exit_long="rsi(close, n) > 60", params={"n": P(3, 2, 8, 1), "lo": P(30, 20, 45, 5)})
BREAK = Strategy(name="Breakout", hypothesis=WHY, entry_long="close > delay(highest(high, n), 1)", exit_long="close < delay(lowest(low, m), 1)", params={"n": P(15, 10, 50, 10), "m": P(10, 5, 25, 5)}, exits=Exits(stop=0.08))
SHORT = Strategy(name="Trend, long and short", hypothesis=WHY, entry_long=TREND.entry_long, exit_long=TREND.exit_long, entry_short=TREND.exit_long, exit_short=TREND.entry_long, params=TREND.params)
CODE = Strategy(name="Python", hypothesis=WHY, code=next(t for t in templates.PYTHON_TEMPLATES if t["name"] == "Python trend").get("code") or next(t for t in templates.PYTHON_TEMPLATES if t["name"] == "Python trend")["spec"]["code"])
TEN = Settings(symbols=["SPY", "AAPL", "MSFT", "XOM", "JPM", "KO", "PG", "WMT", "CVX", "MRK"], start="2012-01-01")
MANY = Settings(top_n=60, start="2012-01-01")
KINDS = {"Long only, 10 names": (TEN, (TREND, DIP, BREAK), TREND), "Long only, 60 names": (MANY, (TREND, DIP, BREAK), TREND), "Long and short": (TEN, (SHORT,), SHORT), "Python": (TEN, (CODE,), None), "Several strategies together": (TEN, None, None)}


def world(settings: Settings, seed: int, push: float):
    p, rng = V.prepare(settings), np.random.default_rng(1000 + seed)
    bars = edge.shuffled(p.sig_bars, rng)
    if push:
        flips = rng.random(bars["close"].shape) < 1 / 80
        drift = np.exp(np.cumsum(push * np.where(np.cumsum(flips, 0) % 2, -1, 1), 0))
        bars = bars.like({k: v * drift if k in ("open", "high", "low", "close") else v for k, v in bars.items()})
    return replace(p, sig_bars=bars, panel=V._panel_from(p.panel, bars))


def one(at: tuple[str, int, float]) -> tuple[str, float, str, dict]:
    kind, seed, push = at
    settings, rules, edge_rule = KINDS[kind]
    settings = settings.model_copy(update={"seed": seed})
    w = world(settings, seed, push)
    if rules is None:
        V.prepare, keep = (lambda *_a, **_k: w), V.prepare
        booktest.prepare = V.prepare
        try:
            r = booktest.run([("a", 1, TREND), ("b", 1, DIP), ("c", 1, BREAK)], settings, "equal", profile="check", rules={})
        finally:
            V.prepare = booktest.prepare = keep
        return kind, push, r["grade"]["grade"], {t["test"]: t["status"] for t in r["tiles"]}
    m = V.run_validate(edge_rule if push else rules[seed % len(rules)], settings, prep=w, rules={}, profile="check", sims=200, only=list(verdict.TESTS))["meta"]
    return kind, push, m["grade"]["grade"], {t["test"]: t["status"] for t in m["tiles"]}


def main(markets: int) -> None:
    todo = [(k, s, 0.0) for k in KINDS for s in range(markets if k != "Python" else max(8, markets // 4))] + [(k, 500 + s, push) for k, (_, _, rule) in KINDS.items() if rule for push in (0.0011, 0.0022) for s in range(max(6, markets // 4))]
    with ProcessPoolExecutor(4) as pool:
        got = []
        for n, row in enumerate(pool.map(one, todo)):
            got.append(row)
            if n % 20 == 0:
                print(n, "of", len(todo), flush=True)
    rates = []
    for kind in KINDS:
        for push in (0.0, 0.0011, 0.0022):
            grades = [g for k, p, g, _ in got if k == kind and p == push]
            if grades:
                rates.append({"kind": kind, "edge": {0.0: "none", 0.0011: "small", 0.0022: "clear"}[push], "markets": len(grades), "good": sum(g in "AB" for g in grades), "grades": {g: grades.count(g) for g in "ABCDF"}})
    points = {"pass": 1.0, "warn": 0.5, "fail": 0.0}
    weights = {}
    for q in verdict.QUESTIONS:
        names = [k for k, v in verdict.TESTS.items() if v[1] == q and not v[2]]
        rows = np.array([[points.get(t.get(k), np.nan) for k in names] for _, _, _, t in got], float)
        told = [i for i in range(len(names)) if np.isfinite(rows[:, i]).sum() > 20 and np.nanstd(rows[:, i]) > 1e-9]
        for i in told:
            alike = []
            for j in told:
                both = np.isfinite(rows[:, i]) & np.isfinite(rows[:, j])
                x, y = rows[both, i], rows[both, j]
                alike.append(max(0.0, float(np.corrcoef(x, y)[0, 1])) if both.sum() > 20 and x.std() > 1e-9 and y.std() > 1e-9 else float(i == j))
            weights[names[i]] = round(1 / sum(alike), 2)  # a test that repeats two others counts for a third
    OUT.write_text(json.dumps({"weights": weights, "rates": rates}, indent=1) + "\n")
    for r in rates:
        print(r)
    print(weights)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 32)
