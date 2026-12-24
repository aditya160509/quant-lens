"""A track record from somewhere else, read as a run: a trade list from TradingView, QuantConnect, a broker or a spreadsheet, or a plain line of returns or account values.
The account is marked every day at our own prices where they agree with the file's, so every question that does not need the rule can be asked of it."""

from __future__ import annotations

import io
import re
import time
from collections import OrderedDict
from threading import Lock

import numpy as np
import pandas as pd

from . import backtest, data, engine, formula
from .asks.why import _daily_profit
from .backtest import Prepared, Refusal
from .spec import Costs, Settings, Strategy

E = engine
MAX_ROWS, MAX_TEXT = 200_000, 20_000_000
WORDS = {
    "symbol": ("symbol", "symbols", "ticker", "instrument", "market", "asset", "security", "contract", "pair", "name"),
    "side": ("side", "direction", "type", "position", "long_short", "action", "trade_type"),
    "entry_date": ("entry_date", "entry_time", "entry_date_time", "open_date", "open_time", "opened", "date_opened", "buy_date", "date_in", "entered", "entry_datetime", "entry"),
    "exit_date": ("exit_date", "exit_time", "exit_date_time", "close_date", "close_time", "closed", "date_closed", "sell_date", "date_out", "exited", "exit_datetime", "exit"),
    "entry_price": ("entry_price", "open_price", "buy_price", "price_in", "avg_entry_price", "average_entry_price", "entry_px", "entry"),
    "exit_price": ("exit_price", "close_price", "sell_price", "price_out", "avg_exit_price", "average_exit_price", "exit_px", "exit"),
    "shares": ("shares", "quantity", "qty", "size", "contracts", "units", "volume", "position_size", "size_qty", "position_size_qty", "lots"),
    "pnl": ("net_pnl", "net_pl", "net_profit", "pnl", "pl", "p_l", "profit", "profit_loss", "realized_pnl", "realised_pnl", "gain"),
    "costs": ("costs", "commission", "commissions", "fees", "fee"),
}
LINE = {"date": ("date", "time", "datetime", "day", "timestamp"), "return": ("return", "returns", "ret", "daily_return", "pct_change", "change"), "value": ("equity", "value", "balance", "nav", "account", "close", "portfolio_value", "strategy", "total")}


def _key(text: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower().replace("&", "")).strip("_")


def _numbers(x: pd.Series) -> pd.Series:
    text = x.astype(str).str.strip()
    away = text.str.startswith("(") & text.str.endswith(")")
    out = pd.to_numeric(text.str.replace(r"[,$€£₹%()\s]", "", regex=True).str.replace("−", "-"), errors="coerce")
    return out.where(~away, -out.abs())


def _dates(x: pd.Series) -> pd.Series:
    return pd.to_datetime(x.astype(str).str.strip(), errors="coerce", utc=True, format="mixed").dt.tz_localize(None).dt.normalize()


def _find(columns: list[str], words: dict[str, tuple[str, ...]]) -> dict[str, str]:
    """Which column holds what, each used once; the first word that fits wins."""
    out: dict[str, str] = {}
    for want, names in words.items():
        for n in names:
            if (hit := next((c for c in columns if c == n and c not in out.values()), None)) or (hit := next((c for c in columns if c.startswith(f"{n}_") and c not in out.values()), None) if len(n) > 3 else None):
                out[want] = hit
                break
    return out


