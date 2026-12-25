"""Company figures as they were first filed, and the splits and dividends that market value on a past day needs. Free, from the SEC and Yahoo.

    .venv/bin/python scripts/company_files.py                 # everything, for the names in factor_files/names.parquet
    .venv/bin/python scripts/company_files.py statements about hours

Writes statements, actions, about (where each name is listed, its industry, what each fund costs) and hours (closes by the hour, two years) into backend/data/factor_files. A figure that was corrected later stands twice, each time with the day it became known."""

from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

HOME = Path(__file__).resolve().parents[1] / "data" / "factor_files"
SEC, YAHOO = "https://data.sec.gov/api/xbrl", "https://query1.finance.yahoo.com/v8/finance/chart"
# companies change the tag they use, so each figure has several, best first
POINT = {
    "equity": ("StockholdersEquity", "CommonStockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
    "assets": ("Assets", "LiabilitiesAndStockholdersEquity"),
    "debt_long": ("LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndFinanceLeaseObligationsNoncurrent"),
    "debt_short": ("LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CommercialPaper"),
    "liabilities": ("Liabilities",), "cash": ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
}
FLOW = {
    "revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet", "RevenuesNetOfInterestExpense"),
    "cost": ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices"), "gross": ("GrossProfit",),
    "net_income": ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"), "op_income": ("OperatingIncomeLoss", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"),
    "op_cash": ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
}
SHARES = ("WeightedAverageNumberOfSharesOutstandingBasic", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted", "WeightedAverageNumberOfDilutedSharesOutstanding")
# companies that filed under another name and number before: Google Inc., the old Walt Disney Company and the old Exxon Mobil
BEFORE = {"GOOGL": "0001288776", "GOOG": "0001288776", "DIS": "0001001039", "XOM": "0000034088"}
_turn, _last = threading.Lock(), [0.0]


def fetch(url: str, gap: float = 0.13) -> dict | None:
    """One answer, never more than about seven a second: the SEC asks for fewer than ten."""
    for wait in (0, 2, 8):
        time.sleep(wait)
        with _turn:
            time.sleep(max(0.0, _last[0] + gap - time.time()))
            _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "factor-files/1.0" if "sec.gov" in url else "Mozilla/5.0"}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except (OSError, ValueError):
            pass
    return None


def plain(name: str) -> str:
    """A company's name without its legal form, to match lists that write it differently."""
    words = re.sub(r"[^a-z0-9 ]", "", name.lower().replace("&", " and ").replace("-", " ")).split()
    return " ".join(w for w in words if w not in {"inc", "corp", "corporation", "company", "co", "ltd", "plc", "the", "holdings", "holding", "group", "nv", "sa", "llc", "lp", "and", "de", "incorporated", "limited", "trust"})


