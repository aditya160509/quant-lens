"""The reader's own ideas: what each holding should do and the size that calls for, and what the ideas and trades of the past were worth."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..core import evidence, moves, panel
from ..core.covariance import black_litterman, implied
from .backtest import judge
from .base import (
    COUNT,
    DATE,
    DAYS,
    MONEY,
    PCT,
    PRICE,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    lines,
    out,
)
from .construct import now
from .track import track

NEAR = 5  # a day to buy or sell is judged against waiting: the average close of this many days from it


@card("construct", "ideas", {"ideas": out("Your views and the sizes they deserve", "pfIdeas", name=("Holding", TEXT, "group"), price=("Price", PRICE, "was"), bad=("If wrong", PRICE, "low"), likely=("Likely", PRICE, "value"), good=("If right", PRICE, "high"), expected=("Expected, a year", PCT, "value"), reward=("Gain for the loss", RATIO, "value"), held=("Held", PCT, "was"), size=("Deserves", PCT, "value"), gap=("To change", PCT, "value"), age=("Days old", DAYS, "value"))},
      (Opt("trust", "Trust in your views", 0.5, 0.05, 1, 0.05, kind="share"), Opt("most", "Most in one holding", 0.25, 0.02, 1, 0.01, kind="share"), Opt("stale", "Old after", 90, 7, 730, 1, unit="days")))
def ideas(c: Ctx, o: dict) -> Answer:
    """Views are mixed with what the weights held imply (Black and Litterman 1992). At the dislike of risk those weights imply too, only holdings with a view move; what they give up goes to cash and what they need comes from it, then from the others alike."""
    a, n, b = Answer(), now(c), c.book
    wide, last = n.wide, panel.prices(n.wide.refs).ffill()
    price = last.iloc[-1].to_numpy(float)
    views = {r: v for r, v in b.doc.views.items() if r in wide.refs}
    today = b.dates[-1]
    rows, yearly = {}, {}
    for r, v in views.items():
        j = wide.refs.index(r)
        middle = v.likely if v.likely is not None else price[j]
        if v.good is None and v.bad is None and v.likely is None:
            continue
        good, bad = v.good if v.good is not None else middle, v.bad if v.bad is not None else middle
        mean = v.p_good * good + v.p_bad * bad + (1 - v.p_good - v.p_bad) * middle
        yearly[j] = max(mean / price[j], 1e-3) ** (12 / v.months) - 1
        up, down = v.p_good * max(good / price[j] - 1, 0) + (1 - v.p_good - v.p_bad) * max(middle / price[j] - 1, 0), v.p_bad * max(1 - bad / price[j], 0) + (1 - v.p_good - v.p_bad) * max(1 - middle / price[j], 0)
        rows[r] = {"expected": yearly[j], "reward": up / down if down > 1e-9 else None, "good": good, "likely": middle, "bad": bad}
    size = None
    if yearly:
        held = np.maximum(wide.weights, 0)
        start = held if held.sum() > 0 else np.full(len(held), 1 / len(held))
        prior = implied(n.cov, start)
        dislike = float((prior @ start) / (start @ n.cov @ start))
        at = np.array(list(yearly))
        mu = black_litterman(n.cov, prior, np.eye(len(prior))[at], np.array([yearly[j] / 252 - n.idle for j in at]), np.full(len(at), o["trust"]))
        size = held.copy()
        size[at] = np.clip(np.linalg.solve(n.cov * dislike, mu)[at], 0, max(o["most"], 0.01))
        room, rest = 1 - c.p["cash"], np.setdiff1d(np.arange(len(size)), at)
        if size.sum() > room + 1e-12:
            short = size.sum() - room
            if len(rest) and size[rest].sum() > 0:
                size[rest] *= max(1 - short / size[rest].sum(), 0)
            size *= min(1, room / size.sum())
    for j, r in enumerate(wide.refs):
        v = views.get(r)
        broken = moves.failed(v.wrong, last[r]) if v is not None else None
        a.tables.setdefault("ideas", []).append({
            "ref": r, "name": wide.names[j], "price": price[j], "held": float(wide.weights[j]), "size": None if size is None else float(size[j]), "gap": None if size is None else float(size[j] - wide.weights[j]),
            **{k: rows.get(r, {}).get(k) for k in ("good", "likely", "bad", "expected", "reward")}, "age": (today.date() - v.at).days if v is not None and v.at and r in rows else None, "moved": float(price[j] / v.price - 1) if v is not None and v.price else None,
            "view": v.model_dump(mode="json") if v is not None else None, "broken": broken, "due": bool(v is not None and v.look and v.look <= today.date()),
        })
    a.tables["ideas"].sort(key=lambda q: (q["view"] is None, -(q["size"] or 0), -q["held"]))
    old = [q for q in a.tables["ideas"] if q["age"] is not None and q["age"] > o["stale"]]
    with_view = [q for q in a.tables["ideas"] if q["expected"] is not None]
    a.detail = {"views": len(with_view), "of": len(wide.refs), "old": len(old), "old_money": float(sum(q["held"] for q in old)), "stale": o["stale"], "broken": [q["name"] for q in a.tables["ideas"] if q["broken"]], "due": [q["name"] for q in a.tables["ideas"] if q["due"]],
                "cash": None if size is None else float(1 - size.sum()), "now": None if size is None else float(wide.weights @ mu * 252), "then": None if size is None else float(size @ mu * 252), "worst": max(with_view, key=lambda q: abs(q["gap"]))["name"] if with_view else None}
    return a


def _lots(c: Ctx):
    t = track(c)
    if not t.replay:
        raise ValueError("Add your trades to see what they were worth")
    return t, [*t.replay.closed_lots, *t.replay.open_lots]


@card("performance", "trade_skill", {"trade_skill": out("What your trades were worth", "pfTradeSkill", decision=("Decision", TEXT, "group"), added=("Added", MONEY, "value"), right=("Right", PCT, "value"), made=("Decisions", COUNT, "value"), luck=("Chance it is luck", PCT, "value")),
                                     "trade_list": out("Every purchase", "pfTradeList", name=("Holding", TEXT, "group"), bought=("Bought", DATE, "x"), sold=("Sold", DATE, "x"), money=("Paid", MONEY, "was"), gain=("Gain", MONEY, "value"), names=("Beyond the market", MONEY, "value"), buy_day=("The day bought", MONEY, "value"), sell_day=("The day sold", MONEY, "value"), after=("Moved since the sale", PCT, "value"))},
      (Opt("after", "Days after a sale", 60, 5, 252, 5, unit="days"),))
def trade_skill(c: Ctx, o: dict) -> Answer:
    """Each purchase against the benchmark over the same days, its days against waiting a week, its size against an equal one. In money; what is not yet sold is judged at today's price."""
    from app.services.studio_v3.core.asks.skill import by_luck

    a, (t, lots) = Answer(), _lots(c)
    r = t.replay
    days, at = r.dates, {x: i for i, x in enumerate(r.refs)}
    line, market = np.cumprod(1 + r.moves, axis=0), np.cumprod(1 + t.benchmark)
    n, last = len(days), len(days) - 1
    rows = []
    for x in lots:
        j, i = at[x.ref], int(np.clip(days.searchsorted(x.bought), 0, last))
        k = int(np.clip(days.searchsorted(x.sold), 0, last)) if x.sold is not None else last
        paid = x.shares * x.cost
        if paid <= 0 or x.price is None and x.sold is not None:
            continue
        grown = line[k, j] / line[i, j]  # with its dividends, from the close of the day it was bought
        near_in, near_out = np.arange(i, min(i + NEAR, n)), np.arange(k, min(k + NEAR, n))
        wait = float(np.mean(line[near_in, j] / line[i, j]) - np.mean(market[near_in] / market[i]))  # what waiting would have cost
        rows.append({
            "name": panel.label(x.ref), "ref": x.ref, "bought": str(x.bought.date()), "sold": str(x.sold.date()) if x.sold is not None else None, "money": paid, "days": k - i, "bar": i, "out": k if x.sold is not None else None,
            "return": grown - 1, "gain": paid * (grown - 1), "names": paid * (grown - market[k] / market[i]), "buy_day": paid * wait,
            "sell_day": -paid * grown * float(np.mean(line[near_out, j] / line[k, j]) - np.mean(market[near_out] / market[k])) if x.sold is not None and k < last else None,
            "after": float(line[min(k + int(o["after"]), last), j] / line[k, j] - market[min(k + int(o["after"]), last)] / market[k]) if x.sold is not None and k + 5 <= last else None,
        })
    if not rows:
        raise ValueError("No purchase has a price here")
    money, back = np.array([q["money"] for q in rows]), np.array([q["return"] for q in rows])
    ahead = np.array([q["names"] / q["money"] for q in rows])
    size = (money - money.mean()) * (ahead - ahead.mean())  # more money where it did better than usual
    for q, s in zip(rows, size, strict=True):
        q["size"] = float(s)
    luck = SimpleNamespace(dates=days, rng=lambda *k: np.random.default_rng([7, *k]))
    plan = [("What you bought", "against the benchmark over the same days", [q["names"] for q in rows], [q["bar"] for q in rows]), ("How much you put in", "against the same sum each time", list(size), [q["bar"] for q in rows]),
            ("The day you bought", "against waiting a week", [q["buy_day"] for q in rows], [q["bar"] for q in rows]), ("The day you sold", "against waiting a week", *_only(rows, "sell_day", lambda q: q["sell_day"])),
            (f"Selling at all, {int(o['after'])} days on", "against keeping it", *_only(rows, "after", lambda q: -q["after"] * q["money"] * (1 + q["return"])))]
    for i, (name, against, v, bars) in enumerate(plan):
        v = np.array(v, float)
        if len(v):
            a.tables.setdefault("trade_skill", []).append({"decision": name, "against": against, "added": float(v.sum()), "right": float((v > 0).mean()), "made": len(v), "luck": by_luck(luck, v, np.array(bars), 200 + i) if len(v) >= 8 else None})
    a.tables["trade_list"] = [{k: v for k, v in q.items() if k not in ("bar", "out")} for q in sorted(rows, key=lambda q: q["bought"], reverse=True)]
    sure = [q for q in a.tables["trade_skill"] if q["luck"] is not None and q["luck"] < 0.05]
    a.detail = {"purchases": len(rows), "sales": sum(1 for q in rows if q["sold"]), "won": float((back > 0).mean()), "beat": float((ahead > 0).mean()), "payoff": float(back[back > 0].mean() / -back[back < 0].mean()) if (back > 0).any() and (back < 0).any() else None, "good": [q["decision"] for q in sure if q["added"] > 0], "bad": [q["decision"] for q in sure if q["added"] < 0], "benchmark": c.benchmark_name}
    return a


