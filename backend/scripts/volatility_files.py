"""What the Volatility lab reads, downloaded once a day. All of it free.

    .venv/bin/python scripts/volatility_files.py                 # everything
    .venv/bin/python scripts/volatility_files.py cboe india       # some of it
    .venv/bin/python scripts/volatility_files.py india 2008       # Indian options from that year on (default: three years, or from the last day kept)

    cboe      VIX and its family, implied correlation, dispersion, strategy indices
    futures   every VIX future since 2005
    prices    daily bars of funds, indices, currencies, commodities, crypto and Indian shares (Yahoo)
    bars      5 minute bars of 60 days and hourly bars of two years for the names that trade most (Yahoo)
    events    days of Fed decisions, inflation, jobs and output, past and coming
    earnings  the minute each company's results were filed (SEC)
    news      uncertainty in the news, geopolitical risk
    india     every option traded on NSE, turned into smiles
    models    the forecasting trees and the small net, trained again (some minutes)
    crypto    Bitcoin and Ether options now, and their volatility index (Deribit)

Writes into backend/data/volatility_files. Nothing is filled in: a source that does not answer leaves the last file as it was."""

from __future__ import annotations

import io
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.factor_lab.core.market import FUNDS
from app.services.vol_lab.core import smiles

HOME = ROOT / "data" / "volatility_files"
CBOE = "https://cdn.cboe.com"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart"
NSE = "https://nsearchives.nseindia.com/content"
FAMILY = ["VIX", "VIX1D", "VIX9D", "VIX3M", "VIX6M", "VIX1Y", "VVIX", "SKEW", "VXN", "RVX", "GVZ", "OVX", "VXEEM", "VXTLT", "VXAPL", "VXAZN", "VXGOG", "VXGS", "VXIBM", "COR1M", "COR3M", "DSPX", "VIXEQ", "LTV", "BXM", "PUT", "VXTH", "SPX"]
GEARED = ["VXX", "VIXY", "VIXM", "VXZ", "UVXY", "SVXY", "SVIX", "UVIX", "SSO", "SDS", "UPRO", "SPXU", "SPXL", "SPXS", "QLD", "QID", "TQQQ", "SQQQ", "UWM", "TWM", "TNA", "TZA", "SOXL", "SOXS", "TMF", "TMV", "TBT", "UBT", "NUGT", "DUST", "LABU", "LABD", "FAS", "FAZ", "ERX", "ERY", "BOIL", "KOLD", "UCO", "SCO", "NVDL", "TSLL", "BITO"]
INDICES = {"^GSPC": "S&P 500", "^NDX": "Nasdaq 100", "^RUT": "Russell 2000", "^DJI": "Dow Jones", "^SOX": "Semiconductors", "^FTSE": "FTSE 100", "^GDAXI": "DAX", "^FCHI": "CAC 40", "^STOXX50E": "Euro Stoxx 50", "^N225": "Nikkei 225", "^HSI": "Hang Seng", "000001.SS": "Shanghai Composite", "^KS11": "KOSPI", "^TWII": "Taiwan", "^AXJO": "ASX 200", "^GSPTSE": "Toronto", "^BVSP": "Bovespa", "^MXX": "Mexico", "^MOVE": "MOVE, bond volatility", "^VIX": "VIX"}
GOODS = {"GC=F": "Gold", "SI=F": "Silver", "HG=F": "Copper", "PL=F": "Platinum", "CL=F": "Crude oil", "BZ=F": "Brent oil", "NG=F": "Natural gas", "RB=F": "Petrol", "ZC=F": "Corn", "ZW=F": "Wheat", "ZS=F": "Soybeans", "KC=F": "Coffee", "SB=F": "Sugar", "CC=F": "Cocoa", "CT=F": "Cotton", "LE=F": "Cattle", "ZN=F": "10-year Treasury note", "ZB=F": "Treasury bond"}
MONEY = {"EURUSD=X": "Euro", "GBPUSD=X": "Pound", "JPY=X": "Yen", "CHF=X": "Swiss franc", "AUDUSD=X": "Australian dollar", "NZDUSD=X": "New Zealand dollar", "CAD=X": "Canadian dollar", "INR=X": "Rupee", "CNY=X": "Yuan", "MXN=X": "Mexican peso", "BRL=X": "Brazilian real", "DX-Y.NYB": "Dollar index"}
COINS = {"BTC-USD": "Bitcoin", "ETH-USD": "Ether", "SOL-USD": "Solana", "XRP-USD": "XRP", "BNB-USD": "BNB", "ADA-USD": "Cardano", "DOGE-USD": "Dogecoin", "LTC-USD": "Litecoin", "LINK-USD": "Chainlink", "AVAX-USD": "Avalanche", "DOT-USD": "Polkadot", "BCH-USD": "Bitcoin Cash"}
INDIA = {"^NSEI": "NIFTY 50", "^NSEBANK": "Bank NIFTY", "^BSESN": "Sensex", "^INDIAVIX": "India VIX"}
OLD = {"TMPV": "TATAMOTORS", "ETERNAL": "ZOMATO", "LTM": "LTIM"}  # a new name on NSE that Yahoo knew by the old one, tried second


