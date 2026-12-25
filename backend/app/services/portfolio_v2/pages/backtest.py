"""Backtest: how would this mix have done, and does the rule matter?"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import replace

import numpy as np
import pandas as pd

from app.services.shared import metrics as M

from ..core import compare, evidence, panel, store
from ..core.construction import METHODS, Limits
from ..core.ledger import money_weighted
from ..core.simulate import EVERY, LOTS, Rules, Run, calendar, period_length, simulate
from .base import (
    COUNT,
    DATE,
    DAYS,
    INPUTS,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    YEAR_,
    Answer,
    Ctx,
    Opt,
    card,
    inp,
    lines,
    out,
)

HOLD = (("target", "Its targets"), ("now", "What is held now"), ("chosen", "Weights chosen again by a method"), ("file", "Weights by date, from you"))
EARLY = (("wait", "Start when all of them trade"), ("spread", "Share their money among the rest"), ("estimate", "Estimate them from the market"))
INPUTS["backtest"] = (
    inp("Portfolio", "portfolio_id", "Portfolio", ""), inp("Portfolio", "hold", "Weights", "target", kind="choice", choices=HOLD),
    inp("Portfolio", "method", "Method", "risk_parity", kind="choice", choices=tuple(METHODS.items()), needs=("hold", "chosen")), inp("Portfolio", "window", "Past days it learns from", 756, 120, 2520, unit="days", needs=("hold", "chosen")), inp("Portfolio", "most", "Most in one holding", 1.0, 0.02, 1, 0.01, kind="share", needs=("hold", "chosen")),
    inp("Portfolio", "file", "Weights by date", "", kind="text", needs=("hold", "file"), help="A first column of dates, then a column for each ticker with its weight, or 1 and 0 for in and out. Each row counts from the next trading day."),
    inp("Portfolio", "against", "Beside portfolio", "", kind="text"),
    inp("Period", "start", "From", "", kind="text", type="date"), inp("Period", "end", "To", "", kind="text", type="date"), inp("Period", "early", "Holdings with no prices yet", "wait", kind="choice", choices=EARLY),
    inp("Rebalancing", "every", "On a calendar", "quarter", kind="choice", choices=tuple(EVERY.items())), inp("Rebalancing", "band", "When a weight is off by", 0.0, 0, 1, 0.005, kind="share", help="0 is off"), inp("Rebalancing", "relative", "Measured as a share of the target", False, kind="switch"), inp("Rebalancing", "to_edge", "Trade only back to the edge", False, kind="switch"),
    inp("Costs", "cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), inp("Costs", "fee", "Fee a year", 0.0, 0, 0.05, 0.0005, kind="share"), inp("Costs", "borrow", "Borrowing above cash", 0.015, 0, 0.1, 0.0025, kind="share"), inp("Costs", "lag", "Trades at the close, days later", 1, 0, 5, 1, unit="days"),
)


def by_date(b: panel.Book, text: str) -> tuple[panel.Book, np.ndarray, np.ndarray]:
    """The reader's own weights by date: what they are about, one row for each date, and the row in force after each day. A row dated on a day is known at its close and traded on the next."""
    from ..core import importer

    if not text.strip():
        raise ValueError("Paste your weights: a column of dates, then one for each ticker")
    rows = importer.cells(text)
    head, body = rows[0], rows[1:]
    if len(head) < 2 or not body:
        raise ValueError("The first line names the columns: a date, then tickers")
    refs = [panel.data_loader.normalize_symbol(str(x).strip().upper().replace("-", "_")) for x in head[1:]]
    if strange := [h for h, r in zip(head[1:], refs, strict=True) if r not in panel.known()]:
        raise ValueError(f"No prices for {', '.join(map(str, strange[:3]))}")
    if len(set(refs)) < len(refs):
        raise ValueError("A ticker is there twice")
    days = importer._dates([r[0] for r in body])
    table = pd.DataFrame([[importer.number(r[j]) if j < len(r) else 0.0 for j in range(1, len(head))] for r in body], index=pd.to_datetime(days), columns=refs).astype(float)
    if table.index.isna().any():
        raise ValueError(f"Could not read the date {body[int(np.argmax(table.index.isna()))][0]}")
    table = table.fillna(0.0).sort_index()
    table = table[~table.index.duplicated(keep="last")]
    w = table.to_numpy()
    size = np.abs(w).sum(axis=1)
    if np.nanmax(np.abs(w)) > 1.5 or ("%" in text):
        w = w / 100
    elif set(np.unique(w)) <= {-1.0, 0.0, 1.0} and size.max() > 1:  # in and out: what is in shares the money
        w = w / np.maximum(size, 1)[:, None]
    if np.abs(w).sum(axis=1).max() > 5:
        raise ValueError("The weights of a day add up to more than 5 times the money")
    prices = panel.prices([*refs, b.doc.benchmark])
    r = prices[refs].pct_change(fill_method=None).to_numpy()[1:]
    dates = prices.index[1:]
    bench = np.nan_to_num(prices[b.doc.benchmark].pct_change(fill_method=None).to_numpy()[1:])
    book = panel.Book(b.id, b.doc, refs, [panel.label(x) for x in refs], [""] * len(refs), w[-1], b.value, prices[refs], r, dates, bench, panel.cash_returns(prices.index)[1:], b.updated)
    return book, w, np.searchsorted(table.index, dates, side="left") - 1  # in force after the close of the day after its date


