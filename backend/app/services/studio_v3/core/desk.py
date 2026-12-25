"""What is only seen across runs: whether a change was real, what the next try must reach, which kinds of rule have helped, what moved when the prices changed, and the broker's fills beside the test.
Also the investor's questions answered from a run, and its files for other tools."""

from __future__ import annotations

import io
import json
import math
import re
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from app.services.research_v2.core.ledger_math import deflated_sharpe_hurdle

from . import against, backtest, bring, data, store
from . import validate as V
from .backtest import Refusal
from .spec import Settings, Strategy

SURE = 0.95


# --- the bar for the next try ------------------------------------------------------------------------------------------


def bar(tries: float, spread: float, years: float) -> float:
    """The Sharpe at which the deflated Sharpe reaches 95% with this many independent tries, for ordinary daily returns. The best of the tries by luck, and room for the record's own error."""
    luck = deflated_sharpe_hurdle(max(round(tries), 1), spread) or 0.0
    n, per = max(years, 0.25) * 252 - 1, math.sqrt(252)
    lo, hi = luck, luck + 12.0
    for _ in range(50):
        mid = (lo + hi) / 2
        sr = mid / per
        sure = norm.cdf((sr - luck / per) * math.sqrt(n) / math.sqrt(1 + sr * sr / 2))
        lo, hi = (mid, hi) if sure < SURE else (lo, mid)
    return hi


def next_try(sid: str, years: float) -> dict:
    """What the next run of this strategy must reach to count, given every try already made on it."""
    led = store.ledger(sid)
    known = [t["sharpe"] for t in led["trials"] if t["sharpe"] is not None and math.isfinite(t["sharpe"])]
    spread = float(np.var(known)) if len(known) > 1 else 1.0 / max(years, 0.5)
    eff = float(led["effective"])
    curve = [{"tries": k, "needs": bar(k * max(eff, 1) / max(led["raw"], 1), spread, years)} for k in sorted({1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, led["raw"] + 1})]
    return {"tries": led["raw"], "effective": eff, "needs": bar(eff + 1, spread, years), "years": years, "curve": curve, "best": max(known, default=None)}


# --- was the change real -------------------------------------------------------------------------------------------------


def baseline(sid: str, job: str | None = None) -> str | None:
    kept = store.kv_get("baselines", {}) or {}
    if job is not None:
        kept = {**{k: v for k, v in kept.items() if k != sid}, **({sid: job} if job else {})}
        store.kv_set("baselines", kept)
    return kept.get(sid)


def verdict(now: dict, was: dict) -> dict:
    """In words: does this run beat the one it is measured against, or is the difference what luck gives?"""
    c = against.compare(now, was)
    a, b, p = (now["meta"]["metrics"].get("sharpe"), was["meta"]["metrics"].get("sharpe"), c["better"])
    sid = (now["meta"].get("strategy") or {}).get("id")
    need = next_try(sid, now["meta"]["years"])["needs"] if sid else None
    if p is None:
        word, why = "Cannot tell", "The two runs share too few days."
    elif not c["settings"]:
        word, why = "Same run", "No setting differs."
    elif p >= SURE:
        lucky = need is not None and a is not None and a < need
        word, why = ("Probably luck", f"It beats the baseline, but a Sharpe of {need:.2f} is needed after this many tries.") if lucky else ("Holds", "Better in at least 95 of 100 redraws of the same days.")
    elif p <= 1 - SURE:
        word, why = "Worse", "Worse in at least 95 of 100 redraws of the same days."
    else:
        word, why = "Inside the noise", f"Better in {p:.0%} of redraws of the same days."
    return {"verdict": word, "why": why, "chance": p, "sharpe": a, "was": b, "changed": [f"{s['setting']}: {s['other'] or 'none'} to {s['this'] or 'none'}" for s in c["settings"] if s["setting"] not in ("Version", "Strategy")][:8]}


# --- what each kind of rule has done ----------------------------------------------------------------------------------------


