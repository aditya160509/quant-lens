"""One table of daily returns for whatever a portfolio holds: shares and funds, Studio strategies, other portfolios and the reader's own series.

Prices are adjusted for splits and dividends, so a return here is the total return. A strategy, a portfolio or a series gets a price of its own that starts at 100."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from . import data_loader, ledger, store
from .simulate import Rules, simulate

MARKET = ("SPY", "VTI", "QQQ")
CASH = ("BIL", "SHV", "SGOV")
SEARCHED = 2000
_CACHE: OrderedDict[tuple, pd.DataFrame] = OrderedDict()
_LOCK = threading.Lock()


def kind(ref: str) -> str:
    return {"s:": "strategy", "p:": "portfolio", "x:": "series", "F:": "factor"}.get(ref[:2], "asset")


def known() -> set[str]:
    return set(data_loader.available_symbols())


def inner() -> set[str]:
    """Every strategy, portfolio and series that can be held."""
    from app.services.studio_v3.core import store as studio

    return {f"s:{x['id']}" for x in studio.list_strategies()} | {f"p:{x['id']}" for x in store.listing()} | {f"x:{x['id']}" for x in store.all_series()}


def label(ref: str) -> str:
    """The name a reader sees."""
    what = kind(ref)
    try:
        if what == "strategy":
            from app.services.studio_v3.core import store as studio

            return studio.get(ref[2:].split("@")[0])["name"]
        if what == "portfolio":
            return store.get(ref[2:])["name"]
        if what == "series":
            return store.series(ref[2:])["name"]
    except (KeyError, ValueError):
        return f"Missing {what}"
    if what == "factor":
        from app.services.factor_lab.core import symbols

        return symbols.label(ref)
    return ref.replace("_", "-")


def _bars(refs: list[str]) -> dict[str, pd.DataFrame]:
    """Close and dollars traded of each ticker, read once."""
    version = data_loader.source_version()
    with _LOCK:
        missing = [r for r in refs if (r, version) not in _CACHE]
        if missing:
            raw = data_loader.bars(tuple(sorted(missing)), version)
            for ref, g in raw.groupby("Ticker", observed=True, sort=False):
                g = g[np.isfinite(g.Close) & (g.Close > 0)].set_index("Date")
                _CACHE[(str(ref), version)] = pd.DataFrame({"close": g.Close.astype(float), "traded": (g.Close * g.Volume).astype(float)})
            while len(_CACHE) > SEARCHED:
                _CACHE.popitem(last=False)
        return {r: _CACHE[(r, version)] for r in refs if (r, version) in _CACHE}


def strategy_run(ref: str):
    """A saved strategy traded with the settings of its last backtest: what it was given, the engine's result and its rules."""
    from app.services.studio_v3.core import backtest
    from app.services.studio_v3.core import store as studio
    from app.services.studio_v3.core.spec import Settings, Strategy

    sid, _, version = ref[2:].partition("@")
    s = studio.get(sid, int(version) if version else None)
    spec, settings = Strategy(**s["spec"]), Settings(**_last_settings(sid, studio))
    key = (sid, s["version"], spec.hash(), settings.hash(), data_loader.source_version())
    if key not in _RUNS:
        prep = backtest.prepare(settings, include_holdout=True)
        _RUNS[key] = prep, backtest.simulate(spec, prep, settings), spec
        while len(_RUNS) > 16:
            _RUNS.popitem(last=False)
    return _RUNS[key]


def _strategy(ref: str) -> pd.Series:
    """A strategy's own equity as a price."""
    prep, run, _ = strategy_run(ref)
    return pd.Series(run.equity / run.equity[0] * 100, index=prep.panel.dates)


def _last_settings(sid: str, studio) -> dict:
    """The settings of the strategy's newest backtest, from its result file; empty means Studio's defaults."""
    for run in studio.runs_of(sid, "st01", 1):
        path = data_loader.BACKEND_DATA / "studio_v3" / "results" / f"{run['job_id']}.json"
        if path.is_file():
            return json.loads(path.read_text()).get("meta", {}).get("settings") or {}
    return {}


_RUNS: OrderedDict[tuple, tuple] = OrderedDict()


