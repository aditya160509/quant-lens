"""Risk, continued: what lies under the holdings, and what would take it away."""

from __future__ import annotations

import math

import numpy as np

from ..core import panel, risk
from .base import (
    DATE,
    MONEY,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    lines,
    out,
)
from .risk import own_moves


@card("risk", "neutral", {"neutral": out("Hedge what you do not want", "pfNeutral", name=("Sold or bought", TEXT, "group"), size=("Size", PCT, "value"), money=("Money", MONEY, "value")),
                          "neutral_drivers": out("Before and after the hedge", "pfNeutralDrivers", driver=("Driver", TEXT, "group"), before=("Before", RATIO, "was"), after=("After, unseen days", RATIO, "value"))},
      (Opt("own", "Take away", "SPY, TLT", kind="text"), Opt("with_", "With", "", kind="text"), Opt("split", "Sized on the first", 0.6, 0.3, 0.85, 0.05, kind="share"), Opt("days", "Days", 1260, 252, 3780, 21, unit="days")))
def neutral(c: Ctx, o: dict) -> Answer:
    """Funds sold short, or bought, so that the mix stops moving with the drivers named. Sized on the earlier days and judged on the later ones."""
    a, n = Answer(), min(int(o["days"]), len(c.mix))
    rows = slice(-n, None)
    drive = own_moves(c, o["own"], rows)
    tools = own_moves(c, o["with_"], rows) if o["with_"].strip() else drive
    if len(tools) < len(drive):
        raise ValueError("Give at least as many funds to hedge with as things to take away")
    r, idle = c.mix[rows], c.cash[rows]
    f, h = np.column_stack(list(drive.values())), np.column_stack(list(tools.values()))
    ok = np.isfinite(f).all(axis=1) & np.isfinite(h).all(axis=1)
    r, idle, f, h, dates = r[ok], idle[ok], f[ok], h[ok], c.dates[rows][ok]
    cut = int(len(r) * o["split"])
    if cut < 120 or len(r) - cut < 60:
        raise ValueError("Needs more days that the funds cover too")
    beta = lambda y, z: np.linalg.lstsq(z - z.mean(axis=0), y - y.mean(), rcond=None)[0]
    own, each = beta(r[:cut], f[:cut]), np.column_stack([beta(h[:cut, j], f[:cut]) for j in range(h.shape[1])])  # what a unit of each fund adds to each driver
    size = -np.linalg.lstsq(each, own, rcond=None)[0]  # the smallest sizes that take every driver to zero
    if np.abs(size).max() > 10:
        raise ValueError("These funds move too little with what you want to take away")
    carry = lambda part: (h[part] - idle[part, None]) @ size  # a fund sold short earns the cash rate on its proceeds, one bought is paid for with cash
    later = slice(cut, None)
    with_it = r[later] + carry(later)
    before, after = beta(r[later], f[later]), beta(with_it, f[later])
    a.tables["neutral"] = sorted(({"name": name, "size": float(size[j]), "money": float(size[j] * c.book.value)} for j, name in enumerate(tools)), key=lambda q: -abs(q["size"]))
    a.tables["neutral_drivers"] = [{"driver": name, "before": float(before[j]), "after": float(after[j])} for j, name in enumerate(drive)]
    look = lambda x: {"volatility": float(x.std(ddof=1) * math.sqrt(252)), "yearly": float(x.mean() * 252), "fall": float((np.cumprod(1 + x) / np.maximum.accumulate(np.r_[1.0, np.cumprod(1 + x)])[1:] - 1).min())}
    a.detail = {"split": str(dates[cut].date()), "to": str(dates[-1].date()), "plain": look(r[later]), "hedged": look(with_it), "left": float(with_it.var() / r[later].var()), "gross": float(np.abs(size).sum())}
    return a


@card("risk", "hidden", {"hidden": out("Hidden drivers", "pfHidden", driver=("Driver", TEXT, "group"), of=("Of the risk", PCT, "value"), of_all=("Of all moves", PCT, "was"), like=("Moves most like", TEXT, "group"), alike=("How alike", RATIO, "value"), up=("On one side", TEXT, "group"), down=("On the other", TEXT, "group")),
                         "hidden_loads": out("What each holding has of them", "pfHiddenLoads", name=("Holding", TEXT, "group"), driver=("Driver", TEXT, "x"), load=("Moves", RATIO, "value"))},
      (Opt("count", "Drivers shown", 4, 2, 10, 1),))