@lru_cache(maxsize=1024)
def _brief(path: str, _changed: float) -> tuple | None:
    """(strategy, its parts, everything else that was set, Sharpe) of a stored run."""
    from .asks.why import without

    run = json.loads(Path(path).read_text())
    m = run.get("meta") or {}
    if run.get("feature_id") != "st01" or m.get("imported") or not m.get("spec"):
        return None
    spec = Strategy(**m["spec"])
    parts = frozenset((part, _plain(text), text) for part, text, _ in without(spec))
    return (m.get("strategy") or {}).get("id") or "draft", parts, json.dumps(m.get("settings"), sort_keys=True) + str(m.get("data_version")), m["metrics"].get("sharpe"), (m.get("strategy") or {}).get("name") or spec.name


def _plain(text: str) -> str:
    """A rule without its numbers, so a 10% and a 12% stop are one idea."""
    return re.sub(r"(?<![A-Za-z_])\d+(?:\.\d+)?", "#", text)


def memory(runs: list[Path], most: int = 400) -> dict:
    """The Sharpe a part added each time it went in or came out, from pairs of runs that differ in that part alone."""
    seen = []
    for path in sorted(runs, key=lambda q: -q.stat().st_mtime)[:most]:
        try:
            got = _brief(str(path), path.stat().st_mtime)
        except (ValueError, KeyError, OSError):
            continue
        if got and got[3] is not None:
            seen.append(got)
    unique = {(s, frozenset(t for *_, t in parts), rest): (s, parts, rest, sharpe, name) for s, parts, rest, sharpe, name in seen}
    kept, made = list(unique.values()), {}
    for i, a in enumerate(kept):
        for b in kept[i + 1:]:
            if a[0] != b[0] or a[2] != b[2]:
                continue
            for more, less in ((a, b), (b, a)):
                extra = more[1] - less[1]
                if len(extra) == 1 and not less[1] - more[1]:
                    part, idea, text = next(iter(extra))
                    made.setdefault((part, idea), []).append({"strategy": more[4], "rule": text, "adds": more[3] - less[3]})
    rows = [{"part": p, "idea": idea, "times": len(v), "helped": sum(x["adds"] > 0 for x in v), "adds": float(np.mean([x["adds"] for x in v])), "best": max(x["adds"] for x in v), "worst": min(x["adds"] for x in v), "strategies": len({x["strategy"] for x in v}), "each": v[:20]} for (p, idea), v in made.items()]
    return {"rows": sorted(rows, key=lambda r: (-r["times"], -r["adds"])), "runs": len(kept)}


# --- followed forward ------------------------------------------------------------------------------------------------------------


def followed(sid: str, settings: Settings) -> dict:
    """Every saved version on the days that came after it was saved, or after an opened hold-out began. The sealed days stay sealed."""
    versions = store.get(sid)["versions"][-20:] if len(store.get(sid)["versions"]) > 20 else store.get(sid)["versions"]
    opened = bool(V.holdout_looks(sid))
    prep = backtest.prepare(settings, include_holdout=opened or not settings.holdout)
    sealed = backtest.prepare(settings).holdout_from if opened else None
    rows, dates = [], prep.panel.dates
    for v in versions:
        saved = pd.Timestamp(v["created"], unit="s").normalize()
        start = min(saved, pd.Timestamp(sealed)) if sealed else saved
        at = int(dates.searchsorted(start, "right"))
        if len(dates) - at < 5:
            continue
        r = backtest.simulate(Strategy(**store.get(sid, v["version"])["spec"]), prep, settings)
        eq = r.equity[at - 1:]
        day = np.diff(eq) / eq[:-1]
        rows.append({"version": v["version"], "from": str(dates[at].date()), "days": len(day), "return": float(eq[-1] / eq[0] - 1), "sharpe": float(day.mean() / day.std(ddof=1) * math.sqrt(252)) if day.std() > 1e-12 else None, "before": float((r.equity[at - 1] / r.equity[0]) ** (252 / max(at - 1, 1)) - 1)})
    if not rows:
        raise Refusal("No day has come since any version was saved.", [f"the prices end on {data.data_version()[:10]}" if re.match(r"\d{4}-", data.data_version()) else "update the prices", "or open the hold-out in Validate"])
    last = rows[-1]
    others = [r["return"] for r in rows[:-1]]
    return {"rows": rows, "kept": last["version"], "beats": float(np.mean([last["return"] > x for x in others])) if others else None, "opened": opened}


