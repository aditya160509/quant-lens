"""Prices within the day and long daily history from Yahoo, asked for once and kept on disk, so that history grows with use. Nothing is made up: a name it does not know has no bars."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from pathlib import Path
from threading import Lock, RLock
from typing import Any

import numpy as np
import pandas as pd

from app.services.portfolio_v2.core.data_loader import BACKEND_DATA

HOME = BACKEND_DATA / "chart_bars"
URL = "https://query1.finance.yahoo.com/v8/finance"
COLUMNS = ("open", "high", "low", "close", "volume")
SPAN = {"1m": "7d", "5m": "60d", "60m": "730d", "1d": ""}  # the most it gives in one answer
FRESH = {"1m": 45, "5m": 120, "60m": 600, "1d": 1800}  # seconds before it is asked again
_LOCKS: dict[str, Lock] = {}
_GUARD = RLock()
_READ: OrderedDict[tuple, pd.DataFrame] = OrderedDict()
_ASKED: dict[str, float] = {}
_META: dict[str, dict[str, Any]] = {}


def spelled(name: str) -> str:
    """A name as Yahoo writes it: BRK.B and BRK_B are BRK-B there, and a mark such as .NS stays."""
    if re.search(r"[=^]|-USD$", name) or re.search(r"\.[A-Z]{1,3}$", name) and not re.search(r"\.[A-DK]$", name):
        return name
    return re.sub(r"[._]", "-", name)


def _get(path: str) -> Any:
    q = urllib.request.Request(f"{URL}/{path}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(q, timeout=15) as r:
        return json.load(r)


def _file(name: str, size: str) -> Path:
    return HOME / f"{re.sub(r'[^A-Z0-9^=.-]', '_', spelled(name))}.{size}.parquet"


def _answer(name: str, size: str, query: str) -> tuple[pd.DataFrame, dict[str, Any], dict[str, Any]]:
    r = _get(f"chart/{urllib.parse.quote(spelled(name))}?interval={size}&includePrePost={'false' if size == '1d' else 'true'}&events=div%2Csplit&{query}")["chart"]["result"][0]
    if not r.get("timestamp"):
        return pd.DataFrame(columns=["time", *COLUMNS]), r["meta"], {}
    q = r["indicators"]["quote"][0]
    t = pd.DataFrame({"time": np.array(r["timestamp"], np.int64) * 1000, **{k: np.array(q[k], np.float64) for k in COLUMNS}})
    if size == "1d":
        t["adjusted"] = np.array(r["indicators"].get("adjclose", [{"adjclose": q["close"]}])[0]["adjclose"], np.float64)
        zone = r["meta"]["exchangeTimezoneName"]
        t["time"] = pd.to_datetime(t["time"], unit="ms", utc=True).dt.tz_convert(zone).dt.tz_localize(None).dt.normalize().astype("datetime64[ms]").astype(np.int64)
    return t[t["close"] > 0], r["meta"], r.get("events", {})


def _keep(name: str, meta: dict[str, Any], events: dict[str, Any] | None = None) -> None:
    p = HOME / f"{_file(name, 'x').name.removesuffix('.x.parquet')}.json"
    known = about(name) if p.exists() else {}
    known |= {k: meta[k] for k in ("exchangeTimezoneName", "instrumentType", "longName", "shortName", "fullExchangeName", "currency", "priceHint", "firstTradeDate") if meta.get(k) is not None}
    if events is not None:
        known["dividends"] = sorted((e["date"], e["amount"]) for e in events.get("dividends", {}).values())
        known["splits"] = sorted((e["date"], e["numerator"], e["denominator"]) for e in events.get("splits", {}).values())
    p.write_text(json.dumps(known))
    _META[name] = known


def about(name: str) -> dict[str, Any]:
    """What Yahoo said about the name when it was asked: its exchange, zone, currency, dividends and splits."""
    if name not in _META:
        p = HOME / f"{_file(name, 'x').name.removesuffix('.x.parquet')}.json"
        _META[name] = json.loads(p.read_text()) if p.exists() else {}
    return _META[name]


def _read(p: Path) -> pd.DataFrame | None:
    if not p.exists():
        return None
    key = (str(p), p.stat().st_mtime_ns)
    with _GUARD:
        if key in _READ:
            _READ.move_to_end(key)
            return _READ[key]
    t = pd.read_parquet(p)
    with _GUARD:
        _READ[key] = t
        while len(_READ) > 60:
            _READ.popitem(last=False)
    return t


def bars(name: str, size: str, ask: bool = True) -> pd.DataFrame | None:
    """Every bar held of a size, by its opening in UTC milliseconds, after asking for newer ones when the last answer is old. None when there never was one."""
    p = _file(name, size)
    with _GUARD:
        lock = _LOCKS.setdefault(str(p), Lock())
    with lock:
        have = _read(p)
        since = _ASKED.get(str(p)) or (p.stat().st_mtime if have is not None else 0)
        if not ask or time.time() - since < FRESH[size]:
            return have
        _ASKED[str(p)] = time.time()
        try:
            if size == "1d":
                t, meta, events = _answer(name, size, f"period1=-2208988800&period2={int(time.time()) + 86400}")
                got = [t]
            elif size == "1m" and have is None:  # a month, a week at a time
                now, got, events = int(time.time()), [], None
                for k in range(4):
                    t, meta, _ = _answer(name, size, f"period1={now - (k + 1) * 7 * 86400 + 3600}&period2={now - k * 7 * 86400}")
                    got.append(t)
            else:
                t, meta, events = _answer(name, size, f"range={SPAN[size] if have is None or time.time() - since > 3 * 86400 else '5d'}")
                got = [t]
        except (OSError, KeyError, TypeError, IndexError, ValueError):
            return have
        new = pd.concat(got)
        if new.empty:
            return have
        HOME.mkdir(parents=True, exist_ok=True)
        _keep(name, meta, events if size == "1d" else None)
        if have is not None and size != "1d":  # a day's history is given whole every time, with its adjustments
            new = pd.concat([have, new])
        new = new.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)
        draft = p.with_suffix(".tmp")
        new.to_parquet(draft, index=False)
        draft.replace(p)
        return new


_QUOTES: dict[str, tuple[float, dict[str, Any]]] = {}


def quotes(names: list[str]) -> dict[str, dict[str, Any]]:
    """The last price of each name, the close before and today's line, a minute old at most. Names without an answer are left out."""
    now, out, want = time.time(), {}, []
    for n in names:
        at, q = _QUOTES.get(n, (0.0, {}))
        if now - at < 60:
            if q:
                out[n] = q
        else:
            want.append(n)
    for k in range(0, len(want), 20):
        some = {spelled(n): n for n in want[k : k + 20]}
        try:
            got = _get(f"spark?symbols={urllib.parse.quote(','.join(some))}&range=1d&interval=15m")
        except (OSError, ValueError):
            got = {}
        for s, n in some.items():
            r = got.get(s) or {}
            line = [x for x in r.get("close") or [] if x]
            q = {"last": line[-1], "before": r.get("chartPreviousClose") or r.get("previousClose"), "line": line, "at": (r.get("timestamp") or [0])[-1] * 1000} if line else {}
            _QUOTES[n] = (now, q)
            if q:
                out[n] = q
    return out


def find(text: str) -> list[dict[str, str]]:
    """Names beyond those held here, by Yahoo's own search."""
    try:
        q = urllib.request.Request(f"https://query1.finance.yahoo.com/v1/finance/search?q={urllib.parse.quote(text)}&quotesCount=12&newsCount=0", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(q, timeout=8) as r:
            got = json.load(r).get("quotes", [])
    except (OSError, ValueError, urllib.error.URLError):
        return []
    return [{"symbol": x["symbol"], "name": x.get("longname") or x.get("shortname") or x["symbol"], "kind": x.get("quoteType", "").lower(), "exchange": x.get("exchDisp", "")} for x in got if x.get("symbol") and x.get("quoteType") in ("EQUITY", "ETF", "INDEX", "CURRENCY", "CRYPTOCURRENCY", "FUTURE", "MUTUALFUND")]
