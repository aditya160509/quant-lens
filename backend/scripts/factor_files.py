"""Published factor returns, macro series and short interest from their own sites: `.venv/bin/python scripts/factor_files.py [french aqr q5 jkp osap india invespar macro assets shorts names world managers]`.

Each download is kept as it came under backend/data/factor_files/raw/<set>/<day>/, because the publishers change the past: a dollar in the French value factor from 1926 to 2005 is $25 in one file and $40 in a later one.
What the app reads is written next to it, one tidy parquet for each set, and what a new download changed about the past goes to changes.json. The rights stay with the publishers: the files are for the machine that fetched them and are not shipped."""

from __future__ import annotations

import csv
import io
import json
import os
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
MACRO = ["VIXCLS", "DGS3MO", "DGS2", "DGS10", "T10YIE", "BAMLH0A0HYM2", "BAA10Y", "DCOILWTICO", "DTWEXBGS", "FEDFUNDS", "CPIAUCSL", "INDPRO", "UNRATE", "USREC"]

ASSETS = ["DGS2", "DGS10", "DGS30", "BAMLH0A0HYM2", "DCOILWTICO", "DCOILBRENTEU", "DHHNGSP", "DEXUSEU", "DEXUSUK", "DEXUSAL", "DEXUSNZ", "DEXJPUS", "DEXSZUS", "DEXCAUS", "DEXSDUS", "DEXNOUS", "DEXMXUS", "DEXBZUS", "DEXSFUS", "DEXINUS", "DEXKOUS", "DEXCHUS", "DEXSIUS", "CBBTCUSD", "CBETHUSD"]


def get(url: str, name: str, group: str) -> bytes:
    """The file at `url`, kept under today's date."""
    why = ""
    for wait in (0, 3, 9):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8" if "stlouisfed" in url else "Mozilla/5.0"}), timeout=120) as answer:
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


def changed(name: str, table: pd.DataFrame, before: str) -> None:
    """What the new file says differently about days the old one had: by column, how much a dollar would have become in each, and the year that moved most."""
    path = HOME / f"{name}.parquet"
    if not path.exists() or before == TODAY:
        return
    old = pd.read_parquet(path).set_index("date").sort_index()
    days, rows = old.index.intersection(table.index), []
    for c in old.columns.intersection(table.columns):
        t = pd.DataFrame({"old": old.loc[days, c], "new": table.loc[days, c]}).dropna()
        d = t["new"] - t["old"]
        if len(t) and (d.abs() > 1e-6).any():
            years = d.groupby(t.index.year).sum()
            rows.append({"set": name, "column": str(c), "before": before, "after": TODAY, "days": int((d.abs() > 1e-6).sum()), "of": len(t), "old": float((1 + t["old"]).prod()), "new": float((1 + t["new"]).prod()), "year": int(years.abs().idxmax()), "by": float(years[years.abs().idxmax()]), "first": int(t.index[(d.abs() > 1e-6).to_numpy()][0].year)})
    file = HOME / "changes.json"
    said = json.loads(file.read_text()) if file.exists() else []
    file.write_text(json.dumps([*said, *rows][-5000:]))


def keep(name: str, table: pd.DataFrame) -> str:
    """Write a set with a `date` index, daily returns as shares."""
    table = table[~table.index.duplicated(keep="last")].sort_index().dropna(how="all")
    if table.empty:
        raise ValueError(f"{name}: nothing could be read")
    log = HOME / "log.json"
    seen = json.loads(log.read_text()) if log.exists() else {}
    changed(name, table, seen.get(name, {}).get("downloaded", ""))
    table.rename_axis("date").reset_index().to_parquet(HOME / f"{name}.parquet", index=False)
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
    for name, region, step in (("jkp_usa", "usa", "monthly"), ("jkp_ind", "ind", "monthly"), ("jkp_daily", "usa", "daily")):
        raw = get(f"https://jkpfactors-data.s3.amazonaws.com/public/%5B{region}%5D_%5Ball_factors%5D_%5B{step}%5D_%5Bvw_cap%5D.zip", f"{region}_{step}.zip", "jkp")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            t = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))))
        out.append(keep(name, t.pivot_table(index=pd.to_datetime(t["date"]), columns="name", values="ret")))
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


def osap() -> list[str]:
    """Open Source Asset Pricing (Chen and Zimmermann), CC BY 4.0: each signal's bought side less its sold one, by month."""
    base = "https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/main"
    page = json.loads(get("https://huggingface.co/api/datasets/OpenSourceAP/CrossSection/refs", "refs.json", "osap"))
    newest = max(b["name"] for b in page["branches"] if b["name"].startswith("Data-Release-"))
    base = base.replace("main", newest)
    t = pd.read_parquet(io.BytesIO(get(f"{base}/Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet", "PredictorLSretWide.parquet", "osap")))
    doc = pd.read_csv(io.BytesIO(get(f"{base}/SignalDoc.csv", "SignalDoc.csv", "osap")))
    day = next(c for c in t.columns if c.lower() in ("date", "yyyymm"))
    t.index = pd.to_datetime(t.pop(day)) + pd.offsets.MonthEnd(0)
    doc = doc[doc["Acronym"].isin(t.columns)]
    pd.DataFrame({"key": doc["Acronym"], "name": doc["LongDescription"], "theme": doc["Cat.Economic"], "paper": doc["Authors"], "year": doc["Year"], "first": doc["SampleStartYear"], "last": doc["SampleEndYear"]}).to_parquet(HOME / "osap_names.parquet", index=False)
    return [keep("osap", t.apply(pd.to_numeric, errors="coerce") / 100), f"osap: {newest}"]


