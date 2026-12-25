"""What is known about a name beside its bars: figures for the side panel, a rating from its averages and oscillators, and the days on which something happened."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np
import pandas as pd

from app.services.factor_lab.core import market, statements
from app.services.vol_lab.core import dates, files

from . import bars, names, yahoo

COMPANY = {"revenue": "Revenue", "gross_profit": "Gross profit", "op_income": "Operating profit", "net_income": "Net profit", "op_cash": "Cash from operations", "assets": "Assets", "liabilities": "Liabilities", "equity": "Equity", "cash": "Cash", "debt": "Debt", "shares": "Shares"}
RATIOS = {"gross_margin": "Gross margin", "op_margin": "Operating margin", "net_margin": "Net margin", "roe": "Return on equity", "roa": "Return on assets", "debt_equity": "Debt over equity", "eps": "Earnings a share", "sales_share": "Sales a share", "book_share": "Book value a share", "pe": "Price over earnings", "ps": "Price over sales", "pb": "Price over book", "cash_yield": "Cash flow yield", "growth": "Revenue, a year on"}


def company(name: str) -> pd.DataFrame | None:
    """What the company had filed, by the day it became known. Money of the last twelve months, the balance as of its date."""
    s = names.ours(name)
    if s is None or statements.source() is None:
        return None
    t = statements.table()
    t = t[t["ticker"] == s]
    return t if len(t) else None


def figure(name: str, what: str) -> dict[str, list]:
    """One figure through time: its value from the day it was known. Those with a price in them move every day."""
    t = company(name)
    if t is None:
        raise ValueError(f"No company figures of {name} are here")
    t = t.drop_duplicates("known", keep="last").sort_values("known")
    q = lambda k: t[k].to_numpy(np.float64)
    with np.errstate(all="ignore"):
        if what in COMPANY:
            v = q(what)
        else:
            shares = q("shares")
            flat = {"gross_margin": lambda: q("gross_profit") / q("revenue"), "op_margin": lambda: q("op_income") / q("revenue"), "net_margin": lambda: q("net_income") / q("revenue"), "roe": lambda: q("net_income") / q("equity"), "roa": lambda: q("net_income") / q("assets"), "debt_equity": lambda: q("debt") / q("equity"), "eps": lambda: q("net_income") / shares, "sales_share": lambda: q("revenue") / shares, "book_share": lambda: q("equity") / shares}
            if what == "growth":
                r = pd.Series(q("revenue"), t["end"]).groupby(level=0).last()
                before = r.reindex(pd.DatetimeIndex(t["end"]) - pd.DateOffset(years=1), method="nearest", tolerance=pd.Timedelta(days=20)).to_numpy()
                v = q("revenue") / before - 1
            elif what in flat:
                v = flat[what]()
            elif what in RATIOS:
                d = bars.daily(name, adjusted=False)
                per = {"pe": lambda: q("net_income") / shares, "ps": lambda: q("revenue") / shares, "pb": lambda: q("equity") / shares, "cash_yield": lambda: q("op_cash") / shares}[what]()
                k = np.searchsorted(t["known"].to_numpy().astype("datetime64[ms]").astype(np.int64), d["time"].to_numpy(), "right") - 1
                x = np.where(k >= 0, per[np.maximum(k, 0)], np.nan)
                v = x / d["close"].to_numpy() if what == "cash_yield" else np.where(x > 0, d["close"].to_numpy() / x, np.nan)
                ok = np.isfinite(v)
                return {"time": d["time"].to_numpy()[ok].tolist(), "value": v[ok].round(6).tolist()}
            else:
                raise ValueError(f"There is no figure called {what}")
    ok = np.isfinite(v)
    return {"time": t["known"].to_numpy().astype("datetime64[ms]").astype(np.int64)[ok].tolist(), "value": v[ok].tolist()}


# --- rating -------------------------------------------------------------------


def _ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def _rma(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def _wma(x: np.ndarray, n: int) -> np.ndarray:
    w = np.arange(1, n + 1)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1 :] = np.convolve(x, w[::-1] / w.sum(), "valid")
    return out


def rating(t: pd.DataFrame) -> dict[str, Any] | None:
    """Fifteen averages and eleven oscillators, each voting up, down or neither by the rules most sites publish; the rating is the average vote from -1 to 1."""
    if len(t) < 210:
        return None
    c, h, l, v = (t[k].to_numpy(np.float64) for k in ("close", "high", "low", "volume"))
    s = pd.Series(c)
    last = c[-1]
    votes_ma: list[tuple[str, float, int]] = []
    for n in (10, 20, 30, 50, 100, 200):
        for said, x in ((f"EMA {n}", _ema(c, n)[-1]), (f"SMA {n}", c[-n:].mean())):
            votes_ma.append((said, x, int(np.sign(last - x))))
    hull = _wma(np.nan_to_num(2 * _wma(c, 4) - _wma(c, 9), nan=c[0]), 3)[-1]
    votes_ma.append(("Hull 9", hull, int(np.sign(last - hull))))
    with np.errstate(all="ignore"):
        w = float((c[-20:] * v[-20:]).sum() / v[-20:].sum()) if v[-20:].sum() else math.nan
    if math.isfinite(w):
        votes_ma.append(("Volume weighted 20", w, int(np.sign(last - w))))
    mid = lambda n, k=0: (h[len(h) - n - k : len(h) - k].max() + l[len(l) - n - k : len(l) - k].min()) / 2
    conv, base = mid(9), mid(26)
    a, b = (mid(9, 26) + mid(26, 26)) / 2, mid(52, 26)
    votes_ma.append(("Ichimoku base", base, 1 if a > b and base > a and conv > base and last > conv else -1 if a < b and base < a and conv < base and last < conv else 0))
    d = np.diff(c, prepend=c[0])
    rsi = 100 - 100 / (1 + _rma(np.maximum(d, 0), 14) / np.maximum(_rma(np.maximum(-d, 0), 14), 1e-12))
    hi, lo = pd.Series(h), pd.Series(l)
    k = (100 * (s - lo.rolling(14).min()) / (hi.rolling(14).max() - lo.rolling(14).min())).rolling(3).mean()
    kd = k.rolling(3).mean()
    tp = pd.Series((h + l + c) / 3)
    m20 = tp.rolling(20).mean()
    dev = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    cci = (tp - m20) / (0.015 * dev)
    up, dn = np.diff(h, prepend=h[0]), -np.diff(l, prepend=l[0])
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.r_[c[0], c[:-1]]), np.abs(l - np.r_[c[0], c[:-1]])))
    atr = np.maximum(_rma(tr, 14), 1e-12)
    pdi, mdi = 100 * _rma(np.where((up > dn) & (up > 0), up, 0), 14) / atr, 100 * _rma(np.where((dn > up) & (dn > 0), dn, 0), 14) / atr
    adx = _rma(100 * np.abs(pdi - mdi) / np.maximum(pdi + mdi, 1e-12), 14)
    med = pd.Series((h + l) / 2)
    ao = (med.rolling(5).mean() - med.rolling(34).mean()).to_numpy()
    mom = c[10:] - c[:-10]
    macd = _ema(c, 12) - _ema(c, 26)
    sig = _ema(macd, 9)
    rs = pd.Series(rsi)
    srsi = (100 * (rs - rs.rolling(14).min()) / (rs.rolling(14).max() - rs.rolling(14).min())).rolling(3).mean()
    srd = srsi.rolling(3).mean()
    wr = -100 * (h[-14:].max() - last) / max(h[-14:].max() - l[-14:].min(), 1e-12)
    wr1 = -100 * (h[-15:-1].max() - c[-2]) / max(h[-15:-1].max() - l[-15:-1].min(), 1e-12)
    e13 = _ema(c, 13)
    bull, bear = h - e13, l - e13
    pc = np.r_[c[0], c[:-1]]
    bp, trr = c - np.minimum(l, pc), np.maximum(h, pc) - np.minimum(l, pc)
    uo = 100 * sum(w_ * bp[-n:].sum() / max(trr[-n:].sum(), 1e-12) for w_, n in ((4, 7), (2, 14), (1, 28))) / 7
    rising = _ema(c, 50)[-1] > _ema(c, 50)[-2]
    votes_os = [
        ("RSI 14", rsi[-1], 1 if rsi[-1] < 30 and rsi[-1] > rsi[-2] else -1 if rsi[-1] > 70 and rsi[-1] < rsi[-2] else 0),
        ("Stochastic 14, 3, 3", k.iloc[-1], 1 if k.iloc[-1] < 20 and kd.iloc[-1] < 20 and k.iloc[-1] > kd.iloc[-1] and k.iloc[-2] < kd.iloc[-2] else -1 if k.iloc[-1] > 80 and kd.iloc[-1] > 80 and k.iloc[-1] < kd.iloc[-1] and k.iloc[-2] > kd.iloc[-2] else 0),
        ("CCI 20", cci.iloc[-1], 1 if cci.iloc[-1] < -100 and cci.iloc[-1] > cci.iloc[-2] else -1 if cci.iloc[-1] > 100 and cci.iloc[-1] < cci.iloc[-2] else 0),
        ("ADX 14", adx[-1], 1 if adx[-1] > 20 and pdi[-1] > mdi[-1] and pdi[-2] < mdi[-2] else -1 if adx[-1] > 20 and pdi[-1] < mdi[-1] and pdi[-2] > mdi[-2] else 0),
        ("Awesome oscillator", ao[-1], 1 if ao[-1] > 0 >= ao[-2] or ao[-1] > 0 and ao[-1] > ao[-2] < ao[-3] else -1 if ao[-1] < 0 <= ao[-2] or ao[-1] < 0 and ao[-1] < ao[-2] > ao[-3] else 0),
        ("Momentum 10", mom[-1], int(np.sign(mom[-1] - mom[-2]))),
        ("MACD 12, 26, 9", macd[-1], int(np.sign(macd[-1] - sig[-1]))),
        ("Stochastic RSI", srsi.iloc[-1], 1 if not rising and srsi.iloc[-1] < 20 and srd.iloc[-1] < 20 and srsi.iloc[-1] > srd.iloc[-1] and srsi.iloc[-2] < srd.iloc[-2] else -1 if rising and srsi.iloc[-1] > 80 and srd.iloc[-1] > 80 and srsi.iloc[-1] < srd.iloc[-1] and srsi.iloc[-2] > srd.iloc[-2] else 0),
        ("Williams %R 14", wr, 1 if wr < -80 and wr > wr1 else -1 if wr > -20 and wr < wr1 else 0),
        ("Bull and bear power", bull[-1] + bear[-1], 1 if rising and bear[-1] < 0 and bear[-1] > bear[-2] else -1 if not rising and bull[-1] > 0 and bull[-1] < bull[-2] else 0),
        ("Ultimate 7, 14, 28", uo, 1 if uo > 70 else -1 if uo < 30 else 0),
    ]
    mean = lambda x: float(np.mean([q[2] for q in x]))
    a, b = mean(votes_ma), mean(votes_os)
    said = lambda x: "Strong buy" if x > 0.5 else "Buy" if x > 0.1 else "Strong sell" if x < -0.5 else "Sell" if x < -0.1 else "Neutral"
    return {"all": (a + b) / 2, "said": said((a + b) / 2), "averages": a, "oscillators": b, "votes": [{"what": w_, "value": float(x) if math.isfinite(x) else None, "vote": v_, "group": g} for g, q in (("Averages", votes_ma), ("Oscillators", votes_os)) for w_, x, v_ in q]}


# --- the side panel -----------------------------------------------------------


def details(name: str) -> dict[str, Any]:
    t = bars.daily(name)
    said, kind = names.label(name)
    c, at = t["close"].to_numpy(), pd.DatetimeIndex(t["time"].to_numpy().astype("datetime64[ms]"))
    q = yahoo.quotes([name]).get(name, {}) if not name.startswith(names.LINES) else {}
    last = q.get("last") or float(c[-1])
    before = q.get("before") or (float(c[-2]) if len(c) > 1 else math.nan)
    back = lambda d: float(last / c[i] - 1) if (i := int(np.searchsorted(at, d, "right")) - 1) >= 0 else None
    end = at[-1]
    year = t.iloc[-252:]
    out: dict[str, Any] = {
        "symbol": name, "name": said, "kind": kind, "currency": yahoo.about(name).get("currency") or (names.world()[name][2] if name in names.world() else "USD"), "exchange": yahoo.about(name).get("fullExchangeName", ""), "sector": market.sector_of().get(names.ours(name) or "", ""), "industry": (market.about().get(names.ours(name) or "") or {}).get("industry", ""),
        "last": last, "change": last - before if math.isfinite(before) else None, "percent": last / before - 1 if math.isfinite(before) and before else None, "at": q.get("at") or int(t["time"].iloc[-1]), "line": q.get("line", []),
        "day": [float(t["low"].iloc[-1]), float(t["high"].iloc[-1])], "year": [float(year["low"].min()), float(year["high"].max())], "volume": float(t["volume"].iloc[-1]), "average_volume": float(t["volume"].iloc[-30:].mean()),
        "returns": {k: back(d) for k, d in (("1W", end - pd.Timedelta(days=7)), ("1M", end - pd.DateOffset(months=1)), ("3M", end - pd.DateOffset(months=3)), ("6M", end - pd.DateOffset(months=6)), ("YTD", pd.Timestamp(end.year - 1, 12, 31)), ("1Y", end - pd.DateOffset(years=1)))},
        "rating": rating(t), "seasons": seasons(t), "from": str(at[0].date()),
    }
    if (f := company(name)) is not None:
        r = f.iloc[-1]
        worth = float(r["shares"] * bars.daily(name, adjusted=False)["close"].iloc[-1]) if r["shares"] > 0 else None
        ratio = lambda a, b: float(a / b) if b and math.isfinite(a) and math.isfinite(b) and b != 0 else None
        out["company"] = {"worth": worth, "pe": ratio(worth, r["net_income"]) if worth and r["net_income"] > 0 else None, "eps": ratio(r["net_income"], r["shares"]), "revenue": _num(r["revenue"]), "net_income": _num(r["net_income"]), "net_margin": ratio(r["net_income"], r["revenue"]), "roe": ratio(r["net_income"], r["equity"]), "debt_equity": ratio(r["debt"], r["equity"]), "until": str(pd.Timestamp(r["end"]).date())}
    if (s := names.ours(name)) and files.path("earnings").exists() and (d := dates.next_report(s)) is not None:
        out["next_results"] = str(d.date())
    a = yahoo.about(name)
    if a.get("dividends"):
        year_ago = time.time() - 366 * 86400
        paid = sum(x for d, x in a["dividends"] if d > year_ago)
        out["dividend"] = {"year": paid, "yield": paid / last if last else None, "last": pd.Timestamp(a["dividends"][-1][0], unit="s").strftime("%Y-%m-%d")}
    return _clean(out)


def seasons(t: pd.DataFrame, years: int = 6) -> list[dict[str, Any]]:
    """Each year from its first day, in percent, at 53 points: this year drawn over earlier ones."""
    at = pd.DatetimeIndex(t["time"].to_numpy().astype("datetime64[ms]"))
    s = pd.Series(t["close"].to_numpy(), at)
    out = []
    for y in sorted(set(at.year))[-years:]:
        g = s[at.year == y]
        prior = s[at.year < y]
        base = float(prior.iloc[-1]) if len(prior) else float(g.iloc[0])
        week = g.groupby((g.index.dayofyear - 1) // 7).last()
        out.append({"year": int(y), "line": [round(float(week[w] / base - 1), 5) if w in week.index else None for w in range(int(week.index.max()) + 1)]})
    return out


def _num(x: float) -> float | None:
    return float(x) if x is not None and math.isfinite(x) else None


def _clean(x: Any) -> Any:
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    return None if isinstance(x, float) and not math.isfinite(x) else x


def quotes(symbols: list[str]) -> list[dict[str, Any]]:
    """A line for each name of a list: last price, change, volume, returns and a small line of thirty days."""
    asked = [names.clean(s) for s in symbols[:300]]
    live = yahoo.quotes([n for n in asked if not n.startswith(names.LINES) and not any(k in n for k in "/*+()")])
    out = []
    for s, n in zip(symbols, asked, strict=False):
        try:
            t = bars.get(n, "D")
        except ValueError:
            out.append({"symbol": s, "name": s, "missing": True})
            continue
        c = t["close"].to_numpy()
        q = live.get(n, {})
        last, before = q.get("last") or float(c[-1]), q.get("before") or (float(c[-2]) if len(c) > 1 else None)
        said, kind = names.label(n) if not names.formula(n) else (n, "formula")
        out.append({"symbol": n, "name": said, "kind": kind, "last": last, "change": last - before if before else None, "percent": last / before - 1 if before else None, "volume": float(t["volume"].iloc[-1]), "week": last / c[-6] - 1 if len(c) > 5 else None, "month": last / c[-22] - 1 if len(c) > 21 else None, "year": last / c[-253] - 1 if len(c) > 252 else None, "high": last / float(t["high"].iloc[-252:].max()) - 1, "line": [round(float(x), 4) for x in c[-30:]]})
    return _clean(out)


ECON = {"fed": "Fed decision", "inflation": "US inflation", "jobs": "US jobs", "output": "US output"}


def events(name: str, start: int, end: int) -> list[dict[str, Any]]:
    """Results, dividends, splits and large releases between two moments."""
    out: list[dict[str, Any]] = []
    s = names.ours(name)
    if s and files.path("earnings").exists():
        t = dates.reports("share")[2]
        for r in t[t["ticker"] == s].itertuples():
            late = r.at.hour * 60 + r.at.minute
            out.append({"time": int(r.at.normalize().value // 1_000_000), "kind": "results", "said": "Results", "when": "After the close" if late >= 960 else "Before the open" if late < 570 else "During the day"})
        if (d := dates.next_report(s)) is not None:
            out.append({"time": int(d.normalize().value // 1_000_000), "kind": "results", "said": "Results, likely", "when": "A guess from a year before"})
    a = yahoo.about(name)
    if not a.get("dividends") and not name.startswith(names.LINES):
        yahoo.bars(name, "1d")
        a = yahoo.about(name)
    day = lambda x: int(x // 86400 * 86400 * 1000)
    out += [{"time": day(d), "kind": "dividend", "said": f"Dividend {x:.4g}", "value": x} for d, x in a.get("dividends", [])]
    out += [{"time": day(d), "kind": "split", "said": f"Split {n:g} for {m:g}", "value": n / m} for d, n, m in a.get("splits", []) if m]
    if files.path("events").exists():
        e = files.table("events")
        out += [{"time": int(pd.Timestamp(r.date).value // 1_000_000), "kind": r.kind, "said": ECON.get(r.kind, r.kind), "when": str(r.time)} for r in e.itertuples()]
    return sorted((x for x in out if start <= x["time"] <= end), key=lambda x: x["time"])


def calendar(symbols: list[str], days: int = 45) -> list[dict[str, Any]]:
    """What is coming: large releases for everybody, and results of the names asked for, or of the largest when none are."""
    now = pd.Timestamp.now().normalize()
    end = now + pd.Timedelta(days=days)
    out = []
    if files.path("events").exists():
        e = files.table("events")
        d = pd.to_datetime(e["date"])
        out += [{"date": str(pd.Timestamp(r.date).date()), "time": str(r.time), "kind": r.kind, "said": ECON.get(r.kind, r.kind), "symbol": ""} for r in e[(d >= now) & (d <= end)].itertuples()]
    if files.path("earnings").exists():
        m = market.market()
        who = [s for x in symbols if (s := names.ours(names.clean(x)))] or [m.names[j] for j in np.argsort(-np.nan_to_num(m.traded[-1]))[:80]]
        for s in who:
            if (d := dates.next_report(s)) is not None and now <= d <= end:
                out.append({"date": str(d.date()), "time": d.strftime("%H:%M"), "kind": "results", "said": f"{market.label(s) or s} results, likely", "symbol": s.replace("_", "-")})
    return sorted(out, key=lambda x: (x["date"], x["kind"] == "results", x["symbol"]))