def companies() -> dict[str, tuple[str, ...]]:
    """The SEC numbers of each name, today's first. Where the list has none, the one company with the same name among all that filed a balance sheet. A company that changed its legal form has an older number too: the one that carried its name before and stopped."""
    names = pd.read_parquet(HOME / "names.parquet")
    found: dict[str, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
    now = date.today().year - 1
    for year in (*range(2010, now, 3), now):
        for r in (fetch(f"{SEC}/frames/us-gaap/Assets/USD/CY{year}Q4I.json") or {}).get("data", ()):
            found[plain(r["entityName"])][f"{r['cik']:010d}"].add(year)
    out = {}
    for r in names.itertuples():
        same = found.get(plain(r.name), {})
        live = [k for k, years in same.items() if now in years]
        today = str(r.cik).zfill(10) if r.cik else live[0] if len(live) == 1 else None
        if today:
            seen = same.get(today, set())
            older = [k for k, years in same.items() if k != today and not years & seen]  # never both in one year: two companies would be
            out[r.ticker] = (today, *older[:1], *([BEFORE[r.ticker]] if r.ticker in BEFORE else []))
    return out


def figures(facts: dict) -> list[dict]:
    """One row for each filing: the state at the end of its period, and the flows of the twelve months to it, as everything stood on the day it was filed."""
    gaap = facts.get("us-gaap", {})

    def entries(tag: str) -> list[dict]:
        units = gaap.get(tag, {}).get("units", {})
        return [e for e in units.get("USD", units.get("shares", ())) if e.get("form", "")[:4] in ("10-K", "10-Q", "20-F", "40-F")]

    day = date.fromisoformat
    points: dict[str, dict] = {}
    for name, tags in POINT.items():
        got: dict[tuple, tuple] = {}
        for rank, tag in enumerate(tags):
            for e in entries(tag):
                got.setdefault((e["end"], e["filed"]), (rank, e["val"]))
        points[name] = got
    flows: dict[str, dict] = {}
    for name, tags in (FLOW | {"shares": SHARES}).items():
        got = {}
        for rank, tag in enumerate(tags):
            for e in entries(tag):
                if "start" in e:
                    got.setdefault((e["start"], e["end"], e["filed"]), (rank, e["val"]))
        flows[name] = got
    filings = sorted({(filed, end) for (end, filed) in points["assets"]})
    newest: dict[str, str] = {}
    for filed, end in filings:  # a filing also repeats older periods: its own is the newest
        newest[filed] = max(end, newest.get(filed, ""))
    rows = []
    known: dict[str, dict[tuple, tuple]] = {n: defaultdict(tuple) for n in flows}  # latest value of each stretch as filings come in
    feed = {n: sorted(((filed, start, end, v) for (start, end, filed), (_, v) in f.items()), key=lambda x: x[0]) for n, f in flows.items()}
    at = dict.fromkeys(flows, 0)
    for filed, end in sorted(newest.items()):
        for n in flows:
            while at[n] < len(feed[n]) and feed[n][at[n]][0] <= filed:
                _, start, stop, v = feed[n][at[n]]
                known[n][start, stop] = v
                at[n] += 1
        row = {"end": end, "known": filed}
        for n in points:
            row[n] = points[n].get((end, filed), (0, None))[1]
        for n in FLOW:
            row[n] = _year(known[n], day(end))
        spans = [(day(end) - day(s), v) for (s, e), v in known["shares"].items() if e == end]
        row["shares"] = min(spans)[1] if spans else None  # the shortest stretch is the latest count
        rows.append(row)
    return rows


def _year(have: dict[tuple, float], end: date) -> float | None:
    """The twelve months to a day: a year as filed, or the year before with this year's part so far put in place of last year's."""
    day = date.fromisoformat
    ends = [(day(s), v) for (s, e), v in have.items() if e == end.isoformat()]
    for s, v in ends:
        if 350 <= (end - s).days <= 380:
            return v
    for s, v in sorted(ends):  # the longest part of the year first
        long = (end - s).days
        if long > 300:
            continue
        year = [x for (a, b), x in have.items() if abs((s - day(b)).days) <= 7 and 350 <= (day(b) - day(a)).days <= 380]
        before = [x for (a, b), x in have.items() if abs((end - day(b)).days - 365) <= 10 and abs((day(b) - day(a)).days - long) <= 10]
        if year and before:
            return year[-1] + v - before[-1]
    return None


def one(job: tuple[str, tuple[str, ...]]) -> list[dict]:
    ticker, numbers = job
    whole: dict[str, dict] = {}
    for cik in numbers:
        for tag, x in ((fetch(f"{SEC}/companyfacts/CIK{cik}.json") or {}).get("facts", {}).get("us-gaap") or {}).items():
            for unit, entries in x["units"].items():
                whole.setdefault(tag, {"units": {}})["units"].setdefault(unit, []).extend(entries)
    return [{"ticker": ticker, **r} for r in figures({"us-gaap": whole})] if whole else []


def statements() -> str:
    jobs = list(companies().items())
    with ThreadPoolExecutor(4) as pool:
        rows = [r for part in pool.map(one, jobs) for r in part]
    t = pd.DataFrame(rows)
    t["end"], t["known"] = pd.to_datetime(t["end"]), pd.to_datetime(t["known"])
    for c in t.columns.difference(["ticker", "end", "known"]):
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t["debt"] = t[["debt_long", "debt_short"]].sum(axis=1, min_count=1)
    t["gross_profit"] = t["gross"].fillna(t["revenue"] - t["cost"])
    if (HOME / "actions.parquet").exists():  # shares are put on today's footing: a filing made before a split counts the old ones
        splits = pd.read_parquet(HOME / "actions.parquet").query("split != 1")
        for name, s in splits.groupby("ticker"):
            its = t["ticker"].eq(name)
            for d, k in zip(s["date"], s["split"], strict=True):
                t.loc[its & (t["known"] < d), "shares"] *= k
    t.drop(columns=["debt_long", "debt_short", "gross", "cost"]).sort_values(["ticker", "known", "end"]).to_parquet(HOME / "statements.parquet", index=False)
    return f"statements: {t['ticker'].nunique()} of {len(jobs)} companies, {len(t):,} filings from {t['known'].min().date()}"


def _actions(ticker: str) -> list[tuple]:
    got = fetch(f"{YAHOO}/{ticker.replace('_', '-')}?period1=0&period2={int(time.time())}&interval=1mo&events=div%2Csplit", 0.05)
    try:
        r = got["chart"]["result"][0]
        month = {}
        for ts, close in zip(r["timestamp"], r["indicators"]["quote"][0]["close"], strict=True):
            if close:
                month[(datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=ts)).date().replace(day=1)] = close
    except (KeyError, TypeError, IndexError, ValueError):
        return []
    out = [(ticker, d, 1.0, k) for d, k in month.items()]
    for s in (r.get("events", {}).get("splits") or {}).values():
        if s.get("numerator") and s.get("denominator"):
            d = (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=s["date"])).date()
            out.append((ticker, d, s["numerator"] / s["denominator"], month.get(d.replace(day=1))))
    return out