class Test:
    """The days, weights and rules of one backtest."""

    def __init__(self, c: Ctx, book: panel.Book | None = None):
        p, b = c.p, book or c.book
        dated_ = by_date(b, p["file"]) if p["hold"] == "file" and book is None else None
        if dated_:
            b = dated_[0]
        w = b.targets if p["hold"] == "target" and b.targets is not None else b.weights
        self.used_targets = bool(p["hold"] == "target" and b.targets is not None)
        ok = np.isfinite(b.returns)
        held = np.abs(w) > 1e-9 if not dated_ else np.abs(dated_[1]).sum(axis=0) > 1e-9
        if not held.any():
            raise ValueError("Nothing is held")
        ready = ok[:, held].all(axis=1)
        first = int(np.argmax(ready)) if ready.any() else len(ready)
        if p["early"] == "spread":
            first = int(np.argmax(ok[:, held].any(axis=1)))
        elif p["early"] == "estimate":
            first = 0
        self.first_all = str(b.dates[int(np.argmax(ready))].date()) if ready.any() else None
        lo = max(first, int(b.dates.searchsorted(pd.Timestamp(p["start"]))) if p["start"] else 0)
        hi = int(b.dates.searchsorted(pd.Timestamp(p["end"]), side="right")) if p["end"] else len(b.dates)
        self.rules = Rules(every=p["every"], band=p["band"], relative=p["relative"], to_edge=p["to_edge"], lag=int(p["lag"]), cost=p["cost"] / 1e4, borrow=p["borrow"], fee=p["fee"])
        self.walk: compare.Walk | None = None
        if p["hold"] == "chosen":
            r = b.returns
            recipe = compare.Recipe(window=int(p["window"]))
            full = np.isfinite(r).cumsum(axis=0) >= recipe.window
            start = int(np.argmax(full.sum(axis=1) >= max(1, math.ceil(held.sum() * 0.5)))) if (full.sum(axis=1) >= max(1, math.ceil(held.sum() * 0.5))).any() else len(r)
            lo = max(lo, start)
            if hi - lo < 60:
                raise ValueError("Too few days are left after the ones it learns from")
            again = p["every"] if p["every"] in ("month", "quarter", "half", "year") else "quarter"
            self.walk = compare.walk(r[:hi], b.dates[:hi], [p["method"]], Limits.free(len(b.refs), p["most"]), recipe, again, b.cash[:hi], lo)[p["method"]]
            targets, which = self.walk.targets, self.walk.which[lo:hi]
        elif dated_:
            lo = max(lo, int(np.argmax(dated_[2] >= 0)) + 1)  # bought at the close of the first day it is in force, so it earns from the day after
            targets, which = dated_[1], dated_[2][lo:hi]
        elif p["early"] == "spread" and not ready[max(lo, 0) : hi].all():
            on = ok[lo:hi]
            sets, which = np.unique(on & held, axis=0, return_inverse=True)
            which = which.reshape(-1)
            total = w.sum()
            targets = np.array([np.where(s, w, 0) * (total / np.where(s, w, 0).sum() if abs(np.where(s, w, 0).sum()) > 1e-9 else 0) for s in sets])
        else:
            targets, which = w[None, :], np.zeros(hi - lo, int)
        if hi - lo < 60:
            raise ValueError(f"Less than 60 days are left. All of these holdings trade from {self.first_all}." if self.first_all else "These holdings never trade together")
        cut = slice(lo, hi)
        self.book, self.w, self.targets, self.which = b, w, targets, which
        self.gap = ~ok[cut]
        self.r = np.nan_to_num(b.returns[cut]) if p["early"] != "estimate" else b.complete(cut)[0]
        self.dates, self.cash, self.bench = b.dates[cut], b.cash[cut], b.benchmark[cut]

    def run(self, rules: Rules | None = None, **k) -> Run:
        return simulate(self.r, self.targets, self.dates, rules or self.rules, which=self.which, cash=self.cash, **k)

    def equal(self, rules: Rules | None = None) -> Run:
        on = (np.abs(self.targets) > 1e-12) if self.walk is None else np.ones_like(self.targets, bool)
        if self.walk is not None:
            first = np.array([np.isfinite(self.book.returns[: d + 1, j]).sum() > 60 for d in self.walk.days for j in range(self.r.shape[1])]).reshape(on.shape)
            on = first
        even = on / np.maximum(on.sum(axis=1, keepdims=True), 1)
        return simulate(self.r, even, self.dates, rules or self.rules, which=self.which, cash=self.cash)

    def stats(self, run: Run) -> dict[str, float | None]:
        years = len(run.returns) / 252
        return {**compare.summary(run.returns, self.cash), "turnover": float((run.traded / run.value[:-1]).sum() / 2 / years), "trades": float(run.fills.sum() / years), "cost": float((run.cost / run.value[:-1]).sum() / years)}