def get(url: str, tries: tuple[int, ...] = (0, 2, 8)) -> bytes:
    why = ""
    for wait in tries:
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8" if "stlouisfed" in url else "volatility-files/1.0" if "sec.gov" in url else "Mozilla/5.0"}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 403, 404):  # not there, or not for us: asking again will not help
                raise
            why = str(e)
        except OSError as e:
            why = str(e)
    raise OSError(f"{url}: {why}")


def said(name: str, text: str) -> str:
    """Writes the day of the download down beside the file."""
    path = HOME / "log.json"
    log = json.loads(path.read_text()) if path.exists() else {}
    log[name] = {"downloaded": date.today().isoformat(), "holds": text}
    path.write_text(json.dumps(log, indent=1))
    return f"{name}: {text}"


def write(name: str, t: pd.DataFrame) -> None:
    draft = HOME / f"{name}.tmp"
    t.to_parquet(draft, index=False)
    draft.replace(HOME / f"{name}.parquet")


def many(fn, jobs, workers: int = 6) -> list:
    with ThreadPoolExecutor(workers) as pool:
        return [x for x in pool.map(fn, jobs) if x is not None]


def cboe() -> str:
    def one(code: str) -> pd.Series | None:
        try:
            t = pd.read_csv(io.BytesIO(get(f"{CBOE}/api/global/us_indices/daily_prices/{code}_History.csv")))
        except OSError as e:
            print(f"  {code}: {e}")
            return None
        t.columns = [c.strip().upper() for c in t.columns]
        s = pd.Series(pd.to_numeric(t[t.columns[-1]], errors="coerce").to_numpy(), pd.to_datetime(t["DATE"], format="%m/%d/%Y"), name=code)
        return s[(s > 0) & ~s.index.duplicated(keep="last")]

    t = pd.concat(many(one, FAMILY), axis=1, sort=True).rename_axis("date").reset_index()
    write("cboe", t)
    return said("cboe", f"{len(t.columns) - 1} indices, {t['date'].min().date()} to {t['date'].max().date()}")