def prices(refs: list[str], inside: tuple[str, ...] = ()) -> pd.DataFrame:
    """Total-return prices, one column for each ref, on the days the market traded. Empty before a holding began."""
    refs = list(dict.fromkeys(refs))
    assets = [r for r in refs if kind(r) == "asset"]
    market = next((m for m in MARKET if m in known()), None)
    bars = _bars(sorted({*assets, *([market] if market else [])}))
    lost = [r for r in assets if r not in bars]
    if lost:
        raise ValueError(f"No prices for {', '.join(label(r) for r in lost)}")
    out: dict[str, pd.Series] = {r: bars[r].close for r in assets}
    for r in refs:
        what = kind(r)
        if what == "strategy":
            out[r] = _strategy(r)
        elif what == "factor":
            from app.services.factor_lab.core import symbols

            out[r] = symbols.line(r)
        elif what == "series":
            s = store.series(r[2:])
            growth = np.cumprod(1 + np.asarray(s["returns"], float)) * 100
            out[r] = pd.Series(growth, index=pd.DatetimeIndex(s["dates"]))
        elif what == "portfolio":
            if r in inside:
                raise ValueError(f"{label(r)} holds itself")
            out[r] = _nested(r, (*inside, r))
    days = bars[market].index if market else pd.DatetimeIndex(sorted(set().union(*(s.index for s in out.values()))))
    frame = pd.DataFrame({r: _on(s, days) for r, s in out.items()}, index=days)
    return frame[refs]


def _on(s: pd.Series, days: pd.DatetimeIndex) -> np.ndarray:
    """A series on the market's days: the last value known, from its first day. A name that stopped trading keeps its last price."""
    s = s[~s.index.duplicated(keep="last")].sort_index()
    at = s.index.searchsorted(days, side="right") - 1
    return np.where(at >= 0, s.to_numpy(float)[np.maximum(at, 0)], np.nan)


def _nested(ref: str, inside: tuple[str, ...]) -> pd.Series:
    """Another saved portfolio as one holding: its mix today, held through time and put back every quarter."""
    doc = store.Portfolio(**store.get(ref[2:]))
    members = [h for h in doc.holdings if not h.off]
    if not members:
        raise ValueError(f"{doc.name} is empty")
    p = prices([h.ref for h in members], inside)
    w = weights_of(doc, p)[0]
    r = p.pct_change(fill_method=None)
    live = r[[h.ref for h in members]].notna().all(axis=1).to_numpy()
    first = int(np.argmax(live)) if live.any() else 0
    r = r.iloc[first:][[h.ref for h in members]]
    run = simulate(r.to_numpy(), w, r.index, Rules(cost=0), cash=cash_returns(r.index))
    return pd.Series(run.value[1:] * 100, index=r.index)


def cash_returns(days: pd.DatetimeIndex) -> np.ndarray:
    """What cash earned each day: a fund of short treasury bills where there is one, else nothing."""
    ref = next((c for c in CASH if c in known()), None)
    if ref is None:
        return np.zeros(len(days))
    p = pd.Series(_on(_bars([ref])[ref].close, days))
    return p.pct_change(fill_method=None).fillna(0).to_numpy()


def weights_of(doc: store.Portfolio, p: pd.DataFrame) -> tuple[np.ndarray, float]:
    """Each live holding's share of the portfolio, and what the portfolio is worth. The rest is cash."""
    live = [h for h in doc.holdings if not h.off]
    if doc.by_weight:
        return np.array([h.weight or 0.0 for h in live]), doc.value
    last = p.ffill().iloc[-1]
    money = np.array([(h.shares or 0.0) * float(last[h.ref]) for h in live])
    total = money.sum() + doc.cash
    if live and total <= 0:
        raise ValueError("The portfolio is worth nothing: check the shares and the cash")
    return (money / total if live else money), float(total)


