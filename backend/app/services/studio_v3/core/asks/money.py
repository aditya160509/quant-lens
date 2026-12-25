"""Is the money real: what size, fills, sizing, deposits, fees and tax do to the account."""

from __future__ import annotations

import itertools
import math
import re
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from .. import compile as C
from .. import engine as E
from ..backtest import Refusal, simulate
from ..options import Answer, Opt
from ..validate import cores
from .why import _measure

if TYPE_CHECKING:
    from ..suite import Case

FILL_NAMES = {"next_open": "Next open", "next_close": "Next close", "next_average": "Next day's average", "same_close": "Same close"}


def thin(dates: pd.DatetimeIndex, most: int = 700, **lines: np.ndarray) -> list[dict]:
    """Lines over the run's days as rows, first and last day kept."""
    n = len(dates)
    keep = sorted({*range(0, n, max(1, n // most)), n - 1})
    return [{"date": str(dates[i].date()), **{k: float(v[i]) for k, v in lines.items()}} for i in keep]


def usual_volume(c: Case) -> np.ndarray:
    """Shares a day, averaged over the 20 days before each one."""
    return c.once("volume20", lambda: pd.DataFrame(c.panel.volume).rolling(20, min_periods=1).mean().shift(1).to_numpy())


def sizes(c: Case, o: dict, _result) -> Answer:
    """The strategy traded again with more and more money, each order paying its share of the spread and moving the price by the root of its share of the day."""
    lo, hi = sorted((float(o["low"]), float(o["high"])))
    steps = int(o["steps"]) if c.sig is not None else min(int(o["steps"]), 6)
    levels = np.geomspace(max(lo, 1e3), max(hi, 2e3), steps)
    costs = c.settings.costs.model_copy(update={"slippage_bps": 0.0, "slippage_range": 0.0, "spread": float(o["spread"]), "impact": float(o["impact"]), "volume_cap": float(o["cap"])})
    fixed = c.spec.sizing.mode in ("cash", "shares")

    def play(cap):
        spec = c.spec.model_copy(update={"sizing": c.spec.sizing.model_copy(update={"value": c.spec.sizing.value * cap / c.cap})}) if fixed else c.spec
        return simulate(spec, c.prep, c.settings.model_copy(update={"capital": float(cap), "costs": costs}), sig=c.sig)

    usual, rows = usual_volume(c), []
    for cap, r in zip(levels, cores(play, levels), strict=True):
        t = r.trades
        part = t[:, E.T_SHARES] / np.maximum(usual[t[:, E.T_ENTRY_BAR].astype(int), t[:, E.T_SYM].astype(int)], 1.0) if len(t) else np.zeros(1)
        turned = float(r.traded.sum())
        rows.append({"capital": float(cap), **_measure(r.equity, t, cap), "slippage": float(t[:, E.T_SLIP].sum() / turned) if turned > 0 else 0.0, "share_of_day": float(np.nanmedian(part)), "unfilled": int(r.unfilled)})
    base, room = rows[0]["cagr"], None
    if base > 0:
        for a, b in itertools.pairwise(rows):
            if b["cagr"] <= base / 2 < a["cagr"]:
                share = (a["cagr"] - base / 2) / (a["cagr"] - b["cagr"])
                room = float(math.exp(math.log(a["capital"]) + share * math.log(b["capital"] / a["capital"])))
                break
    return Answer(tables={"account_sizes": rows}, detail={"sizes": {"half": room, "over": base > 0 and room is None, "none": base <= 0, "first": base, "capital": c.cap}})


def orders(c: Case, o: dict, _result) -> Answer:
    """Each order against the shares its name usually trades in a day."""
    t, usual, rows = c.base.trades, usual_volume(c), []
    for into, bar, px in ((True, E.T_ENTRY_BAR, E.T_ENTRY_PX), (False, E.T_EXIT_BAR, E.T_EXIT_PX)):
        for x in t if into else t[t[:, E.T_REASON] != E.R_OPEN]:
            day, n = int(x[bar]), int(x[E.T_SYM])
            v = usual[day, n]
            share = float(x[E.T_SHARES] / v) if np.isfinite(v) and v > 0 else None
            rows.append({"date": str(c.dates[day].date()), "symbol": c.panel.symbols[n], "side": "buy" if (x[E.T_DIR] > 0) == into else "sell", "shares": float(x[E.T_SHARES]), "traded": float(x[E.T_SHARES] * x[px]), "share_of_day": share, "days_to_sell": share / float(o["take"]) if share is not None else None})
    got = np.array([r["share_of_day"] for r in rows if r["share_of_day"] is not None])
    if not len(got):
        raise Refusal("No volume is known for these names.", ["the price file holds no volume for them"])
    rows.sort(key=lambda r: -(r["share_of_day"] or 0))
    return Answer(tables={"order_sizes": rows[:20000]}, detail={"orders": {"count": len(rows), "median": float(np.median(got)), "large": float(np.quantile(got, 0.95)), "largest": float(got.max()), "over": float((got > float(o["bar"])).mean()), "bar": float(o["bar"]), "slowest": float(got.max() / float(o["take"])), "unknown": len(rows) - len(got)}})


def unclear(c: Case) -> int:
    """Trades that ended on a day whose range held both the stop and the target, with the open between them."""
    t, p = c.closed, c.panel
    t = t[np.isfinite(t[:, E.T_STOP]) & np.isfinite(t[:, E.T_TGT])]
    at, n, d = t[:, E.T_EXIT_BAR].astype(int), t[:, E.T_SYM].astype(int), t[:, E.T_DIR]
    stop, target, o, h, low = t[:, E.T_STOP], t[:, E.T_TGT], p.open[at, n], p.high[at, n], p.low[at, n]
    with np.errstate(invalid="ignore"):
        up = (low <= stop) & (h >= target) & (o > stop) & (o < target)
        down = (h >= stop) & (low <= target) & (o < stop) & (o > target)
    return int(np.where(d > 0, up, down).sum())


def fills(c: Case, _o: dict, _result) -> Answer:
    """The same strategy filled at other prices, and with the target before the stop on days that held both."""
    ways = [(name, {"fill": key}) for key, name in FILL_NAMES.items()]
    has_both = c.closed[:, [E.T_STOP, E.T_TGT]]
    if len(has_both) and np.isfinite(has_both).all(axis=1).any():
        ways.append(("Target before stop", {"target_first": True}))
    got = cores(lambda w: simulate(c.spec, c.prep, c.settings.model_copy(update=w[1]), sig=c.sig), ways)
    rows = [{"fill": name, **_measure(r.equity, r.trades, c.cap), "used": w.get("fill") == c.settings.fill} for (name, w), r in zip(ways, got, strict=True)]
    live = [r for r in rows if r["fill"] not in ("Same close", "Target before stop")]
    return Answer(tables={"fill_prices": rows}, charts={"fill_lines": thin(c.dates, **{name: r.equity for (name, _), r in zip(ways, got, strict=True)})},
                  detail={"fills": {"unclear": unclear(c), "exits": len(c.closed), "low": min(r["cagr"] for r in live), "high": max(r["cagr"] for r in live)}})


SIZES = {"equal": "Equal parts", "pct_equity": "A share of the account", "vol_target": "By volatility", "risk_parity": "Equal risk", "risk": "Risk to the stop", "score": "By ranking", "kelly": "Kelly", "cash": "A fixed sum"}


def sizing(c: Case, o: dict, _result) -> Answer:
    """The same signals with every way to size them."""
    if c.sig is None:
        raise Refusal("A Python strategy sizes its own orders.", ["rules and formulas can be sized here"])
    slots, now = max(c.spec.sizing.max_positions or len(c.panel.symbols), 1), c.spec.sizing.mode
    value = {"pct_equity": 1 / slots, "vol_target": float(o["vol"]), "risk": float(o["risk"]), "kelly": 0.25, "cash": c.cap / slots}
    ways = [k for k in SIZES if (k != "score" or c.spec.score.strip()) and (k != "risk" or c.spec.exits.stop or c.spec.exits.stop_atr)]

    def play(mode):
        spec = c.spec if mode == now else c.spec.model_copy(update={"sizing": c.spec.sizing.model_copy(update={"mode": mode, "value": value.get(mode, 0.0)})})
        sig = C.Signals(c.sig.entries, c.sig.exits, c.sig.score, c.sig.stop_dist, C._vol(spec, c.prep.sig_bars, c.dates, spec.values(), {}))
        return simulate(spec, c.prep, c.settings, sig=sig)

    got = cores(play, ways)
    rows = [{"size": SIZES[k], **_measure(r.equity, r.trades, c.cap), "invested": float(r.gross_exposure.mean()), "used": k == now} for k, r in zip(ways, got, strict=True)]
    return Answer(tables={"sizing": sorted(rows, key=lambda r: -r["sharpe"])}, charts={"sizing_lines": thin(c.dates, **{SIZES[k]: r.equity for k, r in zip(ways, got, strict=True)})}, detail={"sizing": {"now": SIZES.get(now, "A fixed number of shares")}})


# --- the account with more, less or later money ----------------------------------------------------------------------


def levered(r: np.ndarray, gross: np.ndarray, size: np.ndarray, rate: float, cost: float) -> np.ndarray:
    """Daily returns of `size` times the strategy: interest on what is borrowed, and the cost of each change of size. `size` and `gross` are what was held going into the day."""
    change = np.abs(np.diff(size, prepend=1.0)) * gross
    out = size * r - np.maximum(size * gross - 1.0, 0.0) * rate / 252 - change * cost / 1e4
    return np.maximum(out, -1.0)


def overlay(c: Case, o: dict, _result) -> Answer:
    """The finished account held at another size: more or less of it, a steady volatility, or none of it in a slump."""
    r, gross, eq, kind = c.daily, c.base.gross_exposure[:-1], pd.Series(c.base.equity), o["kind"]
    rate, cost = float(o["rate"]), float(o["cost"])
    if kind == "lever":
        size = np.full(len(r), float(o["times"]))
    elif kind == "vol":
        vol = pd.Series(np.concatenate([[np.nan], r])).rolling(int(o["window"]), min_periods=10).std().to_numpy()[:-1] * math.sqrt(252)
        size = np.clip(np.nan_to_num(float(o["target"]) / np.where(vol > 1e-9, vol, np.nan), nan=1.0), 0.0, float(o["most"]))
    else:
        size = np.where(eq.to_numpy()[:-1] >= eq.rolling(int(o["average"]), min_periods=1).mean().to_numpy()[:-1] - 1e-9, 1.0, float(o["rest"]))
    new = c.cap * np.concatenate([[1.0], np.cumprod(1 + levered(r, gross, size, rate, cost))])
    levels = [{"times": k, **_measure(c.cap * np.concatenate([[1.0], np.cumprod(1 + np.maximum(levered(r, gross, np.full(len(r), k), rate, cost), -0.999999))]), c.base.trades, c.cap)} for k in np.arange(0.25, 4.01, 0.25).tolist()]
    best = max(levels, key=lambda x: x["cagr"])
    safe = np.maximum(new, 1e-9)
    return Answer(tables={"overlay_levels": levels}, charts={"overlay": thin(c.dates, tested=c.base.equity, changed=new, size=np.concatenate([size, size[-1:]]))},
                  detail={"overlay": {"kind": kind, "was": _measure(c.base.equity, c.base.trades, c.cap), "now": _measure(safe, c.base.trades, c.cap), "size": float(size.mean()), "changes": int((np.abs(np.diff(size)) > 1e-9).sum()), "ruined": bool(new.min() <= 0), "best_times": best["times"], "best_cagr": best["cagr"]}})


EVERY = {"month": 12, "quarter": 4, "year": 1}


def _firsts(dates: pd.DatetimeIndex, every: str) -> np.ndarray:
    period = dates.to_period({"month": "M", "quarter": "Q", "year": "Y"}[every])
    return np.flatnonzero(np.concatenate([[False], period[1:] != period[:-1]]))


def _own_flows(text: str, dates: pd.DatetimeIndex) -> list[tuple[int, float]]:
    """(session, money) of each "date amount" the reader wrote, on the first session at or after its date."""
    out = []
    for line in filter(None, (x.strip() for x in re.split(r"[;\n]|,(?=\s*\d{4}-)", text))):
        try:
            day, money = line.split(maxsplit=1)
            i, money = int(dates.searchsorted(pd.Timestamp(day))), float(money.replace("$", "").replace(",", ""))
        except ValueError:
            raise Refusal(f"{line!r} is not a date and an amount.", ["write each as 2020-03-23 5000, with a minus for money taken out"]) from None
        if not math.isfinite(money) or not dates[0] < pd.Timestamp(day) or i >= len(dates):
            raise Refusal(f"{line!r} is outside the run.", [f"use days after {dates[0].date()} and up to {dates[-1].date()}"])
        out.append((i, money))
    return out


def cashflow(c: Case, o: dict, _result) -> Answer:
    """The account with money put in or taken out on a schedule, the return on the money really in it, and how much a year it could have paid out."""
    r, start, amount, grow = c.daily, float(o["start"]), float(o["amount"]), float(o["grow"])
    flows, n = np.zeros(len(r) + 1), len(r) + 1
    at = _firsts(c.dates, o["every"])
    flows[at] = amount * (1 + grow) ** ((c.dates[at] - c.dates[0]).days.to_numpy() / 365.25)
    own_days = _own_flows(o["own"], c.dates)
    for i, money in own_days:
        flows[i] += money
    balance, put, empty = np.empty(n), np.empty(n), None
    balance[0] = put[0] = start
    for i in range(1, n):
        have = balance[i - 1] * (1 + r[i - 1]) + flows[i]
        if have <= 0 and empty is None:
            flows[i] -= have
            have, empty = 0.0, str(c.dates[i].date())
            flows[i + 1:] = np.where(flows[i + 1:] < 0, 0.0, flows[i + 1:])
        balance[i], put[i] = max(have, 0.0), put[i - 1] + flows[i]
    days = (c.dates - c.dates[0]).days.to_numpy() / 365.25
    worth = lambda x: float((-start * (1 + x) ** days[-1]) - (flows[1:] * (1 + x) ** (days[-1] - days[1:])).sum() + balance[-1])
    try:
        own = float(brentq(worth, -0.99, 20.0))
    except ValueError:
        own = None
    moved = flows[1:]
    out = Answer(charts={"cashflow": thin(c.dates, balance=balance, put_in=put)}, detail={"cashflow": {"end": float(balance[-1]), "in": float(start + moved[moved > 0].sum()), "out": float(-moved[moved < 0].sum()), "return": own, "strategy": _measure(c.base.equity, c.base.trades, c.cap)["cagr"], "empty": empty, "marks": [{"date": str(c.dates[i].date()), "money": m} for i, m in own_days]}})
    out.tables["withdrawals"] = withdrawals(c, o)
    return out


def withdrawals(c: Case, o: dict) -> list[dict]:
    """Yearly spending, as a share of the money at the start and rising with prices, that a stretch of years could pay. Safe leaves nothing at the end in all but `fail` of the pasts;
    lasting ends with the starting money in today's prices. Pasts are redrawn from this run's own months, a year at a time."""
    eq = pd.Series(c.base.equity, index=c.dates).resample("ME").last()
    months = (eq / eq.shift(1).fillna(c.cap)).to_numpy()
    if len(months) < 24:
        return []
    rng, up, rows = c.rng(66), (1 + float(o["prices"])) ** (1 / 12), []
    for years in (5, 10, 15, 20, 30):
        h = years * 12
        got = months[(rng.integers(0, len(months), (2000, years))[:, :, None] + np.arange(12)).reshape(2000, h) % len(months)]
        ahead = np.cumprod(got[:, ::-1], axis=1)[:, ::-1]  # what a unit held from month j is worth at the end
        paid = (ahead * up ** np.arange(h)).sum(axis=1)
        safe, lasting = 12 * ahead[:, 0] / paid, 12 * np.maximum(ahead[:, 0] - up**h, 0) / paid
        q = float(o["fail"])
        rows.append({"years": years, "safe": float(np.quantile(safe, q)), "lasting": float(np.quantile(lasting, q)), "middle": float(np.median(safe))})
    return rows


TAXES = {"us": ("United States, top rate", 0.408, 0.238), "us_mid": ("United States, middle", 0.24, 0.15), "india": ("India, listed shares", 0.20, 0.125), "uk": ("United Kingdom, higher rate", 0.24, 0.24), "none": ("No tax", 0.0, 0.0), "own": ("My rates", 0.0, 0.0)}


def after_tax(c: Case, o: dict, _result) -> Answer:
    """The account after fees and tax. Gains count when a trade closes, losses are set against gains and carried forward, and tax leaves the account on the last day of each year. An estimate, not advice."""
    _, short, long = TAXES[o["where"]]
    if o["where"] == "own":
        short, long = float(o["short"]), float(o["long"])
    years, eq, n = c.dates.year.to_numpy(), c.base.equity, len(c.dates)
    fee, cut = float(o["fee"]) / 252, float(o["share"])
    t = c.closed
    held = (c.dates[t[:, E.T_EXIT_BAR].astype(int)] - c.dates[t[:, E.T_ENTRY_BAR].astype(int)]).days.to_numpy()
    out, kept, lost, high, rows, net = 1.0, np.empty(n), [0.0, 0.0], c.cap, [], np.empty(n)
    gains = {(y, late): float(t[(years[t[:, E.T_EXIT_BAR].astype(int)] == y) & ((held > int(o["days"])) == late), E.T_PNL].sum()) for y in np.unique(years) for late in (False, True)}
    began = {y: int(np.argmax(years == y)) for y in np.unique(years)}
    for i in range(n):
        out *= 1 - fee if i else 1.0
        net[i] = eq[i] * out
        if i == n - 1 or years[i + 1] != years[i]:
            y, share = years[i], out
            due, taken = 0.0, {}
            left = [gains[y, False] * share + lost[0], gains[y, True] * share + lost[1]]
            for a, b in ((0, 1), (1, 0)):  # a loss of one kind is set against a gain of the other
                if left[a] < 0 < left[b]:
                    used = min(-left[a], left[b])
                    left[a], left[b] = left[a] + used, left[b] - used
            for k, rate in enumerate((short, long)):
                due += max(left[k], 0.0) * rate
                taken[k], lost[k] = max(left[k], 0.0), min(left[k], 0.0)
            bonus = max(net[i] - due - high, 0.0) * cut
            high = max(high, net[i] - due - bonus)
            rows.append({"year": int(y), "short_gains": taken[0], "long_gains": taken[1], "tax": due, "fees": bonus + float((eq[began[y]: i + 1] * share).mean() * fee * (i + 1 - began[y])), "carried": -(lost[0] + lost[1])})
            if net[i] > 0:
                out *= max(net[i] - due - bonus, 0.0) / net[i]
            net[i] = eq[i] * out
        kept[i] = net[i]
    was, now = _measure(eq, c.base.trades, c.cap), _measure(np.maximum(kept, 1e-9), c.base.trades, c.cap)
    return Answer(tables={"tax_years": rows}, charts={"after_tax": thin(c.dates, tested=eq, after=kept)}, detail={"tax": {"was": was, "now": now, "tax": sum(r["tax"] for r in rows), "fees": sum(r["fees"] for r in rows), "short": short, "long": long, "short_share": float((held <= int(o["days"])).mean()) if len(held) else None}})


def rebalance(c: Case, o: dict, _result) -> Answer:
    """A strategy that buys once a week or month, started on each of the other days, and spread over all of them."""
    if c.sig is None or c.spec.frequency == "daily":
        raise Refusal("This strategy can enter on any day, so there is no rebalance day to choose.", ["set entries to the start of a week or month in Build"])
    week = c.spec.frequency == "week_start"
    first = np.flatnonzero(C._period_starts(c.dates, "W-FRI" if week else "M"))
    ends = np.concatenate([first[1:], [len(c.dates)]])
    every = C.signals(c.spec.model_copy(update={"frequency": "daily"}), c.prep.sig_bars, c.dates)
    most = 5 if week else min(int(o["days"]), 21)

    def play(k):
        on = np.zeros(len(c.dates), bool)
        at = first + k
        on[at[at < ends]] = True
        return simulate(c.spec, c.prep, c.settings, sig=C.Signals(np.where(on[:, None], every.entries, 0).astype(np.int8), every.exits, every.score, every.stop_dist, every.size_vol))

    got = cores(play, range(most))
    lines = np.stack([r.equity for r in got])
    spread = lines.mean(axis=0)
    rows = [{"day": k + 1, **_measure(r.equity, r.trades, c.cap), "used": k == 0} for k, r in enumerate(got)]
    years = np.array([r["cagr"] for r in rows])
    return Answer(tables={"rebalance_days": rows}, charts={"rebalance_lines": thin(c.dates, low=lines.min(axis=0), high=lines.max(axis=0), tested=lines[0], all=spread)},
                  detail={"rebalance": {"week": week, "tested": float(years[0]), "low": float(years.min()), "high": float(years.max()), "beats": float((years[0] > years[1:]).mean()) if most > 1 else None, "all": _measure(spread, c.base.trades, c.cap)}})


_vol = ("kind", "vol")
ASKS = {
    "sizes": ((Opt("low", "From", 1e4, 1e3, 1e9, 1, unit="$"), Opt("high", "To", 1e9, 1e4, 1e12, 1, unit="$"), Opt("steps", "Steps", 11, 4, 25), Opt("spread", "Share of the spread paid", 0.5, 0, 2, 0.1), Opt("impact", "Price impact", 1.0, 0, 5, 0.1, unit="× volatility"), Opt("cap", "Most of a day's volume", 0.1, 0, 1, 0.01, "share")), sizes),
    "orders": ((Opt("bar", "Large is above", 0.01, 0.001, 0.25, 0.001, "share"), Opt("take", "Can trade of a day", 0.1, 0.01, 1, 0.01, "share")), orders),
    "fills": ((), fills),
    "sizing": ((Opt("vol", "Volatility aimed for", 0.2, 0.02, 1, 0.01, "share"), Opt("risk", "Risk a trade", 0.01, 0.001, 0.1, 0.001, "share")), sizing),
    "overlay": ((Opt("kind", "Change", "lever", kind="choice", choices=(("lever", "More or less of it"), ("vol", "Steady volatility"), ("slump", "Out in a slump"))), Opt("times", "Size", 2.0, 0, 5, 0.05, unit="×", needs=("kind", "lever")), Opt("target", "Volatility aimed for", 0.15, 0.01, 1, 0.01, "share", needs=_vol), Opt("window", "Measured over", 40, 10, 252, 5, unit="days", needs=_vol),
                 Opt("most", "Never above", 2.0, 0.5, 5, 0.1, unit="×", needs=_vol), Opt("average", "Below its own average of", 100, 10, 300, 5, unit="days", needs=("kind", "slump")), Opt("rest", "Size in a slump", 0.0, 0, 1, 0.05, "share", needs=("kind", "slump")), Opt("rate", "Interest on borrowed money", 0.06, 0, 0.3, 0.005, "share"), Opt("cost", "Cost of a change", 5.0, 0, 100, 1, unit="bp")), overlay),
    "cashflow": ((Opt("start", "Money at the start", 100_000.0, 1, 1e12, 1, unit="$"), Opt("amount", "Added each time", 500.0, -1e9, 1e9, 1, unit="$"), Opt("every", "Every", "month", kind="choice", choices=(("month", "Month"), ("quarter", "Quarter"), ("year", "Year"))), Opt("grow", "Rises a year", 0.0, 0, 0.2, 0.005, "share"), Opt("own", "On days of your own", "", kind="text"),
                  Opt("prices", "Prices rise a year", 0.03, 0, 0.15, 0.005, "share"), Opt("fail", "May run out in", 0.05, 0.01, 0.5, 0.01, "share")), cashflow),
    "after_tax": ((Opt("where", "Tax", "us", kind="choice", choices=tuple((k, v[0]) for k, v in TAXES.items())), Opt("short", "On short gains", 0.3, 0, 0.6, 0.005, "share", needs=("where", "own")), Opt("long", "On long gains", 0.15, 0, 0.6, 0.005, "share", needs=("where", "own")), Opt("days", "Long after", 365, 1, 1500, 1, unit="days"),
                   Opt("fee", "Fee a year", 0.0, 0, 0.05, 0.001, "share"), Opt("share", "Share of new profit", 0.0, 0, 0.5, 0.01, "share")), after_tax),
    "rebalance": ((Opt("days", "Days tried in a month", 20, 5, 21),), rebalance),
}