def _expiry(y: int, m: int) -> date:
    """VIX futures end on the Wednesday 30 days before the third Friday of the next month."""
    n = date(y + m // 12, m % 12 + 1, 1)
    friday = n + timedelta(days=(4 - n.weekday()) % 7 + 14)
    return friday - timedelta(days=30)


def futures() -> str:
    def one(ym: tuple[int, int]) -> pd.DataFrame | None:
        y, m = ym
        end = _expiry(y, m)
        letter = "FGHJKMNQUVXZ"[m - 1]
        places = [f"{CBOE}/data/us/futures/market_statistics/historical_data/VX/VX_{end - timedelta(days=d)}.csv" for d in (0, 1)] + [f"{CBOE}/resources/futures/archive/volume-and-price/CFE_{letter}{y % 100:02d}_VX.csv"]
        for url in places if y >= 2013 else places[2:]:
            try:
                raw = get(url).decode("latin-1")
            except OSError:
                continue
            head = raw.find("Trade Date")
            if head < 0:
                continue
            t = pd.read_csv(io.StringIO(raw[head:]), index_col=False, usecols=range(11))  # some files end their lines with a comma
            t = pd.DataFrame({"date": pd.to_datetime(t["Trade Date"], format="mixed"), "expiry": pd.Timestamp(end), "settle": pd.to_numeric(t["Settle"], errors="coerce"), "volume": pd.to_numeric(t["Total Volume"], errors="coerce"), "open": pd.to_numeric(t["Open Interest"], errors="coerce")})
            if re.search(r"VX_(\S+)\.csv", url):
                t["expiry"] = pd.Timestamp(re.search(r"VX_(\S+)\.csv", url)[1])
            return t[(t["settle"] > 0) & (t["date"] <= t["expiry"])]
        return None

    today = date.today()
    t = pd.concat(many(one, [(y, m) for y in range(2005, today.year + 1) for m in range(1, 13)] + [(today.year + 1, m) for m in range(1, 10)]))
    t.loc[t["date"] < "2007-03-26", "settle"] /= np.where(t.loc[t["date"] < "2007-03-26", "settle"] > 90, 10, 1)  # quoted at ten times the VIX until then
    t = t.sort_values(["date", "expiry"]).drop_duplicates(["date", "expiry"], keep="last")
    write("futures", t)
    return said("futures", f"{t['expiry'].nunique()} contracts, {t['date'].min().date()} to {t['date'].max().date()}")


def _daily(job: tuple[str, str, str]) -> pd.DataFrame | None:
    """Daily bars, with dividends worked back into the past as splits are."""
    ticker, name, family = job
    for asked in (ticker, *([f"{OLD[ticker[:-3]]}.NS"] if ticker[:-3] in OLD else [])):
        try:
            got = json.loads(get(f"{YAHOO}/{urllib.request.quote(asked)}?period1=0&period2={int(time.time())}&interval=1d"))["chart"]["result"][0]
            q, adj = got["indicators"]["quote"][0], got["indicators"]["adjclose"][0]["adjclose"]
            days = pd.to_datetime(np.array(got["timestamp"]) + got["meta"].get("gmtoffset", 0), unit="s").normalize()
            t = pd.DataFrame({"date": days, **{k: np.array(q[k], float) for k in ("open", "high", "low", "close", "volume")}, "adj": np.array(adj, float)})
        except (OSError, KeyError, TypeError, IndexError, ValueError):
            continue
        t = t[t["close"] > 0].drop_duplicates("date", keep="last")
        by = (t["adj"] / t["close"]).where(lambda x: x > 0, 1.0)
        for k in ("open", "high", "low", "close"):
            t[k] = (t[k] * by).astype("float32")
        said_name = name or got["meta"].get("longName") or got["meta"].get("shortName") or ticker
        return t.drop(columns="adj").assign(ticker=ticker, name=said_name, family=family, currency=got["meta"].get("currency") or "USD")
    return None


def _indian() -> list[str]:
    path = HOME / "india.parquet"
    if not path.exists():
        return []
    t = pd.read_parquet(path, columns=["date", "name"])
    return sorted(set(t.loc[t["date"] >= t["date"].max() - pd.Timedelta(days=400), "name"]) - {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50"})


def prices() -> str:
    jobs = [(t, "", "fund") for t in sorted(FUNDS | set(GEARED))] + [(t, n, "index") for t, n in INDICES.items()] + [(t, n, "goods") for t, n in GOODS.items()] + [(t, n, "money") for t, n in MONEY.items()] + [(t, n, "coin") for t, n in COINS.items()] + [(t, n, "india") for t, n in INDIA.items()] + [(f"{t}.NS", "", "india") for t in _indian()]
    got = many(_daily, jobs)
    lost = sorted({j[0] for j in jobs} - {g["ticker"].iloc[0] for g in got})
    t = pd.concat(got)
    for k in ("ticker", "name", "family", "currency"):
        t[k] = t[k].astype("category")
    write("prices", t.sort_values(["ticker", "date"]))
    return said("prices", f"{len(got)} names, {len(t):,} days, to {t['date'].max().date()}" + (f"; no answer for {', '.join(lost)}" if lost else ""))


def bars() -> str:
    from app.services.factor_lab.core import market

    m = market.market()
    top = [m.names[j] for j in np.argsort(-np.nan_to_num(m.traded[-1]))[:150]]
    want = [(n, n.replace("_", "-")) for n in top] + [(t, t) for t in ("SPY", "QQQ", "IWM", "GLD", "TLT", "USO", "^GSPC", "^VIX", "^NSEI", "^NSEBANK", *GOODS, *MONEY, *COINS, *(f"{x}.NS" for x in ("RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "ITC", "LT", "AXISBANK", "BHARTIARTL")))]
    out = []
    for size, span in (("5m", "60d"), ("60m", "730d")):
        def one(job: tuple[str, str], size: str = size, span: str = span) -> pd.DataFrame | None:
            try:
                r = json.loads(get(f"{YAHOO}/{urllib.request.quote(job[1])}?range={span}&interval={size}"))["chart"]["result"][0]
                q = r["indicators"]["quote"][0]
                t = pd.DataFrame({"at": pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(r["meta"]["exchangeTimezoneName"]).tz_localize(None), **{k: np.array(q[k], np.float32) for k in ("open", "high", "low", "close", "volume")}})
            except (OSError, KeyError, TypeError, IndexError, ValueError):
                return None
            return t[t["close"] > 0].drop_duplicates("at").assign(ticker=job[0])

        t = pd.concat(many(one, want))
        t["ticker"] = t["ticker"].astype("category")
        write(f"bars_{size}", t.sort_values(["ticker", "at"]))
        out.append(f"{size}: {t['ticker'].nunique()} names, {len(t):,} bars from {t['at'].min().date()}")
    return said("bars", "; ".join(out))


MONTHS = {m: i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"])}


def _fed() -> list[tuple]:
    """Days on which the Fed said what it decided: the last day of each meeting, at 14:00 since 2013 (14:15 before, 12:30 for some)."""
    days: set[pd.Timestamp] = set()
    t = get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm").decode("utf-8", "ignore")
    parts = re.split(r"(\d{4}) FOMC Meetings", t)
    for y, body in zip(parts[1::2], parts[2::2], strict=False):
        for month, when in re.findall(r"fomc-meeting__month[^>]*><strong>([A-Za-z/]+)</strong></div>\s*<div class=\"fomc-meeting__date[^>]*>([^<]+)<", body):
            if "notation" in when or "unscheduled" in when or not (d := re.findall(r"\d+", when)):
                continue
            last = month.split("/")[-1]
            m = next((v for k, v in MONTHS.items() if k.startswith(last[:3])), None)
            days.add(pd.Timestamp(int(y), m, int(d[-1])))
    for y in range(1994, min((d.year for d in days), default=2021)):
        try:
            t = get(f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm").decode("utf-8", "ignore")
        except OSError:
            continue
        for title in re.findall(r"<h5[^>]*>([^<]*Meeting[^<]*)</h5>", t):
            if "unscheduled" in title.lower():
                continue
            g = re.match(r"\s*([A-Za-z]+)(?:/([A-Za-z]+))?\s+(\d+)(?:-(?:([A-Za-z]+)\s+)?(\d+))?", title)
            if g and (m := next((v for k, v in MONTHS.items() if k.startswith((g[4] or g[2] or g[1])[:3])), None)):
                days.add(pd.Timestamp(y, m, int(g[5] or g[3])))
    return [("fed", d, "14:00") for d in sorted(days)]


def events() -> str:
    rows = _fed()
    for kind, rid in {"inflation": 10, "jobs": 50, "output": 53}.items():
        try:
            raw = get(f"https://alfred.stlouisfed.org/release/downloaddates?rid={rid}&ff=txt").decode("utf-8", "ignore").replace("\r", "")
        except OSError as e:
            print(f"  {kind}: {e}")
            continue
        out = pd.to_datetime(re.findall(r"^\d{4}-\d\d-\d\d", raw, re.MULTILINE)).sort_values()
        out = out[out >= "1994-01-01"]
        if kind != "output":  # the yearly corrections are out on other days: one figure a month, the first in its usual days
            lo, hi = (9, 31) if kind == "inflation" else (1, 12)
            s = pd.Series(out, out).loc[lambda x, a=lo, b=hi: x.dt.day.between(a, b)]
            out = pd.DatetimeIndex(s.groupby(s.dt.to_period("M")).first())
        rows += [(kind, d, "08:30") for d in out if d.weekday() < 5]
    t = pd.DataFrame(rows, columns=["kind", "date", "time"]).drop_duplicates(["kind", "date"]).sort_values("date")
    write("events", t)
    return said("events", ", ".join(f"{k}: {len(g)} from {g['date'].min().date()} to {g['date'].max().date()}" for k, g in t.groupby("kind")))


def earnings() -> str:
    """Form 8-K with item 2.02 is a company's own results. The minute the SEC took it says whether the market was open."""
    from scripts.company_files import companies, fetch

    def one(job: tuple[str, tuple[str, ...]]) -> pd.DataFrame | None:
        ticker, numbers = job
        rows: list[tuple] = []
        for cik in numbers:
            got = fetch(f"https://data.sec.gov/submissions/CIK{cik}.json")
            if not got:
                continue
            pages = [got["filings"]["recent"]]
            for f in got["filings"]["files"]:
                if f["filingTo"] >= "2004-08-01" and (more := fetch(f"https://data.sec.gov/submissions/{f['name']}")):
                    pages.append(more)
            for a in pages:
                rows += [(ticker, t) for f, i, t in zip(a["form"], a["items"], a["acceptanceDateTime"], strict=True) if f == "8-K" and "2.02" in (i or "")]
        return pd.DataFrame(rows, columns=["ticker", "at"]) if rows else None

    t = pd.concat(many(one, list(companies().items())))
    t["at"] = pd.to_datetime(t["at"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
    t = t.sort_values(["ticker", "at"])
    gap = t.groupby("ticker")["at"].diff()
    t = t[gap.isna() | (gap > pd.Timedelta(days=20))]  # corrections and later exhibits of the same quarter
    write("earnings", t)
    return said("earnings", f"{t['ticker'].nunique()} companies, {len(t):,} reports from {t['at'].min().date()} to {t['at'].max().date()}")


def news() -> str:
    a = pd.read_csv(io.BytesIO(get("https://www.policyuncertainty.com/media/All_Daily_Policy_Data.csv")))
    policy = pd.Series(a["daily_policy_index"].to_numpy(float), pd.to_datetime(a[["year", "month", "day"]]), name="policy")
    b = pd.read_stata(io.BytesIO(get("https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.dta")))
    world = pd.Series(pd.to_numeric(b["GPRD"], errors="coerce").to_numpy(), pd.to_datetime(b["date"]), name="world")
    t = pd.concat([policy, world], axis=1, sort=True).rename_axis("date").reset_index()
    write("news", t)
    return said("news", f"{t['date'].min().date()} to {t['date'].max().date()}")


def zipped(raw: bytes, columns: list[str]) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open(z.namelist()[0]) as f:
        return pd.read_csv(f, usecols=columns)


def options_of(day: date) -> tuple[pd.DataFrame, pd.Series] | None:
    """One day of NSE's options in one shape, whichever of its two layouts the file is in, and the price of each name."""
    try:
        if day >= date(2024, 7, 8):
            raw = get(f"{NSE}/fo/BhavCopy_NSE_FO_0_0_0_{day:%Y%m%d}_F_0000.csv.zip")
            t = zipped(raw, ["FinInstrmTp", "TckrSymb", "XpryDt", "StrkPric", "OptnTp", "ClsPric", "UndrlygPric", "OpnIntrst", "TtlTradgVol"])
            spot = t.groupby("TckrSymb")["UndrlygPric"].first()
            t = t[t["OptnTp"].isin(["CE", "PE"]) & (t["TtlTradgVol"] > 0)]
            t = pd.DataFrame({"name": t["TckrSymb"], "expiry": pd.to_datetime(t["XpryDt"]), "strike": t["StrkPric"], "call": t["OptnTp"] == "CE", "price": t["ClsPric"], "volume": t["TtlTradgVol"], "open": t["OpnIntrst"]})
        else:
            raw = get(f"{NSE}/historical/DERIVATIVES/{day:%Y}/{day:%b}/fo{day:%d%b%Y}bhav.csv.zip".replace(f"{day:%b}", f"{day:%b}".upper()))
            t = zipped(raw, ["SYMBOL", "EXPIRY_DT", "STRIKE_PR", "OPTION_TYP", "CLOSE", "CONTRACTS", "OPEN_INT"])
            spot = pd.Series(dtype=float)
            t = t[t["OPTION_TYP"].isin(["CE", "PE", "CA", "PA"]) & (t["CONTRACTS"] > 0)]
            t = pd.DataFrame({"name": t["SYMBOL"], "expiry": pd.to_datetime(t["EXPIRY_DT"], format="%d-%b-%Y"), "strike": t["STRIKE_PR"], "call": t["OPTION_TYP"].str[0] == "C", "price": t["CLOSE"], "volume": t["CONTRACTS"], "open": t["OPEN_INT"]})
    except urllib.error.HTTPError:
        return None  # a holiday
    except (OSError, zipfile.BadZipFile, ValueError) as e:
        print(f"  {day}: {e}")
        return None
    return t, spot


def _indian_day(day: date) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    got = options_of(day)
    if got is None or got[0].empty:
        return None
    t, spot = got
    p = smiles.points(t, pd.Timestamp(day))
    if p.empty:
        return None
    s = smiles.summary(p).assign(date=pd.Timestamp(day))
    s["spot"] = s["name"].map(spot)
    keep = p["name"].isin(["NIFTY", "BANKNIFTY"]) | (day >= date.today() - timedelta(days=400))
    p = p.loc[keep, ["name", "expiry", "years", "forward", "k", "vol", "strike", "price", "volume", "open"]].assign(date=pd.Timestamp(day))
    for c in ("years", "forward", "k", "vol", "strike", "price", "volume", "open"):
        p[c] = p[c].astype("float32")
    return s, p


def india(since: int | None = None) -> str:
    """The figures of every smile on every day, and every strike of the past year and of the two big indices."""
    from concurrent.futures import ProcessPoolExecutor

    parts = [(HOME / f"{n}.parquet") for n in ("india", "india_points")]
    old = [pd.read_parquet(p) if p.exists() else None for p in parts]
    have = set(old[0]["date"].dt.date) if old[0] is not None else set()
    start = date(since, 1, 1) if since else max(have) - timedelta(days=7) if have else date.today() - timedelta(days=3 * 365)
    days = [d for d in (start + timedelta(days=i) for i in range((date.today() - start).days + 1)) if d.weekday() < 5 and d not in have]
    new: list[tuple] = []

    def store() -> None:
        for i, p in enumerate(parts):
            t = pd.concat([x for x in (old[i], *(n[i] for n in new)) if x is not None])
            t["name"] = t["name"].astype(str).astype("category")
            if i:
                t = t[t["name"].isin(["NIFTY", "BANKNIFTY"]) | (t["date"] >= t["date"].max() - pd.Timedelta(days=400))]
            old[i] = t.sort_values(["name", "date", "expiry"])
            write(p.stem, old[i])
        new.clear()

    with ProcessPoolExecutor(4) as pool:
        for n, got in enumerate(pool.map(_indian_day, days, chunksize=4)):
            if got:
                new.append(got)
            if len(new) >= 500:
                store()
                print(f"  {days[n]}", flush=True)
    if new:
        store()
    t = old[0]
    return said("india", f"{t['name'].nunique()} underlyings, {t['date'].nunique():,} days from {t['date'].min().date()} to {t['date'].max().date()}, {len(t):,} smiles")


def crypto() -> str:
    base, out = "https://www.deribit.com/api/v2/public", []
    now = datetime.now(UTC).replace(tzinfo=None)
    rows, lines = [], []
    for coin in ("BTC", "ETH"):
        for x in json.loads(get(f"{base}/get_book_summary_by_currency?currency={coin}&kind=option"))["result"]:
            _, end, strike, side = x["instrument_name"].split("-")
            until = datetime.strptime(end, "%d%b%y") + timedelta(hours=8)
            rows.append({"name": coin, "expiry": pd.Timestamp(until.date()), "years": (until - now).total_seconds() / 86400 / 365, "strike": float(strike.replace("d", ".")), "call": side == "C", "forward": x["underlying_price"], "vol": x["mark_iv"] / 100, "price": (x["mark_price"] or 0) * x["underlying_price"], "bid": (x["bid_price"] or np.nan) * x["underlying_price"], "ask": (x["ask_price"] or np.nan) * x["underlying_price"], "volume": x["volume"], "open": x["open_interest"], "date": pd.Timestamp(now.date())})
        end = int(time.time() * 1000)
        while end:
            r = json.loads(get(f"{base}/get_volatility_index_data?currency={coin}&start_timestamp=1577836800000&end_timestamp={end}&resolution=1D"))["result"]
            lines += [(coin, pd.Timestamp(d[0], unit="ms").normalize(), d[4]) for d in r["data"]]
            end = r["continuation"]
    t = pd.DataFrame(rows)
    path = HOME / "crypto.parquet"  # each day's chain is kept, since nobody gives the past away
    if path.exists():
        before = pd.read_parquet(path)
        t = pd.concat([before[before["date"] != t["date"].iloc[0]], t])
    write("crypto", t)
    v = pd.DataFrame(lines, columns=["name", "date", "vol"]).drop_duplicates(["name", "date"]).pivot(index="date", columns="name", values="vol").reset_index()
    write("crypto_index", v)
    out.append(f"{len(rows):,} options now, index from {v['date'].min().date()}")
    return said("crypto", "; ".join(out))


def models() -> str:
    """Trains what is too slow to train while a reader waits."""
    from app.services.vol_lab.core import board

    return said("models", "; ".join(board.grow(k) for k in board.GROWN))


SETS = {"cboe": cboe, "futures": futures, "events": events, "news": news, "crypto": crypto, "india": india, "prices": prices, "bars": bars, "earnings": earnings, "models": models}

if __name__ == "__main__":
    HOME.mkdir(parents=True, exist_ok=True)
    words = sys.argv[1:]
    since = next((int(w) for w in words if w.isdigit()), None)
    for name in [w for w in words if not w.isdigit()] or SETS:
        try:
            print(india(since) if name == "india" else SETS[name](), flush=True)
        except (OSError, ValueError, KeyError) as e:
            print(f"{name}: not downloaded. {type(e).__name__}: {e}", flush=True)
