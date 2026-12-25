"""What can be charted and where its bars come from: names held here, Yahoo's own, our factors, portfolios and volatility readings, and formulas of any of them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from app.services.factor_lab.core import market
from app.services.portfolio_v2.core import data_loader
from app.services.vol_lab.core import files

from . import yahoo

LINES = ("F:", "P:", "V:")  # one value a day, made by our own labs
SHORT = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN", "SPX": "^GSPC", "NDX": "^NDX", "DJI": "^DJI", "RUT": "^RUT", "VIX": "^VIX", "DXY": "DX-Y.NYB", "BTC": "BTC-USD", "ETH": "ETH-USD", "GOLD": "GC=F", "SILVER": "SI=F", "OIL": "CL=F", "NATGAS": "NG=F", "ES": "ES=F", "NQ": "NQ=F", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "JPY=X", "USDINR": "INR=X"}
KINDS = {"share": "Shares", "fund": "Funds", "index": "Indices", "money": "Currencies", "goods": "Futures", "coin": "Crypto", "india": "India", "factor": "Factors", "portfolio": "My portfolios", "reading": "Volatility"}
OF_YAHOO = {"EQUITY": "share", "ETF": "fund", "MUTUALFUND": "fund", "INDEX": "index", "CURRENCY": "money", "CRYPTOCURRENCY": "coin", "FUTURE": "goods"}
WORD = re.compile(r"\s*(?:(\d+(?:\.\d+)?)(?![A-Z0-9^=.])|([FPV]:[A-Z0-9_^=]+|\^?[A-Z0-9][A-Z0-9.&_]*(?:-USDT?(?![A-Z])|-[A-Z](?![A-Z0-9])|=[XF]|-Y\.NYB)?)|([-+*/()]))")


@lru_cache(maxsize=2)
def _world(stamp: tuple) -> dict[str, tuple[str, str, str]]:
    """Names of the volatility files: spelling to name, kind and currency."""
    t = files.table("prices")[["ticker", "name", "family", "currency"]].drop_duplicates("ticker")
    return {str(r.ticker): (str(r.name) if str(r.name) not in ("", "nan") else str(r.ticker), str(r.family), str(r.currency)) for r in t.itertuples(index=False, name="R")} if len(t) else {}


def world() -> dict[str, tuple[str, str, str]]:
    return _world(files.stamp("prices")) if files.path("prices").exists() else {}


@lru_cache(maxsize=1)
def _held(version: Any) -> frozenset[str]:
    return frozenset(data_loader.available_symbols())


def held() -> frozenset[str]:
    return _held(data_loader.source_version())


def clean(text: str) -> str:
    """A name as it is kept here. BRK.B, BRK-B and BRK_B are one."""
    s = re.sub(r"^[A-Z]+:(?=[A-Z^])", lambda m: m[0] if m[0] in LINES else "", text.strip().upper())
    s = SHORT.get(s, s)
    if s.startswith(LINES):
        return s
    dashed = re.sub(r"[_.](?=[A-DK]$)", "-", s)
    return dashed if re.search(r"-[A-DK]$", dashed) else s


def ours(name: str) -> str | None:
    """The spelling of the daily price file, when it holds the name."""
    s = name.replace("-", "_").replace(".", "_")
    return s if s in held() else None


@dataclass(frozen=True)
class Term:
    kind: str  # number, name or sign
    text: str


def terms(text: str) -> list[Term]:
    """A formula in parts. A name alone is one part."""
    s, at, out = text.strip().upper(), 0, []
    while at < len(s):
        m = WORD.match(s, at)
        if not m or m.end() == at:
            raise ValueError(f"This could not be read: {text}")
        out.append(Term("number", m[1]) if m[1] else Term("name", clean(m[2])) if m[2] else Term("sign", m[3]))
        at = m.end()
    return out


def formula(text: str) -> bool:
    return any(t.kind == "sign" for t in terms(text))


def label(name: str) -> tuple[str, str]:
    """The name for the reader, and its kind."""
    if name.startswith("F:"):
        from app.services.factor_lab.core import symbols

        return symbols.label(name), "factor"
    if name.startswith("P:"):
        from app.services.studio_v3.core.data import own_symbols

        return own_symbols().get(name, (name[2:], ""))[0], "portfolio"
    if name.startswith("V:"):
        from app.services.vol_lab.core import symbols

        return next((x["name"] for x in symbols.matching(name) if x["symbol"] == name), name[2:]), "reading"
    if name in world():
        n, family, _ = world()[name]
        return n, family
    if s := ours(name):
        return market.known_names().get(s, (yahoo.about(name).get("longName") or s.replace("_", "-"), ""))[0], "fund" if market.kind(s) == "fund" else "share"
    a = yahoo.about(name)
    return a.get("longName") or a.get("shortName") or name, OF_YAHOO.get(a.get("instrumentType", ""), "share")


@lru_cache(maxsize=2)
def _everything(version: Any, stamp: tuple) -> list[dict[str, str]]:
    out = [{"symbol": (s := t.replace("_", "-")), "name": (x := label(s))[0], "kind": x[1]} for t in data_loader.available_symbols()]
    return out + [{"symbol": t, "name": n, "kind": k} for t, (n, k, _) in world().items() if t.replace("-", "_") not in held()]


def everything() -> list[dict[str, str]]:
    """Every name with prices here."""
    return _everything(data_loader.source_version(), files.stamp("prices"))


def search(text: str, kind: str = "", limit: int = 40) -> list[dict[str, str]]:
    """Names that fit, the closest spelling first; our own lines, and beyond them Yahoo's when little was found here."""
    w = text.strip().upper()
    rows = everything()
    if w:
        short = SHORT.get(w)
        rank = lambda r: 0 if r["symbol"] in (w, short) else 1 if r["symbol"].startswith(w) else 2 if r["name"].upper().startswith(w) else 3 if w in r["symbol"] or w in r["name"].upper() else 9
        scored = sorted(((k, len(r["symbol"]) if k == 1 else 0, i) for i, r in enumerate(rows) if (k := rank(r)) < 9))
        rows = [rows[i] for _, _, i in scored]
    if w or kind in ("factor", "portfolio", "reading"):
        from app.services.factor_lab.core import symbols as factors
        from app.services.studio_v3.core.data import own_symbols
        from app.services.vol_lab.core import symbols as readings

        rows += [{"symbol": s, "name": n, "kind": "portfolio"} for s, (n, _) in own_symbols().items() if not w or w in s or w in n.upper()]
        rows += [x | {"kind": "factor"} for x in factors.matching(w or "F:")][:20 if w else limit] + [x | {"kind": "reading"} for x in readings.matching(w or "V:")][:20 if w else limit]
    if kind:
        rows = [r for r in rows if r["kind"] == kind]
    if len(w) > 1 and len(rows) < 8:
        have = {r["symbol"] for r in rows}
        rows += [r for x in yahoo.find(text) if x["symbol"] not in have and (not kind or OF_YAHOO.get(x["kind"].upper()) == kind) for r in [{"symbol": x["symbol"], "name": x["name"], "kind": OF_YAHOO.get(x["kind"].upper(), "share"), "exchange": x["exchange"]}]]
    return list({r["symbol"]: r for r in rows}.values())[:limit]
