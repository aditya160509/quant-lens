"""Reads holdings, trades or a return series from pasted text, CSV or Excel. Nothing is saved: the answer says how each line was read and what was not understood."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
import zipfile
from collections import Counter
from difflib import get_close_matches
from xml.etree import ElementTree

import pandas as pd

from .data_loader import normalize_symbol

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
COLUMNS = {
    "date": ("date", "trade date", "run date", "transaction date", "settlement date", "activity date", "time", "datetime", "process date"),
    "kind": ("action", "type", "transaction type", "activity", "side", "trans code", "transaction", "buy/sell", "activity type", "description action"),
    "ref": ("ticker", "symbol", "instrument", "security", "stock", "asset", "holding", "code", "fund", "ticker symbol"),
    "shares": ("shares", "quantity", "qty", "units", "no. of shares", "number of shares", "share", "position", "qty (quantity)", "contracts"),
    "price": ("price", "price ($)", "trade price", "unit price", "price per share", "execution price", "avg. price", "fill price", "price / share"),
    "amount": ("amount", "amount ($)", "net amount", "total", "total amount", "proceeds", "net", "cash amount"),
    "value": ("value", "market value", "current value", "mkt val (market value)", "mkt value", "position value", "balance", "equity", "total value"),
    "weight": ("weight", "%", "allocation", "percent", "% of account", "percent of account", "% of portfolio", "% of acct (% of account)", "portfolio %", "weight %", "pct", "share of portfolio"),
    "cost": ("cost", "avg cost", "average cost", "cost per share", "avg price", "average price", "unit cost", "cost/share", "average cost basis", "purchase price", "avg cost/share", "buy price"),
    "cost_total": ("cost basis", "cost basis total", "total cost", "book value", "cost basis ($)", "total cost basis", "book cost"),
    "target": ("target", "target %", "target weight", "goal"),
    "group": ("group", "asset class", "category", "class", "sector", "security type", "asset type"),
    "account": ("account", "account name", "account number", "portfolio"),
    "fee": ("fee", "fees", "commission", "commission ($)", "fees ($)", "fees & comm", "commissions", "charges", "comm/fee"),
    "return": ("return", "returns", "daily return", "ret", "pct change", "change %"),
    "level": ("nav", "level", "index", "close", "adj close", "price level"),
}
_NAMES = {alias: key for key, aliases in COLUMNS.items() for alias in aliases}
_CASH = {"CASH", "USD", "$$", "CASH & CASH INVESTMENTS", "CASH AND CASH INVESTMENTS", "MONEY MARKET", "SPAXX", "SPAXX**", "FDRXX", "FDRXX**", "FZFXX", "FCASH", "FCASH**", "SWVXX", "SNVXX", "VMFXX", "VMRXX", "CORE**", "CASH BALANCE"}
_TOTALS = ("TOTAL", "ACCOUNT TOTAL", "GRAND TOTAL", "PENDING ACTIVITY", "SUBTOTAL")
_KINDS = [  # first match wins, so the longer meanings come first
    (r"reinvest", "buy"), (r"dividend|\bdiv\b|distribution|cdiv", "dividend"), (r"interest", "interest"), (r"tax|withholding", "tax"),
    (r"\bfee\b|commission|charge", "fee"), (r"withdraw|cash out|transfer out|ach out|wire out|disbursement", "withdraw"),
    (r"deposit|contribution|transfer in|cash in|ach in|wire in|funds received|\bach\b|electronic funds", "deposit"), (r"opening|open(ing)? balance|journal|transferred in|received", "open"),
    (r"bought|buy|purchase|\bb\b|^bot$", "buy"), (r"sold|sell|sale|\bs\b|^sld$", "sell"),
]


def number(text: str | float | None) -> float | None:
    """Reads 1,234.5, (12), 12%, $5, 1.234,5 and 1 234,5. None when it is not a number."""
    if text is None or isinstance(text, (int, float)):
        return None if text is None or math.isnan(text) else float(text)
    s = str(text).strip().replace("\u2212", "-").replace("\xa0", " ")
    if s in ("", "-", "--", "n/a", "N/A"):
        return None
    negative = s.startswith("(") and s.endswith(")") or s.endswith("-")
    s = re.sub(r"(?i)usd|eur|gbp|shares|sh$|[$€£%()+\s']", "", s).rstrip("-")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?|-?\d+,\d{1,2}|-?0,\d+", s):
        s = s.replace(".", "").replace(",", ".")
    s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return -abs(v) if negative else v


def _sheet(data: bytes) -> list[list[str]]:
    """The first sheet of an .xlsx file, with the standard library only."""
    space = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:
            raise ValueError("The workbook is too large once opened")
        names = z.namelist()
        first = next((n for n in sorted(names) if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), None)
        if first is None:
            raise ValueError("The workbook has no sheet")

        def read(name):
            raw = z.read(name)
            if b"<!DOCTYPE" in raw[:2000]:
                raise ValueError("The workbook is not a plain Excel file")
            return ElementTree.fromstring(raw)

        shared = ["".join(t.text or "" for t in si.iter(f"{space}t")) for si in read("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
        dated: set[int] = set()
        if "xl/styles.xml" in names:
            styles = read("xl/styles.xml")
            custom = {int(f.get("numFmtId", 0)) for f in styles.iter(f"{space}numFmt") if re.search(r"[dy]", re.sub(r'"[^"]*"|\[[^\]]*\]', "", f.get("formatCode", "")), re.IGNORECASE)}
            cells = styles.find(f"{space}cellXfs")
            dated = {i for i, xf in enumerate([] if cells is None else cells) if int(xf.get("numFmtId", 0)) in {14, 15, 16, 17, 22} | custom}
        rows = []
        for row in read(first).iter(f"{space}row"):
            cells: dict[int, str] = {}
            for c in row.iter(f"{space}c"):
                letters = re.match(r"[A-Z]+", c.get("r", "A"))
                at = 0
                for ch in letters.group() if letters else "A":
                    at = at * 26 + ord(ch) - 64
                v = c.find(f"{space}v")
                text = v.text if v is not None else "".join(t.text or "" for t in c.iter(f"{space}t"))
                if c.get("t") == "s" and text:
                    text = shared[int(text)]
                elif int(c.get("s", 0)) in dated and text:
                    text = str((pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(text))).date())
                cells[at - 1] = text or ""
            rows.append([cells.get(i, "") for i in range(min(max(cells, default=-1) + 1, 200))])
            if len(rows) > MAX_ROWS:
                raise ValueError(f"At most {MAX_ROWS:,} rows")
        return rows


def cells(data: bytes | str) -> list[list[str]]:
    if isinstance(data, bytes):
        if len(data) > MAX_BYTES:
            raise ValueError("Files go up to 5 MB")
        if data[:4] == b"PK\x03\x04":
            return _sheet(data)
        if data[:4] == b"\xd0\xcf\x11\xe0":
            raise ValueError("This is an old Excel file (.xls). Save it as .xlsx or CSV.")
        for enc in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("The text in this file could not be read")
    else:
        text = data
    lines = [x for x in text.splitlines() if x.strip()]
    if len(lines) > MAX_ROWS:
        raise ValueError(f"At most {MAX_ROWS:,} rows")
    if not lines:
        raise ValueError("There is nothing here")
    counts = {d: sum(x.count(d) for x in lines) for d in "\t;|"}
    sep = max(counts, key=counts.get)
    if counts[sep] >= len(lines) * 0.5:
        return [[c.strip() for c in r] for r in csv.reader(lines, delimiter=sep)]
    if sum(bool(re.search(r",", re.sub(r"\d,\d{3}(?!\d)", "", x))) for x in lines) >= len(lines) * 0.5:
        return [[c.strip() for c in r] for r in csv.reader(lines)]
    return [re.split(r"\s*[:=]\s*|\s+", x.strip()) for x in lines]


def _header(rows: list[list[str]]) -> tuple[int, dict[str, int]]:
    """The first line that names two or more columns we know. Brokers put titles above it."""
    for i, row in enumerate(rows[:25]):
        found: dict[str, int] = {}
        for j, c in enumerate(row):
            key = _NAMES.get(re.sub(r"\s+", " ", str(c).strip().lower().strip('"*:')))
            if key and key not in found:
                found[key] = j
        if len(found) >= 2 or (len(found) == 1 and len(row) <= 2 and i == 0 and number(row[-1]) is None):
            return i, found
    return -1, {}


def _symbol(text: str, known: set[str]) -> tuple[str | None, str]:
    """The ref for a written name, or None with the reason."""
    own = str(text).strip()
    if own.split("@")[0] in known:  # a strategy, a portfolio or a series, as this app writes it
        return own, ""
    raw = own.upper().strip("*").strip()
    raw = raw.split(":")[-1] if ":" in raw and len(raw) < 20 else raw  # NYSE:KO
    ref = normalize_symbol(raw.replace("/", "_"))
    if ref in known:
        return ref, ""
    if (short := ref.split(" ")[0]) in known and " " in ref:
        return short, ""
    near = get_close_matches(ref, known, 1, 0.75) if len(ref) > 2 else []
    return None, f"No prices for {raw[:24]}" + (f". Did you mean {near[0].replace('_', '-')}?" if near else "")


def read(data: bytes | str, known: set[str], reading: str | None = None) -> dict:
    """How the text was understood: `holdings`, `trades` or `series`, with its rows and the lines left out."""
    rows = cells(data)
    at, cols = _header(rows)
    body = [(i + 1, r) for i, r in enumerate(rows) if i > at and any(str(c).strip() for c in r)]
    if not body:
        raise ValueError("There is nothing under the column names")

    def cell(r, key):
        j = cols.get(key)
        return r[j] if j is not None and j < len(r) else None

    if at < 0:
        cols = _guess(body)
    if "date" in cols and "ref" not in cols and ({"return", "level", "price", "value"} & set(cols)):
        return _series(body, cell, cols)
    if "date" in cols and ("kind" in cols or "shares" in cols or "amount" in cols):
        return _trades(body, cell, known)
    if "ref" not in cols:
        raise ValueError("No column of tickers was found. Name one Ticker or Symbol.")
    return _holdings(body, cell, cols, known, reading)


def _guess(body) -> dict[str, int]:
    """Without column names: words are tickers, the first numbers the size, dates make it trades or a series."""
    width = Counter(len(r) for _, r in body).most_common(1)[0][0]
    cols: dict[str, int] = {}
    sample = [r for _, r in body if len(r) == width][:50]
    for j in range(width):
        col = [str(r[j]) for r in sample]
        if "date" not in cols and all(re.search(r"\d{4}-\d\d|\d+/\d+/\d+", c) for c in col):
            cols["date"] = j
        elif all(number(c) is not None for c in col):
            size = "return" if "date" in cols and "ref" not in cols else "shares"
            key = size if size not in cols else "price" if "date" in cols else "cost"
            cols.setdefault(key, j)
        elif "ref" not in cols and all(number(c) is None for c in col):
            lower = [c.lower() for c in col]
            is_kind = all(any(re.search(p, c) for p, _ in _KINDS) for c in lower)
            cols.setdefault("kind" if is_kind else "ref", j)
    if "shares" in cols and any("%" in str(r[cols["shares"]]) for r in sample):
        cols["weight"] = cols.pop("shares")
    elif "shares" in cols and any("$" in str(r[cols["shares"]]) for r in sample):
        cols["value"] = cols.pop("shares")
    return cols


def _holdings(body, cell, cols, known, reading) -> dict:
    out: dict[tuple[str, str], dict] = {}
    problems, cash, raw = [], 0.0, []
    size = reading if reading in ("shares", "value", "weight") else next((k for k in ("shares", "value", "weight") if k in cols), None)
    source = size if size in cols else next((k for k in ("shares", "value", "weight") if k in cols), None)
    if source is None:
        raise ValueError("No column of shares, values or weights was found")
    for line, r in body:
        name = str(cell(r, "ref") or "").strip()
        if not name or name.upper().startswith(_TOTALS) or len(name) > 60:
            continue
        n = number(cell(r, source))
        if name.upper() in _CASH or name.upper().startswith("CASH"):
            v = number(cell(r, "value")) if size == "shares" and "value" in cols else n
            cash += v or 0.0
            continue
        if n is None:
            problems.append({"line": line, "text": name, "why": f"No {'weight' if source == 'weight' else source} given"})
            continue
        ref, why = _symbol(name, known)
        if ref is None:
            problems.append({"line": line, "text": name, "why": why})
            continue
        cost, total = number(cell(r, "cost")), number(cell(r, "cost_total"))
        shares = number(cell(r, "shares"))
        if cost is None and total is not None and shares:
            cost = abs(total / shares)
        raw.append((ref, n, cost, number(cell(r, "target")), str(cell(r, "group") or "").strip()[:60], str(cell(r, "account") or "").strip()[:60]))
    if not raw and not cash:
        return {"kind": "holdings", "reading": size, "rows": [], "cash": 0, "problems": problems}
    total = sum(x[1] for x in raw) + cash
    if reading is None and size == "shares" and "cost" not in cols and "value" not in cols and (abs(total - 100) < 0.51 or abs(total - 1) < 0.0051) and (len(raw) > 1 or cash):
        size = "weight"  # numbers without a name that add up to 100 are percentages
    scale = 1.0
    if size == "weight":
        scale = 100.0 if total > 2.5 else 1.0
        if abs(total / scale - 1) < 0.02:
            scale = total  # rounded percentages are made to add up
    targets = [x[3] for x in raw if x[3] is not None]
    per = 100.0 if targets and max(map(abs, targets)) > 1.5 else 1.0
    for ref, n, cost, target, group, account in raw:
        have = out.setdefault((ref, account), {"ref": ref, size: 0.0, "cost": None, "target": None, "group": group, "account": account, "_paid": 0.0, "_with": 0.0})
        have[size] += n / scale
        if cost is not None and size == "shares":
            have["_paid"] += cost * n
            have["_with"] += n
            have["cost"] = have["_paid"] / have["_with"] if have["_with"] else None
        if target is not None:
            have["target"] = (have["target"] or 0) + target / per
    rows = [{k: v for k, v in h.items() if not k.startswith("_")} for h in out.values()]
    return {"kind": "holdings", "reading": size, "rows": rows, "cash": cash / scale, "problems": problems}


def _dates(values: list[str]) -> list[str | None]:
    """Dates as ISO text. Day first only when some date cannot be month first."""
    text = [re.sub(r"\s+as of.*", "", str(v or "").strip(), flags=re.IGNORECASE) for v in values]
    first = [m.groups() for t in text if (m := re.match(r"(\d{1,2})[/.](\d{1,2})[/.]\d{2,4}", t))]
    day_first = any(int(a) > 12 for a, _ in first) and not any(int(b) > 12 for _, b in first)
    return [None if pd.isna(d := pd.to_datetime(t, errors="coerce", dayfirst=day_first)) else str(d.date()) for t in text]


def _trades(body, cell, known) -> dict:
    rows, problems, seen = [], [], Counter()
    dates = _dates([cell(r, "date") for _, r in body])
    for (line, r), day in zip(body, dates):
        text = " ".join(str(c) for c in r if c)[:80]
        if day is None:
            if any(number(c) is not None for c in r):
                problems.append({"line": line, "text": text, "why": "No date"})
            continue
        shares, price, amount, fee = (number(cell(r, k)) for k in ("shares", "price", "amount", "fee"))
        word = str(cell(r, "kind") or "").strip().lower()
        kind = next((k for p, k in _KINDS if re.search(p, word)), None)
        if kind is None and not word and shares:
            kind = "buy" if shares > 0 else "sell"
        if kind is None:
            problems.append({"line": line, "text": text, "why": f"Not a trade we know: {word[:30] or 'no action'}"})
            continue
        name, ref = str(cell(r, "ref") or "").strip(), ""
        if kind in ("buy", "sell", "open", "dividend") and name:
            if name.upper() in _CASH:
                continue
            ref_or, why = _symbol(name, known)
            if ref_or is None:
                problems.append({"line": line, "text": name, "why": why})
                continue
            ref = ref_or
        shares, amount, fee = abs(shares or 0), abs(amount or 0), abs(fee or 0)
        if kind in ("buy", "sell", "open"):
            if not ref or not shares:
                problems.append({"line": line, "text": text, "why": "No ticker" if not ref else "No number of shares"})
                continue
            price = abs(price or 0) or (abs(amount - (fee if kind == "buy" else -fee)) / shares if amount else 0)
            if not price:
                problems.append({"line": line, "text": text, "why": "No price or amount"})
                continue
            amount = shares * price
        elif not amount:
            amount = shares * abs(price or 0)
            if not amount:
                continue
        account = str(cell(r, "account") or "").strip()[:60]
        key = f"{day}|{kind}|{ref}|{shares:.6f}|{price or 0:.6f}|{amount:.2f}|{account}"
        seen[key] += 1
        rows.append({"id": hashlib.sha256(f"{key}|{seen[key]}".encode()).hexdigest()[:16], "date": day, "kind": kind, "ref": ref, "shares": shares, "price": price or 0, "amount": amount, "fee": fee if kind in ("buy", "sell") else 0, "split": 1, "account": account})
    rows.sort(key=lambda t: t["date"])
    return {"kind": "trades", "rows": rows, "cash": 0, "problems": problems}


def _series(body, cell, cols) -> dict:
    key = next(k for k in ("return", "level", "price", "value") if k in cols)
    dates = _dates([cell(r, "date") for _, r in body])
    pairs = {d: v for (_, r), d in zip(body, dates) if d and (v := number(cell(r, key))) is not None}
    s = pd.Series(pairs).sort_index()
    if len(s) < 20:
        raise ValueError("A return series needs 20 or more dated rows")
    if key == "return" and (s.abs().median() > 5 or (s > 20).all()):
        key = "level"
    if key == "return":
        r = s / 100 if any("%" in str(cell(row, "return")) for _, row in body[:20]) or s.abs().quantile(0.9) > 0.5 else s
    else:
        if (s <= 0).any():
            raise ValueError("Prices must be above zero")
        r = s.pct_change().iloc[1:]
    if (r <= -1).any() or r.abs().max() > 5:
        raise ValueError("Some returns are below -100% or above 500%")
    return {"kind": "series", "rows": [], "dates": list(r.index), "returns": [float(x) for x in r], "cash": 0, "problems": []}


SPLITS = (0.02, 0.04, 0.05, 0.1, 0.125, 0.2, 0.25, 1 / 3, 0.5, 1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 21, 25, 28, 30, 40, 50, 60, 100)


def split_hint(price: float, adjusted: float, years: float) -> float:
    """Shares today for each share then. Prices here are adjusted for splits and dividends, so a price paid far above the adjusted one means a split. Dividends of up to 4.5% a year explain the rest."""
    ratio = price / adjusted if adjusted > 0 and price > 0 else 1.0
    if 0.9 <= ratio <= 1.06 * math.exp(0.045 * years):
        return 1.0
    usual = ratio / math.exp(0.015 * years)
    best = min(SPLITS, key=lambda s: abs(math.log(usual / s)))
    return float(best) if abs(math.log(usual / best)) < 0.25 else 1.0
