"""Published factor returns, macro series and short interest from their own sites: `.venv/bin/python scripts/factor_files.py [french aqr q5 jkp india macro shorts names]`.

Each download is kept as it came under backend/data/factor_files/raw/<set>/<day>/, because the publishers change the past: a dollar in the French value factor from 1926 to 2005 is $25 in one file and $40 in a later one.
What the app reads is written next to it, one tidy parquet for each set. The rights stay with the publishers: the files are for the machine that fetched them and are not shipped."""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from xml.etree.ElementTree import iterparse

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
HOME = DATA / "factor_files"
TODAY = date.today().isoformat()
FRENCH = {"ff5": "F-F_Research_Data_5_Factors_2x3_daily", "ff3": "F-F_Research_Data_Factors_daily", "momentum": "F-F_Momentum_Factor_daily", "short_reversal": "F-F_ST_Reversal_Factor_daily", "long_reversal": "F-F_LT_Reversal_Factor_daily", "industries": "12_Industry_Portfolios_daily"}
AQR = {"QMJ": "Quality-Minus-Junk-Factors-Daily", "BAB": "Betting-Against-Beta-Equity-Factors-Daily", "HML Devil": "The-Devil-in-HMLs-Details-Factors-Daily"}
MACRO = ["VIXCLS", "DGS3MO", "DGS2", "DGS10", "T10YIE", "BAMLH0A0HYM2", "BAA10Y", "DCOILWTICO", "DTWEXBGS", "CPIAUCSL", "INDPRO", "UNRATE", "USREC"]


def get(url: str, name: str, group: str) -> bytes:
    """The file at `url`, kept under today's date."""
    why = ""
    for wait in (0, 3, 9):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0" if "fred" not in url else "curl/8"}), timeout=120) as answer:
                raw = answer.read()
            break
        except OSError as exc:
            why = str(exc)
            if getattr(exc, "code", 0) in (403, 404):  # not there: asking again will not help
                raise
    else:
        raise OSError(f"{name}: {why}")
    path = HOME / "raw" / group / TODAY / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def keep(name: str, table: pd.DataFrame) -> str:
    """Write a set with a `date` index, daily returns as shares."""
    table = table[~table.index.duplicated(keep="last")].sort_index().dropna(how="all")
    if table.empty:
        raise ValueError(f"{name}: nothing could be read")
    table.rename_axis("date").reset_index().to_parquet(HOME / f"{name}.parquet", index=False)
    log = HOME / "log.json"
    seen = json.loads(log.read_text()) if log.exists() else {}
    seen[name] = {"downloaded": TODAY, "from": str(table.index[0].date()), "to": str(table.index[-1].date()), "columns": len(table.columns)}
    log.write_text(json.dumps(seen, indent=1))
    return f"{name}: {len(table.columns)} columns, {table.index[0].date()} to {table.index[-1].date()}"


def french_table(text: str) -> pd.DataFrame:
    """The first table of a French file: dates as eight figures, percent, -99.99 for missing."""
    head: list[str] = []
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split(",")]
        if re.fullmatch(r"\d{8}", cells[0]):
            rows.append(cells)
        elif rows:
            break  # the next table of the file is weighted another way
        elif len(cells) > 1 and not cells[0]:
            head = cells[1:]
    t = pd.DataFrame([r[1 : len(head) + 1] for r in rows], columns=head, index=pd.to_datetime([r[0] for r in rows])).astype(float)
    return t.where(t > -99) / 100


def french() -> list[str]:
    out, parts = [], []
    (DATA / "factors_us").mkdir(parents=True, exist_ok=True)
    for key, file in FRENCH.items():
        raw = get(f"https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{file}_CSV.zip", f"{file}.zip", "french")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            text = z.read(z.namelist()[0]).decode("latin-1")
        t = french_table(text)
        if key in ("ff5", "ff3", "momentum"):  # the names the older labs read
            (DATA / "factors_us" / f"{key}_daily.csv").write_text(text)
        if key == "industries":
            out.append(keep("industries", t))
        else:
            parts.append(t if key != "ff3" else t[["Mkt-RF", "SMB", "HML", "RF"]].add_suffix(" 3"))
    return [keep("french", pd.concat(parts, axis=1, sort=True)), *out]