INVESPAR = {"ff6": ["SMB5", "HML", "RMW", "CMA", "WML", "MF"], "low_risk_factors": None, "f2_week_high": None, "cms_portfolios": ["CMS"], "fi_factors": None}


def invespar() -> list[str]:
    """Indian factors by month from invespar.com/research. The site asks programs to stay away, so nothing is fetched: save the files you want from there by hand into factor_files/raw/invespar/ and they are read."""
    folder, parts = HOME / "raw" / "invespar", {}
    for file in sorted(folder.glob("*.csv")):
        name = file.stem
        if name not in INVESPAR:
            continue
        lines = file.read_text("utf-8-sig", "ignore").splitlines()
        top = next(i for i, x in enumerate(lines) if x.lower().startswith("date"))  # a title may stand above
        end = next((i for i, x in enumerate(lines) if i > top and not re.match(r"\d{4}-\d{2}-\d{2}", x)), len(lines))
        t = pd.read_csv(io.StringIO("\n".join(lines[top:end])), index_col=0, parse_dates=True).apply(pd.to_numeric, errors="coerce")
        for c in t.columns:
            if (INVESPAR[name] is None or c in INVESPAR[name]) and c not in parts and c.upper() not in ("RF", "RM", "MKT"):
                parts[c] = t[c] / 100
    if not parts:
        raise ValueError(f"save {', '.join(f'{n}.csv' for n in INVESPAR)} from invespar.com/research into {folder}")
    return [keep("invespar", pd.DataFrame(parts))]


def world() -> list[str]:
    """Global Factor Data for every country and region, by month. One file of about 180 MB, read and not kept."""
    out = []
    for kind in ("countries", "regions"):
        url = f"https://jkpfactors-data.s3.amazonaws.com/public/%5Ball_{kind}%5D_%5Ball_factors%5D_%5Bmonthly%5D_%5Bvw_cap%5D.zip"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=600) as answer:
            raw = answer.read()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            t = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))), usecols=["location", "name", "date", "ret"], dtype={"location": "category", "name": "category", "ret": "float32"})
        out.append(t.assign(date=pd.to_datetime(t["date"])))
    t = pd.concat(out, ignore_index=True)
    t[["location", "name"]] = t[["location", "name"]].astype("category")
    t.sort_values(["name", "location", "date"]).to_parquet(HOME / "world.parquet", index=False, row_group_size=200_000)
    log = HOME / "log.json"
    seen = json.loads(log.read_text()) if log.exists() else {}
    seen["world"] = {"downloaded": TODAY, "from": str(t["date"].min().date()), "to": str(t["date"].max().date()), "columns": int(t["location"].nunique())}
    log.write_text(json.dumps(seen, indent=1))
    return [f"world: {t['location'].nunique()} countries and regions, {t['name'].nunique()} factors"]


def india() -> list[str]:
    page = get("https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/", "index.html", "india").decode("utf-8", "ignore")
    file = max(set(re.findall(r"DATA/[\d-]+_FourFactors_and_Market_Returns_Daily_SurvivorshipBiasAdjusted\.csv", page)))
    t = pd.read_csv(io.BytesIO(get(f"https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/{file}", Path(file).name, "india")), index_col=0, parse_dates=True)
    return [keep("india", t.apply(pd.to_numeric, errors="coerce") / 100)]


