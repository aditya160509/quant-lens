"""The past looked at in more ways: years ranked, how long the wait was, risk through time, the lead over the benchmark, income."""

from __future__ import annotations

import json
import math
import re

import numpy as np
import pandas as pd

from ..core import compare, figures, panel, risk
from .base import (
    COUNT,
    DATE,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    YEAR_,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    lines,
    out,
)
from .track import track

YEAR = 252


@card("performance", "quilt", {"quilt": out("Each year, best to worst", "pfQuilt", year=("Year", YEAR_, "x"), rank=("Place", COUNT, "group"), name=("Holding", TEXT, "group"), value=("Return", PCT, "value"))})
def quilt(c: Ctx, o: dict) -> Answer:
    """Every holding's own return in every year it had prices for, with the portfolio at today's weights among them."""
    a, b = Answer(), c.book
    year = np.asarray(b.dates.year)
    mix = pd.Series(c.mix, index=c.dates)
    for y in np.unique(year)[-20:]:
        r = b.returns[year == y]
        full = np.isfinite(r).mean(axis=0) > 0.95
        made = np.prod(1 + np.nan_to_num(r), axis=0) - 1
        rows = [(n, float(v)) for n, v, ok in zip(b.names, made, full, strict=True) if ok]
        own = mix[mix.index.year == y]
        if len(own) > 0.95 * len(r):
            rows.append(("Portfolio", float(np.prod(1 + own) - 1)))
        a.tables.setdefault("quilt", []).extend({"year": int(y), "rank": i + 1, "name": n, "value": v} for i, (n, v) in enumerate(sorted(rows, key=lambda q: -q[1])))
    if len(c.w) < 2:
        raise ValueError("Needs two holdings to rank")
    return a


@card("performance", "beside", {"beside": out("Each holding beside the whole", "pfBeside", name=("Holding", TEXT, "group"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), best=("Best year", PCT, "high"), worst=("Worst year", PCT, "low"), beta=("Beta", RATIO, "value"), correlation=("With the whole", RATIO, "value"), up=("Good days", PCT, "value"))})
def beside(c: Ctx, o: dict) -> Answer:
    """The same days for all, so nothing looks better for having started later. Days before a holding began are left out for everyone."""
    a, b = Answer(), c.book
    have = np.isfinite(b.returns)
    late = [n for n, k in zip(b.names, have.argmax(axis=0), strict=True) if k > len(b.dates) - 3 * YEAR]
    use = np.array([n not in late for n in b.names])
    first = int(have[:, use].argmax(axis=0).max()) if use.any() else 0
    r, cash, bench, market = (x[first:] for x in (np.nan_to_num(b.returns[:, use]), b.cash, b.benchmark, np.nan_to_num(panel.market_returns(b.dates))))
    if len(r) < YEAR:
        raise ValueError("The holdings share less than a year of prices")
    w = c.w[use]
    mix = r @ w + cash * (1 - w.sum())
    x = np.column_stack([mix, bench, r])
    s = compare.summaries(x, cash)
    v = np.vstack([np.ones(x.shape[1]), np.cumprod(1 + x, axis=0)])
    span = v[YEAR:] / v[:-YEAR] - 1
    m = market - market.mean()
    beta = m @ (x - x.mean(axis=0)) / (m @ m) if m.any() else np.full(x.shape[1], np.nan)
    names = ["Portfolio", c.benchmark_name, *(n for n, u in zip(b.names, use, strict=True) if u)]
    a.tables["beside"] = [{"name": n, "whole": j < 2, **{k: float(s[k][j]) for k in ("yearly", "volatility", "sharpe", "fall")}, "best": float(span[:, j].max()) if len(span) else None, "worst": float(span[:, j].min()) if len(span) else None, "beta": float(beta[j]), "correlation": float(np.corrcoef(x[:, j], mix)[0, 1]) if j else None, "up": float((x[:, j] > 0).mean())} for j, n in enumerate(names)]
    a.detail = {"from": str(b.dates[first].date()), "late": late, "days": len(r)}
    return a


WAITS = (1, 3, 6, 12, 24, 36, 60, 84, 120)


@card("performance", "waiting", {"waiting": out("How long you had to wait", "pfWaiting", months=("Held for", COUNT, "x"), worst=("Worst", PCT, "low"), low=("1 in 20 worse", PCT, "low"), middle=("Middle", PCT, "value"), best=("Best", PCT, "high"), lost=("Lost money", PCT, "value"), behind=("Behind the benchmark", PCT, "value"))},
      (Opt("yearly", "Show it a year", False, kind="switch"),))
