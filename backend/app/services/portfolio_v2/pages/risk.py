"""Risk: what can I lose, and which holding causes it?"""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

from ..core import evidence, panel, risk, stress
from ..core.construction import tree
from ..core.covariance import covariance
from .base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    ESTIMATOR,
    HALF_LIFE,
    INPUTS,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    TIMES,
    WINDOW,
    Answer,
    Ctx,
    Opt,
    card,
    inp,
    lines,
    out,
)

INPUTS["risk"] = (inp("Portfolio", "portfolio_id", "Portfolio", ""), WINDOW, ESTIMATOR, HALF_LIFE)
CONFIDENCE = Opt("confidence", "Confidence", 0.95, 0.9, 0.995, 0.005, kind="share")
LOOK = Opt("window", "Days it learns from", 500, 120, 1500, 10, unit="days")


@card("risk", "shares", {"risk_shares": out("Money and risk", "pfShares", name=("Holding", TEXT, "group"), weight=("Of the money", PCT, "was"), risk=("Of the risk", PCT, "value"), volatility=("Volatility", PCT, "value"), beta=("Beta", RATIO, "value"), correlation=("With the rest", RATIO, "value"), without=("Volatility without it", PCT, "value"))},
      (Opt("by", "By", "name", kind="choice", choices=(("name", "Holding"), ("group", "Group"))),))
def shares(c: Ctx, o: dict) -> Answer:
    a, w, cov = Answer(), c.w, c.cov
    share, sd, vol = risk.shares(cov, w), np.sqrt(np.diag(cov)) * risk.YEAR, c.volatility
    rows = []
    if o["by"] == "group":
        label = [g or n for g, n in zip(c.book.groups, c.names)]
        for g in dict.fromkeys(label):
            m = np.array([x == g for x in label])
            left = np.where(m, 0, w)
            own = np.where(m, w, 0)
            rows.append({"name": g, "weight": float(w[m].sum()), "risk": float(share[m].sum()), "volatility": risk.volatility(cov, own / own.sum()) if abs(own.sum()) > 1e-9 else None, "beta": risk.beta(c.x @ own, c.market[-len(c.x):]), "correlation": _with(cov, own, left), "without": risk.volatility(cov, left / left.sum() * w.sum()) if abs(left.sum()) > 1e-9 else None})
    else:
        for j, n in enumerate(c.names):
            left = w.copy()
            left[j] = 0
            own = np.zeros(len(w))
            own[j] = 1
            rows.append({"name": n, "weight": w[j], "risk": share[j], "volatility": sd[j], "beta": risk.beta(c.x[:, j], c.market[-len(c.x):]), "correlation": _with(cov, own, left), "without": risk.volatility(cov, left / left.sum() * w.sum()) if abs(left.sum()) > 1e-9 else None})
    if c.book.cash_weight > 1e-6:
        rows.append({"name": "Cash", "weight": c.book.cash_weight, "risk": 0.0, "volatility": 0.0, "beta": 0.0, "correlation": None, "without": None})
    a.tables["risk_shares"] = sorted(rows, key=lambda r: -r["risk"])
    a.detail = {"volatility": vol, "beta": risk.beta(c.mix[-len(c.x):], c.market[-len(c.x):]), **{f"bets_{k}": v for k, v in risk.bets(cov, w).items()}, "holdings": len(w)}
    return a


def _with(cov, own, left) -> float | None:
    a, b = own @ cov @ own, left @ cov @ left
    return float(own @ cov @ left / np.sqrt(a * b)) if a > 0 and b > 0 else None


def measures(c: Ctx, refs: list[str], w: np.ndarray, x: np.ndarray, market: np.ndarray, idle: np.ndarray, replays: list[tuple[str, float]]) -> dict[str, float | None]:
    cov = covariance(x, c.p["estimator"], c.p["half_life"])
    mix = x @ w + idle * (1 - w.sum())
    share = risk.shares(cov, w)
    limit, short = risk.loss_now(mix, "scaled", 0.95)
    worst = min(replays, key=lambda r: r[1]) if replays else ("", None)
    v = np.cumprod(1 + mix)
    return {"volatility": risk.volatility(cov, w), "loss": limit, "short": short, "beta": risk.beta(mix, market), "fall": float((v / np.maximum.accumulate(np.maximum(v, 1)) - 1).min()), "crisis": worst[1], "crisis_name": worst[0], "bets": risk.bets(cov, w)["risk"], "largest": float(share.max()) if len(share) else None, "yearly": float(v[-1] ** (252 / len(v)) - 1), "cash": float(1 - w.sum())}