@card("performance", "conduct", {"conduct": out("Your own rules, kept and broken", "pfConduct", rule=("Rule", TEXT, "group"), broken=("Broken", COUNT, "value"), of=("Of", COUNT, "was"), cost=("Those trades made, beyond the market", MONEY, "value"), kept=("The others made", MONEY, "value"), last=("Last broken", DATE, "x"))},
      (Opt("hold", "Hold at least", 90, 0, 3650, 1, unit="days"), Opt("size", "One purchase at most, of the portfolio", 0.1, 0, 1, 0.01, kind="share"), Opt("chase", "Do not buy after a rise in 21 days of", 0.2, 0, 3, 0.01, kind="share"), Opt("panic", "Do not sell after a fall in 21 days of", 0.15, 0, 1, 0.01, kind="share"), Opt("often", "Trades in a month at most", 5, 0, 500, 1)))
def conduct(c: Ctx, o: dict) -> Answer:
    """Each rule on every trade it speaks of. What the broken ones made is their gain beyond the benchmark over the same days; 0 turns a rule off."""
    a, (t, lots) = Answer(), _lots(c)
    r, at = t.replay, {x: i for i, x in enumerate(t.replay.refs)}
    line, market = np.vstack([np.ones(len(r.refs)), np.cumprod(1 + r.moves, axis=0)]), np.r_[1.0, np.cumprod(1 + t.benchmark)]
    last = len(r.dates) - 1
    day = lambda d: int(np.clip(r.dates.searchsorted(d), 0, last))
    made = []
    for x in lots:
        i, k, j = day(x.bought), day(x.sold) if x.sold is not None else last, at[x.ref]
        before = lambda q, j=j: line[q + 1, j] / line[max(q + 1 - 21, 0), j] - 1
        made.append({"bought": x.bought, "sold": x.sold, "money": x.shares * x.cost, "extra": x.shares * x.cost * (line[k + 1, j] / line[i + 1, j] - market[k + 1] / market[i + 1]), "held": (x.sold - x.bought).days if x.sold is not None else None, "part": x.shares * x.cost / max(t.value[i], 1e-9), "rise": before(i), "fall": -before(k) if x.sold is not None else None,
                     "since": x.shares * x.price * (market[-1] / market[k + 1] - line[-1, j] / line[k + 1, j]) if x.sold is not None and x.price else 0.0})
    months: dict[str, int] = {}
    for q in c.book.doc.trades:
        if q.kind in ("buy", "sell"):
            months[f"{q.date:%Y-%m}"] = months.get(f"{q.date:%Y-%m}", 0) + 1
    rules = [
        (o["hold"], f"Hold at least {int(o['hold'])} days", [q for q in made if q["sold"] is not None], lambda q: q["held"] < o["hold"], "extra", "sold"),
        (o["size"], f"No purchase over {o['size']:.0%} of the portfolio", made, lambda q: q["part"] > o["size"], "extra", "bought"),
        (o["chase"], f"No buying after a rise of {o['chase']:.0%} in 21 days", made, lambda q: q["rise"] > o["chase"], "extra", "bought"),
        (o["panic"], f"No selling after a fall of {o['panic']:.0%} in 21 days", [q for q in made if q["sold"] is not None], lambda q: q["fall"] > o["panic"], "since", "sold"),
        (o["often"], f"At most {int(o['often'])} trades in a month", made, lambda q: months.get(f"{q['bought']:%Y-%m}", 0) > o["often"], "extra", "bought"),
    ]
    for on, name, some, bad, what, when in rules:
        if on and some:
            broke = [q for q in some if bad(q)]
            a.tables.setdefault("conduct", []).append({"rule": name, "broken": len(broke), "of": len(some), "cost": float(sum(q[what] for q in broke)) if broke else None, "kept": float(sum(q[what] for q in some if not bad(q))), "last": str(max(q[when] for q in broke).date()) if broke else None})
    if not a.tables:
        raise ValueError("Turn on a rule that speaks of your trades")
    a.detail = {"broken": sum(q["broken"] for q in a.tables["conduct"]), "cost": sum(q["cost"] or 0 for q in a.tables["conduct"])}
    return a