# --- after a data update ------------------------------------------------------------------------------------------------------------


def moved(old: dict, fresh: dict) -> dict:
    """What a run's numbers became on today's prices, and the trades behind the move."""
    c, a, b = against.compare(fresh, old), fresh["meta"], old["meta"]
    pick = lambda m: {"return": m["total_return"], "sharpe": m["metrics"].get("sharpe"), "max_drawdown": m["metrics"].get("max_drawdown"), "trades": m["metrics"].get("trades")}
    same = a["result_hash"] == b["result_hash"]
    return {"same": same, "was": pick(b), "now": pick(a), "names": [b["universe"]["held"], a["universe"]["held"]], "delisted": [b["universe"]["delisted"], a["universe"]["delisted"]], "groups": c["groups"],
            "trades": [t for t in c["trades"] if abs(t["gap"]) > 0.005][:200], "data": [b["data_version"], a["data_version"]]}


# --- the broker's fills -----------------------------------------------------------------------------------------------------------------

FILL = {"date": ("date", "time", "date_time", "datetime", "trade_date", "filled_at", "execution_time", "tradedate"), "symbol": bring.WORDS["symbol"], "side": ("side", "action", "buy_sell", "type", "b_s", "transaction_type"),
        "shares": ("quantity", "shares", "qty", "filled_quantity", "size", "units"), "price": ("price", "fill_price", "trade_price", "t_price", "avg_price", "average_price", "tradeprice"), "costs": ("commission", "commissions", "ibcommission", "fees", "fee", "costs")}


def fills(text: str) -> pd.DataFrame:
    """A broker's export as round trips. A list of buys and sells is paired first in, first out; a list of finished trades is read as it is."""
    raw = pd.read_csv(io.StringIO(text.lstrip("\ufeff").strip()), sep=None, engine="python", dtype=str)
    raw.columns = [bring._key(c) for c in raw.columns]
    found = bring._find(list(raw.columns), FILL)
    if not {"date", "symbol", "shares", "price"} <= set(found) or any(c.startswith(("entry", "exit", "open_", "close_")) for c in raw.columns):
        kind, t = bring.read(text)
        if kind != "trades":
            raise Refusal("This file holds returns, not trades.", ["export the account's executions"])
        return t
    x = pd.DataFrame({"date": bring._dates(raw[found["date"]]), "symbol": raw[found["symbol"]].astype(str).str.upper().str.strip(), "shares": bring._numbers(raw[found["shares"]]), "price": bring._numbers(raw[found["price"]]), "costs": bring._numbers(raw[found["costs"]]).abs().fillna(0.0) if "costs" in found else 0.0})
    if "side" in found:
        sold = raw[found["side"]].astype(str).str.lower().str.match(r"\s*(s|sell|sld|sold|short)")
        x["shares"] = x["shares"].abs() * np.where(sold, -1, 1)
    x = x[x["date"].notna() & x["shares"].notna() & (x["price"] > 0) & (x["shares"] != 0)].sort_values("date", kind="stable")
    if x.empty:
        raise Refusal("No fill could be read.", ["each row needs a date, a symbol, a quantity and a price"])
    out = []
    for sym, rows in x.groupby("symbol", sort=False):
        held: list[list] = []  # [date, signed shares, price, costs a share]
        for r in rows.itertuples():
            left, each = float(r.shares), float(r.costs) / abs(r.shares)
            while left and held and held[0][1] * left < 0:
                lot = held[0]
                n = min(abs(left), abs(lot[1]))
                sign = math.copysign(1, lot[1])
                costs = n * (each + lot[3])
                out.append((sym, sign, lot[0], r.date, lot[2], float(r.price), n, sign * n * (r.price - lot[2]) - costs, costs))
                lot[1] -= sign * n
                left += sign * n
                if abs(lot[1]) < 1e-9:
                    held.pop(0)
                if abs(left) < 1e-9:
                    left = 0.0
            if left:
                held.append([r.date, left, float(r.price), each])
        out += [(sym, math.copysign(1, lot[1]), lot[0], pd.NaT, lot[2], np.nan, abs(lot[1]), np.nan, abs(lot[1]) * lot[3]) for lot in held]
    t = pd.DataFrame(out, columns=["symbol", "sign", "entry_date", "exit_date", "entry_price", "exit_price", "shares", "pnl", "costs"])
    # an order filled in pieces is one trade
    key = ["symbol", "sign", "entry_date", "exit_date"]
    t["in"], t["out"] = t["entry_price"] * t["shares"], t["exit_price"] * t["shares"]
    g = t.groupby(key, dropna=False, sort=False).agg(shares=("shares", "sum"), pnl=("pnl", lambda v: v.sum(min_count=1)), costs=("costs", "sum"), **{"in": ("in", "sum"), "out": ("out", lambda v: v.sum(min_count=1))}).reset_index()
    g["entry_price"], g["exit_price"] = g["in"] / g["shares"], g["out"] / g["shares"]
    return g.sort_values("entry_date", kind="stable").reset_index(drop=True)


