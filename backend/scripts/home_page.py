"""The prices behind the home page, kept in one small file with their date.

    .venv/bin/python scripts/home_page.py
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
EVERY = 8  # one close in so many is enough for a line this long


def main() -> None:
    spy = pl.scan_parquet(ROOT / "backend/data/market_universe.parquet").filter(pl.col("Ticker") == "SPY").sort("Date").select("Date", "Close").collect()
    out = {"to": str(spy["Date"][-1].date()), "spy": [[(d - spy["Date"][0]).days, round(c, 1)] for d, c in spy.gather_every(EVERY).iter_rows()]}
    (ROOT / "frontend/src/modules/home/answers.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