def test(c: Ctx) -> Test:
    if "_test" not in c.__dict__:
        c.__dict__["_test"] = Test(c)
    return c.__dict__["_test"]


def main(c: Ctx) -> Run:
    if "_main" not in c.__dict__:
        c.__dict__["_main"] = test(c).run()
    return c.__dict__["_main"]


def equal(c: Ctx) -> Run:
    if "_equal" not in c.__dict__:
        c.__dict__["_equal"] = test(c).equal()
    return c.__dict__["_equal"]


_S = {"yearly": ("Return a year", PCT, "value"), "volatility": ("Volatility", PCT, "value"), "sharpe": ("Sharpe", RATIO, "value"), "fall": ("Worst fall", PCT, "value")}
_R = {**_S, "turnover": ("Traded a year", PCT, "value"), "trades": ("Days traded a year", COUNT, "value"), "cost": ("Cost a year", PCT, "value")}


@card("backtest", "result", {"bt_growth": out("Growth", "pfBacktest", date=("Date", DATE, "x"), portfolio=("Portfolio", RATIO, "value"), benchmark=("Benchmark", RATIO, "was"), equal=("Equal weight", RATIO, "was"), beside=("Beside", RATIO, "was")), "bt_stats": out("Figures", "dataTable", name=("Mix", TEXT, "group"), **_S, sortino=("Sortino", RATIO, "value"), worst_year=("Worst year", PCT, "value"), turnover=("Traded a year", PCT, "value"), trades=("Days traded a year", COUNT, "value"), cost=("Cost a year", PCT, "value"))})
def result(c: Ctx, o: dict) -> Answer:
    a, t, run, even = Answer(), test(c), main(c), equal(c)
    cols = {"portfolio": np.cumprod(1 + run.returns), "benchmark": np.cumprod(1 + t.bench), "equal": np.cumprod(1 + even.returns)}
    rows = [{"key": "portfolio", "name": c.book.doc.name, **t.stats(run)}, {"key": "equal", "name": "Equal weight", **t.stats(even)}, {"key": "benchmark", "name": c.benchmark_name, **compare.summary(t.bench, t.cash), "turnover": None, "trades": None, "cost": None}]
    if c.p["against"] and c.p["against"] != c.book.id:
        other = Test(c, panel.book(c.p["against"]))
        r = pd.Series(other.run().returns, index=other.dates).reindex(t.dates)
        if r.notna().mean() > 0.98:
            r = r.fillna(0).to_numpy()
            cols["beside"] = np.cumprod(1 + r)
            rows.insert(1, {"key": "beside", "name": other.book.doc.name, **compare.summary(r, t.cash), "turnover": None, "trades": None, "cost": None})
        else:
            c.notes.append(f"{other.book.doc.name} does not cover the same days, so it is left out.")
    a.tables["bt_growth"] = lines(t.dates, **cols)
    a.tables["bt_stats"] = rows
    a.detail = {"from": str(t.dates[0].date()), "to": str(t.dates[-1].date()), "years": len(t.dates) / 252, "benchmark": c.benchmark_name, "targets": t.used_targets, "first_all": t.first_all, "names": {"beside": rows[1]["name"] if "beside" in cols else None}, "own": rows[0], "estimated": float((t.gap @ np.abs(t.w) / max(np.abs(t.w).sum(), 1e-9)).mean()) if c.p["early"] == "estimate" else 0.0}
    return a


@card("backtest", "verdict", {"bt_verdict": out("Better, or luck", "pfVerdict", against=("Against", TEXT, "group"), apart=("Apart a year, at the same risk", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), luck=("Chance it is luck", PCT, "value"), years_needed=("Years needed", COUNT, "value"), verdict=("Verdict", TEXT, "group"))},
      (Opt("draws", "Redraws", 2000, 200, 10000, 100), Opt("block", "Days kept together", 21, 1, 126, 1, unit="days"), Opt("bar", "Call it better below", 0.05, 0.01, 0.2, 0.01, kind="share")))
def verdict(c: Ctx, o: dict) -> Answer:
    a, t, run = Answer(), test(c), main(c)
    rows = []
    for name, other in (("Equal weight", equal(c).returns), (c.benchmark_name, t.bench)):
        rows.append(judge(evidence.at_same_risk(run.returns, other, t.cash), name, int(o["draws"]), o["block"], o["bar"]))
    a.tables["bt_verdict"] = rows
    over = run.returns - t.cash
    s = float(over.mean() / over.std()) if over.std() > 0 else 0.0
    tried = store.count_tries(c.book.id, [(_hash(c), s)]) if c.book.id else [s]
    a.detail = {"tries": len(tried), "sure": evidence.deflated(s, over, tried), "years": len(over) / 252, "sharpe": s * math.sqrt(252), "rows": rows}
    return a