@card("risk", "whatif", {"whatif": out("What if", "pfWhatIf", measure=("Measure", TEXT, "group"), now=("Now", RATIO, "was"), then=("After", RATIO, "value")), "whatif_weights": out("Weights tried", "dataTable", name=("Holding", TEXT, "group"), now=("Now", PCT, "was"), then=("After", PCT, "value"), risk_now=("Risk now", PCT, "was"), risk_then=("Risk after", PCT, "value"))},
      (Opt("weights", "Weights", "", kind="text"),))
def whatif(c: Ctx, o: dict) -> Answer:
    """`weights` is a JSON object of ref to share of the money; what is left out keeps its weight, and cash takes the difference."""
    a, b = Answer(), c.book
    asked = {str(k): float(v) for k, v in json.loads(o["weights"]).items()} if o["weights"] else {}
    if any(abs(v) > 10 for v in asked.values()):
        raise ValueError("Weights are shares of the portfolio")
    extra = [r for r in asked if r not in b.refs]
    refs = [*b.refs, *extra]
    if len(extra) > 20:
        raise ValueError("At most 20 new holdings at once")
    r = b.returns
    if extra:
        more = panel.prices([*b.refs, *extra]).pct_change(fill_method=None)[extra].reindex(b.dates).to_numpy()
        r = np.column_stack([r, more])
    now = np.r_[c.w, np.zeros(len(extra))]
    then = np.array([asked.get(x, n) for x, n in zip(refs, now)])
    if then.sum() > 5 or np.abs(then).sum() < 1e-9:
        raise ValueError("Those weights hold nothing, or far too much")
    whole = panel.Book(b.id, b.doc, refs, [*b.names, *(panel.label(x) for x in extra)], [*b.groups, *[""] * len(extra)], then, b.value, b.prices, r, b.dates, b.benchmark, b.cash)
    x, _ = whole.complete(slice(c.start, None), noise=True)
    flat, gap = whole.complete()
    n = min(c.p["window"], len(x))
    market, idle = c.market[-n:], c.cash[-n:]
    pair = []
    for w in (now, then):
        runs = [(name, got["end"]) for name, s, e in stress.CRISES if (got := stress.crisis(flat, gap, b.dates, w, b.cash, s, e))]
        pair.append(measures(c, refs, w, x[-n:], market, idle, runs))
    was, new = pair
    names = [("volatility", "Volatility", PCT), ("loss", "Daily loss, 1 day in 20", PCT), ("short", "Average of those days", PCT), ("beta", "Market beta", RATIO), ("fall", "Worst fall in these days", PCT), ("crisis", "Worst crisis", PCT), ("bets", "Bets by risk", RATIO), ("largest", "Largest share of the risk", PCT), ("cash", "Cash", PCT)]
    a.tables["whatif"] = [{"key": k, "measure": label, "now": was[k], "then": new[k], "unit": unit, "why": new["crisis_name"] if k == "crisis" else ""} for k, label, unit in names]
    cov = covariance(x[-n:], c.p["estimator"], c.p["half_life"])
    s0, s1 = risk.shares(cov, now), risk.shares(cov, then)
    a.tables["whatif_weights"] = [{"ref": k, "name": nm, "now": now[j], "then": then[j], "risk_now": s0[j], "risk_then": s1[j]} for j, (k, nm) in enumerate(zip(refs, whole.names))]
    a.detail = {"bought": float(np.maximum(then - now, 0).sum() * b.value), "sold": float(np.maximum(now - then, 0).sum() * b.value), "changed": bool(np.abs(then - now).max() > 1e-9), "value": b.value}
    return a


def known_factors() -> pd.DataFrame:
    got = panel.data_loader.factor_returns()
    if got is None:
        raise ValueError("The factor files are not on this computer yet")
    return got