def reality(run: dict, text: str) -> dict:
    """The account's own trades beside the test's over the same days: which were missed, taken late or never signalled, and what each gap cost. Prices are compared at the test's size."""
    real, test = fills(text), pd.DataFrame(run["tables"]["trades"])
    if test.empty:
        raise Refusal("The run has no trades.", [])
    for k in ("entry_date", "exit_date"):
        test[k] = pd.to_datetime(test[k])
    first, last = real["entry_date"].min(), max(real["entry_date"].max(), real["exit_date"].max())
    test = test[(test["entry_date"] >= first - pd.Timedelta(days=5)) & (test["entry_date"] <= last)].reset_index(drop=True)
    if test.empty:
        raise Refusal("The test has no trade on the days of this file.", [f"the file runs from {first.date()} to {last.date()}", f"the run from {run['meta']['period'][0]} to {run['meta']['period'][1]}"])
    free, rows, late = set(range(len(real))), [], 0
    day = lambda d: None if pd.isna(d) else str(d.date())
    for t in test.itertuples():
        sign = 1 if t.side == "long" else -1
        near = [i for i in free if real.at[i, "symbol"] == t.symbol and real.at[i, "sign"] == sign and abs((real.at[i, "entry_date"] - t.entry_date).days) <= 10 and (real.at[i, "entry_date"] <= t.exit_date)]
        base = {"symbol": t.symbol, "side": t.side, "entry_date": day(t.entry_date), "exit_date": day(t.exit_date), "pnl": float(t.pnl)}
        if not near:
            rows.append({**base, "what": "Missed", "real_entry": None, "real_exit": None, "real_pnl": None, "days_late": None, "entry_cost": None, "exit_cost": None, "size_gap": None, "gap": -float(t.pnl)})
            continue
        i = min(near, key=lambda k: abs((real.at[k, "entry_date"] - t.entry_date).days))
        free.discard(i)
        r = real.loc[i]
        ended = not pd.isna(r.exit_date)
        n = int(np.busday_count(t.entry_date.date(), r.entry_date.date()))
        into = -sign * (r.entry_price - t.entry) * t.shares
        out = sign * (r.exit_price - t.exit) * t.shares if ended else None
        gap = float(r.pnl - t.pnl) if ended else None
        rows.append({**base, "what": "Late" if n > 0 else "Early" if n < 0 else "Same day", "real_entry": day(r.entry_date), "real_exit": day(r.exit_date), "real_pnl": float(r.pnl) if ended else None, "days_late": n, "entry_cost": float(into), "exit_cost": float(out) if ended else None,
                     "size_gap": gap - float(into) - float(out) if ended else None, "gap": gap})
        late += n > 0
    for i in sorted(free):
        r = real.loc[i]
        done = not pd.isna(r.exit_date)
        rows.append({"symbol": r.symbol, "side": "long" if r.sign > 0 else "short", "entry_date": None, "exit_date": None, "pnl": None, "what": "Not in the test", "real_entry": day(r.entry_date), "real_exit": day(r.exit_date), "real_pnl": float(r.pnl) if done else None, "days_late": None, "entry_cost": None, "exit_cost": None, "size_gap": None, "gap": float(r.pnl) if done else None})
    f = pd.DataFrame(rows)
    both = f["what"].isin(["Same day", "Late", "Early"])
    add = lambda on, k: float(pd.to_numeric(f.loc[on, k]).sum())
    done = f["gap"].notna()
    steps = [{"step": "The test", "money": add(done & (f["what"] != "Not in the test"), "pnl")}, {"step": "Trades missed", "money": add(f["what"] == "Missed", "gap")}, {"step": "Buying at another price", "money": add(both & done, "entry_cost")}, {"step": "Selling at another price", "money": add(both & done, "exit_cost")},
             {"step": "Another size, and costs", "money": add(both & done, "size_gap")}, {"step": "Trades not in the test", "money": add(f["what"] == "Not in the test", "gap")}, {"step": "The account", "money": add(done & (f["what"] != "Missed"), "real_pnl")}]
    return {"rows": sorted(rows, key=lambda r: -abs(r["gap"] or 0)), "steps": steps, "counts": f["what"].value_counts().to_dict(), "late": int(late), "from": str(first.date()), "to": str(last.date()), "open": int((~done).sum())}