def sheet(raw: bytes, title: str) -> list[list[str | None]]:
    """Rows of one sheet of an Excel file, as text."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        words = []
        if "xl/sharedStrings.xml" in z.namelist():
            for _, e in iterparse(z.open("xl/sharedStrings.xml")):
                if e.tag == f"{ns}si":
                    words.append("".join(t.text or "" for t in e.iter(f"{ns}t")))
                    e.clear()
        books = [e.attrib for _, e in iterparse(z.open("xl/workbook.xml")) if e.tag == f"{ns}sheet"]
        links = {e.attrib["Id"]: e.attrib["Target"] for _, e in iterparse(z.open("xl/_rels/workbook.xml.rels")) if "Target" in e.attrib}
        rid = next(b[k] for b in books if b["name"] == title for k in b if k.endswith("}id"))
        out = []
        for _, e in iterparse(z.open("xl/" + links[rid].lstrip("/").removeprefix("xl/"))):
            if e.tag != f"{ns}row":
                continue
            row: list[str | None] = []
            for c in e.iter(f"{ns}c"):
                at = 0
                for ch in re.match(r"[A-Z]+", c.attrib["r"]).group():
                    at = at * 26 + ord(ch) - 64
                row += [None] * (at - len(row))
                v = c.find(f"{ns}v")
                row[at - 1] = None if v is None else words[int(v.text)] if c.attrib.get("t") == "s" else v.text
            out.append(row)
            e.clear()
    return out


def aqr() -> list[str]:
    parts = {}
    for name, file in AQR.items():
        rows = sheet(get(f"https://images.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/{file}.xlsx", f"{file}.xlsx", "aqr"), {"QMJ": "QMJ Factors", "BAB": "BAB Factors", "HML Devil": "HML Devil"}[name])
        top = next(i for i, r in enumerate(rows) if r and str(r[0]).upper() == "DATE")
        at = rows[top].index("USA")
        got = [(r[0], r[at]) for r in rows[top + 1 :] if r and r[0] and len(r) > at and r[at] not in (None, "")]
        days = [pd.to_datetime(d) if "/" in d or "-" in d else pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(d)) for d, _ in got]
        parts[name] = pd.Series([float(v) for _, v in got], index=days)
    return [keep("aqr", pd.DataFrame(parts))]


def q5() -> list[str]:
    page = get("https://global-q.org/factors.html", "factors.html", "q5").decode("utf-8", "ignore")
    file = max(set(re.findall(r"/uploads/[^\"']*q5_factors_daily_\d{4}\.csv", page)))
    t = pd.read_csv(io.BytesIO(get(f"https://global-q.org{file}", Path(file).name, "q5")))
    t.columns = [c.strip().upper() for c in t.columns]
    day = t.pop("DATE").astype(str) if "DATE" in t else t.pop("YEAR").astype(str) + t.pop("MONTH").astype(str).str.zfill(2) + t.pop("DAY").astype(str).str.zfill(2)
    t.index = pd.to_datetime(day)
    return [keep("q5", t / 100)]


def jkp() -> list[str]:
    out = []
    for region in ("usa", "ind"):
        raw = get(f"https://jkpfactors-data.s3.amazonaws.com/public/%5B{region}%5D_%5Ball_factors%5D_%5Bmonthly%5D_%5Bvw_cap%5D.zip", f"{region}_monthly.zip", "jkp")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            t = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))))
        out.append(keep(f"jkp_{region}", t.pivot_table(index=pd.to_datetime(t["date"]), columns="name", values="ret")))
    code = "https://raw.githubusercontent.com/bkelly-lab/ReplicationCrisis/master/GlobalFactors/"
    theme = dict(csv.reader(io.StringIO(get(f"{code}Cluster%20Labels.csv", "themes.csv", "jkp").decode())))
    rows = sheet(get(f"{code}Factor%20Details.xlsx", "details.xlsx", "jkp"), "details")
    head, said = rows[0], {}
    for r in rows[1:]:
        d = dict(zip(head, r + [None] * len(head), strict=False))
        if d["abr_jkp"]:
            said[d["abr_jkp"]] = (d["name_new"] or d["name"], d["cite"] or "", *[int(y) for y in re.findall(r"\d{4}", d["in-sample period"] or "")[:2]])
    pd.DataFrame([(k, v[0], theme.get(k, ""), v[1], v[2] if len(v) > 3 else None, v[3] if len(v) > 3 else None) for k, v in said.items()], columns=["key", "name", "theme", "paper", "first", "last"]).to_parquet(HOME / "jkp_names.parquet", index=False)
    return [*out, f"jkp_names: {len(said)}"]


def india() -> list[str]:
    page = get("https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/", "index.html", "india").decode("utf-8", "ignore")
    file = max(set(re.findall(r"DATA/[\d-]+_FourFactors_and_Market_Returns_Daily_SurvivorshipBiasAdjusted\.csv", page)))
    t = pd.read_csv(io.BytesIO(get(f"https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/{file}", Path(file).name, "india")), index_col=0, parse_dates=True)
    return [keep("india", t.apply(pd.to_numeric, errors="coerce") / 100)]


def macro() -> list[str]:
    parts = []
    for code in MACRO:
        t = pd.read_csv(io.BytesIO(get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}", f"{code}.csv", "macro")), index_col=0, parse_dates=True)
        parts.append(pd.to_numeric(t.iloc[:, 0], errors="coerce").rename(code.lower()))
    got = pd.concat(parts, axis=1, sort=True)
    cache = DATA / "parquet_cache"
    cache.mkdir(parents=True, exist_ok=True)
    got.rename_axis("Date").reset_index().to_parquet(cache / "macro_fred.parquet", index=False)  # where the older labs look
    return [keep("macro", got)]


def shorts(years: int = 3) -> list[str]:
    """Shares sold short by name, twice a month. It is known about eight working days after the settlement date it is for."""
    rows, day = [], date.today()
    while day > date.today() - timedelta(days=365 * years):
        try:
            text = get(f"https://cdn.finra.org/equity/otcmarket/biweekly/shrt{day:%Y%m%d}.csv", f"{day:%Y%m%d}.csv", "shorts").decode("utf-8", "ignore") if day.day in (13, 14, 15, 26, 27, 28, 29, 30, 31) and day.weekday() < 5 else ""
        except OSError:
            text = ""
        for r in csv.DictReader(io.StringIO(text), delimiter="|") if text else ():
            if r["marketClassCode"] in ("NYSE", "NNM", "ARCA", "BZX", "AMEX", "NASDAQ"):
                rows.append((day, r["symbolCode"], float(r["currentShortPositionQuantity"] or 0), float(r["daysToCoverQuantity"] or 0)))
        day -= timedelta(days=1)
    t = pd.DataFrame(rows, columns=["settled", "ticker", "shares_short", "days_to_cover"])
    t["known"] = pd.to_datetime(t["settled"]) + pd.offsets.BDay(9)
    t.to_parquet(HOME / "shorts.parquet", index=False)
    return [f"shorts: {t['ticker'].nunique()} names, {t['settled'].min()} to {t['settled'].max()}"]


def names() -> list[str]:
    """Sector and SEC number of the S&P 500, 400 and 600, from Wikipedia. Used where the fundamentals file is not on this machine."""
    rows = {}
    for size in (500, 400, 600):
        page = get(f"https://en.wikipedia.org/wiki/List_of_S%26P_{size}_companies", f"sp{size}.html", "names").decode("utf-8", "ignore")
        cells = [[re.sub("<.*?>", "", c).strip().replace("&amp;", "&") for c in re.findall(r"<t[dh].*?</t[dh]>", r, re.DOTALL)] for r in re.findall(r"<tr.*?</tr>", page[page.index('id="constituents"') :].split("</table>")[0], re.DOTALL)]
        head = cells[0]
        for c in cells[1:]:
            d = dict(zip(head, c, strict=False))
            rows[d["Symbol"].replace(".", "_").replace("-", "_")] = (d["Security"], d["GICS Sector"], d.get("CIK", ""), size)
    pd.DataFrame([(k, *v) for k, v in rows.items()], columns=["ticker", "name", "sector", "cik", "index"]).to_parquet(HOME / "names.parquet", index=False)
    return [f"names: {len(rows)}"]


SETS: dict[str, Callable[[], list[str]]] = {"french": french, "aqr": aqr, "q5": q5, "jkp": jkp, "india": india, "macro": macro, "shorts": shorts, "names": names}

if __name__ == "__main__":
    for want in sys.argv[1:] or SETS:
        try:
            print("\n".join(SETS[want]()), flush=True)
        except (OSError, ValueError, KeyError, StopIteration, IndexError) as exc:
            print(f"{want}: failed, {type(exc).__name__}: {exc}", flush=True)