def waiting(c: Ctx, o: dict) -> Answer:
    """Every day of the past as the day of buying today's mix."""
    a = Answer()
    v, b = (np.r_[0.0, np.cumsum(np.log1p(x))] for x in (c.mix, c.benchmark))
    never = None
    for m in WAITS:
        n = m * 21
        if len(v) <= n + 21:
            break
        got, other = np.expm1(v[n:] - v[:-n]), np.expm1(b[n:] - b[:-n])
        lost, behind = float((got < 0).mean()), float((got < other).mean())
        if o["yearly"] and m > 12:
            got = (1 + got) ** (12 / m) - 1
        a.tables.setdefault("waiting", []).append({"months": m, "worst": float(got.min()), "low": float(np.quantile(got, 0.05)), "middle": float(np.median(got)), "best": float(got.max()), "lost": lost, "behind": behind, "days": len(got)})
    if not a.tables:
        raise ValueError("Needs a few months of prices")
    for n in range(1, len(v) - 63):  # the shortest wait after which no day of buying had lost, and none longer had either
        if (v[n:] >= v[:-n] - 1e-12).all():
            never = n if never is None else never
        else:
            never = None
    a.detail = {"never": never, "from": str(c.dates[0].date()), "benchmark": c.benchmark_name, "years": len(v) / YEAR}
    return a


@card("risk", "through", {"through": out("Risk through time", "pfThrough", date=("Date", DATE, "x"), portfolio=("Portfolio", RATIO, "value"), benchmark=("Benchmark", RATIO, "was")), "through_shares": out("Who carried the risk", "pfThroughShares", date=("Date", DATE, "x"), name=("Holding", TEXT, "group"), share=("Share", PCT, "value"))},
      (Opt("what", "Show", "volatility", kind="choice", choices=(("volatility", "Volatility"), ("beta", "Market beta"), ("bets", "Bets by risk"), ("largest", "Largest share"))), Opt("days", "Over", 126, 42, 756, 21, unit="days"), Opt("as_", "Weights", "now", kind="choice", choices=(("now", "Of today"), ("then", "As they were")))))
def through(c: Ctx, o: dict) -> Answer:
    """Each date uses only the days before it. As they were needs a record of trades."""
    a, n = Answer(), int(o["days"])
    x, dates, bench, market = c.full[0], c.dates, c.benchmark, c.market
    if len(x) < n + 42:
        raise ValueError("The past here is shorter than that")
    held = None
    if o["as_"] == "then":
        t = track(c)
        if not t.own:
            raise ValueError("Add your trades to see the weights as they were")
        part = pd.DataFrame(t.held / np.maximum(t.value, 1e-9)[:, None], index=t.dates, columns=t.refs).T.groupby(level=0).sum().T
        held = part.reindex(index=dates, columns=c.book.refs).to_numpy()
    at = dated(dates[n - 1 :], 260) + n - 1
    rows = []
    for k in at:
        w = c.w if held is None else np.nan_to_num(held[k])
        if not np.abs(w).sum() > 1e-9:
            continue
        r = x[k - n + 1 : k + 1]
        cov = np.cov(r.T).reshape(len(w), len(w))
        share = risk.shares(cov, w)
        mix, m, b = r @ w, market[k - n + 1 : k + 1], bench[k - n + 1 : k + 1]
        if o["what"] == "volatility":
            mine, other = float(np.sqrt(w @ cov @ w * YEAR)), float(b.std(ddof=1) * math.sqrt(YEAR))
        elif o["what"] == "beta":
            mine, other = risk.beta(mix, m), risk.beta(b, m)
        elif o["what"] == "bets":
            mine, other = risk.bets(cov, w)["risk"], None
        else:
            mine, other = float(share.max()), None
        day = str(dates[k].date())
        rows.append({"date": day, "portfolio": mine, "benchmark": other})
        a.tables.setdefault("through_shares", []).extend({"date": day, "name": q, "share": float(s)} for q, s in zip(c.names, share, strict=True) if abs(s) > 1e-6)
    if len(rows) < 2:
        raise ValueError("Your trades cover too few days for that")
    a.tables["through"] = rows
    known = [r["portfolio"] for r in rows if r["portfolio"] is not None]
    a.detail = {"what": o["what"], "now": rows[-1]["portfolio"], "usual": float(np.median(known)), "high": max(known), "low": min(known), "benchmark": c.benchmark_name, "own": o["as_"] == "then"}
    return a


