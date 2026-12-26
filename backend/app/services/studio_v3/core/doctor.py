"""Faults of a finished run: what went wrong, on which bar, how often, and what to change. Each is found in the run's own trades and orders; none is a view on the idea."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import engine as E

STOPS = (E.R_STOP, E.R_TRAIL, E.R_BREAKEVEN)


def faults(spec, settings, prep, r: E.Result, closed: np.ndarray, sig=None, seconds: float = 0.0) -> list[dict]:
    p, dates, out = prep.panel, prep.panel.dates, []
    n, cap, day = len(dates), settings.capital, lambda t: str(dates[int(t)].date())

    def add(level: str, warning: str, detail: str, fix: str = "", at=None, sym=None, count: int | None = None) -> None:
        out.append({"level": level, "warning": warning, "detail": detail, "fix": fix, "date": None if at is None else day(at), "symbol": None if sym is None else p.symbols[int(sym)], "count": count})

    trades = r.trades
    if not len(trades):
        return out
    entry, leave, sym, pnl, why = closed[:, E.T_ENTRY_BAR].astype(int), closed[:, E.T_EXIT_BAR].astype(int), closed[:, E.T_SYM].astype(int), closed[:, E.T_PNL], closed[:, E.T_REASON].astype(int)
    held, code, x = leave - entry, bool(spec.code.strip()), spec.exits

    # Orders ------------------------------------------------------------------------------------------------------
    if r.orders:
        state = pd.DataFrame(r.orders)
        no = state[state["state"] == "rejected"]
        for note, rows in no.groupby(no["note"].fillna("").replace("", "refused")):
            first = rows.iloc[0]
            fix = {"no buying power": "Size each order from the cash that is left, or hold fewer names.", "no free position slot": "Rank the signals so the best get the places, or allow more positions."}.get(note, "Check the order against the account before sending it.")
            add("low" if "slot" in note or "cool-down" in note else "high" if len(rows) > 0.1 * max(1, (state["state"] == "filled").sum()) else "medium", f"{len(rows):,} orders refused: {note}", f"First on {day(first['bar'])}.", fix, first["bar"], first["sym"], len(rows))
        # an order that rests on after the position it guarded is gone can open a trade nobody asked for
        fate = {(o["sym"], o["signal_bar"]): (o["state"], o["bar"]) for o in r.orders if o["state"] in ("filled", "partial", "cancelled")}
        later: dict[int, list[int]] = {}  # a new order for a name takes the place of the one resting there
        for o in r.orders:
            if o["state"] == "submitted":
                later.setdefault(o["sym"], []).append(o["bar"])
        opened: dict[int, list] = {}
        for t in trades:
            opened.setdefault(int(t[E.T_SYM]), []).append((int(t[E.T_ENTRY_BAR]), int(t[E.T_EXIT_BAR]) if t[E.T_REASON] != E.R_OPEN else n, t[E.T_DIR]))
        loose = []
        for o in r.orders:
            if o["state"] != "submitted" or o["note"] not in ("stop", "limit", "trailing stop") or not o["quantity"]:
                continue
            guards = next((b for a, b, d in opened.get(o["sym"], ()) if a <= o["bar"] < b and d * (1 if o["side"] == "buy" else -1) < 0), None)
            if guards is None or guards >= n - 1 or any(o["bar"] < b <= guards for b in later[o["sym"]]):
                continue
            end = fate.get((o["sym"], o["bar"]))
            if end is None or end[1] > guards:
                loose.append((o, bool(end and end[0] != "cancelled")))
        if loose:
            filled = sum(f for _, f in loose)
            o = next((o for o, f in loose if f), loose[0][0])
            add("high" if filled else "medium", f"{len(loose):,} stops or limits left working after the position closed", f"{f'{filled:,} of them opened a trade the rules never asked for' if filled else 'None has filled yet, but each could open a trade the rules never asked for'}. First on {day(o['bar'])}.",
                "Cancel what is resting for a name when its position closes.", o["bar"], o["sym"], len(loose))
        same = state[state["state"] == "submitted"].groupby(["bar", "sym"]).size()
        if len(same) and (same > 3).any():
            at = same[same > 3].index[0]
            add("medium", f"{int((same > 3).sum()):,} bars sent more than three orders for one name", f"First on {day(at[0])}.", "Keep the order and change it instead of sending another.", at[0], at[1], int((same > 3).sum()))
    if sig is not None and sig.entries is not None:
        free = np.ones(sig.entries.shape, bool)
        for t in trades:
            free[int(t[E.T_SIGNAL_BAR]) + 1 : int(t[E.T_EXIT_BAR]) + 1, int(t[E.T_SYM])] = False
        asked = int(np.count_nonzero((sig.entries != 0) & free))
        missed = asked - len(trades)
        if missed > 20 and missed > 0.5 * asked:
            add("low", f"{missed / asked:.0%} of entry signals found no place", f"{asked:,} signals in names not already held, {len(trades):,} trades.", "Rank the signals so the best get the places, or allow more positions.", count=missed)

    # Time ----------------------------------------------------------------------------------------------------------
    busy = r.positions > 0
    first = int(np.argmax(busy)) if busy.any() else 0
    if first > max(252, 0.1 * n):
        add("medium", f"No trade in the first {first / 252:.1f} years", f"The first position opens on {day(first)}, so those years add nothing to the test.", "Start later, or check which look-back is still filling.", first)
    edges = np.flatnonzero(np.diff(np.r_[1, busy[first:].astype(np.int8), 1]))
    gaps = edges.reshape(-1, 2) if len(edges) % 2 == 0 and len(edges) else np.zeros((0, 2), int)
    if len(gaps):
        a, b = gaps[np.argmax(gaps[:, 1] - gaps[:, 0])] + first
        if b - a > 126 and b - a > 5 * max(1, float(np.median(held)) if len(held) else 1):
            tail = b >= n - 1
            add("medium" if tail else "low", f"{'No position since' if tail else 'No position for'} {day(a) if tail else f'{(b - a) / 21:.0f} months'}", f"{day(a)} to {day(min(b, n - 1))}.", "See whether the rule stopped firing or its names stopped trading." if tail else "Check the market filter over those months.", a)
    if first < n and float(np.mean(r.gross_exposure[first:])) < 0.2:
        add("low", f"{float(np.mean(r.gross_exposure[first:])):.0%} of the account is at work on average", "Return and drawdown are both those of a small position.", "Compare with others at the same volatility, or size up.")
    if seconds > 20:
        add("low", f"The run took {seconds:.0f} s", "Most of that is the strategy's own code." if code else "", "Open Build and run with the profiler to see the slow line." if code else "Fewer names or a shorter period run faster.")

    if not len(closed):
        return out
    # Exits ---------------------------------------------------------------------------------------------------------
    if not code:
        for name, on, reasons in (("stop", x.stop or x.stop_atr, (E.R_STOP,)), ("target", x.target, (E.R_TARGET,)), ("trailing stop", x.trail, (E.R_TRAIL,)), ("time limit", x.time_stop, (E.R_TIME,))):
            hits = int(np.isin(why, reasons).sum()) if on else -1
            if on and hits == 0 and len(closed) >= 20:
                add("low", f"The {name} never closed a trade", f"{len(closed):,} trades ended some other way first.", f"Take the {name} out or bring it closer.", count=0)
            elif on and hits > 0.9 * len(closed) and len(closed) >= 20 and (spec.exit_long or spec.exit_short):
                add("medium", f"The {name} closed {hits / len(closed):.0%} of trades", "The exit rule hardly ever had its turn.", f"Move the {name} further away, or drop the exit rule.", count=hits)
    quick = held <= 1
    if len(closed) >= 20 and quick.mean() > 0.5 and x.time_stop != 1:
        i = int(np.argmax(quick))
        add("medium", f"{quick.mean():.0%} of trades end within a day", "Daily bars cannot show what happened inside the day, so their fills are a guess.", "Hold for longer, or test on smaller bars.", entry[i], sym[i], int(quick.sum()))
    stopped = np.isin(why, STOPS)
    with np.errstate(invalid="ignore", divide="ignore"):
        beyond = closed[:, E.T_DIR] * (closed[:, E.T_STOP] - closed[:, E.T_EXIT_PX]) / closed[:, E.T_ENTRY_PX]
    far = stopped & np.isfinite(beyond) & (beyond > 0.02)
    if far.sum() >= 3:
        i = int(np.argmax(np.where(far, beyond, 0)))
        add("medium", f"{int(far.sum()):,} stops filled over 2% past their level", f"The worst missed by {beyond[i]:.0%}. The price opened beyond it, and a stop cannot help with that.", "Hold less of each name; a tighter stop does not limit this loss.", leave[i], sym[i], int(far.sum()))
    order = np.lexsort((entry, sym))
    s, e, q = sym[order], entry[order], leave[order]
    again = (s[1:] == s[:-1]) & (e[1:] - q[:-1] <= 2) & stopped[order][:-1] & (closed[order][1:, E.T_DIR] == closed[order][:-1, E.T_DIR])
    if again.sum() >= max(5, 0.1 * len(closed)):
        i = int(np.argmax(again))
        add("medium", f"{int(again.sum()):,} trades went back in within two days of being stopped out", "The entry rule was still true, so the stop only added costs.", "Ask for a fresh signal after a stop, or wait some bars.", e[i + 1], s[i], int(again.sum()))

    # Where the money came from ---------------------------------------------------------------------------------------
    total = float(r.equity[-1] - cap)
    left = trades[trades[:, E.T_REASON] == E.R_OPEN]
    if total > 0 and len(left) and left[:, E.T_PNL].sum() > 0.3 * total:
        i = int(np.argmax(left[:, E.T_PNL]))
        add("high", f"{left[:, E.T_PNL].sum() / total:.0%} of the profit is in trades still open", f"The largest is {p.symbols[int(left[i, E.T_SYM])]}, held since {day(left[i, E.T_ENTRY_BAR])}.", "Judge the closed trades alone, or end the test after they close.", left[i, E.T_ENTRY_BAR], left[i, E.T_SYM], len(left))
    if len(closed) >= 20 and pnl.sum() > 0 and len(np.unique(sym)) > 3:
        by = np.bincount(sym, weights=pnl, minlength=len(p.symbols))
        k = int(np.argmax(by))
        if by[k] > 0.4 * pnl.sum():
            add("high", f"{p.symbols[k]} made {by[k] / pnl.sum():.0%} of the profit", f"{int((sym == k).sum())} of {len(closed):,} trades.", "Run it again without that name.", entry[int(np.argmax(sym == k))], k, int((sym == k).sum()))
    for d, name, other in ((1, "Long", "short"), (-1, "Short", "long")):
        mine = closed[:, E.T_DIR] == d
        if 20 <= mine.sum() < len(closed) and pnl[mine].sum() < -0.1 * abs(pnl[~mine].sum()):
            add("medium", f"{name} trades lost money", f"{int(mine.sum()):,} trades took {-pnl[mine].sum() / cap:.0%} of the starting capital.", f"Test the {other} side alone.", count=int(mine.sum()))
    with np.errstate(invalid="ignore", divide="ignore"):
        jump = np.abs(p.close[1:] / p.close[:-1] - 1)
    wild = [(float(np.nanmax(jump[a:b, k])), a + int(np.nanargmax(jump[a:b, k])) + 1, k, v) for a, b, k, v in zip(entry, leave, sym, pnl, strict=True) if b > a and np.isfinite(jump[a:b, k]).any()]
    odd = [w for w in wild if w[0] > 0.6]
    if odd:
        big = max(odd, key=lambda w: abs(w[3]))
        add("high" if pnl.sum() > 0 and sum(max(0, w[3]) for w in odd) > 0.1 * pnl.sum() else "medium", f"{len(odd)} trades held a day that moved over 60%", f"{p.symbols[big[2]]} moved {big[0]:.0%} on {day(big[1])}. That is a real shock or a bad price.", "Look at that day before believing the trade.", big[1], big[2], len(odd))
    days, crowd = np.unique(entry, return_counts=True)
    if len(closed) >= 50 and len(days) > 10:
        top = np.sort(crowd)[::-1][: max(1, len(days) // 20)].sum() / len(closed)
        if top > 0.5:
            i = int(np.argmax(crowd))
            add("medium", f"{top:.0%} of trades opened on one entry day in twenty", f"Trades opened together win and lose together, so {len(closed):,} trades are worth far fewer. The most, {crowd[i]}, opened on {day(days[i])}.", "Count days, not trades, when judging the sample.", days[i], count=int(crowd[i]))
    size = np.abs(trades[:, E.T_SHARES] * trades[:, E.T_ENTRY_PX]) / np.maximum(r.equity[np.maximum(trades[:, E.T_ENTRY_BAR].astype(int) - 1, 0)], 1e-9)
    if size.max() > 0.5 and len(p.symbols) > 1 and spec.sizing.max_positions != 1:
        i = int(np.argmax(size))
        add("medium", f"One position was {size[i]:.0%} of the account", f"{p.symbols[int(trades[i, E.T_SYM])]} on {day(trades[i, E.T_ENTRY_BAR])}; {int((size > 0.5).sum()):,} trades were over half.", "Cap each name under Risk.", trades[i, E.T_ENTRY_BAR], trades[i, E.T_SYM], int((size > 0.5).sum()))

    # The account and the rule ------------------------------------------------------------------------------------------
    if r.equity.min() < 0.5 * cap:
        at = int(np.argmax(r.equity < 0.5 * cap))
        add("high", "The account lost half its starting capital", f"First on {day(at)}. Few would have kept going.", "Lower the size or add a drawdown limit under Risk.", at)
    if r.risk_events:
        at = r.risk_events[0]["bar"]
        add("medium", f"A risk limit stopped trading {len(r.risk_events):,} time{'s' if len(r.risk_events) > 1 else ''}", f"First on {day(at)}.", "Read the results with the limit off as well.", at, count=len(r.risk_events))
    text = " ".join([*(getattr(spec, k) for k in ("entry_long", "entry_short", "exit_long", "exit_short", "score", "market_filter", "scale_in")), spec.code, *spec.files.values()])
    idle = [k for k in spec.params if not re.search(rf"\b{re.escape(k)}\b", text)]
    if idle:
        add("medium", f"{', '.join(idle)} {'is' if len(idle) == 1 else 'are'} never used", "Changing it changes nothing, and a sweep over it wastes tries.", "Take it out or use it in a rule.", count=len(idle))
    return out