def _only(rows: list[dict], key: str, value) -> tuple[list[float], list[int]]:
    some = [q for q in rows if q[key] is not None]
    return [value(q) for q in some], [q["out"] for q in some]


@card("performance", "sizes", {"sizes": out("What your sizes did", "pfSizes", date=("Date", DATE, "x"), held=("Your sizes", RATIO, "value"), even=("Equal sizes", RATIO, "was"))})
def sizes(c: Ctx, o: dict) -> Answer:
    """The same names on the same days, held in the sizes they had and in equal ones."""
    a, t = Answer(), track(c)
    if not t.replay:
        raise ValueError("Add your trades to see what your sizes did")
    move, before = t.replay.moves[1:], t.held[:-1]
    on = before > 1e-6
    live = on.sum(axis=1) >= 2
    if live.sum() < 60:
        raise ValueError("Needs two holdings held together for 60 days")
    first = int(np.argmax(live))
    move, before, on = move[first:], before[first:], on[first:]
    total = np.maximum(before.sum(axis=1), 1e-12)
    held = np.where(on.any(axis=1), (before * move).sum(axis=1) / total, 0.0)
    even = np.where(on.any(axis=1), np.where(on, move, 0).sum(axis=1) / np.maximum(on.sum(axis=1), 1), 0.0)
    dates, cash = t.dates[first + 1 :], t.cash[first + 1 :]
    a.tables["sizes"] = lines(dates, 900, held=np.cumprod(1 + held), even=np.cumprod(1 + even))
    sd = lambda x: float(x.std(ddof=1) * np.sqrt(252))
    rate = lambda x: float(np.prod(1 + x) ** (252 / len(x)) - 1)
    a.detail = {"held": rate(held), "even": rate(even), "vol": sd(held), "even_vol": sd(even), "judged": judge(evidence.at_same_risk(held, even, cash), "equal sizes", 1000), "from": str(dates[0].date()), "top": float((before.max(axis=1) / total).mean())}
    return a


