"""Which decisions made the money: the name, the day it was bought, its size and the day it was sold; what happened after; and what a signal is worth before the account gets in its way."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from .. import edge, engine, formula
from ..backtest import Refusal
from ..options import Answer, Opt
from .why import _group, at_entry

if TYPE_CHECKING:
    from ..suite import Case

E = engine
NEAR = 5  # an entry or exit is judged against waiting: the average close of this many days from its own. Days before it are no fair judge, since a rule that buys falls always bought below them


def _filled(c: Case) -> np.ndarray:
    return c.once("filled", lambda: pd.DataFrame(c.panel.close).ffill().to_numpy())


def _index(c: Case) -> np.ndarray:
    """The names of the run held in equal parts, as one line over its days."""
    return c.once("index", lambda: np.concatenate([[1.0], np.cumprod(1 + np.nan_to_num(c.market))]))


def _opens(c: Case) -> np.ndarray:
    """The same line at each day's open."""

    def make():
        close = _filled(c)
        with np.errstate(invalid="ignore", divide="ignore"):
            gap = c.panel.open[1:] / close[:-1] - 1
        live = np.isfinite(gap) & np.isfinite(c.panel.close[1:])
        mean = np.where(live, gap, 0.0).sum(1) / np.maximum(live.sum(1), 1)
        return np.concatenate([[1.0], _index(c)[:-1] * (1 + mean)])

    return c.once("opens", make)