def actions() -> str:
    """Each split, and the price at the end of each month as it was quoted, on today's share footing and without dividends taken off."""
    names = list(pd.read_parquet(HOME / "names.parquet")["ticker"])
    with ThreadPoolExecutor(6) as pool:
        rows = [r for part in pool.map(_actions, names) for r in part]
    t = pd.DataFrame(rows, columns=["ticker", "date", "split", "close"])
    t["date"] = pd.to_datetime(t["date"])
    t.sort_values(["ticker", "date"]).to_parquet(HOME / "actions.parquet", index=False)
    return f"actions: {t['ticker'].nunique()} names, {(t['split'] != 1).sum()} splits"


EXCHANGES = {"N": "NYSE", "A": "NYSE American", "P": "NYSE Arca", "Z": "Cboe", "V": "IEX"}


def _said(ticker: str) -> tuple[str, str | None, float | None]:
    import yfinance as yf

    for wait in (0, 3, 10):
        time.sleep(wait)
        try:
            x = yf.Ticker(ticker.replace("_", "-")).info
            cost = x.get("netExpenseRatio")
            return ticker, x.get("industry"), cost / 100 if cost is not None else None
        except Exception:  # noqa: BLE001, S112 - the library raises many kinds; the name stays without them
            continue
    return ticker, None, None


def about() -> str:
    """Where each share is listed today, from Nasdaq's public list of symbols, with its industry and the yearly cost of each fund, from Yahoo."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.services.factor_lab.core.market import FUNDS

    where: dict[str, str] = {}
    for file in ("nasdaqlisted", "otherlisted"):
        with urllib.request.urlopen(urllib.request.Request(f"https://www.nasdaqtrader.com/dynamic/SymDir/{file}.txt", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            for line in r.read().decode().splitlines()[1:]:
                cells = line.split("|")
                if len(cells) > 6:
                    where[re.sub(r"[.\-$]", "_", cells[0])] = "Nasdaq" if file == "nasdaqlisted" else EXCHANGES.get(cells[2], cells[2])
    names = [*pd.read_parquet(HOME / "names.parquet")["ticker"], *sorted(FUNDS)]
    with ThreadPoolExecutor(4) as pool:
        t = pd.DataFrame(list(pool.map(_said, names)), columns=["ticker", "industry", "cost"])
    t["exchange"] = t["ticker"].map(where)
    t.to_parquet(HOME / "about.parquet", index=False)
    return f"about: {t['exchange'].notna().sum()} listings, {t['industry'].notna().sum()} industries, {t['cost'].notna().sum()} fund costs, of {len(t)} names"


def _hours(ticker: str) -> pd.Series | None:
    got = fetch(f"{YAHOO}/{ticker.replace('_', '-')}?range=730d&interval=60m", 0.05)
    try:
        r = got["chart"]["result"][0]
        s = pd.Series(r["indicators"]["quote"][0]["close"], pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None), dtype="float32", name=ticker)
    except (KeyError, TypeError, IndexError, ValueError):
        return None
    s = s[s.index.minute == 30]  # a quote at the close stands beside the bars
    return s[~s.index.duplicated(keep="last")].dropna()


def hours() -> str:
    """The close of each trading hour over the past two years, as far as Yahoo keeps them. Adjusted for splits, not for dividends."""
    names = list(pd.read_parquet(HOME / "names.parquet")["ticker"])
    with ThreadPoolExecutor(6) as pool:
        t = pd.concat([s for s in pool.map(_hours, names) if s is not None], axis=1, sort=True)
    t = t[t.notna().mean(axis=1) > 0.5]
    t.rename_axis("date").reset_index().to_parquet(HOME / "hours.parquet", index=False)
    return f"hours: {t.shape[1]} names, {len(t):,} hours, {t.index[0]} to {t.index[-1]}"


SETS = {"actions": actions, "statements": statements, "about": about, "hours": hours}

if __name__ == "__main__":
    for name in sys.argv[1:] or SETS:
        print(SETS[name](), flush=True)