def by_factors(r: np.ndarray, dates: pd.DatetimeIndex, moves: pd.DataFrame, days: int | None = None) -> tuple[list[dict], float, pd.Timestamp, int, dict]:
    """Returns against factors on the last days both have, which can end before the prices do."""
    x = moves.reindex(dates)
    ok = np.flatnonzero(x.notna().all(axis=1).to_numpy())[-(days or len(dates)) :]
    if len(ok) < 120:
        raise ValueError("Needs half a year of days that the factors cover too")
    rows, explained, rest = risk.drivers(r[ok], {n: x[n].to_numpy()[ok] for n in x})
    return rows, explained, dates[ok[-1]], len(ok), rest


def driver_moves(c: Ctx, rows: slice) -> dict[str, np.ndarray]:
    known = panel.known()
    wanted: dict[str, tuple[str, str | None]] = {}
    for name, refs, less in risk.DRIVERS:
        ref = next((r for r in refs if r in known), None)
        if ref and (less is None or less in known):
            wanted[name] = (ref, less)
    refs = sorted({x for pair in wanted.values() for x in pair if x})
    if not refs:
        raise ValueError("None of the funds these are measured with has prices here")
    p = panel.prices(refs).pct_change(fill_method=None).reindex(c.dates)
    return {n: (p[r] - (p[less] if less else 0)).to_numpy()[rows] for n, (r, less) in wanted.items()}


def own_moves(c: Ctx, text: str, rows: slice) -> dict[str, np.ndarray]:
    """`SPY, HYG less IEF` as the daily moves of each, the second taken from the first."""
    from .construct import refs_of

    out = {}
    for part in filter(None, (x.strip() for x in re.split(r"[,;\n]", text))):
        names = re.split(r"\s+(?:less|minus|over)\s+", part, flags=re.IGNORECASE)
        refs = [refs_of(x)[0] for x in names if x.strip()]
        if not 1 <= len(refs) <= 2:
            raise ValueError(f"Could not read “{part}”. Write a symbol, or one less another.")
        p = panel.prices(refs).pct_change(fill_method=None).reindex(c.dates)
        out[" less ".join(panel.label(x) for x in refs)] = (p[refs[0]] - (p[refs[1]] if len(refs) == 2 else 0)).to_numpy()[rows]
    if not 1 <= len(out) <= 12:
        raise ValueError("Give one to twelve drivers")
    return out


@card("risk", "drivers", {"drivers": out("What it moves with", "pfDrivers", driver=("Driver", TEXT, "group"), beta=("Moves", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), share=("Of the risk", PCT, "value"), clear=("Clear", BOOL, "group"))},
      (Opt("days", "Days", 504, 120, 2520, 21, unit="days"), Opt("of", "Of", "", kind="text"), Opt("own", "Your drivers", "SPY, TLT, GLD, HYG less IEF", kind="text", needs=("by", "own")), Opt("by", "Measured with", "funds", kind="choice", choices=(("funds", "Funds"), ("own", "Your own"), ("factors", "Fama-French factors"), ("macro", "Volatility, rates and credit")))))
def drivers(c: Ctx, o: dict) -> Answer:
    a = Answer()
    r = c.full[0][:, c.book.refs.index(o["of"])] if o["of"] in c.book.refs else c.mix
    if o["by"] in ("funds", "own"):
        n = min(int(o["days"]), len(r))
        rows, explained, _ = risk.drivers(r[-n:], driver_moves(c, slice(-n, None)) if o["by"] == "funds" else own_moves(c, o["own"], slice(-n, None)))
        to = c.dates[-1]
    else:
        moves = known_factors() if o["by"] == "factors" else panel.data_loader.macro_moves()
        if moves is None:
            raise ValueError("The macro file is not on this computer yet")
        rows, explained, to, n = by_factors(r - (c.cash if o["by"] == "factors" else 0), c.dates, moves, int(o["days"]))[:4]
    a.tables["drivers"] = sorted(({**x, "clear": bool(x["low"] * x["high"] > 0)} for x in rows), key=lambda x: -abs(x["share"]))
    a.detail = {"explained": explained, "days": n, "by": o["by"], "to": str(to.date()), "behind": int((c.dates[-1] - to).days), "choices": [[x, nm] for x, nm in zip(c.book.refs, c.names)]}
    return a