def _market_at(c: Case, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The line when each trade was opened and when it was closed: at the open where the order filled there, half way through the day for a stop or target."""
    a, b, line, opens = t[:, E.T_ENTRY_BAR].astype(int), t[:, E.T_EXIT_BAR].astype(int), _index(c), _opens(c)
    if c.settings.fill == "next_open":
        planned = np.isin(t[:, E.T_REASON], (E.R_SIGNAL, E.R_TIME, E.R_RISK))
        inside = np.isin(t[:, E.T_REASON], (E.R_STOP, E.R_TARGET, E.R_TRAIL, E.R_BREAKEVEN, E.R_SCALE))
        return opens[a], np.where(planned, opens[b], np.where(inside, (opens[b] + line[b]) / 2, line[b]))
    return line[a], line[b]


def _spans(c: Case, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(name, close before the entry, last close held through) of each trade. An order filled at the open has not lived through that day."""
    a, b = t[:, E.T_ENTRY_BAR].astype(int), t[:, E.T_EXIT_BAR].astype(int)
    if c.settings.fill == "next_open":
        a, b = a - 1, b - np.isin(t[:, E.T_REASON], (E.R_SIGNAL, E.R_TIME, E.R_RISK)).astype(int)
    return t[:, E.T_SYM].astype(int), np.maximum(a, 0), np.maximum(b, 0)


def _weights(c: Case, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(account the evening before each entry, the trade's size as a share of it)."""
    held = c.base.equity[np.maximum(t[:, E.T_ENTRY_BAR].astype(int) - 1, 0)]
    return held, t[:, E.T_SHARES] * t[:, E.T_ENTRY_PX] / held


def by_luck(c: Case, x: np.ndarray, bars: np.ndarray, key: int, runs: int = 1000) -> float:
    """Chance that an average this far from zero is an accident. Trades opened in the same quarter share the market's luck, so whole quarters are redrawn."""
    q = c.dates[bars.astype(int)].to_period("Q").astype(str)
    each = pd.DataFrame({"q": np.asarray(q), "x": x}).groupby("q")["x"].agg(["sum", "count"]).to_numpy()
    if len(each) < 4 or np.ptp(x) <= 1e-15:
        return 1.0
    pick = c.rng(key).integers(0, len(each), (runs, len(each)))
    mean = each[pick, 0].sum(1) / each[pick, 1].sum(1)
    side = float((mean <= 0).mean() if x.mean() > 0 else (mean >= 0).mean())
    return min(1.0, max(2 * side, 1 / runs))


# --- each decision -------------------------------------------------------------------------------------------------


def _builds(c: Case) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(closed trades cut back to what the first order of each position bought, every later purchase as rows of (trade, bar, shares, price), the part of its position each trade sold,
    whether the position went on after it). A trade's own price is the average of all that was bought, so it is taken apart by going through the position's orders again."""
    t, col = c.closed.copy(), (E.T_SYM, E.T_ENTRY_BAR)
    part, went_on, bought, more = np.ones(len(t)), np.zeros(len(t), bool), {}, []
    for n, opened, *order in c.base.adds.tolist():
        bought.setdefault((n, opened), []).append(order)
    held: dict = {}
    for k in np.lexsort((t[:, E.T_EXIT_BAR], t[:, E.T_ENTRY_BAR], t[:, E.T_SYM])):
        held.setdefault(tuple(t[k, col].tolist()), []).append(k)
    still, sold = set(), defaultdict(float)
    for n, opened, shares, reason in c.base.trades[:, (*col, E.T_SHARES, E.T_REASON)].tolist():
        sold[n, opened] += shares
        if reason == E.R_OPEN:
            still.add((n, opened))
    for key, ks in held.items():
        orders = bought.get(key, [])
        if orders:
            price = lambda s: sum(x[1] * x[2] for x in s) / sum(x[1] for x in s)
            # shares bought are shares sold: the first order is what the later ones leave over
            rest, first = sold[key] - sum(o[1] for o in orders), orders[0][3]
            stack, waiting = [[-1.0, rest, first]], list(orders)
            for k in ks:
                while waiting and waiting[0][0] <= t[k, E.T_EXIT_BAR]:
                    if waiting[0][0] == t[k, E.T_EXIT_BAR] and np.isclose(price(stack), t[k, E.T_ENTRY_PX], rtol=1e-9):
                        break  # sold in the day, before that day's purchase at the close
                    stack.append(list(waiting.pop(0)))
                share = min(t[k, E.T_SHARES] / sum(x[1] for x in stack), 1.0)
                more += [(k, x[0], x[1] * share, x[2]) for x in stack[1:] if x[1] * share > 1e-12]
                t[k, E.T_SHARES], t[k, E.T_ENTRY_PX] = stack[0][1] * share, first
                for x in stack:
                    x[1] *= 1 - share
        part[ks] = t[ks, E.T_SHARES] / max(t[ks, E.T_SHARES].sum(), 1e-12)
        went_on[ks if key in still else ks[:-1]] = True
    return t, np.array(more, dtype=float).reshape(-1, 4), part, went_on


def split_trades(c: Case) -> dict[str, np.ndarray]:
    """Every closed trade's profit before costs, shared out between the market, the name, the entry day, the exit day, the size and what was added later. The parts add up to it exactly."""
    t, more, part, went_on = c.once("builds", lambda: _builds(c))
    close, sym = _filled(c), t[:, E.T_SYM].astype(int)
    (start, end), index = _market_at(c, t), _index(c)
    d, entry, out = t[:, E.T_DIR], t[:, E.T_ENTRY_PX], t[:, E.T_EXIT_PX]

    def around(bar):
        """(the name's average close from this day on, the market's). What the market did meanwhile is taken out: in a rising one, waiting to sell always looks better."""
        rows = np.clip(bar[:, None] + np.arange(NEAR), 0, len(close) - 1)
        return close[rows, sym[:, None]].mean(axis=1), index[rows].mean(axis=1)

    held, w = _weights(c, t)
    usual, gross = float(w.sum() / part.sum()), d * (out / entry - 1)  # the usual size is that of a whole position, of which a sale may close a part
    market = d * (end / start - 1)
    (wait_in, market_in), (wait_out, market_out) = around(t[:, E.T_ENTRY_BAR].astype(int)), around(t[:, E.T_EXIT_BAR].astype(int))
    into = d * (wait_in / entry - market_in / start)
    leave = -d * (wait_out / out - market_out / end) * out / entry
    base = held * usual * part
    k, bar = more[:, 0].astype(int), more[:, 1].astype(int)
    paid, lift = more[:, 2] * more[:, 3], d[k] * (end[k] / (_opens(c) if c.settings.fill == "next_open" else index)[bar] - 1)
    add = paid * (d[k] * (out[k] / more[:, 3] - 1) - lift)
    into_adds, beta_adds = np.bincount(k, add, len(t)), np.bincount(k, paid * lift, len(t))
    return {"market": base * market + beta_adds, "name": base * (gross - market - into - leave), "entry": base * into, "exit": base * leave, "size": held * (w - usual * part) * gross,
            "gross": held * w * gross + into_adds + beta_adds, "add": into_adds, "adds": add, "add_bar": bar, "went_on": went_on}


WORDS = {"name": "The names it chose", "entry": "The day it bought", "size": "How much it put in", "add": "Buying more", "trim": "Selling a part", "exit": "The day it sold", "market": "Being in the market", "costs": "Costs"}
NEUTRAL = {"name": "the run's names in equal parts, over the same days", "entry": f"waiting: the average close of the {NEAR} days from then, less the market", "size": "the same share of the account in every trade", "add": "the run's names in equal parts, from that day", "trim": f"waiting: the average close of the {NEAR} days from then, less the market", "exit": f"waiting: the average close of the {NEAR} days from then, less the market", "market": "cash", "costs": "no costs"}


def decisions(c: Case, o: dict, _result) -> Answer:
    """What each kind of decision added in money, each against a neutral choice."""
    t = c.closed
    if len(t) < 10:
        raise Refusal("Fewer than 10 closed trades.", ["test more names or a longer period"])
    p = split_trades(c)
    part = p["went_on"]
    each = {"name": p["name"], "entry": p["entry"], "size": p["size"], "exit": np.where(part, 0.0, p["exit"]), "market": p["market"]}
    if part.any():
        each["trim"] = np.where(part, p["exit"], 0.0)
    if len(p["adds"]):
        each["add"] = p["adds"]
    costs = float(t[:, E.T_PNL].sum() - p["gross"].sum())
    rows = []
    for i, (k, x) in enumerate(each.items()):
        on = part if k == "trim" else ~part if k == "exit" else np.ones(len(x), bool)
        v, bars = x[on], p["add_bar"] if k == "add" else t[on, E.T_ENTRY_BAR]
        won, lost = v[v > 0], v[v < 0]
        rows.append({"decision": WORDS[k], "against": NEUTRAL[k], "added": float(v.sum()), "right": float((v > 0).mean()), "payoff": float(won.mean() / -lost.mean()) if len(won) and len(lost) else None, "made": len(v), "p": by_luck(c, v, bars, 80 + i), "own": k != "market"})
    rows.sort(key=lambda r: (not r["own"], -r["added"]))
    rows.append({"decision": WORDS["costs"], "against": NEUTRAL["costs"], "added": costs, "right": None, "payoff": None, "made": len(t), "p": None, "own": False})
    return Answer(tables={"decision_skill": rows}, detail={"decisions": {"profit": float(t[:, E.T_PNL].sum()), "real": [r["decision"] for r in rows if r["own"] and r["p"] < 0.05 and r["added"] > 0], "hurt": [r["decision"] for r in rows if r["own"] and r["p"] < 0.05 and r["added"] < 0]}})


# --- after the exit --------------------------------------------------------------------------------------------------


def after_exit(c: Case, o: dict, _result) -> Answer:
    """What the price did once each trade was over, in the trade's own direction. Rising lines mean it was sold too early."""
    span, t, close, index = int(o["days"]), c.closed, _filled(c), _index(c)
    sym, _, _ = _spans(c, t)
    x, d, T = t[:, E.T_EXIT_BAR].astype(int), t[:, E.T_DIR], len(close)
    at = x[:, None] + np.arange(span + 1)
    seen = np.where(at < T, at, T - 1)
    ran = d[:, None] * (close[seen, sym[:, None]] / t[:, E.T_EXIT_PX][:, None] - 1)
    if o["against"] == "market":
        ran = ran - d[:, None] * (index[seen] / _market_at(c, t)[1][:, None] - 1)
    gone = t[:, E.T_REASON] == E.R_DELISTED
    ran[(at >= T) | gone[:, None]] = np.nan
    ran[:, 0] = np.where(gone, np.nan, 0.0)
    if np.isfinite(ran[:, min(5, span)]).sum() < 5:
        raise Refusal("Fewer than 5 trades have days after them.", ["test a longer period"])
    kinds = {"Every exit": np.ones(len(t), bool)} | {E.REASONS[int(r)].capitalize(): t[:, E.T_REASON] == r for r in np.unique(t[:, E.T_REASON]) if (t[:, E.T_REASON] == r).sum() >= 5 and r != E.R_DELISTED}
    if len(kinds) == 2:
        kinds.pop(list(kinds)[1])
    rows, lines, marks = [], [], [k for k in (5, 10, 20, 60, 120) if k <= span]
    with np.errstate(invalid="ignore"):
        for name, on in kinds.items():
            row = {"exit": name, "trades": int(on.sum())}
            for k in marks:
                v = ran[on, k][np.isfinite(ran[on, k])]
                row[f"after_{k}"] = float(v.mean()) if len(v) >= 5 else None
            last = ran[on, marks[-1]] if marks else ran[on, span]
            ok = np.isfinite(last)
            row["p"] = by_luck(c, last[ok], x[on][ok], 90) if ok.sum() >= 5 else None
            rows.append(row)
            for k in range(span + 1):
                v = ran[on, k][np.isfinite(ran[on, k])]
                if len(v) >= 5:
                    lines.append({"exit": name, "day": k, "move": float(v.mean())})
    return Answer(tables={"after_exit": rows}, charts={"after_lines": lines}, detail={"after": {"last": marks[-1] if marks else span, "all": rows[0], "against": o["against"]}})


# --- the life of a trade ---------------------------------------------------------------------------------------------


def life(c: Case, o: dict, _result) -> Answer:
    """The average trade's gain over the run's other names, from its first day to its last, and the profit if every trade had ended on the best day of the trades finished before it."""
    t, close, index, steps = c.closed, _filled(c), _index(c), 20
    sym, a, b = _spans(c, t)
    start = _market_at(c, t)[0]
    d, entry = t[:, E.T_DIR], t[:, E.T_ENTRY_PX]
    ahead = lambda k, bars: d[k] * ((close[bars, sym[k]] / entry[k] - 1) - (index[bars] / start[k] - 1))
    long_enough = np.flatnonzero(b - a >= 3)
    if len(long_enough) < 10:
        raise Refusal("Fewer than 10 trades last three days or more.", ["the life of a trade cannot be cut into parts"])
    paths = np.stack([np.interp(np.linspace(0, b[k] - a[k], steps + 1), np.arange(b[k] - a[k] + 1), np.r_[0.0, ahead(k, np.arange(a[k] + 1, b[k] + 1))]) for k in long_enough])
    se = paths.std(axis=0, ddof=1) / np.sqrt(len(paths))
    curve = paths.mean(axis=0)
    lines = [{"part": i / steps, "ahead": float(curve[i]), "low": float(curve[i] - 1.64 * se[i]), "high": float(curve[i] + 1.64 * se[i])} for i in range(steps + 1)]
    # ended at the peak found on trades already over
    most = int(np.quantile(b - a, 0.95)) + 1
    by_day = np.full((len(t), most + 1), np.nan)
    for k in range(len(t)):
        m = min(b[k] - a[k], most)
        by_day[k, 0], by_day[k, 1:m + 1] = 0.0, ahead(k, np.arange(a[k] + 1, a[k] + m + 1))
        by_day[k, m + 1:] = by_day[k, m]
    year, pnl, rows = c.dates[t[:, E.T_ENTRY_BAR].astype(int)].year.to_numpy(), t[:, E.T_PNL], []
    cut = pnl.copy()
    for y in np.unique(year):
        now, before = year == y, c.dates[t[:, E.T_EXIT_BAR].astype(int)].year.to_numpy() < y
        if before.sum() < 20:
            continue
        best = int(np.argmax(by_day[before].mean(axis=0)))
        if best == 0:
            best = 1
        early = now & (b - a > best)
        k = np.flatnonzero(early)
        cut[k] = t[k, E.T_SHARES] * d[k] * (close[a[k] + best, sym[k]] - entry[k]) - t[k, E.T_COSTS]
        rows.append({"year": int(y), "best_day": best, "ended_early": len(k), "pnl": float(pnl[now].sum()), "at_peak": float(cut[now].sum())})
    peak = int(np.argmax(curve))
    known = sum(r["pnl"] for r in rows)
    return Answer(tables={"life_years": rows}, charts={"trade_life": lines}, detail={"life": {"peak": peak / steps, "top": float(curve[peak]), "end": float(curve[-1]), "was": known, "at_peak": sum(r["at_peak"] for r in rows), "trades": len(long_enough)}})


# --- the size of the bets --------------------------------------------------------------------------------------------


def bets(c: Case, o: dict, _result) -> Answer:
    """Trades from the smallest to the largest at entry, and what the same trades make when every one is the same size."""
    t = c.closed
    held, w = _weights(c, t)
    n = int(o["groups"])
    if len(t) < 4 * n:
        raise Refusal(f"Fewer than {4 * n} closed trades.", ["ask for fewer groups"])
    order = np.argsort(w, kind="stable")
    ret, rows = t[:, E.T_RET], []
    for i, k in enumerate(np.array_split(order, n)):
        rows.append({"group": i + 1, "from": float(w[k].min()), "to": float(w[k].max()), **_group(ret[k], t[k, E.T_PNL])})
    even = float((held * w.mean() * ret).sum())
    real = float((held * w * ret).sum())
    v = held * (w - w.mean()) * ret
    return Answer(tables={"bet_sizes": rows}, detail={"bets": {"even": even, "real": real, "added": real - even, "p": by_luck(c, v, t[:, E.T_ENTRY_BAR], 91), "same": bool(np.quantile(w, 0.95) < 1.1 * np.quantile(w, 0.05)), "average": float(w.mean())}})


# --- what is lost on the way ------------------------------------------------------------------------------------------


def capture(c: Case, o: dict, _result) -> Answer:
    """One average trade followed from the signal to the bank: every signal, those that found room, with the run's own exits, and after costs."""
    if c.sig is None:
        raise Refusal("A Python strategy sends orders, not signals, so there is nothing to follow.", ["rules and formulas show it"])
    t, close = c.closed, _filled(c)
    hold = max(1, int(np.median(t[:, E.T_EXIT_BAR] - t[:, E.T_ENTRY_BAR]))) if not int(o["days"]) else int(o["days"])
    late = c.settings.fill != "same_close"
    price = {"next_open": c.panel.open, "same_close": close, "next_close": close}.get(c.settings.fill, (c.panel.open + c.panel.high + c.panel.low + c.panel.close) / 4)
    index, begin = _index(c), _opens(c) if c.settings.fill == "next_open" else _index(c)
    last = lambda bar: np.minimum(bar + late + hold - 1 + (not late), len(close) - 1)
    beyond = lambda bar: index[last(bar)] / begin[bar + late] - 1 if o["against"] == "market" else 0.0

    def worth(bar, sym, d):
        got = d * (close[last(bar), sym] / price[bar + late, sym] - 1)
        return got - d * beyond(bar)

    bar, sym = np.nonzero((c.sig.entries != 0) & np.isfinite(c.panel.close))
    ok = bar + late + hold < len(close)
    bar, sym = bar[ok], sym[ok]
    every = worth(bar, sym, c.sig.entries[bar, sym].astype(float))
    s, n = t[:, E.T_SIGNAL_BAR].astype(int), t[:, E.T_SYM].astype(int)
    fits = s + late + hold < len(close)
    taken = worth(s[fits], n[fits], t[fits, E.T_DIR])
    span_market = 0.0
    if o["against"] == "market":
        a, b = _market_at(c, t)
        span_market = t[:, E.T_DIR] * (b / a - 1)
    slip = t[:, E.T_SLIP] / (t[:, E.T_SHARES] * t[:, E.T_ENTRY_PX])
    ours = t[:, E.T_DIR] * (t[:, E.T_EXIT_PX] / t[:, E.T_ENTRY_PX] - 1) + slip - span_market
    net = t[:, E.T_RET] - span_market
    every, taken = every[np.isfinite(every)], taken[np.isfinite(taken)]
    if not len(every) or not len(taken):
        raise Refusal("No signal has enough days after it.", ["hold for fewer days"])
    rows = [{"step": name, "average": float(np.mean(v)), "count": len(v), "won": float((v > 0).mean())} for name, v in ((f"Every signal, held {hold} days", every), ("Those that found room", taken), ("With the run's own exits", ours), ("After costs", net))]
    for i, r in enumerate(rows):
        r["change"] = r["average"] - rows[i - 1]["average"] if i else None
    worst = min(rows[1:], key=lambda r: r["change"])
    return Answer(tables={"capture": rows}, detail={"capture": {"kept": rows[-1]["average"] / rows[0]["average"] if rows[0]["average"] > 1e-4 else None, "first": rows[0]["average"], "last": rows[-1]["average"], "worst": worst["step"], "worst_change": worst["change"], "days": hold}})


# --- the side --------------------------------------------------------------------------------------------------------


def sides(c: Case, o: dict, _result) -> Answer:
    """The same trades with long and short dealt between them at random, as often as the run took each."""
    t = c.closed
    d = t[:, E.T_DIR]
    if min((d > 0).sum(), (d < 0).sum()) < 5:
        raise Refusal("The strategy takes one side only.", ["this asks what choosing between long and short adds"])
    move = t[:, E.T_SHARES] * (t[:, E.T_EXIT_PX] - t[:, E.T_ENTRY_PX])
    rest = t[:, E.T_PNL] - d * move
    rng, runs = c.rng(92), int(o["runs"])
    dealt = d[np.argsort(rng.random((runs, len(d))), axis=1)]
    got, real = (dealt * move).sum(axis=1) + rest.sum(), float(t[:, E.T_PNL].sum())
    return Answer(tables={"random_sides": [{"run": i + 1, "pnl": float(v)} for i, v in enumerate(got)]}, detail={"sides": {"real": real, "middle": float(np.median(got)), "adds": real - float(np.median(got)), "beats": float((got < real).mean()), "p": float((1 + (got >= real).sum()) / (runs + 1))}})


# --- two values at once -----------------------------------------------------------------------------------------------


def two_values(c: Case, o: dict, _result) -> Answer:
    """Trades sorted by two values read on their signal day."""
    x, y = at_entry(c, o["across"]), at_entry(c, o["down"])
    ok, n = np.isfinite(x) & np.isfinite(y), int(o["groups"])
    if ok.sum() < 3 * n * n:
        raise Refusal(f"{int(ok.sum())} trades have both values; {n} by {n} groups need {3 * n * n}.", ["ask for fewer groups", "test more names"])
    t, x, y = c.closed[ok], x[ok], y[ok]

    def place(v):
        edges = np.unique(np.quantile(v, np.linspace(0, 1, n + 1)))
        return edges, np.clip(np.searchsorted(edges, v, side="right") - 1, 0, max(len(edges) - 2, 0))

    (ex, px), (ey, py) = place(x), place(y)
    rows = []
    for i in range(max(len(ey) - 1, 1)):
        for j in range(max(len(ex) - 1, 1)):
            on = (py == i) & (px == j)
            if on.any():
                rows.append({"down_from": float(ey[i]), "down_to": float(ey[min(i + 1, len(ey) - 1)]), "across_from": float(ex[j]), "across_to": float(ex[min(j + 1, len(ex) - 1)]), **_group(t[on, E.T_RET], t[on, E.T_PNL])})
    solid = [r for r in rows if r["trades"] >= 5]
    return Answer(tables={"two_values": rows}, detail={"two": {"across": o["across"], "down": o["down"], "best": max(solid, key=lambda r: r["average_trade"]) if solid else None}})


# --- one condition before there is a strategy ---------------------------------------------------------------------------


def claim(c: Case, o: dict, _result) -> Answer:
    """What followed every day a condition held, against the same names on all their other days. No exits, sizes or costs: only whether the condition says anything."""
    text = str(o["formula"]).strip()
    own = not text
    text = text or c.spec.entry_long.strip() or c.spec.entry_short.strip()
    if not text:
        raise Refusal("Write a condition.", ["for example rsi(close, 2) < 10"])
    raw = np.asarray(formula.evaluate(text, c.prep.sig_bars, c.dates, c.spec.values()))
    on = (raw if raw.dtype == bool else np.nan_to_num(raw) > 0) & np.isfinite(c.panel.close)
    if o["once"]:
        on[1:] &= ~on[:-1]
    span, close, d = int(o["days"]), _filled(c), -1.0 if o["side"] == "short" else 1.0
    T = len(close)
    bar, sym = np.nonzero(on)
    ok = (bar + 1 + span < T) & np.isfinite(c.panel.open[np.minimum(bar + 1, T - 1), sym])
    bar, sym = bar[ok], sym[ok]
    if len(bar) < 20:
        raise Refusal(f"The condition held on {len(bar)} days that can be followed.", ["20 are needed", "loosen it or follow fewer days"])
    if len(bar) > 60_000:
        keep = np.sort(c.rng(93).choice(len(bar), 60_000, replace=False))
        bar, sym = bar[keep], sym[keep]
    index = _index(c)
    at = bar[:, None] + 1 + np.arange(-10, span + 1)
    ok = at[:, 0] >= 0
    bar, sym, at = bar[ok], sym[ok], at[ok]
    base = c.panel.open[bar + 1, sym]
    path = d * ((close[at, sym[:, None]] / base[:, None] - 1) - (index[at] / _opens(c)[bar + 1][:, None] - 1))
    path = np.nan_to_num(path)
    # days near each other share their luck: whole months of events are redrawn together
    month = c.dates[bar].to_period("M")
    codes, _ = pd.factorize(month)
    m = codes.max() + 1
    total, count = np.zeros((m, path.shape[1])), np.bincount(codes, minlength=m)
    np.add.at(total, codes, path)
    pick = c.rng(94).integers(0, m, (1000, m))
    draws = total[pick].sum(1) / count[pick].sum(1)[:, None]
    mean, lo, hi = path.mean(0), np.quantile(draws, 0.025, axis=0), np.quantile(draws, 0.975, axis=0)
    lines = [{"day": int(k), "ahead": float(mean[i]), "low": float(lo[i]), "high": float(hi[i])} for i, k in enumerate(range(-10, span + 1))]
    end = path[:, -1]
    p = float(min(1.0, max(2 * min((draws[:, -1] <= 0).mean(), (draws[:, -1] >= 0).mean()), 0.001)))
    top = int(np.argmax(mean[10:]))
    events = [{"symbol": c.panel.symbols[n], "date": str(c.dates[t].date()), "ahead": float(v)} for t, n, v in zip(bar, sym, end, strict=True)]
    out = Answer(tables={"claim_events": sorted(events, key=lambda r: r["date"], reverse=True)[:5000]}, charts={"claim_path": lines},
                 detail={"claim": {"formula": text, "own": own, "events": len(bar), "ahead": float(end.mean()), "low": float(lo[-1]), "high": float(hi[-1]), "hit": float((end > 0).mean()), "p": p, "peak": top, "days": span}})
    if not own:  # a new idea tried on this data is a try, as a run is
        monthly = pd.Series(end, index=c.dates[bar]).groupby(pd.Grouper(freq="ME")).mean().reindex(pd.date_range(c.dates[0], c.dates[-1], freq="ME")).fillna(0.0).to_numpy()
        out.detail["_try"] = {"rule": f"{text}|{o['side']}|{span}", "sharpe": edge.sharpe(monthly) * np.sqrt(12 / 252), "returns": monthly.tolist()}
    return out


_AGAINST = Opt("against", "Measured", "market", kind="choice", choices=(("market", "Against the run's names"), ("plain", "On its own")))
ASKS = {
    "decisions": ((), decisions),
    "after_exit": ((Opt("days", "Days after", 60, 5, 250, 5), _AGAINST), after_exit),
    "life": ((), life),
    "bets": ((Opt("groups", "Groups", 5, 2, 10),), bets),
    "capture": ((Opt("days", "Held for, 0 is the usual", 0, 0, 250), _AGAINST), capture),
    "sides": ((Opt("runs", "Deals", 1000, 200, 5000, 100),), sides),
    "two_values": ((Opt("across", "Across", "rsi(close, 14)", kind="text"), Opt("down", "Down", "std(returns, 20)", kind="text"), Opt("groups", "Groups each way", 3, 2, 6)), two_values),
    "claim": ((Opt("formula", "Condition", "", kind="text"), Opt("side", "Side", "long", kind="choice", choices=(("long", "Long"), ("short", "Short"))), Opt("days", "Days followed", 20, 2, 120), Opt("once", "First day only", True, kind="switch")), claim),
}