def fred(codes: list[str], group: str) -> pd.DataFrame:
    parts = []
    for code in codes:
        t = pd.read_csv(io.BytesIO(get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}", f"{code}.csv", group)), index_col=0, parse_dates=True)
        parts.append(pd.to_numeric(t.iloc[:, 0], errors="coerce").rename(code.lower()))
    return pd.concat(parts, axis=1, sort=True)


def assets() -> list[str]:
    """Rates, currencies, oil, gas and crypto by day from FRED, for finding what moves them together."""
    return [keep("assets", fred(ASSETS, "assets"))]


def macro() -> list[str]:
    got = fred(MACRO, "macro")
    cache = DATA / "parquet_cache"
    cache.mkdir(parents=True, exist_ok=True)
    got.rename_axis("Date").reset_index().to_parquet(cache / "macro_fred.parquet", index=False)  # where the older labs look
    return [keep("macro", got), releases()]


def releases() -> str:
    """The day each month's inflation, output and unemployment figure first came out, from the archive of the St. Louis Fed."""
    rows = []
    for code, rid in {"cpiaucsl": 10, "indpro": 13, "unrate": 50}.items():
        said = pd.to_datetime(re.findall(r"^\d{4}-\d\d-\d\d", get(f"https://alfred.stlouisfed.org/release/downloaddates?rid={rid}&ff=txt", f"release_{rid}.txt", "macro").decode("utf-8", "ignore").replace("\r", ""), re.MULTILINE)).sort_values()
        for month in pd.period_range(said[0], said[-1], freq="M"):
            # yearly corrections come out in the first days of a month, before its figure does; employment is out on the first Friday
            after = said[said >= month.end_time.normalize() + pd.Timedelta(days=1 if code == "unrate" else 9)]
            if len(after) and (after[0] - month.end_time).days < 75:
                rows.append((code, month.start_time, after[0]))
    t = pd.DataFrame(rows, columns=["series", "month", "known"])
    t.to_parquet(HOME / "releases.parquet", index=False)
    return f"releases: {len(t)} figures, from {t['known'].min().date()}"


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


def managers() -> list[str]:
    """How many large managers hold each share, by quarter, from the SEC's 13F data sets. www.sec.gov answers programs only when they name somebody to write to: set SEC_CONTACT to your own address and the last twelve quarters are fetched, or save the form13f and cnsfails zips by hand into factor_files/raw/managers."""
    folder, who = HOME / "raw" / "managers", os.environ.get("SEC_CONTACT", "").strip()
    folder.mkdir(parents=True, exist_ok=True)
    if who:
        def ask(url: str) -> bytes:
            time.sleep(0.2)
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": f"factor-files/1.0 {who}"}), timeout=300) as answer:
                return answer.read()

        for page, want, most in (("form-13f-data-sets", r'href="([^"]*form13f[^"]*\.zip)"', 12), ("fails-deliver-data", r'href="([^"]*cnsfails[^"]*\.zip)"', 6)):
            for link in re.findall(want, ask(f"https://www.sec.gov/data-research/sec-markets-data/{page}").decode("utf-8", "ignore"))[:most]:
                file = folder / link.rsplit("/", 1)[1]
                if not file.exists():
                    file.write_bytes(ask(f"https://www.sec.gov{link}" if link.startswith("/") else link))
    codes: dict[str, str] = {}  # the lists of late deliveries give both the CUSIP and the ticker of a share
    for file in sorted(folder.glob("cnsfails*.zip")):
        with zipfile.ZipFile(file) as z:
            for line in z.read(z.namelist()[0]).decode("latin-1").splitlines()[1:]:
                cells = line.split("|")
                if len(cells) > 2 and len(cells[1]) == 9:
                    codes[cells[1]] = re.sub(r"[.\-]", "_", cells[2].strip())
    got = []
    for file in sorted(folder.glob("*form13f*.zip")):
        with zipfile.ZipFile(file) as z:
            part = lambda name, columns, z=z: pd.read_csv(z.open(next(n for n in z.namelist() if n.upper().endswith(name))), sep="\t", usecols=columns, dtype=str)
            sent = part("SUBMISSION.TSV", ["ACCESSION_NUMBER", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"])
            sent = sent[sent["SUBMISSIONTYPE"].eq("13F-HR")]
            held = part("INFOTABLE.TSV", ["ACCESSION_NUMBER", "CUSIP", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"])
        held = held[held["SSHPRNAMTTYPE"].eq("SH") & held["PUTCALL"].isna()].merge(sent, on="ACCESSION_NUMBER")
        held["ticker"] = held["CUSIP"].str.upper().map(codes)
        got.append(held.dropna(subset=["ticker"]).assign(end=lambda t: pd.to_datetime(t["PERIODOFREPORT"], format="mixed", dayfirst=False), shares=lambda t: pd.to_numeric(t["SSHPRNAMT"], errors="coerce"))[["ticker", "end", "CIK", "shares"]])
    if not got or not codes:
        raise ValueError(f"set SEC_CONTACT to your own address, or save the form13f and cnsfails zips from sec.gov into {folder}")
    t = pd.concat(got).drop_duplicates(["ticker", "end", "CIK"], keep="last")
    whole = t.groupby("end")["CIK"].nunique()
    whole = whole[whole > 0.2 * whole.max()]  # late filings for older quarters are not a quarter
    out = t.groupby(["ticker", "end"], as_index=False).agg(holders=("CIK", "nunique"), shares=("shares", "sum"))
    out = out[out["end"].isin(whole.index)].assign(managers=lambda x: x["end"].map(whole), known=lambda x: x["end"] + pd.Timedelta(days=46))
    out.to_parquet(HOME / "managers.parquet", index=False)
    return [f"managers: {out['ticker'].nunique()} shares, {len(whole)} quarters"]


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


SETS: dict[str, Callable[[], list[str]]] = {"french": french, "aqr": aqr, "q5": q5, "jkp": jkp, "osap": osap, "india": india, "invespar": invespar, "macro": macro, "assets": assets, "shorts": shorts, "names": names, "world": world, "managers": managers}

if __name__ == "__main__":
    for want in sys.argv[1:] or SETS:
        try:
            print("\n".join(SETS[want]()), flush=True)
        except (OSError, ValueError, KeyError, StopIteration, IndexError) as exc:
            print(f"{want}: failed, {type(exc).__name__}: {exc}", flush=True)
