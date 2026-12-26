"""What the data is, said plainly (PLAN §5.3). One source for the limits pill, the freshness pill and Library > Data."""

from __future__ import annotations

import datetime as dt
from functools import lru_cache

import numpy as np

from app.services.screener_v2.core import data_loader

from . import data

ADJUSTMENT = "Mixed price adjustment: older segments raw, newer ones dividend-adjusted (rebuilt in the data refresh)"


@lru_cache(maxsize=2)
def _audit(version: str) -> dict:
    g = data_loader.price_grid()
    first, last, bars = (x[g.spans[2] > 0] for x in g.spans)
    ends, names_ending = np.unique(g.dates[last].astype("datetime64[D]"), return_counts=True)
    usual = ends[np.lexsort((-ends.astype(int), -names_ending))][:5]  # the latest where as many end
    common_from, common_to = usual.min(), usual.max()
    ended = int((g.dates[last] < common_from).sum())  # stopped before the bulk of the file did
    years = g.dates.astype("datetime64[Y]").astype(int) + 1970
    cuts = np.r_[np.flatnonzero(np.r_[True, years[1:] != years[:-1]]), len(years)]
    counts = np.vstack([np.add.reduceat(~np.isnan(g.fields["Close"][i : i + 500]), cuts[:-1], axis=1, dtype=np.int64) for i in range(0, len(g.names), 500)])
    by_year = [{"year": int(years[c]), "symbols": int((n > 0).sum()), "bars": int(n.sum())} for c, n in zip(cuts, counts.T)]
    return {
        "tickers": len(bars), "bars": int(bars.sum()), "first_date": str(g.dates[first.min()])[:10], "last_date": str(g.dates[last.max()])[:10],
        "most_end": [str(common_from), str(common_to)], "started_2015_or_later": int((years[first] >= 2015).sum()),
        "ended_early": ended, "ended_early_share": ended / len(bars),
        "median_bars": float(np.median(bars)), "by_year": by_year,
        "adjustment": ADJUSTMENT, "fundamentals": "Fundamentals from 2021, 90-day filing lag", "data_version": version,
    }


def audit() -> dict:
    return _audit(data.data_version())


def freshness(today: dt.date | None = None) -> dict:
    """Age of the bulk of the data: most tickers end well before the file's last date, so the pill uses where most end."""
    a = audit()
    to = dt.date.fromisoformat(a["most_end"][1])
    age = ((today or dt.date.today()) - to).days
    return {"date": str(to), "age_days": age, "tone": "red" if age > 10 else "amber" if age > 3 else "ok", "label": f"Data to {to} ({age} days old)"}


FILL_WORDS = {"next_open": "Signal at the close, fill at the next open", "next_close": "Signal at the close, fill at the next close", "next_average": "Signal at the close, fill at the next day's average price (O+H+L+C)/4",
              "same_close": "Fill at the signal bar's close (optimistic)"}


def run_limits(*, start: str, end: str, requested: int, held: int, delisted: int, fill: str, costs: dict, haircut: float, holdout_from: str | None, top_n: int | None = None) -> list[dict]:
    a, f = audit(), freshness()
    c = costs
    sized = c.get("spread") or c.get("impact")
    cost = "Costs off" if not (c["commission_bps"] or c["slippage_bps"] or c["commission_share"] or c["slippage_range"] or sized) else (
        (f"Slippage read from each order: {c['spread']:g} of the spread and {c['impact']:g} × daily volatility × the root of its share of the day. " if sized else "") + f"Costs: commission {c['commission_bps']:g} bp, slippage {c['slippage_bps']:g} bp, borrow {c['borrow_bps']:g} bp a year" + (f", at most {c['volume_cap'] * 100:g}% of a bar's volume" if c["volume_cap"] else ""))
    rows = [
        ("Data range", f"{start} to {end}"),
        ("Coverage", f"{held} of {requested} names have bars in the range"),
        *([("Universe", f"Top {top_n} by today's liquidity: the list is chosen with hindsight, so past winners are over-represented")] if top_n else []),
        ("Delisted", f"{delisted} of {held} names stop trading inside the range; holdings settle at the last close" + (f" less {haircut * 100:g}%" if haircut else "")),
        ("Fill model", FILL_WORDS[fill] + "; a gapped stop fills at the open; stop before target inside one bar"),
        ("Costs", cost),
        ("Hold-out", f"Bars from {holdout_from} are sealed for Validate and not shown" if holdout_from else "No hold-out kept"),
        ("Adjustment", a["adjustment"]),
        ("Dividends", "Dividends on shorts are not charged: the file holds no dividend column yet"),
        ("Fundamentals", a["fundamentals"]),
        ("Freshness", f["label"]),
    ]
    return [{"limit": k, "detail": v} for k, v in rows]