@card("performance", "decisions", {"decisions": out("Decisions", "pfDecisions", date=("Date", DATE, "x"), text=("Decided", TEXT, "group"), kept=("Kept as it was", PCT, "was"), market=("Benchmark", PCT, "was"), now=("Today's mix, had you held it", PCT, "value"), changed=("Changed since", PCT, "value"))})
def decisions(c: Ctx, o: dict) -> Answer:
    """What was written down, and what followed for the portfolio as it was on that day and as it is now."""
    a, b = Answer(), c.book
    for d in reversed(b.doc.decisions):
        i = int(b.dates.searchsorted(pd.Timestamp(d.date), side="right"))
        later = slice(i, None)
        refs = [r for r in d.weights if r in panel.known() or panel.kind(r) != "asset"]
        p = panel.prices(refs).reindex(b.dates).ffill()
        grown = {r: float(p[r].iloc[-1] / p[r].iloc[i - 1]) for r in refs if i and np.isfinite(p[r].iloc[i - 1])}
        idle, market = float(np.prod(1 + b.cash[later])), float(np.prod(1 + b.benchmark[later]) - 1)
        kept = sum(w * grown.get(r, 1.0) for r, w in d.weights.items()) + (1 - sum(d.weights.values())) * idle - 1
        then = {r: d.weights.get(r, 0.0) for r in {*d.weights, *b.refs}}
        a.tables.setdefault("decisions", []).append({"id": d.id, "date": str(d.date), "text": d.text, "days": len(b.dates) - i, "kept": kept if i < len(b.dates) else None, "market": market if i < len(b.dates) else None,
                                                     "now": float(np.prod(1 + np.nan_to_num(b.returns[later]), axis=0) @ b.weights + b.cash_weight * idle - 1) if i < len(b.dates) else None, "changed": float(sum(abs(w - (b.weights[b.refs.index(r)] if r in b.refs else 0.0)) for r, w in then.items()) / 2)})
    a.detail = {"count": len(b.doc.decisions), "today": str(b.dates[-1].date())}
    return a