@card("backtest", "without", {"bt_without": out("Without each holding", "pfWithout", name=("Left out", TEXT, "group"), weight=("Weight", PCT, "was"), **_S, sharpe_change=("Sharpe, change", RATIO, "value"), fall_change=("Worst fall, change", PCT, "value"))})
def without(c: Ctx, o: dict) -> Answer:
    """The same backtest with one holding gone and its money shared among the rest."""
    a, t = Answer(), test(c)
    if t.walk is not None:
        raise ValueError("Choose fixed weights to see the mix without each holding")
    held = np.flatnonzero(np.abs(t.w) > 1e-9)
    if len(held) < 2:
        raise ValueError("Needs two holdings")
    base = compare.summary(main(c).returns, t.cash)
    for j in held[np.argsort(-np.abs(t.w[held]))][:60]:
        left = t.targets.copy()
        left[:, j] = 0
        size = left.sum(axis=1, keepdims=True)
        left = np.where(np.abs(size) > 1e-9, left * t.targets.sum(axis=1, keepdims=True) / np.where(np.abs(size) > 1e-9, size, 1), 0)
        s = compare.summary(simulate(t.r, left, t.dates, t.rules, which=t.which, cash=t.cash).returns, t.cash)
        a.tables.setdefault("bt_without", []).append({"name": t.book.names[j], "weight": float(t.w[j]), **{k: s[k] for k in _S}, "sharpe_change": s["sharpe"] - base["sharpe"], "fall_change": s["fall"] - base["fall"]})
    a.tables["bt_without"].sort(key=lambda r: r["sharpe_change"])
    worst = a.tables["bt_without"][0]
    a.detail = {"most": worst["name"], "sharpe": base["sharpe"], "left": worst["sharpe"], "better": sum(1 for r in a.tables["bt_without"] if r["sharpe_change"] > 0.005)}
    return a


