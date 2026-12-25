"""Daily prices for about 130 US stocks and funds, for a machine that does not hold the real market file: `.venv/bin/python scripts/sample_prices.py`.

It writes backend/data/market_universe.parquet and refuses to touch one that is there. Every name still trades today, so results on it look better than they should.
A file of symbols, a first year and another place to write can be given: `scripts/sample_prices.py names.txt 2000 elsewhere.parquet`."""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl

OUT = Path(__file__).resolve().parents[1] / "data" / "market_universe.parquet"
FUNDS = "SPY QQQ IWM DIA TLT IEF SHY GLD SLV USO EEM EFA VNQ HYG LQD XLK XLF XLE XLV XLI XLY XLP XLU XLB XLRE XLC SMH VTI AGG BIL MTUM VLUE QUAL SIZE USMV SPLV SPHB RSP IWD IWF IWN IWO IJR IJH IJS VTV VUG VBR VBK SCHD VIG VYM DVY"
STOCKS = """AAPL MSFT NVDA GOOGL AMZN META TSLA AVGO JPM V MA UNH HD PG XOM CVX KO PEP COST WMT JNJ LLY MRK ABBV PFE TMO ABT CRM ORCL ADBE NFLX AMD INTC CSCO QCOM TXN MU IBM NOW INTU AMAT
BAC WFC GS MS C AXP BLK SCHW BRK-B CAT DE GE HON UPS LMT RTX BA MMM UNP MCD SBUX NKE LOW TGT DIS CMCSA T VZ TMUS NEE DUK SO LIN APD FCX NEM NUE COP SLB EOG AMT PLD SPG GILD AMGN BMY CVS MDT ISRG F GM PYPL UBER SHOP PLTR COIN"""


def daily(symbol: str, since: int = 2010) -> pl.DataFrame | str:
    """Total-return adjusted bars since a year, or why there are none."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={int(datetime(since, 1, 1, tzinfo=UTC).timestamp())}&period2={int(time.time())}&interval=1d&events=div%2Csplit"
    reason = ""
    for wait in (0, 2, 4, 8):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as answer:
                r = json.load(answer)["chart"]["result"][0]
            break
        except (OSError, KeyError, TypeError, ValueError) as exc:
            reason = f"{symbol}: {exc}"
    else:
        return reason
    q, adjusted = r["indicators"]["quote"][0], np.array(r["indicators"]["adjclose"][0]["adjclose"], float)
    factor = adjusted / np.array(q["close"], float)
    dates = (np.array(r["timestamp"]) // 86400).astype("datetime64[D]").astype("datetime64[us]")
    return pl.DataFrame({"Ticker": [symbol] * len(dates), "Date": dates, **{f.capitalize(): np.array(q[f], float) * factor for f in ("open", "high", "low")}, "Close": adjusted, "Volume": np.array(q["volume"], float)}).drop_nans("Close")


def main() -> None:
    names, since, out = [*FUNDS.split(), *STOCKS.split()], 2010, OUT
    if len(sys.argv) > 1:
        names, since, out = Path(sys.argv[1]).read_text().split(), int(sys.argv[2]), Path(sys.argv[3])
    if out.exists():
        sys.exit(f"{out} is there already")
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda s: daily(s, since), names))
    bars = pl.concat([x for x in got if isinstance(x, pl.DataFrame)]).sort("Ticker", "Date")
    out.parent.mkdir(parents=True, exist_ok=True)
    bars.write_parquet(out)
    print(f"{bars['Ticker'].n_unique()} names, {bars['Date'].min():%Y-%m-%d} to {bars['Date'].max():%Y-%m-%d}")
    for x in got:
        if isinstance(x, str):
            print("missing", x)


if __name__ == "__main__":
    main()