def hidden(c: Ctx, o: dict) -> Answer:
    """Principal components of the holdings at equal swings, each named by the fund it moves most like."""
    from .construct import COMMON_FUNDS

    a, w = Answer(), c.w
    if len(w) < 3:
        raise ValueError("Needs three holdings")
    sd = np.sqrt(np.diag(c.cov))
    value, vector = np.linalg.eigh(c.cov / np.outer(sd, sd))
    value, vector = value[::-1], vector[:, ::-1]
    size = w * sd  # each holding in units of its own swing
    part = value * (vector.T @ size) ** 2
    part = part / part.sum()
    z = (c.x / sd) @ vector
    known = panel.known()
    funds = [r for r in COMMON_FUNDS if r in known]
    moves = panel.prices(funds).pct_change(fill_method=None).reindex(c.dates[-len(c.x):]).to_numpy() if funds else np.empty((len(c.x), 0))
    k = min(int(o["count"]), len(w))
    for i in range(k):
        side = 1.0 if vector[:, i].sum() >= 0 else -1.0
        v = side * vector[:, i]
        same = np.array([np.corrcoef(side * z[ok, i], moves[ok, j])[0, 1] if (ok := np.isfinite(moves[:, j])).sum() > 120 else 0.0 for j in range(moves.shape[1])])
        j = int(np.argmax(np.abs(same))) if len(same) else -1
        order = np.argsort(-v)
        a.tables.setdefault("hidden", []).append({"driver": f"Driver {i + 1}", "of": float(part[i]), "of_all": float(value[i] / value.sum()), "like": (("" if same[j] > 0 else "The opposite of ") + panel.label(funds[j])) if j >= 0 and abs(same[j]) > 0.3 else "Nothing known", "alike": float(abs(same[j])) if j >= 0 else None,
                                                   "up": ", ".join(c.names[q] for q in order[:3] if v[q] > 0.1), "down": ", ".join(c.names[q] for q in order[::-1][:3] if v[q] < -0.1)})
        a.tables.setdefault("hidden_loads", []).extend({"name": c.names[q], "driver": f"Driver {i + 1}", "load": float(v[q] * math.sqrt(value[i]))} for q in range(len(w)))
    top = np.argsort(-part)
    a.detail = {"first": float(part.max()), "shown": float(part[:k].sum()), "enough": int(np.searchsorted(np.cumsum(part[top]), 0.9) + 1), "holdings": len(w), "largest": f"Driver {int(top[0]) + 1}"}
    return a


