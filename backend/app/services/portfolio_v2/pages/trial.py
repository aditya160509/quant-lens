"""Try: what if I changed it? Weights are moved in a scratch copy, and nothing is saved until the reader says so."""

from __future__ import annotations

import numpy as np

from ..core import orders, panel, risk, stress
from ..core.covariance import covariance
from .base import (
    DATE,
    ESTIMATOR,
    HALF_LIFE,
    INPUTS,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    WINDOW,
    Answer,
    Ctx,
    Opt,
    card,
    inp,
    lines,
    out,
)
from .overview import guards
from .track import open_lots

INPUTS["try"] = (inp("Portfolio", "portfolio_id", "Portfolio", ""), WINDOW, ESTIMATOR, HALF_LIFE)


def measures(c: Ctx, refs: list[str], w: np.ndarray, x: np.ndarray, market: np.ndarray, idle: np.ndarray, replays: list[tuple[str, float]]) -> dict[str, float | None]:
    cov = covariance(x, c.p["estimator"], c.p["half_life"], refs, c.dates[-len(x) :])
    mix = x @ w + idle * (1 - w.sum())
    share = risk.shares(cov, w)
    limit, short = risk.loss_now(mix, "scaled", 0.95)
    worst = min(replays, key=lambda r: r[1]) if replays else ("", None)
    v = np.cumprod(1 + mix)
    return {"volatility": risk.volatility(cov, w), "loss": limit, "short": short, "beta": risk.beta(mix, market), "fall": float((v / np.maximum.accumulate(np.maximum(v, 1)) - 1).min()), "crisis": worst[1], "crisis_name": worst[0], "bets": risk.bets(cov, w)["risk"], "largest": float(share.max()) if len(share) else None, "yearly": float(v[-1] ** (252 / len(v)) - 1), "cash": float(1 - w.sum())}


@card("try", "whatif", {"whatif": out("What if", "pfWhatIf", measure=("Measure", TEXT, "group"), now=("Now", RATIO, "was"), then=("After", RATIO, "value")), 
                         "whatif_weights": out("What changes", "pfWhatIfWeights", name=("Holding", TEXT, "group"), now=("Now", PCT, "was"), then=("After", PCT, "value"), money=("To trade", MONEY, "value"), risk_now=("Risk now", PCT, "was"), risk_then=("Risk after", PCT, "value")),
                         "whatif_lines": out("Before and after, held through the past", "pfWhatIfLines", date=("Date", DATE, "x"), now=("Now", RATIO, "was"), then=("After", RATIO, "value"))},
      (Opt("weights", "Weights", "", kind="text"), Opt("cost", "Cost of a trade", 5.0, 0, 200, 0.5, unit="bps"), Opt("rate_short", "Your tax on gains within a year", 0.3, 0, 0.7, 0.01, kind="share"), Opt("rate_long", "Your tax on later gains", 0.15, 0, 0.7, 0.01, kind="share")))
def whatif(c: Ctx, o: dict) -> Answer:
    """`weights` is a JSON object of ref to share of the money; what is left out keeps its weight, and cash takes the difference."""
    a, b = Answer(), c.book
    asked = panel.typed_weights(o["weights"])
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
    cov = covariance(x[-n:], c.p["estimator"], c.p["half_life"], refs, c.dates[-n:])
    s0, s1 = risk.shares(cov, now), risk.shares(cov, then)
    a.tables["whatif_weights"] = [{"ref": k, "name": nm, "now": now[j], "then": then[j], "money": (then[j] - now[j]) * b.value, "risk_now": s0[j], "risk_then": s1[j]} for j, (k, nm) in enumerate(zip(refs, whole.names))]
    idle_all, start = c.cash, c.start
    past = flat[start:]
    lines_ = [np.cumprod(1 + past @ w + idle_all * (1 - w.sum())) for w in (now, then)]
    a.tables["whatif_lines"] = lines(c.dates, 500, now=lines_[0], then=lines_[1])
    after = Ctx(c.page, c.payload, whole)
    price = dict(zip(b.refs, b.prices.ffill().iloc[-1].to_numpy(float), strict=True))
    move = (then - now) * b.value
    due = orders.sell_lots(open_lots(c), {r: float(-m / price[r]) for r, m in zip(refs, move) if m < -0.005 and r in price}, b.dates[-1].date(), "least_tax", o["rate_short"], o["rate_long"]) if not b.doc.by_weight else None
    a.detail = {
        "bought": float(np.maximum(move, 0).sum()), "sold": float(np.maximum(-move, 0).sum()), "changed": bool(np.abs(then - now).max() > 1e-9), "value": b.value, "cost": float(np.abs(move).sum() * o["cost"] / 1e4),
        "tax": due.due if due else None, "unknown": due.unknown if due else 0.0, "broken": [f"{x['name']} {x['now']:.1%} against {x['set']:.0%}" if x["unit"] == PCT else f"{x['name']} {x['now']:,.2f} against {x['set']:,.2f}" for x in guards(after) if not x["ok"]],
        "from": str(c.dates[0].date()), "cash": float(1 - then.sum()),
    }
    return a


def headline(c: Ctx, detail: dict) -> str:
    return f"As held, volatility is {c.volatility:.1%} a year"