def read(text: str, symbol: str = "") -> tuple[str, pd.DataFrame]:
    """("trades" or "line", its rows in our own columns). Says which column it could not find. `symbol` is what was traded when the file does not say, as TradingView's does not."""
    if len(text) > MAX_TEXT:
        raise Refusal("The file is over 20 MB.", ["split it by year"])
    try:
        raw = pd.read_csv(io.StringIO(text.lstrip("\ufeff").strip()), sep=None, engine="python", dtype=str)
    except (ValueError, pd.errors.ParserError) as exc:
        raise Refusal("This is not a table of rows and columns.", ["export it as CSV"]) from exc
    raw.columns = [_key(c) for c in raw.columns]
    if not 1 <= len(raw) <= MAX_ROWS:
        raise Refusal(f"The file has {len(raw):,} rows; it may have 1 to {MAX_ROWS:,}.", ["export fewer trades"])
    number = next((c for c in raw.columns if c in ("trade", "trade_number", "trade_no")), None)
    kind = raw.get("type")
    if number and kind is not None and kind.str.contains("entry", case=False, na=False).any():  # TradingView: an entry row and an exit row for each trade
        raw = raw.assign(leg=np.where(kind.str.contains("entry", case=False, na=False), "entry", "exit"))
        found = _find([c for c in raw.columns if c not in (number, "type", "leg")], {"date": ("date_time", "date_and_time", "date"), "price": ("price",), "shares": WORDS["shares"], "pnl": WORDS["pnl"], "symbol": WORDS["symbol"]})
        if missing := {"date", "price"} - set(found):
            raise Refusal(f"No column for {' or '.join(sorted(missing))}.", ["export the list of trades again"])
        a, b = (raw[raw["leg"] == leg].drop_duplicates(number).set_index(number) for leg in ("entry", "exit"))
        both = a.index.intersection(b.index)
        a, b = a.loc[both], b.loc[both]
        t = pd.DataFrame({"symbol": a[found["symbol"]] if "symbol" in found else symbol or "TRADE", "side": a["type"], "entry_date": a[found["date"]], "exit_date": b[found["date"]], "entry_price": a[found["price"]], "exit_price": b[found["price"]],
                          **({"shares": a[found["shares"]]} if "shares" in found else {}), **({"pnl": b[found["pnl"]]} if "pnl" in found else {})}).reset_index(drop=True)
        return "trades", _trades(t)
    found = _find(list(raw.columns), WORDS)
    if {"entry_date", "exit_date"} <= set(found) and ({"entry_price", "exit_price"} <= set(found) or "pnl" in found):
        return "trades", _trades(pd.DataFrame({k: raw[c] for k, c in found.items()}), symbol)
    line = _find(list(raw.columns), LINE)
    if "date" in line and ("return" in line or "value" in line):
        when = _dates(raw[line["date"]])
        use = "value" if "value" in line else "return"
        v = _numbers(raw[line[use]])
        if use == "return" and (raw[line[use]].astype(str).str.contains("%").any() or v.abs().max() > 1.5):
            v = v / 100
        out = pd.DataFrame({"date": when, use: v}).dropna().drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
        if len(out) < 20:
            raise Refusal(f"Only {len(out)} days could be read.", ["dates like 2024-03-01", "one number a day"])
        return "line", out
    raise Refusal(f"No trades and no returns found in the columns {', '.join(raw.columns[:12])}.", ["a trade list needs an entry date, an exit date and prices or profit", "a line needs a date and a return or an account value"])


def _trades(t: pd.DataFrame, symbol: str = "") -> pd.DataFrame:
    side = t["side"].astype(str).str.lower() if "side" in t else pd.Series("long", index=t.index)
    out = pd.DataFrame({"symbol": t["symbol"].astype(str).str.upper().str.split(":").str[-1].str.strip() if "symbol" in t else symbol.upper() or "TRADE", "sign": np.where(side.str.contains(r"short|sell|\b-1\b|^s$", regex=True), -1.0, 1.0), "entry_date": _dates(t["entry_date"]), "exit_date": _dates(t["exit_date"])})
    for k in ("entry_price", "exit_price", "shares", "pnl", "costs"):
        out[k] = _numbers(t[k]) if k in t else np.nan
    out["shares"], out["costs"] = out["shares"].abs(), out["costs"].abs().fillna(0.0)
    ok = out["entry_date"].notna() & out["exit_date"].notna() & (out["exit_date"] >= out["entry_date"]) & ((out["entry_price"] > 0) & (out["exit_price"] > 0) | out["pnl"].notna())
    if not ok.any():
        raise Refusal("No trade could be read.", ["dates like 2024-03-01", "prices or a profit on every row"])
    return out[ok].sort_values("entry_date", kind="stable").reset_index(drop=True)