@card("risk", "pair", {"pair": out("Two together through time", "pfPair", date=("Date", DATE, "x"), value=("Correlation", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"))},
      (Opt("first", "First", "", kind="text"), Opt("second", "Second", "", kind="text"), Opt("window", "Days", 126, 20, 756, 1, unit="days"), Opt("what", "Show", "correlation", kind="choice", choices=(("correlation", "Correlation"), ("beta", "Moves of the first for 1 of the second"), ("ratio", "Price of the first over the second")))))
def pair(c: Ctx, o: dict) -> Answer:
    """How two things moved together, with the range it kept nine times in ten up to each day."""
    import pandas as pd

    from .construct import refs_of

    a = Answer()
    order = np.argsort(-np.abs(c.w))
    pick = [refs_of(o[k])[0] if o[k].strip() else c.book.refs[order[min(i, len(order) - 1)]] for i, k in enumerate(("first", "second"))]
    if pick[0] == pick[1]:
        pick[1] = next((r for r in ("SPY", "AGG") if r != pick[0] and r in panel.known()), pick[1])
    p = panel.prices(pick).reindex(c.dates).dropna()
    if len(p) < int(o["window"]) + 60 or pick[0] == pick[1]:
        raise ValueError("Pick two different things that share more days")
    x, y = (p[r].pct_change(fill_method=None) for r in pick)
    n = int(o["window"])
    if o["what"] == "ratio":
        v = np.log(p[pick[0]] / p[pick[1]])
        v = v - v.rolling(n).mean()  # how far the price of one is from its usual price in the other
    else:
        v = x.rolling(n).corr(y) if o["what"] == "correlation" else x.rolling(n).cov(y) / y.rolling(n).var()
    v = v.dropna()
    low, high = v.expanding(60).quantile(0.05), v.expanding(60).quantile(0.95)
    a.tables["pair"] = lines(pd.DatetimeIndex(v.index), 900, value=v.to_numpy(), low=low.to_numpy(), high=high.to_numpy())
    out_ = ((v < low.shift(1)) | (v > high.shift(1))).to_numpy()
    a.detail = {"first": panel.label(pick[0]), "second": panel.label(pick[1]), "refs": pick, "what": o["what"], "now": float(v.iloc[-1]), "low": float(low.iloc[-1]), "high": float(high.iloc[-1]), "whole": float(x.corr(y)), "outside": bool(out_[-1]), "days_out": int(out_[-252:].sum())}
    return a


@card("risk", "between", {"between": out("A loss explained", "pfBetween", name=("Holding", TEXT, "group"), weight=("Weight", PCT, "was"), move=("Moved", PCT, "value"), part=("Of the result", PCT, "value"), market=("From the market", PCT, "value"), own=("Its own", PCT, "value"))},
      (Opt("start", "From", "", kind="text"), Opt("end", "To", "", kind="text")))
def between(c: Ctx, o: dict) -> Answer:
    """Two days, and what happened between them to today's holdings: by holding, and how much of each was the market. Without dates, the deepest fall of the last three years."""
    import pandas as pd

    a, r, dates = Answer(), c.full[0], c.dates
    if o["start"] or o["end"]:
        try:
            lo = int(dates.searchsorted(pd.Timestamp(o["start"] or dates[0]), side="right"))
            hi = int(dates.searchsorted(pd.Timestamp(o["end"] or dates[-1]), side="right"))
        except ValueError:
            raise ValueError("Give the days as 2025-02-19") from None
    else:
        v = np.r_[1.0, np.cumprod(1 + c.mix[-756:])]
        low = int(np.argmin(v / np.maximum.accumulate(v)))
        lo, hi = len(dates) - len(v) + 1 + int(np.argmax(v[: low + 1])), len(dates) - len(v) + 1 + low
    if hi - lo < 1:
        raise ValueError(f"Choose two days between {dates[0].date()} and {dates[-1].date()}")
    grown, market = np.prod(1 + r[lo:hi], axis=0) - 1, float(np.prod(1 + c.market[lo:hi]) - 1)
    past = slice(max(lo - 504, 0), lo)
    beta = np.array([risk.beta(r[past, j], c.market[past]) if lo > 120 else 1.0 for j in range(r.shape[1])], float)
    idle = float((np.prod(1 + c.cash[lo:hi]) - 1) * c.book.cash_weight)
    rows = [{"name": n, "weight": float(c.w[j]), "move": float(grown[j]), "part": float(c.w[j] * grown[j]), "market": float(c.w[j] * beta[j] * market), "own": float(c.w[j] * (grown[j] - beta[j] * market))} for j, n in enumerate(c.names)]
    if abs(idle) > 1e-6:
        rows.append({"name": "Cash", "weight": c.book.cash_weight, "move": None, "part": idle, "market": 0.0, "own": idle})
    a.tables["between"] = sorted(rows, key=lambda q: q["part"])
    total = sum(q["part"] for q in rows)
    a.detail = {"from": str(dates[lo - 1 if lo else 0].date()), "to": str(dates[hi - 1].date()), "days": hi - lo, "result": total, "money": total * c.book.value, "market": sum(q["market"] for q in rows), "own": sum(q["own"] for q in rows), "market_move": market}
    return a



@card("risk", "look_inside", {"look_inside": out("Inside your funds", "pfLookInside", name=("Company", TEXT, "group"), direct=("Held directly", PCT, "was"), through=("Through funds", PCT, "value"), total=("In all", PCT, "value"), money=("Money", MONEY, "value"), funds=("Found in", TEXT, "group"))},
      (Opt("smallest", "Leave out below", 0.001, 0, 0.1, 0.0005, kind="share"),))
def look_inside(c: Ctx, o: dict) -> Answer:
    """What each fund holds is your own list. A company's share is its share of the fund times the fund's share of the portfolio, added to what is held directly."""
    from ..core import store

    a, b = Answer(), c.book
    lists = store.kv("inside") or {}
    rows: dict[str, dict] = {}
    known = 0.0
    for r, name, w in zip(b.refs, b.names, b.weights, strict=True):
        if r in lists:
            for q, share in lists[r].items():
                row = rows.setdefault(q, {"direct": 0.0, "through": 0.0, "funds": []})
                row["through"] += float(w) * share
                row["funds"].append(f"{name} {share:.1%}")
                known += float(w) * share
        else:
            row = rows.setdefault(r, {"direct": 0.0, "through": 0.0, "funds": []})
            row["direct"] += float(w)
    funds = [{"ref": r, "name": n, "weight": float(w), "named": sum(lists.get(r, {}).values()), "count": len(lists.get(r, {}))} for r, n, w in zip(b.refs, b.names, b.weights, strict=True)]
    listed = [{"ref": k, "name": panel.label(k) if k in panel.known() else k, "direct": v["direct"], "through": v["through"], "total": v["direct"] + v["through"], "money": (v["direct"] + v["through"]) * b.value, "funds": ", ".join(v["funds"])} for k, v in rows.items()]
    a.tables["look_inside"] = sorted((q for q in listed if abs(q["total"]) >= o["smallest"]), key=lambda q: -abs(q["total"]))[:300]
    both = [q for q in listed if q["direct"] > 0 and q["through"] > 0 or q["funds"].count(",") > 0]
    a.detail = {"funds": funds, "lists": {r: "\n".join(f"{panel.label(k) if k in panel.known() else k} {v * 100:g}" for k, v in lists[r].items()) for r in b.refs if r in lists}, "known": known, "twice": len(both), "largest": a.tables["look_inside"][0]["name"] if a.tables["look_inside"] else None}
    return a