# --- an investor's questions -----------------------------------------------------------------------------------------------------------------


def questions(run: dict) -> list[dict]:
    """The Standards Board for Alternative Investments' questions on backtests, answered from the run where it can. The rest are left for the owner of the strategy."""
    m, spec, s = run["meta"], run["meta"]["spec"], run["meta"]["settings"]
    x, led, costs = m["metrics"], m.get("ledger") or {}, s["costs"]
    pct = lambda v, d=1: "unknown" if v is None else f"{v * 100:.{d}f}%"
    ladder = {r["multiple"]: r for r in run["charts"].get("cost_ladder") or []}
    years = sorted((y for y in run["tables"].get("years") or [] if (y.get("sessions") or 0) > 60), key=lambda y: y["return"])
    crises = sorted(run["tables"].get("crises") or [], key=lambda c: c["strategy"])
    fill = {"next_open": "the open of the day after the signal", "same_close": "the same close that gave the signal", "next_close": "the close of the day after the signal", "next_average": "the average price of the day after the signal"}[s["fill"]]
    charged = [f"{costs[k]:g} {w}" for k, w in (("commission_bps", "bps commission"), ("slippage_bps", "bps slippage"), ("spread", "of the bid-ask spread"), ("impact", "× price impact"), ("borrow_bps", "bps a year to borrow"), ("financing_bps", "bps a year on borrowed cash")) if costs.get(k)]
    uni = m["universe"]
    said = [
        ("Disclosure", "How were the results made, and is this a real account?", "From a file brought in, not simulated here." if m.get("imported") else f"Simulated on daily prices from {m['period'][0]} to {m['period'][1]}. No real account traded this way, and past results promise nothing."),
        ("Disclosure", "Are simulated and live results kept apart?", "Yes. This document holds simulated days only."),
        ("Disclosure", "Which version of the strategy is this?", f"Version {m['strategy'].get('version') or 'draft'}, run {m['run_hash']}, result {m['result_hash']}."),
        ("Process", "Was there a reason to expect this before testing it?", spec.get("hypothesis") or None),
        ("Process", "Are trades filled at the price that gave the signal?", f"Trades fill at {fill}."),
        ("Process", "What does the test charge?", ", ".join(charged).capitalize() + f". Costs came to ${m['costs']['total']:,.0f}." if charged else "Nothing. The result is before all costs."),
        ("Process", "What happens if costs are higher?", f"At twice the costs the return a year is {pct(ladder[2]['cagr'])}, at four times {pct(ladder[4]['cagr'])}, against {pct(ladder[1]['cagr'])}." if {1, 2, 4} <= set(ladder) else None),
        ("Data", "Were all available markets tested?", f"{uni['held']} names. " + (f"{uni['delisted']} of them stopped trading during the test." if uni["delisted"] else "None stopped trading during the test, so failures may be missing.")),
        ("Data", "Is the longest history used?", None),
        ("Data", "Could any data source be withdrawn?", None),
        ("Approach", "How many versions were tried?", f"{led['raw']} on record, worth about {led['effective']:g} independent tries." if led.get("raw") and not led.get("unsaved") else None),
        ("Approach", "Was any data held back?", f"Yes, everything from {m['holdout_from']} is sealed." if m.get("holdout_from") else "No."),
        ("Approach", "Does it work at a larger size?", f"Up to about ${m['capacity']:,.0f}, where one trade in ten passes 1% of its name's day." if m.get("capacity") else None),
        ("Reading it", "How much should the result be marked down?", None),
        ("Reading it", "When did it do badly?", (f"Worst year {years[0]['year']}, {pct(years[0]['return'])}. " if years else "") + (f"Worst crisis {crises[0]['period']}, {pct(crises[0]['strategy'])}. " if crises else "") + f"Worst fall {pct(x.get('max_drawdown'))}."),
        ("Reading it", "What speaks against it?", " ".join(w["warning"] + "." for w in run["tables"].get("warnings") or []) or "Nothing was flagged."),
        ("Reading it", "Is today's market like the one tested?", None),
    ]
    return [{"part": p, "question": q, "answer": a} for p, q, a in said]