@card("risk", "volatility", {"volatility_methods": out("Volatility ahead", "pfVolatility", method=("Method", TEXT, "group"), forecast=("Next month", PCT, "value"), bias=("Real over forecast", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), right=("Right", BOOL, "group"), miss=("Miss", RATIO, "value")), "volatility_line": out("Forecast and what followed", "pfVolLine", date=("Date", DATE, "x"), forecast=("Forecast", PCT, "value"), real=("What followed", PCT, "was"))},
      (Opt("method", "Method", "ewma", kind="choice", choices=tuple(risk.FORECASTS.items())), Opt("horizon", "Days ahead", 21, 5, 63, 1, unit="days")))
def volatility(c: Ctx, o: dict) -> Answer:
    a, r, h = Answer(), c.mix, int(o["horizon"])
    rows = []
    for k, name in risk.FORECASTS.items():
        try:
            rows.append({"key": k, "method": name, "forecast": risk.forecast(r, k, h), **risk.forecast_record(r, k, h)})
        except ValueError:
            rows.append({"key": k, "method": name, "forecast": risk.forecast(r, k, h) if len(r) > 252 else None, "bias": None, "low": None, "high": None, "right": None, "miss": None})
    a.tables["volatility_methods"] = rows
    at = np.arange(min(252, len(r) // 2), len(r) - h, max(h, 5))
    said = np.array([risk.forecast(r[:t], o["method"], h) for t in at])
    real = np.array([np.sqrt((r[t : t + h] ** 2).mean()) * risk.YEAR for t in at])
    a.tables["volatility_line"] = lines(c.dates[at], forecast=said, real=real)
    scored = [x for x in rows if x["miss"] is not None]
    a.detail = {"method": o["method"], "now": next(x["forecast"] for x in rows if x["key"] == o["method"]), "best": min(scored, key=lambda x: x["miss"])["key"] if scored else None, "horizon": h}
    return a


@card("risk", "loss", {"loss_methods": out("Daily loss", "pfLoss", method=("Method", TEXT, "group"), loss=("Loss limit", PCT, "value"), money=("Money", MONEY, "value"), short=("Average beyond", PCT, "value"), breaks=("Days broken", COUNT, "value"), expected=("Expected", COUNT, "was"), p_count=("Chance, count", RATIO, "value"), p_apart=("Chance, spread", RATIO, "value"), beyond=("Beyond, over forecast", TIMES, "value"), verdict=("Verdict", TEXT, "group")),
                       "loss_line": out("Loss limit day by day", "pfLossLine", date=("Date", DATE, "x"), move=("Day", PCT, "value"), limit=("Loss limit", PCT, "was"), broken=("Broken", BOOL, "group"))},
      (CONFIDENCE, Opt("method", "Method", "scaled", kind="choice", choices=tuple(risk.LOSS.items())), LOOK, Opt("horizon", "Days ahead", 1, 1, 21, 1, unit="days")))
def loss(c: Ctx, o: dict) -> Answer:
    a, r, conf, n = Answer(), c.mix, o["confidence"], int(o["window"])
    if len(r) < 180:
        raise ValueError("Needs 180 days of prices")
    n = min(n, max(len(r) - 60, 100) if len(r) < n + 60 else n)
    root = np.sqrt(o["horizon"])
    rows, shown = [], None
    for k, name in risk.LOSS.items():
        limit, short = risk.loss_now(r, k, conf, n)
        rec = risk.loss_record(r, k, conf, n)
        if k == o["method"]:
            shown = rec
        rows.append({"key": k, "method": name, "loss": limit * root, "money": limit * root * c.book.value, "short": short * root, "breaks": rec.breaks, "expected": rec.expected, "days": rec.days, "p_count": rec.p_count, "p_apart": rec.p_apart, "beyond": rec.beyond, "p_beyond": rec.p_beyond, "verdict": rec.verdict})
    a.tables["loss_methods"] = rows
    keep = slice(max(len(r) - 1000, n), None)
    a.tables["loss_line"] = [{"date": str(d.date()), "move": float(m), "limit": float(-x) if np.isfinite(x) else None, "broken": bool(h)} for d, m, x, h in zip(c.dates[keep], r[keep], shown.level[keep], shown.broken[keep])]
    a.detail = {"method": o["method"], "confidence": conf, "horizon": o["horizon"], "window": n, "days": shown.days}
    return a


@card("risk", "fall_chance", {"fall_chance": out("Chance of a fall", "pfFallChance", fall=("Fall", PCT, "x"), chance=("Chance", PCT, "value"))},
      (Opt("years", "Within", 1, 0.25, 20, 0.25, unit="years"), Opt("fall", "A fall of", 0.2, 0.02, 0.8, 0.01, kind="share"), Opt("block", "Days kept together", 21, 1, 126, 1, unit="days")))
def fall_chance(c: Ctx, o: dict) -> Answer:
    a = Answer()
    deep, end = evidence.falls(c.mix, o["years"], 4000, o["block"])
    grid = np.arange(0.02, min(max(-np.quantile(deep, 0.005), 0.1), 0.95) + 0.02, 0.01)
    a.tables["fall_chance"] = [{"fall": float(g), "chance": float((deep <= -g).mean())} for g in grid]
    a.detail = {"chance": float((deep <= -o["fall"]).mean()), "fall": o["fall"], "years": o["years"], "usual": float(-np.median(deep)), "bad": float(-np.quantile(deep, 0.05)), "loss": float((end < 1).mean())}
    return a


@card("risk", "correlation", {"correlation": out("Correlation", "pfCorrelation", a=("Holding", TEXT, "x"), b=("With", TEXT, "group"), correlation=("Correlation", RATIO, "value"))},
      (Opt("linkage", "Joined by", "ward", kind="choice", choices=(("ward", "Ward"), ("average", "Average"), ("single", "Nearest"), ("complete", "Furthest"))), Opt("days", "Days", 504, 60, 2520, 21, unit="days")))
def correlation(c: Ctx, o: dict) -> Answer:
    a = Answer()
    if len(c.w) < 2:
        raise ValueError("Needs two holdings")
    corr = np.corrcoef(c.full[0][-int(o["days"]) :], rowvar=False)
    link, order = tree(corr, o["linkage"]) if len(corr) > 2 else (np.zeros((0, 4)), [0, 1])
    names = [c.names[i] for i in order]
    a.tables["correlation"] = [{"a": c.names[i], "b": c.names[j], "correlation": corr[i, j]} for i in order for j in order]
    n = len(corr)
    a.detail = {"order": names, "link": link.tolist(), "leaves": order, "average": float((corr.sum() - n) / (n * (n - 1)))}
    return a


@card("risk", "tail_correlation", {"tail_correlation": out("On the market's worst days", "pfTail", when=("When", TEXT, "group"), correlation=("Average correlation", RATIO, "value"), kept=("Volatility removed by spreading", PCT, "value")),
                                   "tail_holdings": out("Each holding on the worst days", "pfTailHoldings", name=("Holding", TEXT, "group"), all=("With the rest, all days", RATIO, "was"), worst=("With the rest, worst days", RATIO, "value"))},
      (Opt("share", "Worst days", 0.1, 0.02, 0.25, 0.01, kind="share"), Opt("days", "Days", 2520, 250, 5000, 10, unit="days")))
def tail_correlation(c: Ctx, o: dict) -> Answer:
    a = Answer()
    held = np.abs(c.w) > 1e-6
    if held.sum() < 2:
        raise ValueError("Needs two holdings")
    x, m = c.full[0][-int(o["days"]) :][:, held], c.market[-int(o["days"]) :]
    if len(x) * o["share"] < 20:
        raise ValueError("Too few bad days in this window")
    got, w = risk.tail_correlation(x, m, o["share"]), c.w[held]

    def kept(rows):
        sd = x[rows].std(axis=0)
        return float(1 - (x[rows] @ w).std() / (np.abs(w) @ sd))

    low, high = np.quantile(m, o["share"]), np.quantile(m, 1 - o["share"])
    a.tables["tail_correlation"] = [{"when": n, "correlation": got[k], "kept": kept(r) if r is not None else None} for k, n, r in (("all", "All days", slice(None)), ("best", "Market's best days", m >= high), ("worst", "Market's worst days", m <= low), ("normal", "Worst days, if normal", None))]
    rest = (x @ w)[:, None] - x * w
    pair = lambda rows: [float(np.corrcoef(x[rows, j], rest[rows, j])[0, 1]) for j in range(len(w))]
    a.tables["tail_holdings"] = sorted(({"name": n, "all": p, "worst": q} for n, p, q in zip(np.array(c.names)[held], pair(slice(None)), pair(m <= low))), key=lambda r: r["all"] - r["worst"])
    a.detail = {**got, "days": int((m <= low).sum()), "excess": got["worst"] - got["normal"]}
    return a


@card("risk", "one_bet", {"one_bet": out("Close to one bet", "pfOneBet", a=("Holding", TEXT, "group"), b=("And", TEXT, "group"), correlation=("Correlation", RATIO, "value"), weight=("Together", PCT, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), falls=("Down together", PCT, "value"))},
      (Opt("above", "Above", 0.7, 0.3, 0.99, 0.01),))
def one_bet(c: Ctx, o: dict) -> Answer:
    a = Answer()
    x = c.x
    corr = np.corrcoef(x, rowvar=False) if len(c.w) > 1 else np.ones((1, 1))
    down = x < 0
    rows = []
    for i in range(len(c.w)):
        for j in range(i):
            if corr[i, j] >= o["above"]:
                z, e = np.arctanh(min(corr[i, j], 0.99999)), 1.96 / np.sqrt(len(x) - 3)
                big, small = (i, j) if c.w[i] >= c.w[j] else (j, i)
                rows.append({"a": c.names[big], "b": c.names[small], "correlation": corr[i, j], "low": np.tanh(z - e), "high": np.tanh(z + e), "weight": c.w[i] + c.w[j], "falls": float((down[:, i] & down[:, j]).sum() / max(down[:, big].sum(), 1))})
    a.tables["one_bet"] = sorted(rows, key=lambda r: -r["correlation"])[:40]
    a.detail = {"pairs": len(c.w) * (len(c.w) - 1) // 2, "above": o["above"], "found": len(rows)}
    return a


@card("risk", "selling", {"selling": out("Days to sell", "pfSelling", name=("Holding", TEXT, "group"), value=("Value", MONEY, "value"), traded=("Traded a day", MONEY, "value"), days=("Days to sell", DAYS, "value"), hurry=("Cost to sell in a day", PCT, "value"), cost=("Cost in money", MONEY, "value"))},
      (Opt("part", "Of the day's trading", 0.1, 0.01, 0.5, 0.01, kind="share"), Opt("scale", "If the portfolio were worth", 0, 0, 1e12, 1, unit="$")))
def selling(c: Ctx, o: dict) -> Answer:
    a = Answer()
    value = o["scale"] or c.book.value
    money, traded = np.abs(c.w) * value, panel.dollars_traded(c.book.refs)
    days, hurry = risk.days_to_sell(money, traded, np.sqrt(np.diag(c.cov)) * risk.YEAR, o["part"])
    ok = np.isfinite(traded)
    if not ok.any():
        raise ValueError("Only tickers have a traded volume")
    a.tables["selling"] = sorted(({"name": n, "value": money[j], "traded": traded[j], "days": days[j], "hurry": hurry[j], "cost": hurry[j] * money[j]} for j, n in enumerate(c.names) if ok[j]), key=lambda r: -r["days"])
    within = [float(money[ok][days[ok] <= d].sum() / money.sum()) for d in (1, 5, 21)]
    a.detail = {"longest": float(days[ok].max()), "day": within[0], "week": within[1], "month": within[2], "cost": float(np.nansum(hurry * money)), "value": value, "left_out": [n for j, n in enumerate(c.names) if not ok[j]]}
    return a


def headline(c: Ctx, detail: dict) -> str:
    rows = risk.shares(c.cov, c.w)
    k = int(np.argmax(rows))
    return f"{c.names[k]} is {c.w[k]:.0%} of the money and {rows[k]:.0%} of the risk; volatility is {c.volatility:.1%} a year"
