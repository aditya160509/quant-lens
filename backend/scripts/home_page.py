"""The real answers and prices the home page shows, kept in one small file with their date.

    .venv/bin/python scripts/home_page.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
IDEAS = {"mom_12": "Buy last year's winners", "rev_1m": "Buy what fell last month", "low_beta": "Buy the calmest shares"}
STORMS = [("2015-05-21", "2016-02-11"), ("2011-04-29", "2011-10-03"), ("2018-09-20", "2018-12-24"), ("2020-02-19", "2020-03-23"), ("2000-03-24", "2002-10-09"), ("2007-10-09", "2009-03-09")]
DAYS, BAND = 108, 20  # candles shown, and the days in the band around them


def main() -> None:
    from app.services.factor_lab.pages.base import Ctx, answer

    ideas = []
    for key, said in IDEAS.items():
        v = answer(Ctx("test", {"parts": key}), "ft_verdict", {})
        ideas.append({"said": said, "sentence": v["detail"]["ft_verdict"]["sentence"], "checks": [{"value": r["value"], "passed": r["passed"]} for r in v["tables"]["ft_verdict"]]})
    prices = pl.scan_parquet(ROOT / "backend/data/market_universe.parquet").filter(pl.col("Ticker") == "SPY").sort("Date")
    rows = prices.tail(DAYS + BAND - 1)
    mid, wide = pl.col("Close").rolling_mean(BAND), 2 * pl.col("Close").rolling_std(BAND)
    spy = rows.with_columns(mid=mid, low=mid - wide, high=mid + wide).tail(DAYS).collect()
    storms = []
    for start, end in STORMS:  # each day's close, and its date as days since the first
        s = prices.filter(pl.col("Date").is_between(pl.lit(start).str.to_datetime(), pl.lit(end).str.to_datetime())).select("Date", "Close").collect()
        storms.append({"from": start, "day": [(d - s["Date"][0]).days for d in s["Date"]], "close": [round(c, 2) for c in s["Close"]]})
    out = {"to": str(spy["Date"][-1].date()), "ideas": ideas, "storms": storms, "spy": [[str(r[0].date()), *(round(v, 2) for v in r[1:])] for r in spy.select("Date", "Open", "High", "Low", "Close", "low", "mid", "high").iter_rows()]}
    (ROOT / "frontend/src/modules/home/answers.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
