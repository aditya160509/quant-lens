"""Backtest, continued: the reader's own rules, borrowing, and cutting after falls. Each is laid over the same mix, days and costs."""

from __future__ import annotations

import json
import math
import re

import numpy as np
import pandas as pd

from ..core import compare, evidence, moves, panel
from ..core.simulate import simulate
from .backtest import _R, _S, judge, main, test
from .base import (
    COUNT,
    DATE,
    DAYS,
    PCT,
    RATIO,
    TEXT,
    TIMES,
    Answer,
    Ctx,
    Opt,
    card,
    lines,
    out,
)

FIRST = [{"if": "average", "of": "market", "is": "below", "value": 0, "days": 200, "move": 100, "into": "cash"}]
WHENS = {"average": "average", "return": "return", "fall": "fall", "volatility": "volatility", "month": "month", "formula": "formula"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _read(text: str) -> list[dict]:
    try:
        rules = json.loads(text) if text.strip() else FIRST
        rules = [{**FIRST[0], **{k: r[k] for k in FIRST[0] if k in r}, "text": str(r.get("text", ""))[:300]} for r in rules]
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Could not read the rules") from None
    if not 1 <= len(rules) <= 6:
        raise ValueError("Write one to six rules")
    for r in rules:
        if r["if"] not in WHENS or r["is"] not in ("above", "below"):
            raise ValueError("Could not read the rules")
        try:
            r["value"], r["days"], r["move"] = (r["value"] if r["if"] == "month" else float(r["value"] or 0)), int(float(r["days"] or 0)), float(r["move"] or 0)
        except ValueError:
            raise ValueError("A rule needs numbers for its amount and days") from None
        if r["if"] in ("average", "return", "volatility") and not 2 <= r["days"] <= 1000:
            raise ValueError("Use between 2 and 1,000 days")
        if not 0 < r["move"] <= 100:
            raise ValueError("Move between 1% and 100%")
    return rules


def _name(ref: str) -> str:
    return {"market": "the market", "mix": "the mix"}.get(ref, panel.label(ref))


def said(r: dict) -> str:
    of, side = _name(r["of"]), r["is"]
    when = {
        "average": lambda: f"{of} is {side} its {r['days']}-day average" + (f" by {r['value']:g}%" if r["value"] else ""),
        "return": lambda: f"{of} made {'more' if side == 'above' else 'less'} than {r['value']:g}% in {r['days']} days",
        "fall": lambda: f"{of} is {'at least' if side == 'above' else 'less than'} {r['value']:g}% under its high",
        "volatility": lambda: f"{of} swings {'more' if side == 'above' else 'less'} than {r['value']:g}% a year over {r['days']} days",
        "month": lambda: "it is " + " or ".join(MONTHS[m - 1] for m in _months(r["value"])),
        "formula": lambda: f"{r['text']} on {of}",
    }[r["if"]]()
    return when if r["if"] == "formula" else when[0].upper() + when[1:]


def _months(value) -> list[int]:
    got = [int(x) for x in re.findall(r"\d+", str(value))]
    if not got or any(not 1 <= m <= 12 for m in got):
        raise ValueError("Give the months as numbers, for example 5, 6, 7")
    return got


def holds(r: dict, price: pd.Series) -> pd.Series:
    """Whether a rule holds at each close, from that close and those before it. Before it can be told, it does not."""
    n, up = r["days"], r["is"] == "above"
    if r["if"] == "month":
        return pd.Series(np.isin(price.index.month, _months(r["value"])), index=price.index)
    if r["if"] == "formula":
        from app.services.studio_v3.core import formula

        c = price.to_numpy(float)[:, None]
        try:
            got = formula.evaluate(r["text"], {k: c for k in ("open", "high", "low", "close")} | {"volume": np.full_like(c, np.nan)}, price.index)[:, 0]
        except Exception as e:  # noqa: BLE001 whatever the formula engine says is what its writer needs
            raise ValueError(f"The formula could not be read: {e}") from None
        return pd.Series(np.nan_to_num(np.asarray(got, float)) != 0, index=price.index)
    if r["if"] == "average":
        x, bar = price / price.rolling(n).mean() - 1, r["value"] / 100 * (1 if up else -1)
    elif r["if"] == "return":
        x, bar = price / price.shift(n) - 1, r["value"] / 100
    elif r["if"] == "fall":
        x, bar = 1 - price / (price.rolling(n, min_periods=1).max() if n > 1 else price.cummax()), r["value"] / 100
    else:
        x, bar = price.pct_change(fill_method=None).rolling(n).std() * math.sqrt(252), r["value"] / 100
    return ((x >= bar) if up else (x < bar)) & x.notna()


@card("backtest", "own_rules", {"bt_own": out("Your own rules", "pfOwnRules", date=("Date", DATE, "x"), plain=("The plain mix", RATIO, "was"), ruled=("With the rules", RATIO, "value"), on=("Rule in force", COUNT, "value")),
                                "bt_switch_list": out("Every switch", "pfSwitchList", date=("Traded", DATE, "x"), to=("To", TEXT, "group"), days=("Days", DAYS, "value"), turnover=("Traded", PCT, "value"), ruled=("Made until the next", PCT, "value"), plain=("The plain mix made", PCT, "was"), apart=("Difference", PCT, "value"))},
      (Opt("rules", "Rules", "", kind="text"), Opt("check", "Looked at", "week", kind="choice", choices=(("day", "Every day"), ("week", "Every week"), ("month", "Every month"))), Opt("confirm", "Must hold for", 1, 1, 60, 1, unit="days")))
def own_rules(c: Ctx, o: dict) -> Answer:
    """The first rule that holds decides. It is read at a close and traded `lag` closes later, like every other trade here."""
    from ..core.simulate import calendar

    a, t, rules = Answer(), test(c), _read(o["rules"])
    if t.walk is not None:
        raise ValueError("Choose fixed weights to lay rules over")
    w, n, plain = t.targets[-1], len(t.r), main(c)
    into = [r["into"] for r in rules]
    norm = lambda x: x if x[:2] in ("s:", "p:", "x:") else panel.data_loader.normalize_symbol(x)
    outside = list(dict.fromkeys(norm(x) for x in [*into, *(r["of"] for r in rules)] if x not in ("cash", "market", "mix")))
    unknown = [x for x in outside if x[:2] not in ("s:", "p:", "x:") and x not in panel.known()]
    if unknown:
        raise ValueError(f"No prices for {', '.join(unknown)}")
    seen = panel.prices(outside).ffill() if outside else None
    market = pd.Series(np.cumprod(1 + np.nan_to_num(panel.market_returns(t.book.dates))), index=t.book.dates)
    look = np.flatnonzero(calendar(t.dates, o["check"])) if o["check"] != "day" else np.arange(n)
    state = np.zeros(n, int)
    for k, r in reversed(list(enumerate(rules, 1))):  # the first in the list wins, so it is laid on last
        price = market if r["of"] == "market" else pd.Series(np.cumprod(1 + plain.returns), index=t.dates) if r["of"] == "mix" else seen[norm(r["of"])].dropna()
        on = holds(r, price)
        if o["confirm"] > 1:
            on = on.rolling(int(o["confirm"])).min().fillna(0) > 0
        state = np.where(on.reindex(t.dates).fillna(False).to_numpy(bool), k, state)
    if o["check"] != "day":  # between looks nothing changes
        at = np.searchsorted(look, np.arange(n), side="right") - 1
        state = np.where(at >= 0, state[look[np.maximum(at, 0)]], 0)
    extra = list(dict.fromkeys(norm(x) for x in into if x != "cash"))
    r, wide = t.r, len(w) + len(extra)
    if extra:
        more = seen[extra].pct_change(fill_method=None).reindex(t.dates)
        late = [x for x in extra if more[x].iloc[1:].isna().any()]
        if late:
            raise ValueError(f"{panel.label(late[0])} has no prices on some of these days. Start later or move into something else.")
        r = np.column_stack([t.r, np.nan_to_num(more.to_numpy())])
    targets = np.zeros((len(rules) + 1, wide))
    targets[0, : len(w)] = w
    for k, x in enumerate(rules, 1):
        part = x["move"] / 100
        targets[k, : len(w)] = w * (1 - part)
        if x["into"] != "cash":
            targets[k, len(w) + extra.index(norm(x["into"]))] += w.sum() * part
    run = simulate(r, targets, t.dates, t.rules, which=state, cash=t.cash)
    a.tables["bt_own"] = lines(t.dates, 900, plain=np.cumprod(1 + plain.returns), ruled=np.cumprod(1 + run.returns), on=state.astype(float))
    cut = np.r_[0, np.flatnonzero(np.diff(state) != 0) + 1, n]
    names = ["The plain mix", *(said(x) for x in rules)]
    done = np.minimum(cut[:-1] + int(t.rules.lag), n - 1)  # the day the order fills
    rows = []
    for i in range(1, len(cut) - 1):
        lo, hi = done[i] + 1, min(done[i + 1] + 1, n) if i + 1 < len(done) else n
        if hi <= lo:
            continue
        x, y = np.prod(1 + run.returns[lo:hi]) - 1, np.prod(1 + plain.returns[lo:hi]) - 1
        rows.append({"date": str(t.dates[done[i]].date()), "to": names[state[cut[i]]], "days": int(hi - lo), "turnover": float(run.traded[done[i]] / run.value[done[i]] / 2), "ruled": float(x), "plain": float(y), "apart": float(x - y), "last": i == len(cut) - 2})
    a.tables["bt_switch_list"] = rows[::-1]
    s, base = t.stats(run), t.stats(plain)
    away = [x for x in rows if x["to"] != "The plain mix"]
    a.detail = {"rules": rules, "said": names[1:], "in_force": [float((state == k).mean()) for k in range(1, len(names))], "ruled": s, "plain": base, "judged": judge(evidence.at_same_risk(run.returns, plain.returns, t.cash), "the plain mix", 1000), "switches": len(rows), "a_year": len(rows) / (n / 252), "away": len(away), "right": float(np.mean([x["apart"] > 0 for x in away])) if away else None, "now": names[state[-1]], "tickers": outside}
    return a


@card("backtest", "borrowing", {"bt_borrow": out("Borrowing", "pfBorrow", date=("Date", DATE, "x"), plain=("Own money only", RATIO, "was"), borrowed=("Borrowed", RATIO, "value"), share=("Borrowed share", PCT, "value")),
                                "bt_borrow_levels": out("How much to borrow", "pfBorrowLevels", times=("Times your money", TIMES, "x"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), calls=("Margin calls", COUNT, "value"), chance=("Chance of a call", PCT, "value"))},
      (Opt("times", "Times your money", 1.5, 1, 5, 0.1), Opt("how", "Loan", "fixed", kind="choice", choices=(("fixed", "One loan, left alone"), ("kept", "Kept at this multiple"))), Opt("spread", "Rate above cash", 0.015, 0, 0.1, 0.0025, kind="share"), Opt("call", "Called when your part is below", 0.25, 0.05, 0.6, 0.01, kind="share", needs=("how", "fixed")), Opt("years", "Chance within", 5, 1, 20, 1, unit="years")))
def borrowing(c: Ctx, o: dict) -> Answer:
    a, t, plain = Answer(), test(c), main(c)
    r, idle = plain.returns, t.cash
    if 1 / o["times"] <= o["call"] and o["how"] == "fixed":
        raise ValueError(f"At {o['times']:g} times your money your part is {1 / o['times']:.0%}, which the lender would call at once")

    def play(times: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        if o["how"] == "kept" or times <= 1:
            x = moves.kept(r, idle, times, o["spread"], t.rules.cost)
            return x, np.full(len(r), 1 - 1 / times), np.zeros(len(r), bool)
        value, share, called = moves.loan(r, idle, times, o["spread"], o["call"], times)
        return np.divide(value[1:], value[:-1], out=np.zeros(len(r)), where=value[:-1] > 0) - 1, share, called

    x, share, called = play(o["times"])
    a.tables["bt_borrow"] = lines(t.dates, 900, plain=np.cumprod(1 + r), borrowed=np.maximum(np.cumprod(1 + x), 1e-9), share=share)
    top = min(5.0, 0.98 / o["call"]) if o["how"] == "fixed" else 5.0
    rows = []
    for times in np.unique(np.round(np.r_[np.arange(1, top + 1e-9, 0.25), o["times"]], 2)):
        y, _, hit = play(float(times))
        s = compare.summary(y, idle)
        chance = moves.loan_chance(r, idle, o["years"], float(times), o["spread"], o["call"], 1000)[0] if o["how"] == "fixed" and times > 1 else 0.0
        rows.append({"times": float(times), **{k: s[k] for k in _S}, "calls": int(hit.sum()), "chance": chance, "chosen": abs(times - o["times"]) < 1e-9})
    a.tables["bt_borrow_levels"] = rows
    best = max(rows, key=lambda q: q["yearly"])
    days = np.flatnonzero(called)
    chance, half = moves.loan_chance(r, idle, o["years"], o["times"], o["spread"], o["call"]) if o["how"] == "fixed" and o["times"] > 1 else (None, None)
    a.detail = {"times": o["times"], "how": o["how"], "own": next(q for q in rows if q["chosen"]), "plain": rows[0], "best": best["times"], "calls": [str(t.dates[d].date()) for d in days[:20]], "called": len(days), "chance": chance, "half": half, "years": o["years"], "call": o["call"], "end": float(share[-1]), "lost": bool(np.cumprod(1 + x)[-1] <= 1e-9)}
    return a


@card("backtest", "cutting", {"bt_cut": out("Cutting after a fall", "pfCut", date=("Date", DATE, "x"), plain=("Left alone", RATIO, "was"), cut=("Cut", RATIO, "value"), size=("Invested", PCT, "value")),
                              "bt_cut_ways": out("Other ways to cut", "pfCutWays", way=("Rule", TEXT, "group"), **{k: _R[k] for k in ("yearly", "volatility", "sharpe", "fall")}, size=("Invested on average", PCT, "value"), cuts=("Cuts", COUNT, "value"), apart=("At the same risk, a year", PCT, "value"), luck=("Chance it is luck", PCT, "value"))},
      (Opt("levels", "Cut at", "5 to 50, 7.5 to 0", kind="text"), Opt("back", "Back after winning back", 0.5, 0, 1, 0.05, kind="share"), Opt("wait", "Or after", 0, 0, 504, 21, unit="days")))
def cutting(c: Ctx, o: dict) -> Answer:
    a, t, plain = Answer(), test(c), main(c)
    if not o["back"] and not o["wait"]:
        raise ValueError("Say when to come back: after winning back a part of the fall, or after some days")
    r, idle, lag, cost = plain.returns, t.cash, int(t.rules.lag), t.rules.cost

    def play(text: str, back: float, wait: float):
        pairs = sorted(_levels(text))
        return moves.cut(r, idle, np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs]), back, int(wait), lag, cost)

    x, size = play(o["levels"], o["back"], o["wait"])
    a.tables["bt_cut"] = lines(t.dates, 900, plain=np.cumprod(1 + r), cut=np.cumprod(1 + x), size=size)
    count = lambda z: int(((np.diff(np.r_[1.0, z]) < -1e-9)).sum())
    ways = [("Yours", o["levels"], o["back"], o["wait"]), ("5% to half, 7.5% out", "5 to 50, 7.5 to 0", 0.5, 0), ("10% to half", "10 to 50", 0.5, 0), ("10% out", "10 to 0", 0.5, 0), ("20% to half", "20 to 50", 0.5, 0), ("20% out", "20 to 0", 0.5, 0), ("10% to half, back after 3 months", "10 to 50", 0, 63)]
    s = compare.summary(r, idle)
    a.tables["bt_cut_ways"] = [{"way": "Left alone", **{k: s[k] for k in ("yearly", "volatility", "sharpe", "fall")}, "size": 1.0, "cuts": 0, "apart": 0.0, "luck": None}]
    played = [play(text, back, wait) for _, text, back, wait in ways]
    gaps = np.column_stack([evidence.at_same_risk(y, r, idle) for y, _ in played])
    up, down = (evidence.best_by_luck(side * gaps, 1000)[1] for side in (1, -1))  # all of them in one set of redraws
    for i, ((name, *_), (y, z)) in enumerate(zip(ways, played, strict=True)):
        s = compare.summary(y, idle)
        a.tables["bt_cut_ways"].append({"way": name, **{k: s[k] for k in ("yearly", "volatility", "sharpe", "fall")}, "size": float(z.mean()), "cuts": count(z), "apart": float(gaps[:, i].mean() * 252), "luck": float(min(up[i], down[i])), "verdict": "Better" if up[i] < 0.05 else "Worse" if down[i] < 0.05 else "Not proven"})
    own = a.tables["bt_cut_ways"][1]
    base = a.tables["bt_cut_ways"][0]
    a.detail = {"own": own, "plain": base, "now": float(size[-1]), "saved": own["fall"] - base["fall"], "gave_up": base["yearly"] - own["yearly"], "cuts": own["cuts"], "years": len(r) / 252}
    return a


def _levels(text: str) -> list[tuple[float, float]]:
    out = []
    for part in filter(None, (x.strip() for x in re.split(r"[,;\n]", text))):
        m = re.match(r"^([\d.]+)\s*%?\s*(?:to|:|=)\s*([\d.]+)\s*%?$", part)
        if not m or not 0 < float(m[1]) < 100 or not 0 <= float(m[2]) < 100:
            raise ValueError(f"Could not read “{part}”. Write it as 5 to 50: after a fall of 5%, half invested.")
        out.append((float(m[1]) / 100, float(m[2]) / 100))
    if not out:
        raise ValueError("Give at least one fall and the size to cut to")
    if any(b[1] >= a[1] for a, b in zip(sorted(out), sorted(out)[1:])):
        raise ValueError("Each deeper fall must cut to a smaller size")
    return out