@dataclass
class Book:
    """A saved portfolio ready for the engines. Columns follow `refs`; a ticker held in two accounts is one column."""

    id: str
    doc: store.Portfolio
    refs: list[str]
    names: list[str]
    groups: list[str]
    weights: np.ndarray  # of today's value; the rest is cash
    value: float
    prices: pd.DataFrame  # total-return prices, NaN before a holding began
    returns: np.ndarray  # days by holdings, NaN before a holding began
    dates: pd.DatetimeIndex
    benchmark: np.ndarray
    cash: np.ndarray  # daily return of cash
    updated: float = 0.0
    missing: list[str] = field(default_factory=list)

    @property
    def cash_weight(self) -> float:
        return float(1 - self.weights.sum())

    @property
    def targets(self) -> np.ndarray | None:
        """The share each holding should have, or None when no target was set."""
        by: dict[str, float] = {}
        for h in self.doc.holdings:
            if not h.off and h.target is not None:
                by[h.ref] = by.get(h.ref, 0.0) + h.target
        return np.array([by.get(r, 0.0) for r in self.refs]) if by else None

    def window(self, days: int) -> slice:
        return slice(max(len(self.dates) - days, 0), len(self.dates))

    def complete(self, rows: slice = slice(None), noise: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """Returns without gaps, and what is estimated. Days before a holding began are its beta times the market; `noise` adds days drawn from the rest of its own moves, so that its risk is not understated."""
        r = self.returns[rows].copy()
        gap = ~np.isfinite(r)
        if not gap.any():
            return r, gap
        market = market_returns(self.dates)
        rng = np.random.default_rng(7)
        for j in np.flatnonzero(gap.any(axis=0)):
            own = self.returns[:, j]
            ok = np.isfinite(own) & np.isfinite(market)
            beta, rest = 1.0, np.zeros(1)
            if ok.sum() > 60:
                m = market[ok] - market[ok].mean()
                beta = float(m @ own[ok] / (m @ m))
                beta = 0.75 * beta + 0.25 if ok.sum() < 252 else beta  # a short record is pulled towards 1
                rest = own[ok] - own[ok].mean() - beta * m
            fill = beta * np.nan_to_num(market[rows][gap[:, j]])
            r[gap[:, j], j] = fill + (rng.choice(rest, len(fill)) if noise else 0)
        return r, gap


def price_level(days: pd.DatetimeIndex) -> np.ndarray:
    """Consumer prices on each day, from the macro file, in straight lines between the months."""
    from app.services.research_v2.core.data_loader import load_macro

    table = load_macro()
    table.columns = [str(c).lower() for c in table.columns]
    name = next((c for c in ("cpi", "cpiaucsl", "consumer_prices", "cpi_all") if c in table), None)
    if table.empty or name is None:
        raise ValueError("There are no consumer prices in the macro files here. Use a rate of your own.")
    s = pd.Series(pd.to_numeric(table[name], errors="coerce").to_numpy(), index=pd.to_datetime(table["date"])).dropna().sort_index()
    s = s[s.ne(s.shift())]
    return np.exp(np.interp(days.astype("int64"), s.index.astype("int64"), np.log(s.to_numpy(float))))


def market_returns(days: pd.DatetimeIndex) -> np.ndarray:
    ref = next((m for m in MARKET if m in known()), None)
    if ref is None:
        return np.zeros(len(days))
    return pd.Series(_on(_bars([ref])[ref].close, days)).pct_change(fill_method=None).to_numpy()


def accounts(doc: Mapping[str, Any]) -> dict[str, str]:
    """The accounts of a saved portfolio by a short key, when there is more than one. Each can be looked at alone as `<portfolio id>@<key>`."""
    names = list(dict.fromkeys(h["account"] for h in doc["holdings"]))
    return {hashlib.sha256(n.encode()).hexdigest()[:6]: n for n in names} if len(names) > 1 else {}


def saved(pid: str) -> dict[str, Any]:
    """A saved portfolio, or one account of it with its own holdings, trades and cash. Its targets are scaled to add up to the same share as the whole."""
    whole, _, key = pid.partition("@")
    doc = store.get(whole)
    if not key:
        return doc
    if key not in (names := accounts(doc)):
        raise KeyError("No such account in this portfolio")
    name = names[key]
    mine, trades = ([x for x in doc[k] if x["account"] == name] for k in ("holdings", "trades"))
    out = doc | {"id": pid, "name": f"{doc['name']}, {name or 'no account'}", "holdings": mine, "trades": trades, "cash": 0.0, "cash_target": None, "limits": {"band": doc["limits"]["band"]}, "paper": None}
    if any(h["weight"] is not None for h in mine):
        part = sum(h["weight"] or 0 for h in mine) or 1.0
        out |= {"value": abs(doc["value"] * part), "holdings": [h | {"weight": (h["weight"] or 0) / part} for h in mine]}
    elif trades:
        got = ledger.replay([store.Trade(**t) for t in trades], prices(list(dict.fromkeys(t["ref"] for t in trades if t["ref"]))))
        out["cash"] = float(got.cash[-1]) if got.own_cash else 0.0
    aims, every = ([h["target"] for h in hs if h["target"] is not None] for hs in (mine, doc["holdings"]))
    if aims and sum(aims):
        out["holdings"] = [h | {"target": None if h["target"] is None else h["target"] / sum(aims) * min(sum(every), 1)} for h in out["holdings"]]
    return out


def as_of(pid: str, day: str) -> Book:
    """The portfolio as it stood at the close of a day, with nothing known of what came after: from the trades up to then, or the version saved then."""
    try:
        end = pd.Timestamp(day)
    except ValueError:
        raise ValueError("Give the day as 2020-03-31") from None
    doc = saved(pid)
    key = ("as of", pid, doc["updated"], data_loader.source_version(), str(end.date()))
    if key in _BOOKS:
        return _BOOKS[key]
    if doc["trades"]:
        mine = [store.Trade(**t) for t in doc["trades"] if pd.Timestamp(t["date"]) <= end]
        if not mine:
            raise ValueError(f"The record begins on {min(str(t['date']) for t in doc['trades'])}")
        p = prices(list(dict.fromkeys(t.ref for t in mine if t.ref)))
        got = ledger.replay(mine, p[p.index <= end])
        was = {(h["ref"], h["account"]): h for h in doc["holdings"]} | {(h["ref"], ""): h for h in doc["holdings"]}
        size: dict[tuple[str, str], list[float]] = {}
        for x in got.open_lots:
            q = size.setdefault((x.ref, x.account), [0.0, 0.0])
            q[0] += x.shares
            q[1] += x.shares * x.cost
        if not size:
            raise ValueError("Nothing was held on that day")
        rows = [store.Holding(ref=r, account=a, shares=n, cost=paid / n, group=(was.get((r, a)) or was.get((r, "")) or {}).get("group", ""), target=(was.get((r, a)) or was.get((r, "")) or {}).get("target")) for (r, a), (n, paid) in size.items()]
        whole = store.Portfolio(**{**doc, "holdings": rows, "trades": mine, "cash": float(got.cash[-1]) if got.own_cash else 0.0, "cash_target": None, "paper": None})
    else:
        old = store.version(pid.partition("@")[0], end.timestamp() + 86400)
        if old is None:
            raise ValueError("No version of this portfolio is kept from that day. With trades, any day can be shown")
        whole = store.Portfolio(**old)
    _BOOKS[key] = build(whole, pid, doc["updated"], end)
    while len(_BOOKS) > 128:
        _BOOKS.popitem(last=False)
    return _BOOKS[key]


def typed_weights(text: str) -> dict[str, float]:
    """Weights sent as JSON, a share of the money for each ref."""
    try:
        got = {str(k): float(v) for k, v in json.loads(text).items()} if text else {}
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Could not read the weights") from None
    if any(not abs(v) <= 10 for v in got.values()):
        raise ValueError("Weights are shares of the portfolio")
    return got


SLICES = ("group", "account", "tag", "ref", "age")


def sliced(b: Book, text: str) -> Book:
    """The part of a portfolio that passes a filter: any of the values given for each of group, account, tag and holding, and lots held over a year or not. It is looked at alone, with its own trades and no cash."""
    try:
        asked = {k: [str(x) for x in v] for k, v in json.loads(text).items() if v}
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Could not read the filter") from None
    if strange := set(asked) - set(SLICES):
        raise ValueError(f"A filter goes by {', '.join(SLICES)}, not {', '.join(sorted(strange))}")
    if not asked:
        return b
    key = ("slice", b.id, b.updated, data_loader.source_version(), b.dates[-1], text, b.doc.benchmark, tuple(b.weights))
    if key in _BOOKS:
        return _BOOKS[key]
    group = dict(zip(b.refs, b.groups, strict=True))
    fits = lambda h: (
        ("group" not in asked or (h.group or group.get(h.ref, "")) in asked["group"]) and ("account" not in asked or h.account in asked["account"]) and ("tag" not in asked or bool(set(h.tags) & set(asked["tag"]))) and ("ref" not in asked or h.ref in asked["ref"])
    )
    kept = [h for h in b.doc.holdings if not h.off and fits(h)]
    pairs = {(h.ref, h.account) for h in kept}
    trades = [t for t in b.doc.trades if t.ref and (t.ref, t.account) in pairs]
    if "age" in asked and len(asked["age"]) == 1:
        if not b.doc.trades:
            raise ValueError("Add your trades to tell old lots from new ones")
        lots = ledger.replay(b.doc.trades, prices(list(dict.fromkeys(t.ref for t in b.doc.trades if t.ref)))).open_lots
        old: dict[tuple[str, str], float] = {}
        for x in lots:
            if ((b.dates[-1] - x.bought).days > 365) == (asked["age"][0] == "long"):
                old[x.ref, x.account] = old.get((x.ref, x.account), 0.0) + x.shares
        kept = [h.model_copy(update={"shares": old[h.ref, h.account]}) for h in kept if old.get((h.ref, h.account), 0) > 0]
        trades = []
    if not kept:
        raise ValueError("Nothing in this portfolio passes the filter")
    more: dict[str, Any] = {"holdings": kept, "trades": trades, "cash": 0.0, "cash_target": None, "paper": None}
    if b.doc.by_weight:
        part = sum(h.weight or 0 for h in kept)
        if part <= 0:
            raise ValueError("What passes the filter is worth nothing")
        more |= {"value": b.value * part, "holdings": [h.model_copy(update={"weight": (h.weight or 0) / part}) for h in kept]}
    aims = [h.target for h in kept if h.target is not None]
    if aims and sum(aims) > 0:
        more["holdings"] = [h.model_copy(update={"target": None if h.target is None else h.target / sum(aims)}) for h in more["holdings"]]
    _BOOKS[key] = build(store.Portfolio(**b.doc.model_copy(update=more).model_dump()), b.id, b.updated)
    while len(_BOOKS) > 128:
        _BOOKS.popitem(last=False)
    return _BOOKS[key]


def without_sums(pid: str) -> Book:
    """The same portfolio worth exactly 100, so that every sum on a page is a share of it and no real one can be read back."""
    b = book(pid)
    k = 100 / b.value
    doc = b.doc.model_copy(deep=True)
    for h in doc.holdings:
        h.shares = None if h.shares is None else h.shares * k
    doc.cash *= k
    doc.value = 100.0
    for t in doc.trades:
        t.shares, t.amount, t.fee = t.shares * k, t.amount * k, t.fee * k
    doc.views, doc.decisions = {}, []
    return build(doc, pid, b.updated)


def within(b: Book, since: str, until: str) -> Book:
    """The same portfolio with only some days of the past to look at. What it is worth and holds stays as it is today."""
    try:
        first, last = pd.Timestamp(since) if since else b.dates[0], pd.Timestamp(until) if until else b.dates[-1]
    except ValueError:
        raise ValueError("Give the days as 2020-03-31") from None
    keep = (b.dates >= first) & (b.dates <= last)
    if keep.sum() < 60:
        raise ValueError("Pick a stretch of at least 60 trading days")
    return replace(b, returns=b.returns[keep], dates=b.dates[keep], benchmark=b.benchmark[keep], cash=b.cash[keep])


def beside(b: Book, benchmark: str) -> Book:
    """The same portfolio measured against something else."""
    if benchmark == b.doc.benchmark:
        return b
    line = prices([benchmark]).reindex(b.prices.index).ffill()[benchmark].pct_change(fill_method=None).to_numpy()[1:]
    return replace(b, doc=b.doc.model_copy(update={"benchmark": benchmark}), benchmark=np.nan_to_num(line))


_BOOKS: OrderedDict[tuple, Book] = OrderedDict()


def drafted(pid: str, text: str) -> Book:
    """A saved portfolio with some weights changed and nothing saved: what every page shows while a change is being tried. The trades of the past are not the draft's, so it has none."""
    b, asked = book(pid), typed_weights(text)
    key = (pid, b.updated, data_loader.source_version(), b.dates[-1], text)
    if key not in _BOOKS:
        now = dict(zip(b.refs, b.weights, strict=True)) | asked
        first: dict[str, store.Holding] = {}
        for h in b.doc.holdings:
            if not h.off:
                first.setdefault(h.ref, h)
        rows = [(first[r] if r in first else store.Holding(ref=r)).model_copy(update={"weight": float(w), "shares": None, "amount": None, "cost": None}) for r, w in now.items() if abs(w) > 1e-9]
        if not rows:
            raise ValueError("The trial holds nothing")
        doc = b.doc.model_copy(update={"holdings": rows, "trades": [], "cash": 0.0, "cash_target": None, "value": b.value, "paper": None})
        _BOOKS[key] = build(store.Portfolio(**doc.model_dump()), pid, b.updated)
        while len(_BOOKS) > 128:
            _BOOKS.popitem(last=False)
    return _BOOKS[key]


def book(pid: str) -> Book:
    doc = saved(pid)
    nested = any(h["ref"][:2] in ("p:", "s:") for h in doc["holdings"]) or doc["benchmark"][:2] in ("p:", "s:")
    key = (pid, doc["updated"], data_loader.source_version(), date.today() if nested else None)
    if key not in _BOOKS or nested:
        _BOOKS[key] = build(store.Portfolio(**doc), pid, doc["updated"])
        while len(_BOOKS) > 128:
            _BOOKS.popitem(last=False)
    return _BOOKS[key]


def build(doc: store.Portfolio, pid: str = "", updated: float = 0.0, end: pd.Timestamp | None = None) -> Book:
    live = [h for h in doc.holdings if not h.off]
    if not live:
        raise ValueError("Add a holding first")
    refs = list(dict.fromkeys(h.ref for h in live))
    p = prices([*refs, doc.benchmark], (f"p:{pid.partition('@')[0]}",) if pid else ())
    if end is not None:
        p = p[p.index <= end]
        if len(p) < 3:
            raise ValueError("There are no prices yet on that day")
    each, value = weights_of(doc, p)
    sector = data_loader.sectors()
    w = np.zeros(len(refs))
    at = {r: i for i, r in enumerate(refs)}
    group = [""] * len(refs)
    for h, x in zip(live, each):
        w[at[h.ref]] += x
        group[at[h.ref]] = group[at[h.ref]] or h.group or sector.get(h.ref, "")
    r = p[refs].pct_change(fill_method=None).to_numpy()
    for h in live:
        if h.start or h.vol:
            r[:, at[h.ref]] *= sleeve_size(r[:, at[h.ref]], p.index, h)
    bench = p[doc.benchmark].pct_change(fill_method=None).to_numpy()
    return Book(pid, doc, refs, _unique([label(x) for x in refs]), group, w, value, p[refs], r[1:], p.index[1:], np.nan_to_num(bench[1:]), cash_returns(p.index)[1:], updated)


def _unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n} ({seen[n]})")
    return out


def sleeve_size(r: np.ndarray, days: pd.DatetimeIndex, h: store.Holding) -> np.ndarray:
    """How much of a holding counts on each day, with its own start day and volatility target. A day uses only the days before it."""
    size = np.ones(len(r))
    if h.vol:
        past = pd.Series(r).rolling(63, min_periods=42).std().shift(1).to_numpy() * np.sqrt(252)
        size = np.where(np.isfinite(past) & (past > 0), np.minimum(h.vol / np.maximum(past, 1e-9), 2.0), 1.0)
    if h.start:
        size = np.where(days < pd.Timestamp(h.start), 0.0, size)
    return size


def dollars_traded(refs: list[str], days: int = 60) -> np.ndarray:
    """Median dollars traded a day over the last `days`, NaN for what is not a ticker."""
    bars = _bars([r for r in refs if kind(r) == "asset"])
    return np.array([float(bars[r].traded.tail(days).median()) if r in bars else np.nan for r in refs])