@card("backtest", "random", {"bt_random": out("Against random portfolios", "pfRandom", yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "x"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"))},
      (Opt("drawn", "Drawn at random", "names", kind="choice", choices=(("names", "Other names, your weights"), ("weights", "Other weights, your names"), ("both", "Both"))), Opt("pool", "Choose from", "all", kind="choice", choices=(("all", "Everything with prices"), ("funds", "Common funds"), ("list", "My list")), needs=("drawn", ("names", "both"))),
       Opt("names", "My list", "", kind="text", needs=("pool", "list")), Opt("runs", "Portfolios", 500, 200, 5000, 100), Opt("of", "Judged by", "sharpe", kind="choice", choices=(("sharpe", "Sharpe"), ("yearly", "Return"), ("fall", "Worst fall")))))
def random(c: Ctx, o: dict) -> Answer:
    """Was it the names, or the weights? The same number of holdings drawn blindly, traded by the same rules over the same days."""
    from .construct import COMMON_FUNDS, refs_of

    a, t = Answer(), test(c)
    if t.walk is not None:
        raise ValueError("Choose fixed weights to compare with random portfolios")
    held = np.flatnonzero(np.abs(t.w) > 1e-9)
    size, sizes = t.w[held], len(held)
    if sizes < 2:
        raise ValueError("Needs two holdings")
    if t.gap[:, held].any():
        raise ValueError("Start when all of the holdings trade to compare with random portfolios")
    rng, runs, x = np.random.default_rng(11), int(o["runs"]), t.r[:, held]
    if o["drawn"] != "weights":
        known = panel.known()
        refs = {"all": sorted(known), "funds": [r for r in COMMON_FUNDS if r in known], "list": refs_of(o["names"])}[o["pool"]]
        r = panel.prices(refs).pct_change(fill_method=None).reindex(t.dates)
        full = r.columns[(r.notna().mean() > 0.995).to_numpy()]
        if len(full) < sizes + 2:
            raise ValueError(f"Only {len(full)} names have prices over these days. Shorten the period or choose from more.")
        x = np.nan_to_num(r[full].to_numpy())
    n = x.shape[1]
    long = bool((size > 0).all())
    if o["drawn"] != "names" and not long:
        raise ValueError("Random weights are drawn for portfolios without shorts")
    got = []
    for _ in range(runs):
        who = np.arange(n) if o["drawn"] == "weights" else rng.choice(n, sizes, replace=False)
        w = size if o["drawn"] == "names" else rng.dirichlet(np.ones(sizes)) * size.sum()
        got.append(simulate(x[:, who], w, t.dates, t.rules, cash=t.cash).returns)
    mine = compare.summary(main(c).returns, t.cash)
    keep = ("yearly", "volatility", "sharpe", "fall")
    all_ = compare.summaries(np.array(got).T, t.cash)
    a.tables["bt_random"] = [{k: all_[k][i] for k in keep} for i in range(runs)]
    beats = {k: float(np.mean(mine[k] > all_[k])) for k in ("yearly", "sharpe", "fall")}
    a.detail = {"drawn": o["drawn"], "from": n, "size": sizes, "of": o["of"], "own": {k: mine[k] for k in keep}, "beats": beats, "middle": {k: float(np.median(all_[k])) for k in keep}, "runs": runs, "survivors": o["drawn"] != "weights" and o["pool"] == "all"}
    return a


def _hash(c: Ctx) -> str:
    return hashlib.sha256(json.dumps(["backtest", {k: v for k, v in c.p.items() if k != "portfolio_id"}, c.book.refs, [round(float(x), 4) for x in test(c).w]], sort_keys=True, default=str).encode()).hexdigest()[:20]


def judge(excess: np.ndarray, name: str = "", draws: int = 2000, block: float = 21, bar: float = 0.05) -> dict:
    """Is the difference real? `excess` is measured at the same risk, so a calmer mix is not called worse for being calmer. Better or worse only when chance alone would show it less often than `bar`."""
    apart = float(excess.mean() * 252)
    if np.ptp(excess) < 1e-12:
        return {"against": name, "apart": 0.0, "low": 0.0, "high": 0.0, "luck": 1.0, "years_needed": None, "verdict": "The same"}
    up, down = evidence.best_by_luck(excess[:, None], draws, block)[1][0], evidence.best_by_luck(-excess[:, None], draws, block)[1][0]
    spread = evidence._means(excess[:, None], draws, block, 7)[:, 0] * 252
    say = "Better" if up < bar else "Worse" if down < bar else "Not proven"
    return {"against": name, "apart": apart, "low": float(np.quantile(spread, 0.05)), "high": float(np.quantile(spread, 0.95)), "luck": float(up if apart > 0 else down), "years_needed": evidence.years_needed(excess if apart > 0 else -excess), "verdict": say}


@card("backtest", "rules", {"bt_rules": out("Every rebalance rule", "pfRules", rule=("Rule", TEXT, "group"), **_R, apart=("Against never", PCT, "value"))},
      (Opt("bands", "Bands, points", "2, 5, 10", kind="text"), Opt("edge", "Also back to the edge only", True, kind="switch")))
def rules(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), test(c)
    if t.walk is not None:
        raise ValueError("A method that chooses weights again sets its own days to trade")
    plan: list[tuple[str, Rules]] = [(v, replace(t.rules, every=k, band=0, to_edge=False)) for k, v in EVERY.items() if k not in ("day", "week")]
    for text in o["bands"].replace(";", ",").split(","):
        if text.strip():
            b = float(text)
            if not 0 < b <= 100:
                raise ValueError("A band is between 0 and 100 points")
            plan.append((f"Off by {b:g} points", replace(t.rules, every="never", band=b / 100, relative=False, to_edge=False)))
            if o["edge"]:
                plan.append((f"Off by {b:g} points, to the edge", replace(t.rules, every="never", band=b / 100, relative=False, to_edge=True)))
    plan.append(("Off by a fifth of its target", replace(t.rules, every="never", band=0.2, relative=True, to_edge=False)))
    base = None
    for name, r in plan:
        run = t.run(r)
        s = t.stats(run)
        base = s["yearly"] if base is None else base
        a.tables.setdefault("bt_rules", []).append({"rule": name, **{k: s[k] for k in _R}, "apart": s["yearly"] - base, "used": r == t.rules})
    ys = [x["yearly"] for x in a.tables["bt_rules"]]
    a.detail = {"spread": max(ys) - min(ys), "best": max(a.tables["bt_rules"], key=lambda x: x["sharpe"] or -9)["rule"]}
    return a


@card("backtest", "timing", {"bt_timing": out("Luck of the rebalance day", "pfTiming", offset=("Days later", DAYS, "x"), yearly=("Return a year", PCT, "value"))})
def timing(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), test(c)
    if t.walk is not None or c.p["every"] in ("never", "day"):
        raise ValueError("Choose a calendar rule: a week, a month, a quarter, half a year or a year")
    n = period_length(c.p["every"])
    got = np.array([compare.summary(t.run(replace(t.rules, offset=k)).returns)["yearly"] for k in range(n)], float)
    a.tables["bt_timing"] = [{"offset": k, "yearly": v} for k, v in enumerate(got)]
    a.detail = {"spread": float(np.ptp(got)), "low": float(got.min()), "high": float(got.max()), "used": float(got[0]), "place": float((got < got[0]).mean()), "days": n, "money": float((1 + got.max()) ** (len(t.dates) / 252) - (1 + got.min()) ** (len(t.dates) / 252))}
    return a


@card("backtest", "start_end", {"bt_start_end": out("Every start and end", "pfStartEnd", **{"from": ("Start of", YEAR_, "group")}, to=("End of", YEAR_, "x"), yearly=("Return a year", PCT, "value"))},
      (Opt("show", "Show", "own", kind="choice", choices=(("own", "Return a year"), ("benchmark", "Above the benchmark"), ("equal", "Above equal weight"))),))
def start_end(c: Ctx, o: dict) -> Answer:
    a, t, run = Answer(), test(c), main(c)
    rows = compare.start_end(run.returns, t.dates)
    if o["show"] != "own":
        other = compare.start_end(t.bench if o["show"] == "benchmark" else equal(c).returns, t.dates)
        rows = [{**x, "yearly": x["yearly"] - y["yearly"]} for x, y in zip(rows, other)]
    a.tables["bt_start_end"] = rows
    ys = np.array([x["yearly"] for x in rows])
    a.detail = {"show": o["show"], "above": float((ys > 0).mean()), "best": float(ys.max()), "worst": float(ys.min()), "stretches": len(ys)}
    return a


@card("backtest", "costs", {"bt_costs": out("At other costs", "pfCosts", cost=("Cost of a trade", COUNT, "x"), portfolio=("Return a year", PCT, "value"), apart=("Above equal weight", PCT, "value"))},
      (Opt("most", "Up to", 50, 5, 500, 5, unit="bps"),))
def costs(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), test(c)
    grid = np.linspace(0, o["most"], 11)
    own, even = (np.array([compare.summary(f(replace(t.rules, cost=x / 1e4)).returns)["yearly"] for x in grid]) for f in (t.run, t.equal))
    a.tables["bt_costs"] = [{"cost": float(x), "portfolio": p, "apart": p - e} for x, p, e in zip(grid, own, even)]
    bench = compare.summary(t.bench)["yearly"]
    slope = (own[-1] - own[0]) / o["most"]
    edge = own[0] - even[0]
    lost = (own - even)[-1] - edge
    a.detail = {"used": c.p["cost"], "per_10": float(slope * 10), "gone_equal": float(-edge / (lost / o["most"])) if edge > 0 and lost < 0 else None, "ahead_equal": bool(edge > 0), "gone_benchmark": float((bench - own[0]) / slope) if own[0] > bench and slope < 0 else None, "ahead_benchmark": bool(own[0] > bench), "benchmark": c.benchmark_name}
    return a


TAX = (Opt("short", "Tax on gains within a year", 0.3, 0, 0.6, 0.01, kind="share"), Opt("long", "Tax on older gains", 0.15, 0, 0.6, 0.01, kind="share"), Opt("lots", "Sell first", "highest", kind="choice", choices=tuple(LOTS.items())))


@card("backtest", "after_tax", {"bt_tax": out("After tax, by rule", "pfTax", rule=("Rule", TEXT, "group"), before=("Before tax", PCT, "was"), after=("After tax", PCT, "value"), sold=("After tax, all sold at the end", PCT, "value"), drag=("Lost to tax a year", PCT, "value"), paid=("Tax paid on 100,000", MONEY, "value"))}, TAX)
def after_tax(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), test(c)
    years = len(t.dates) / 252
    plans = [("This backtest", t.rules)] + ([] if t.walk is not None else [(v, replace(t.rules, every=k, band=0, to_edge=False)) for k, v in EVERY.items() if k in ("never", "month", "quarter", "year")] + [("Off by 5 points", replace(t.rules, every="never", band=0.05, relative=False, to_edge=False)), ("Off by 5 points, to the edge", replace(t.rules, every="never", band=0.05, relative=False, to_edge=True))])
    for name, r in plans:
        before = compare.summary(t.run(r).returns)["yearly"]
        run = t.run(replace(r, tax_short=o["short"], tax_long=o["long"], lots=o["lots"]), start=100_000.0)
        after = (run.value[-1] / run.value[0]) ** (1 / years) - 1
        sold = ((run.value[-1] - run.owed) / run.value[0]) ** (1 / years) - 1
        a.tables.setdefault("bt_tax", []).append({"rule": name, "before": before, "after": after, "sold": sold, "drag": before - sold, "paid": float(run.tax.sum() + run.owed)})
    traded = [r for r in a.tables["bt_tax"] if r["rule"] != "Never"]
    a.detail = {"least": min(traded, key=lambda x: x["drag"])}
    return a


@card("backtest", "money", {"bt_money": out("Money in and out", "pfMoney", date=("Date", DATE, "x"), portfolio=("Portfolio", MONEY, "value"), benchmark=("Same money in the benchmark", MONEY, "was"), paid=("Money put in", MONEY, "was"))},
      (Opt("start", "Start with", 10_000, 0, 1e9, 100, unit="$"), Opt("monthly", "Each month", 500, -1e6, 1e6, 50, unit="$"), Opt("grows", "Growing each year by", 0.02, 0, 0.2, 0.005, kind="share"), Opt("streams", "More money in and out", "", kind="text")))
def money(c: Ctx, o: dict) -> Answer:
    a, t = Answer(), test(c)
    from .contest import flow, streams

    more = streams(o["streams"], t.dates)
    if o["start"] <= 0 and o["monthly"] <= 0 and not more:
        raise ValueError("Start with some money, or pay some in")
    start = max(o["start"], 1.0)
    when = np.flatnonzero(calendar(t.dates, "month"))
    flows = np.zeros(len(t.dates))
    flows[when] = o["monthly"] * (1 + o["grows"]) ** (np.arange(len(when)) // 12)
    fixed = flows
    run = t.run(start=start, flows=(flows := fixed + flow(more, t.dates)))
    if any(q["share"] for q in more):  # a share of the value needs the value, which needs the share: a few rounds settle it
        for _ in range(12):
            again = fixed + flow(more, t.dates, run.value[1:])
            if np.abs(again - flows).max() < 0.01:
                break
            run = t.run(start=start, flows=(flows := again))
    bench = np.empty(len(flows))
    v = start
    for i, (r, f) in enumerate(zip(t.bench, flows)):
        v = max(v * (1 + r) + f, 0.0)
        bench[i] = v
    a.tables["bt_money"] = lines(t.dates, 700, portfolio=run.value[1:], benchmark=bench, paid=start + np.cumsum(flows))
    days = (t.dates - t.dates[0]).days.to_numpy().astype(float)
    paid = flows.copy()
    paid[0] += start
    empty = np.flatnonzero(run.value[1:] <= 0)
    a.detail = {"end": float(run.value[-1]), "paid": float(start + flows.sum()), "benchmark_end": float(bench[-1]), "benchmark": c.benchmark_name, "rate": money_weighted(paid, float(run.value[-1]), days), "ran_out": str(t.dates[empty[0]].date()) if len(empty) else None, "monthly": o["monthly"]}
    return a


@card("backtest", "weights_time", {"bt_weights": out("Weights over time", "pfWeightsTime", date=("Date", DATE, "x"), name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value"))})
def weights_time(c: Ctx, o: dict) -> Answer:
    a, t, run = Answer(), test(c), main(c)
    n = len(t.dates)
    at = np.unique(np.linspace(0, n - 1, min(n, 220)).astype(int))
    names = t.book.names
    a.tables["bt_weights"] = [{"date": str(t.dates[i].date()), "name": x, "weight": float(run.weights[i, j])} for i in at for j, x in enumerate(names) if np.abs(run.weights[:, j]).max() > 1e-6]
    a.detail = {"method": METHODS.get(c.p["method"]) if t.walk is not None else None, "furthest": float(np.abs(run.weights - t.targets[np.maximum(t.which, 0)]).max())}
    return a


@card("backtest", "switches", {"bt_switches": out("Rules that switch", "pfSwitches", rule=("Rule", TEXT, "group"), **_R, apart=("Against the plain mix, at the same risk", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), luck=("Chance it is luck", PCT, "value"), verdict=("Verdict", TEXT, "group")), "bt_switch_lines": out("Rules that switch, growth", "pfSwitchLines", date=("Date", DATE, "x"), rule=("Rule", TEXT, "group"), value=("Growth", RATIO, "value"))},
      (Opt("top", "Hold the strongest", 3, 1, 20, 1), Opt("look", "Strength over", 126, 21, 504, 21, unit="days"), Opt("average", "Market above its average of", 200, 20, 400, 10, unit="days"), Opt("fall", "Cut after a fall of", 0.1, 0.02, 0.5, 0.01, kind="share"), Opt("cut", "Cut to", 0.5, 0, 1, 0.05, kind="share"), Opt("rough", "Below the average, weigh by", "min_variance", kind="choice", choices=tuple((k, v) for k, v in METHODS.items() if k not in ("max_sharpe", "mean_variance"))), Opt("learn", "It learns from", 252, 60, 1260, 21, unit="days")))
def switches(c: Ctx, o: dict) -> Answer:
    """Every signal is known at a close and traded at the next one, with the same costs as the plain mix."""
    a, t = Answer(), test(c)
    if t.walk is not None:
        raise ValueError("Choose fixed weights to compare switch rules with")
    n, k = t.r.shape
    w = t.targets[-1]
    plain = t.run()
    month = calendar(t.dates, "month")
    growth = np.vstack([np.ones(k), np.cumprod(1 + t.r, axis=0)])
    plans: list[tuple[str, np.ndarray, np.ndarray]] = []

    # the strongest
    look, top = int(o["look"]), min(int(o["top"]), k)
    rows, which, idle = [w], np.zeros(n, int), np.r_[1.0, np.cumprod(1 + t.cash)]
    for d in np.flatnonzero(month):
        if d + 1 < look:
            continue
        past = growth[d + 1] / growth[d + 1 - look] - 1
        rest = idle[d + 1] / idle[d + 1 - look] - 1
        pick = [j for j in np.argsort(-past)[:top] if past[j] > rest]
        x = np.zeros(k)
        x[pick] = w.sum() / top
        rows.append(x)
        which[d:] = len(rows) - 1
    plans.append((f"The {top} strongest", np.array(rows), which))

    # the market above its average
    b = t.book
    every = pd.Series(np.cumprod(1 + np.nan_to_num(panel.market_returns(b.dates))), index=b.dates)
    above = (every >= every.rolling(int(o["average"]), min_periods=int(o["average"])).mean()).where(every.rolling(int(o["average"])).mean().notna(), True).reindex(t.dates).to_numpy(bool)
    plans.append((f"Out below the market's {int(o['average'])}-day average", np.array([np.zeros(k), w]), above.astype(int)))

    # another way to weigh while the market is below its average
    if int(o["learn"]) < n - 60:
        again = compare.walk(t.r, t.dates, [o["rough"]], Limits.free(k), compare.Recipe(window=int(o["learn"])), "month", t.cash)[o["rough"]]
        plans.append((f"{METHODS[o['rough']]} below the market's {int(o['average'])}-day average", np.vstack([w, again.targets * w.sum()]), np.where(above, 0, again.which + 1)))

    # less after a fall, back at a new high of the plain mix
    v = np.cumprod(1 + plain.returns)
    high = np.maximum.accumulate(np.maximum(v, 1))
    state, on = np.ones(n, int), True
    for i in range(n):
        if on and v[i] / high[i] - 1 <= -o["fall"]:
            on = False
        elif not on and v[i] >= high[i] * (1 - o["fall"] / 2):
            on = True
        state[i] = int(on)
    plans.append((f"{o['cut']:.0%} invested after a fall of {o['fall']:.0%}", np.array([w * o["cut"], w]), state))

    base = t.stats(plain)
    a.tables["bt_switches"] = [{"rule": "The plain mix", **{q: base[q] for q in _R}, "apart": 0.0, "low": None, "high": None, "luck": None, "verdict": ""}]
    at = np.unique(np.linspace(0, n - 1, min(n, 260)).astype(int))
    a.tables["bt_switch_lines"] = [{"date": str(t.dates[i].date()), "rule": "The plain mix", "value": float(v[i])} for i in at]
    for name, targets, idx in plans:
        run = simulate(t.r, targets, t.dates, t.rules, which=idx, cash=t.cash)
        s = t.stats(run)
        j = judge(evidence.at_same_risk(run.returns, plain.returns, t.cash), name, 1000)
        a.tables["bt_switches"].append({"rule": name, **{q: s[q] for q in _R}, "apart": j["apart"], "low": j["low"], "high": j["high"], "luck": j["luck"], "verdict": j["verdict"]})
        g = np.cumprod(1 + run.returns)
        a.tables["bt_switch_lines"] += [{"date": str(t.dates[i].date()), "rule": name, "value": float(g[i])} for i in at]
    a.detail = {"out": float(1 - above.mean()), "cut": float(1 - state.mean())}
    return a


@card("backtest", "calendar", {"bt_months": out("Months", "pfMonths", year=("Year", YEAR_, "group"), month=("Month", COUNT, "x"), value=("Return", PCT, "value"), benchmark=("Benchmark", PCT, "was")), "bt_falls": out("Worst falls", "pfFalls", depth=("Fall", PCT, "value"), peak=("From", DATE, "x"), trough=("Low", DATE, "x"), recovered=("Back", DATE, "x"), days=("Days down", DAYS, "value"), benchmark=("Benchmark", PCT, "was"), caused=("Most of it", TEXT, "group")), "bt_rolling": out("One year at a time", "pfRolling", date=("Date", DATE, "x"), portfolio=("Portfolio", PCT, "value"), benchmark=("Benchmark", PCT, "was"))})
def calendar_(c: Ctx, o: dict) -> Answer:
    a, t, run = Answer(), test(c), main(c)
    key = pd.Index(t.dates.year * 100 + t.dates.month)
    f = pd.DataFrame({"v": np.log1p(np.maximum(run.returns, -0.9999)), "b": np.log1p(t.bench)}, index=key).groupby(level=0).sum()
    a.tables["bt_months"] = [{"year": int(k // 100), "month": int(k % 100), "value": math.expm1(v), "benchmark": math.expm1(b)} for k, v, b in f.itertuples()]
    v = np.r_[1.0, np.cumprod(1 + run.returns)]
    part = run.profit / run.value[:-1, None]
    for e in sorted(M.drawdowns(v), key=lambda e: e["depth"])[:6]:
        i, j, k = int(e["peak"]), int(e["trough"]), e["recovery"]
        cause = part[i:j].sum(axis=0)
        end = int(k) if k is not None else len(v) - 1
        a.tables.setdefault("bt_falls", []).append({"depth": e["depth"], "peak": str(t.dates[max(i - 1, 0)].date()), "trough": str(t.dates[j - 1].date()), "recovered": str(t.dates[end - 1].date()) if k is not None else None, "days": int((t.dates[end - 1] - t.dates[max(i - 1, 0)]).days),
                                                          "benchmark": float(np.prod(1 + t.bench[i:j]) - 1), "caused": ", ".join(f"{t.book.names[q]} {cause[q] * 100:.1f}" for q in np.argsort(cause)[:3] if cause[q] < -0.001)})
    if len(run.returns) > 272:
        x, b = pd.Series(run.returns), pd.Series(t.bench)
        look = lambda s: np.expm1(np.log1p(s).rolling(252).sum()).to_numpy()[251:]
        a.tables["bt_rolling"] = lines(t.dates[251:], 900, portfolio=look(x), benchmark=look(b))
    m = np.array([x["value"] for x in a.tables["bt_months"]])
    a.detail = {"up": float((m > 0).mean()), "best": float(m.max()), "worst": float(m.min()), "what": "return", "benchmark": c.benchmark_name}
    return a


def headline(c: Ctx, detail: dict) -> str:
    d = detail.get("verdict")
    c.notes.insert(0, "Holdings chosen today are ones that did well. Nobody could have known that at the start, so a backtest of them looks better than it would have been.")
    r = compare.summary(main(c).returns, test(c).cash)
    lead = f"{r['yearly']:.1%} a year with a worst fall of {-r['fall']:.0%}"
    if not d:
        return lead
    rows = d.get("rows") or []
    say = {"Better": "better than", "Worse": "worse than", "Not proven": "not proven better than", "The same": "the same as"}
    return f"{lead}; " + ", ".join(f"{say[x['verdict']]} {x['against'] if x['against'] != 'Equal weight' else 'equal weight'}" for x in rows) if rows else lead
