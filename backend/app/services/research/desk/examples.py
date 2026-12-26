"""Finished projects to open and take apart, from question to printed paper. Two use our own prices; two use made-up data and say so."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd

from . import store, work

LIST = (
    ("survey", "What keeps people with their payment app", "A college project from a questionnaire", "Made up"),
    ("events", "Do shares drift after company results?", "An event study on ten large firms", "Real data"),
    ("factor", "Does momentum still pay?", "A factor test, from the first sort to every version", "Real data"),
    ("policy", "Did the training grant raise wages?", "A policy change that came at two dates", "Made up"),
)


def make(which: str) -> dict[str, Any]:
    """The reader's own copy if there is one, else a new one."""
    for p in store.rows("SELECT * FROM projects ORDER BY updated DESC"):
        if p["state"].get("example") == which:
            return p
    p = {"survey": work.example, "events": _events, "factor": _factor, "policy": _policy}[which]()
    store.change("projects", p["id"], state={**p["state"], "example": which})
    return store.one("projects", p["id"])


def _paper(p: dict[str, Any], abstract: str, parts: list[tuple[str, list[Any]]]) -> None:
    """The written paper. A part is a heading with paragraphs, and runs in place of paragraphs become their finding and first exhibits."""
    nodes: list[dict[str, Any]] = []
    for head, body in parts:
        nodes.append(work.heading(head, 1))
        for b in body:
            if isinstance(b, str):
                nodes.append(work.text(b))
                continue
            r, table, chart = b
            named = [f"table:{table}"] * bool(table) + [f"chart:{chart}"] * bool(chart)
            nodes += [{"type": "paragraph", "content": [{"type": "text", "text": r["answer"]["write"] + " See "}, *(x for i, k in enumerate(named) for x in ([{"type": "text", "text": " and "}] if i else []) + [{"type": "ref", "attrs": {"run": r["id"], "part": k}}]), {"type": "text", "text": "."}]}, *work.put_in(r, table, chart)]
    nodes += [work.heading("Data and code", 1), work.text("The cleaning steps, the data and the script behind each table come with this paper. No generative AI was used for its results. The author has no interests to declare.")]
    store.put("papers", {"project": p["id"], "doc": {"type": "doc", "content": nodes}, "setup": {"template": "article", "title": p["name"], "author": "Example author", "year": "2026", "abstract": abstract}, "updated": time.time()})


def _claim(p: dict[str, Any], study: str, claim: str, who: str, wrong: str, smallest: str) -> None:
    plan = {"claim": claim, "who": who, "wrong": wrong, "smallest": smallest}
    old = store.one("projects", p["id"])["state"]
    store.change("projects", p["id"], state={**old, "plans": {**(old.get("plans") or {}), study: {**plan, "signed": {"at": time.time(), "text": "\n".join(plan.values()), "looks": 0}}}})


def _main(r: dict[str, Any], title: str) -> dict[str, Any]:
    store.change("runs", r["id"], mark="main", title=title)
    return r


def _events() -> dict[str, Any]:
    p = store.create("Do shares drift after company results?", "article", example=True)
    _claim(p, "event_average", "Prices go on moving in the month after results, in the direction of the first day.", "Ten large US firms, 2012 to 2024", "The groups of good and bad first days end the month at the same place.", "1 point in a month")
    names = ["AAPL", "MSFT", "JPM", "XOM", "KO", "WMT", "PG", "JNJ", "CAT", "IBM"]
    found = work.go(p["id"], "event_find", None, {"names": names, "kind": "earnings", "since": "2012-01-01", "until": "2024-06-30"})
    ev = pd.DataFrame(found["answer"]["more"]["events"])
    from ..studies._events import moves, prices

    px = prices()
    first = moves(px, pd.DataFrame({"row": range(len(ev)), "ticker": ev["ticker"], "asked": pd.to_datetime(ev["date"])}), 0, 1, "market")
    ev = ev.iloc[first.ev["row"]].assign(first_days=np.where(first.car(0, 1) > 0, "Up", "Down"))
    # The drift is counted from the day after the two that sort the firms. Counted from day 0 the groups would differ by the way they were made.
    ev = ev.assign(later=px.days[np.minimum(px.day0(pd.to_datetime(ev["date"])) + 2, len(px.days) - 1)])
    t = store.add_table(p["id"], "Result dates of ten firms", ev.reset_index(drop=True), {"ticker": {"label": "Ticker", "kind": "group"}, "date": {"label": "Date", "kind": "date"}, "later": {"label": "Two trading days later", "kind": "date"}, "first_days": {"label": "First two days", "kind": "group"}}, [], source="SEC filings and our prices")
    base = {"ticker": "ticker", "date": "date"}
    day = _main(work.go(p["id"], "event_average", t["id"], {**base, "before": 1, "after": 1}), "The days of the news")
    after = work.go(p["id"], "event_split", t["id"], {"ticker": "ticker", "date": "later", "by": "column", "group": "first_days", "before": 0, "after": 18})
    tests = work.go(p["id"], "event_tests", t["id"], {**base, "before": 1, "after": 1})
    _paper(p, "We ask whether prices of ten large US firms go on moving after company results. Abnormal returns are measured against the market model. Firms are sorted by their first two days, and what follows from the third day to the twenty-first is compared.", [
        ("Introduction", ["Prices of firms with good news have been reported to go on rising for weeks after results are known. If that still holds for large firms, the news is not in the price on the day it is out.", "We look at ten large firms, for which trading is cheap and many people watch, so that a drift would be hardest to explain."]),
        ("Data", [f"The sample holds {len(ev)} filings of results between 2012 and mid 2024. The date is the day the firm filed with the SEC. A press release can come some hours earlier, so the window starts one day before."]),
        ("Method", ["Normal returns come from the market model, estimated on 250 quiet days that end before each window. Events that share dates are not separate proofs, so the test allows for it.", "Firms are sorted by their first two days, and the drift is counted only from the third day on. A window that held the first two days would show a gap that the sorting itself had made."]),
        ("Results", [(day, "windows", "path"), (after, "groups", "path")]),
        ("Robustness", [(tests, "tests", None)]),
        ("Conclusion", [after["answer"]["said"], "The list holds firms that are large today. Firms that shrank or failed are missing, so nothing here speaks for them."])])
    return store.one("projects", p["id"])