def _calendar(first: pd.Timestamp, last: pd.Timestamp) -> pd.DatetimeIndex:
    spy = data.panel(["SPY"], None, None).dates
    days = spy[(spy >= first - pd.Timedelta(days=5)) & (spy <= last)]
    return days if len(days) and spy[-1] >= last else pd.bdate_range(first - pd.Timedelta(days=5), last)


def _prepared(dates: pd.DatetimeIndex, symbols: list[str], bars: dict[str, np.ndarray], benchmark: str) -> Prepared:
    panel = data.Panel(dates, tuple(symbols), *(bars[f] for f in data.FIELDS))

    def on(sym: str) -> np.ndarray | None:
        b = data.panel([sym], None, None) if sym else None
        line = pd.Series(b.close[:, 0], index=b.dates).reindex(dates, method="ffill").to_numpy() if b is not None and len(b.dates) else None
        return line if line is not None and np.isfinite(line).any() else None

    spy = on("SPY")
    market = np.repeat((spy if spy is not None else np.full(len(dates), np.nan))[:, None], len(symbols), axis=1)
    return Prepared(panel, formula.History({**bars, "market": market}), on(benchmark), None, len(symbols), dates)


def account(text: str, capital: float, benchmark: str, symbol: str = "") -> tuple[Prepared, engine.Result, dict]:
    """The record as an account marked daily, and what had to be assumed."""
    kind, t = read(text, symbol)
    if kind == "line":
        dates = pd.DatetimeIndex(t["date"])
        eq = capital * (t["value"] / t["value"].iloc[0] if "value" in t else (1 + t["return"]).cumprod()).to_numpy(float)
        if (eq <= 0).any():
            raise Refusal("The account reaches zero in this file.", ["check the return column: 0.01 or 1% is one per cent"])
        px = eq[:, None]
        one = np.zeros((1, E.NT))
        one[0, [E.T_DIR, E.T_EXIT_BAR, E.T_ENTRY_PX, E.T_EXIT_PX, E.T_SHARES, E.T_PNL, E.T_RET, E.T_MAE, E.T_MFE, E.T_REASON]] = 1, len(eq) - 1, eq[0], eq[-1], 1, eq[-1] - eq[0], eq[-1] / eq[0] - 1, eq.min() / eq[0] - 1, eq.max() / eq[0] - 1, E.R_OPEN
        one[0, [E.T_STOP, E.T_TGT, E.T_RISK]] = np.nan
        flat = np.ones(len(eq))
        return (_prepared(dates, ["Account"], {"open": px, "high": px, "low": px, "close": px, "volume": np.full_like(px, np.nan)}, benchmark), engine.Result(one, eq, eq.copy(), flat, flat, flat, np.zeros(len(eq)), 0), {"kind": kind, "days": len(eq)})
    dates = _calendar(t["entry_date"].min(), t["exit_date"].max())
    symbols = sorted(t["symbol"].unique())
    a, b = dates.searchsorted(t["entry_date"]).clip(max=len(dates) - 1), dates.searchsorted(t["exit_date"]).clip(max=len(dates) - 1)
    bars = {f: np.full((len(dates), len(symbols)), np.nan) for f in data.FIELDS}
    p = data.panel(symbols, str(dates[0].date()), str(dates[-1].date()))
    own = {s: i for i, s in enumerate(p.symbols)}
    rows = pd.Index(dates).get_indexer(p.dates)
    ours = []
    for k, s in enumerate(symbols):
        mine = (t["symbol"] == s).to_numpy()
        if s in own:
            line = {f: np.full(len(dates), np.nan) for f in data.FIELDS}
            for f in data.FIELDS:
                line[f][rows[rows >= 0]] = getattr(p, f)[rows >= 0, own[s]]
            close = pd.Series(line["close"]).ffill().to_numpy()
            gap = np.abs(close[a[mine]] / t["entry_price"].to_numpy()[mine] - 1)
            if np.isfinite(gap).any() and np.nanmedian(gap) < 0.1:  # the file's prices are ours, give or take the hour
                ours.append(s)
                for f in data.FIELDS:
                    bars[f][:, k] = line[f]
    lane = np.array([symbols.index(s) for s in t["symbol"]])
    busy: dict[int, list[tuple[int, int]]] = {}  # a name without our prices holds one trade at a time, so each keeps its own path
    for k in np.flatnonzero(~t["symbol"].isin(ours).to_numpy()):
        first = lane[k]
        for n in [first, *(j for j in range(len(symbols)) if j != first and symbols[j] == symbols[first])]:
            if not busy.get(n) or busy[n][-1][1] < a[k]:
                break
        else:
            n = len(symbols)
            symbols.append(symbols[first])
            bars = {f: np.column_stack([v, np.full(len(dates), np.nan)]) for f, v in bars.items()}
        busy.setdefault(n, []).append((a[k], b[k]))
        lane[k] = n
    entry, leave, sign = t["entry_price"].to_numpy(float), t["exit_price"].to_numpy(float), t["sign"].to_numpy(float)
    unpriced = ~((entry > 0) & (leave > 0))
    entry, leave = np.where(unpriced, 100.0, entry), np.where(unpriced, 100.0, leave)
    shares, pnl, costs = t["shares"].to_numpy(float), t["pnl"].to_numpy(float), t["costs"].to_numpy(float)
    per_share = sign * (leave - entry)
    guessed = ~(shares > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        from_profit = np.abs(pnl / per_share)
    shares = np.where(guessed, np.where(np.isfinite(from_profit) & (from_profit > 0), from_profit, capital / 10 / entry), shares)
    pnl = np.where(np.isfinite(pnl), pnl, per_share * shares - costs)
    trades = np.zeros((len(t), E.NT))
    for k in range(len(t)):
        n = lane[k]
        span = slice(a[k], b[k] + 1)
        if symbols[n] not in ours:  # no price of ours: worth its entry price until the day it ends, so nothing is made up about the days between
            path = np.full(b[k] - a[k] + 1, entry[k])
            path[-1] = leave[k]
            for f in ("open", "high", "low", "close"):
                bars[f][span, n] = path
        hi, low = np.nanmax(np.r_[bars["high"][span, n], entry[k], leave[k]]), np.nanmin(np.r_[bars["low"][span, n], entry[k], leave[k]])
        best, worst = (hi, low) if sign[k] > 0 else (low, hi)
        trades[k] = [n, sign[k], a[k], b[k], entry[k], leave[k], shares[k], pnl[k], pnl[k] / (shares[k] * entry[k]), sign[k] * (worst / entry[k] - 1), sign[k] * (best / entry[k] - 1), E.R_SIGNAL, costs[k], max(a[k] - 1, 0), np.nan, np.nan, np.nan, 0.0]
    trades = trades[np.argsort(trades[:, E.T_EXIT_BAR], kind="stable")]
    filled = pd.DataFrame(bars["close"]).ffill().to_numpy()
    profit, held = _daily_profit(trades, filled, len(dates), len(symbols), E.R_OPEN)
    eq = capital + np.cumsum(profit.sum(axis=1))
    if (eq <= 0).any():
        raise Refusal(f"The trades lose more than the {capital:,.0f} the account starts with.", ["raise the starting capital"])
    paid = np.cumsum(np.bincount(trades[:, E.T_EXIT_BAR].astype(int), weights=trades[:, E.T_COSTS], minlength=len(dates)))
    traded = np.bincount(a, weights=shares * entry, minlength=len(dates)) + np.bincount(b, weights=shares * leave, minlength=len(dates))
    count = (np.abs(held) > 1e-9).sum(axis=1).astype(float)
    r = engine.Result(trades, eq, eq + paid, np.abs(held).sum(axis=1) / eq, held.sum(axis=1) / eq, count, traded, 0)
    return _prepared(dates, symbols, bars, benchmark), r, {"kind": kind, "trades": len(t), "names": len(set(symbols)), "marked": len(ours), "sized": int(guessed.sum())}


_kept: OrderedDict[tuple, tuple] = OrderedDict()
_lock = Lock()


def settings_of(payload: dict) -> Settings:
    return Settings(symbols=["SPY"], capital=float(payload.get("capital") or 100_000), benchmark=str(payload.get("benchmark") or "SPY"), holdout=0, costs=Costs(profile="From the file", commission_bps=0, slippage_bps=0, borrow_bps=0, financing_bps=0))


def _account(payload: dict) -> tuple[Prepared, engine.Result, dict]:
    s = settings_of(payload)
    symbol = str(payload["imported"].get("symbol") or "")
    key = (hash(payload["imported"]["text"]), symbol, s.capital, s.benchmark, data.data_version())
    with _lock:
        if key in _kept:
            return _kept[key]
    out = account(payload["imported"]["text"], s.capital, s.benchmark, symbol)
    with _lock:
        _kept[key] = out
        while len(_kept) > 3:
            _kept.popitem(last=False)
    return out


def run(payload: dict) -> dict:
    """The backtest page's result for a record from a file."""
    started, settings, name = time.perf_counter(), settings_of(payload), str(payload["imported"].get("name") or "Imported record")[:120]
    prep, r, said = _account(payload)
    out = backtest.report_on(Strategy(name=name), settings, prep, r, sig=None, n_entries=len(r.trades), costs_used=engine.Params(capital=settings.capital, commission_bps=0, slippage_bps=0, borrow_bps=0), output={}, found={"findings": [], "description": ""}, started=started, again=False)
    out["tables"]["warnings"] = [w for w in out["tables"]["warnings"] if w["warning"] not in ("Costs are off", "Only names that survived")]
    add = lambda title, detail: out["tables"]["warnings"].append({"level": "low", "warning": title, "detail": detail})
    if said["kind"] == "line":  # an account without its trades
        out["tables"] |= {key: [] for key in ("trades", "carried_by", "per_name", "by_regime", "side_stats", "attribution", "orders")}
        out["charts"] |= {key: [] for key in ("event_study", "side_equity", "exposure", "weights")}
        out["tables"]["warnings"] = [w for w in out["tables"]["warnings"] if "trade" not in w["warning"].lower()]
        out["meta"]["headline"] = out["meta"]["headline"].replace(", 1 trades", "")
    else:
        if said["marked"] < said["names"]:
            out["tables"]["warnings"].insert(0, {"level": "high", "warning": f"{said['names'] - said['marked']} of {said['names']} names have no prices here", "detail": "Their profit counts on the day each trade ends, so falls inside those trades are hidden and the Sharpe is rough."})
        if said["sized"]:
            add(f"{said['sized']:,} trades had no size", "The size was worked out from the profit, or set to a tenth of the account.")
    out["meta"] |= {"imported": said, "costs_off": not float(r.trades[:, E.T_COSTS].sum()), "universe": {"requested": len(prep.panel.symbols), "held": len(prep.panel.symbols), "delisted": 0}}
    return out


def case(payload: dict):
    """The record as something a question can be asked of."""
    from .suite import Case

    prep, r, _ = _account(payload)
    return Case(Strategy(name="Imported record"), settings_of(payload), prep, base=r)