# --- files for other tools --------------------------------------------------------------------------------------------------------------------


def python_files(run: dict) -> bytes:
    """returns.csv, transactions.csv and positions.csv, in the shapes quantstats and pyfolio read."""
    m = run["meta"]
    spec, settings = Strategy(**m["spec"]), Settings(**m["settings"])
    if m.get("imported"):
        prep, r, _ = bring._account(m["run"]["payload"])
    else:
        prep = backtest.prepare(settings)
        r = backtest.simulate(spec, prep, settings)
    from .asks.why import _daily_profit

    E, dates, names = backtest.engine, prep.panel.dates, prep.panel.symbols
    ret = {"strategy": np.diff(r.equity) / r.equity[:-1]}
    if prep.benchmark is not None:
        ret["benchmark"] = np.diff(prep.benchmark) / prep.benchmark[:-1]
    t = r.trades
    rows = [(dates[int(x[E.T_ENTRY_BAR])], names[int(x[E.T_SYM])], x[E.T_DIR] * x[E.T_SHARES], x[E.T_ENTRY_PX]) for x in t] + [(dates[int(x[E.T_EXIT_BAR])], names[int(x[E.T_SYM])], -x[E.T_DIR] * x[E.T_SHARES], x[E.T_EXIT_PX]) for x in t if x[E.T_REASON] != E.R_OPEN]
    done = pd.DataFrame(rows, columns=["date", "symbol", "amount", "price"]).sort_values("date", kind="stable")
    _, held = _daily_profit(t, pd.DataFrame(prep.panel.close).ffill().to_numpy(), len(dates), len(names), E.R_OPEN)
    used = np.flatnonzero(np.abs(held).max(axis=0) > 0)
    book = pd.DataFrame(held[:, used], index=dates, columns=[names[i] for i in used])
    book["cash"] = r.equity - held.sum(axis=1)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("returns.csv", pd.DataFrame(ret, index=dates[1:]).to_csv(index_label="date"))
        z.writestr("transactions.csv", done.to_csv(index=False))
        z.writestr("positions.csv", book.to_csv(index_label="date"))
        z.writestr("read.py", 'import pandas as pd\nimport quantstats as qs\n\nr = pd.read_csv("returns.csv", index_col="date", parse_dates=True)\nqs.reports.html(r["strategy"], r.get("benchmark"), output="report.html")\n')
    return out.getvalue()