def _factor() -> dict[str, Any]:
    p = store.create("Does momentum still pay?", "article", example=True)
    _claim(p, "signal_report", "Shares that rose most over the past year earn more in the next month than those that rose least.", "The thousand most traded US shares, held in proportion to size", "The gap is not clear of zero, or six known factors explain it.", "0.3% a month")
    go = lambda s, **o: work.go(p["id"], s, None, o)  # noqa: E731
    report, new, versions, shelf = _main(go("signal_report"), "Momentum, the main test"), go("signal_new"), go("signal_versions"), go("signal_shelf")
    _paper(p, "Momentum is among the best known patterns in share returns. We test it on the most traded US shares since 2001, against known factors, after costs, and in every sensible version of the test.", [
        ("Introduction", ["Shares that did well over the past year have gone on doing well in the next months in many samples. The finding was printed in 1993, so all of our data come after everybody knew it."]),
        ("Data", ["We use the thousand most traded US shares on each date, chosen again every month from what was known then. The list holds mostly firms that still trade, so we judge the gap between groups and never the return of one side."]),
        ("Method", ["Each month shares are put into five groups by their return over the past twelve months without the last one. Groups are held for a month in proportion to size, bought at the close of the next day."]),
        ("Results", [(report, "four", "groups" if any(c["id"] == "groups" for c in report["answer"]["charts"]) else report["answer"]["charts"][0]["id"]), (new, "close", None)]),
        ("Robustness", [(versions, "versions", "versions"), (shelf, None, shelf["answer"]["charts"][0]["id"])]),
        ("Conclusion", [report["answer"]["said"], "This does not show that momentum never paid. It shows that these firms in these years give no clear sign of it."])])
    return store.one("projects", p["id"])


def _policy() -> dict[str, Any]:
    p = store.create("Did the training grant raise wages?", "thesis", example=True)
    _claim(p, "cause_did", "The grant raised wages in the regions that got it.", "48 regions, 2008 to 2023", "Regions with and without the grant move alike after it, or were already drifting apart before.", "1% of the average wage")
    rng = np.random.default_rng(4)
    n, years = 48, np.arange(2008, 2024)
    start = np.r_[np.full(9, 2014), np.full(9, 2018), np.full(30, 0)]
    base, d = rng.normal(100, 8, n), []
    for i in range(n):
        shock = np.zeros(len(years))
        for k in range(1, len(years)):
            shock[k] = 0.4 * shock[k - 1] + rng.normal(0, 1.4)
        for k, y in enumerate(years):
            on = start[i] > 0 and y >= start[i]
            d.append({"Region": f"Region {i + 1:02d}", "Year": y, "Wage": round(base[i] + 1.1 * (y - 2008) + shock[k] + (0.9 * min(y - start[i] + 1, 3) if on else 0), 2), "Grant": int(on), "Jobless rate": round(6 + 0.02 * (100 - base[i]) + rng.normal(0, 0.7), 1)})
    t = store.add_file(p["id"], "Regions and wages (made-up).csv", pd.DataFrame(d).to_csv(index=False).encode())
    s = {"y": "wage", "unit": "region", "time": "year", "treat": "grant"}
    drawn = work.go(p["id"], "drawn", t["id"], {"arrows": "How rich the region is -> Grant\nHow rich the region is -> Wage\nHow rich the region is -> Jobless rate\nGrant -> Wage", "x": "Grant", "y": "Wage"})
    design = work.go(p["id"], "cause_design", t["id"], s)
    main = _main(work.go(p["id"], "cause_did", t["id"], s), "Effect of the grant")
    drift = work.go(p["id"], "cause_pretrends", t["id"], s)
    _paper(p, "Eighteen of 48 regions received a training grant, in 2014 or in 2018. We compare how wages changed in regions with and without it. All data in this example are made up, with a true effect that grows to 2.7 over three years.", [
        ("Introduction", ["Grants for training are meant to raise wages. Regions that get them differ from others from the start, so their level of wages says little. What can be compared is how wages changed.", "This is a teaching example. The data are made up, so the true effect is known and the method can be judged against it."]),
        ("Design", [(drawn, "roles", "drawing"), (design, "designs", None)]),
        ("Results", [(main, "estimates", "path")]),
        ("Were they already drifting apart?", [(drift, "bounds", None)]),
        ("Conclusion", [main["answer"]["said"], "It holds only if the regions would have moved alike without the grant. The section before shows how large a drift would be needed to undo it."])])
    return store.one("projects", p["id"])