def phases(line: np.ndarray, depth: float) -> list[tuple[int, int, bool]]:
    """Stretches of a line from high to low and back up, a turn being a move of `depth` from the last extreme. (first, last, rising)"""
    out_, start, hi, lo, up = [], 0, 0, 0, True
    for i, v in enumerate(line):
        if up:
            if v > line[hi]:
                hi = i
            elif v <= line[hi] * (1 - depth):
                if hi > start:
                    out_.append((start, hi, True))
                start, lo, up = hi, i, False
        elif v < line[lo]:
            lo = i
        elif v >= line[lo] * (1 + depth):
            out_.append((start, lo, False))
            start, hi, up = lo, i, True
    out_.append((start, len(line) - 1, up))
    return [q for q in out_ if q[1] > q[0]]


@card("performance", "lead", {"lead_phases": out("In rising and falling markets", "pfLeadPhases", from_=("From", DATE, "x"), to=("To", DATE, "x"), phase=("Benchmark", TEXT, "group"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"), apart=("Lead", PCT, "value")),
                              "lead_line": out("Lead over the benchmark", "pfLeadLine", date=("Date", DATE, "x"), lead=("Lead", PCT, "value")),
                              "lead_holdings": out("Which holdings led", "pfLeadHoldings", name=("Holding", TEXT, "group"), lead=("Its lead a year", PCT, "value"), added=("Added to yours a year", PCT, "value"))},
      (Opt("months", "Rolling over", 12, 0, 60, 1, unit="months"), Opt("depth", "A market turns after", 0.1, 0.05, 0.5, 0.01, kind="share")))
def lead(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), track(c)
    r, b, dates = t.returns[1:], t.against[1:], t.dates[1:]
    if len(r) < 120:
        raise ValueError("Needs half a year of days")
    line = np.r_[1.0, np.cumprod(1 + b)]
    for first, last, up in phases(line, o["depth"]):
        x, y = (float(np.prod(1 + q[first:last]) - 1) for q in (r, b))
        a.tables.setdefault("lead_phases", []).append({"from_": str(t.dates[first].date()), "to": str(t.dates[last].date()), "phase": "Rising" if up else "Falling", "portfolio": x, "benchmark": y, "apart": x - y})
    n = int(o["months"]) * 21
    gap = np.log1p(r) - np.log1p(b)
    if n and len(gap) > n + 20:
        run = pd.Series(gap).rolling(n).sum().to_numpy()[n - 1 :] * YEAR / n
        a.tables["lead_line"] = lines(dates[n - 1 :], 900, lead=np.expm1(run))
    else:
        a.tables["lead_line"] = lines(dates, 900, lead=np.expm1(np.cumsum(gap)))
    base = np.where(t.value[:-1, None] > 1e-9, t.held[:-1] / np.maximum(t.value[:-1, None], 1e-9), 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        own = np.where(t.held[:-1] > 1e-6, t.profit[1:] / (t.held[1:] - t.profit[1:]), np.nan)
    ahead = np.where(np.isfinite(own), own - b[:, None], 0.0)
    on = np.isfinite(own)
    a.tables["lead_holdings"] = sorted(({"name": q, "lead": float(ahead[:, j].sum() / on[:, j].sum() * YEAR), "added": float((ahead[:, j] * base[:, j]).mean() * YEAR)} for j, q in enumerate(t.names) if on[:, j].sum() > 20), key=lambda q: -q["added"])
    rise = [q for q in a.tables["lead_phases"] if q["phase"] == "Rising"]
    fall = [q for q in a.tables["lead_phases"] if q["phase"] == "Falling"]
    a.detail = {"benchmark": c.benchmark_name, "rising": sum(q["apart"] > 0 for q in rise), "rises": len(rise), "falling": sum(q["apart"] > 0 for q in fall), "falls": len(fall), "months": int(o["months"]), "own": t.own}
    return a


SHOWN = ("yearly", "volatility", "sharpe", "fall", "average_fall", "short", "beta", "alpha", "tracking", "skew")
WORSE = {"volatility", "fall", "average_fall", "below", "loss", "short", "worst_day", "worst_month", "tracking"}


@card("risk", "scales", {"scales": out("Each figure on its own scale", "pfScales", measure=("Figure", TEXT, "group"), portfolio=("Portfolio", RATIO, "value"), benchmark=("Benchmark", RATIO, "was"), low=("Lowest holding", RATIO, "low"), high=("Highest holding", RATIO, "high"), good=("Good", RATIO, "value"), bad=("Bad", RATIO, "value"))},
      (Opt("marks", "Your marks", "", kind="text"),))
def scales(c: Ctx, o: dict) -> Answer:
    """Portfolio, benchmark and holdings on one line each. `marks` is a JSON object of figure to [good, bad]."""
    a = Answer()
    try:
        marks = {str(k): [None if x is None else float(x) for x in v][:2] for k, v in json.loads(o["marks"]).items()} if o["marks"] else {}
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Could not read the marks") from None
    n = int(c.p["window"])
    x, cash, bench, market = c.full[0][-n:], c.cash[-n:], c.benchmark[-n:], c.market[-n:]
    got = figures.Lines(np.column_stack([c.mix[-n:], bench, x]), cash, bench, market)
    for k in SHOWN:
        label, unit, how = figures.RETURNS[k]
        v = np.asarray(how(got), float)
        good, bad = marks.get(k, [None, None])
        less = k in WORSE
        state = None
        if good is not None and (v[0] <= good if less else v[0] >= good):
            state = "good"
        elif bad is not None and (v[0] >= bad if less else v[0] <= bad):
            state = "bad"
        a.tables.setdefault("scales", []).append({"key": k, "measure": label, "unit": unit, "portfolio": float(v[0]), "benchmark": float(v[1]) if k != "tracking" else None, "low": float(np.nanmin(v[2:])), "high": float(np.nanmax(v[2:])), "good": good, "bad": bad, "less": less, "state": state})
    a.detail = {"benchmark": c.benchmark_name, "days": len(x)}
    return a


@card("performance", "income", {"income": out("Income received", "pfIncome", month=("Month", DATE, "x"), name=("Holding", TEXT, "group"), money=("Money", MONEY, "value")),
                                "income_by": out("Income by holding", "pfIncomeBy", name=("Holding", TEXT, "group"), year=("Last 12 months", MONEY, "value"), all=("In all", MONEY, "value"), on_cost=("Of what you paid", PCT, "value"), on_value=("Of its value", PCT, "value"))},
      (Opt("by", "By", "quarter", kind="choice", choices=(("month", "Month"), ("quarter", "Quarter"), ("year", "Year"))),))
def income(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), track(c)
    if not t.replay:
        raise ValueError("Add your trades to see what they paid you")
    d = pd.DataFrame(t.replay.dividends, index=t.replay.dates, columns=[panel.label(r) for r in t.replay.refs])
    d = d.loc[t.dates[0] : t.dates[-1]].T.groupby(level=0).sum().T
    if not d.to_numpy().sum() > 0:
        raise ValueError("No income is on record")
    by = d.groupby(d.index.to_period({"month": "M", "quarter": "Q", "year": "Y"}[o["by"]])).sum()
    a.tables["income"] = [{"month": str(p.start_time.date()), "name": n, "money": float(v)} for p, r in by.iterrows() for n, v in r.items() if v > 0.005]
    last = d[d.index > d.index[-1] - pd.DateOffset(years=1)].sum()
    paid: dict[str, float] = {}
    for x in t.replay.open_lots:
        paid[panel.label(x.ref)] = paid.get(panel.label(x.ref), 0.0) + x.shares * x.cost
    worth = dict(zip(c.names, c.w * c.book.value, strict=True))
    a.tables["income_by"] = sorted(({"name": n, "year": float(last[n]), "all": float(d[n].sum()), "on_cost": float(last[n] / paid[n]) if paid.get(n, 0) > 0 else None, "on_value": float(last[n] / worth[n]) if worth.get(n, 0) > 0 else None} for n in d if d[n].sum() > 0.005), key=lambda r: -r["year"])
    held = sum(paid.values())
    a.detail = {"year": float(last.sum()), "all": float(d.to_numpy().sum()), "on_cost": float(last.sum() / held) if held > 0 else None, "guessed": not t.replay.own_dividends, "before": float(d[(d.index <= d.index[-1] - pd.DateOffset(years=1)) & (d.index > d.index[-1] - pd.DateOffset(years=2))].to_numpy().sum())}
    return a


def yardstick(c: Ctx, text: str) -> tuple[str, np.ndarray]:
    """A benchmark as it is written: a ticker, a blend such as 60 SPY 40 AGG, cash with a spread, a rate a year, or one of the reader's portfolios by name."""
    said = " ".join(text.split())
    from ..core import store

    if m := re.fullmatch(r"cash(?:\s*\+\s*([\d.]+)\s*%?)?", said, re.IGNORECASE):
        more = float(m[1] or 0) / 100
        return f"Cash plus {more:.1%}" if more else "Cash", c.book.cash + (1 + more) ** (1 / YEAR) - 1
    if m := re.fullmatch(r"(-?[\d.]+)\s*%", said):
        return f"{float(m[1]):g}% a year", np.full(len(c.book.dates), (1 + float(m[1]) / 100) ** (1 / YEAR) - 1)
    own = next((q for q in store.listing() if q["name"].lower() == said.lower() or f"p:{q['id']}" == said), None)
    if own:
        ref = f"p:{own['id']}"
        return own["name"], np.nan_to_num(panel.prices([ref]).pct_change(fill_method=None)[ref].reindex(c.book.dates).to_numpy())
    parts = re.findall(r"([\d.]+)\s*%?\s+([A-Za-z][\w.\-]*)", said)
    pairs = [(float(w), panel.data_loader.normalize_symbol(r.upper())) for w, r in parts] if parts and " ".join(f"{w} {r}" for w, r in parts) == said.replace("%", "") else [(100.0, panel.data_loader.normalize_symbol(said.upper()))]
    if strange := [r for _, r in pairs if r not in panel.known()]:
        raise ValueError(f"No prices for {strange[0]}")
    x = panel.prices(list(dict.fromkeys(r for _, r in pairs))).pct_change(fill_method=None).reindex(c.book.dates)
    total = sum(w for w, _ in pairs)
    line = sum(w / total * x[r].to_numpy() for w, r in pairs)
    return (panel.label(pairs[0][1]) if len(pairs) == 1 else ", ".join(f"{w:g} {panel.label(r)}" for w, r in pairs)), line


@card("performance", "yardsticks", {"yardsticks": out("Against several benchmarks", "pfYardsticks", name=("Benchmark", TEXT, "group"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), apart=("Your lead a year", PCT, "value"), tracking=("Tracking error", PCT, "value")), "yardstick_lines": out("Growth beside them", "pfYardstickLines", date=("Date", DATE, "x"), name=("Name", TEXT, "group"), value=("Growth", RATIO, "value"))},
      (Opt("list", "Benchmarks", "", kind="text"),))
def yardsticks(c: Ctx, o: dict) -> Answer:
    """Every one over the days that all of them have, a blend put back to its shares each day."""
    a, t = Answer(), track(c)
    asked = [x for x in re.split(r"[,;\n]", o["list"]) if x.strip()] or [c.benchmark_name, "60 SPY 40 AGG", "cash"]
    if len(asked) > 10:
        raise ValueError("At most ten benchmarks")
    got = dict(yardstick(c, x) for x in asked)
    frame = pd.DataFrame(got, index=c.book.dates).reindex(t.dates)
    frame.insert(0, "Portfolio", t.returns)
    frame = frame.iloc[1:].dropna()
    if len(frame) < 60:
        raise ValueError("These share less than 60 days with the portfolio")
    cash = pd.Series(t.cash, index=t.dates).reindex(frame.index).to_numpy()
    x = frame.to_numpy(float)
    s = compare.summaries(x, cash)
    for j, name in enumerate(frame.columns):
        a.tables.setdefault("yardsticks", []).append({"name": name, "own": j == 0, **{k: float(s[k][j]) if np.isfinite(s[k][j]) else None for k in ("yearly", "volatility", "sharpe", "fall")}, "apart": float(s["yearly"][0] - s["yearly"][j]) if j else None, "tracking": float((x[:, 0] - x[:, j]).std(ddof=1) * math.sqrt(YEAR)) if j else None})
    at = dated(frame.index, 400)
    v = np.cumprod(1 + x, axis=0)
    a.tables["yardstick_lines"] = [{"date": str(frame.index[k].date()), "name": n, "value": float(v[k, j])} for k in at for j, n in enumerate(frame.columns)]
    a.detail = {"asked": [q.strip() for q in asked], "from": str(frame.index[0].date()), "beat": sum(1 for r in a.tables["yardsticks"][1:] if r["apart"] > 0), "of": len(asked)}
    return a
