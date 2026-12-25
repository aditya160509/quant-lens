"""What leaves the app: a page shown as shares behind a link, a workbook whose formulas work, and a page of plain text for an assistant."""

from __future__ import annotations

import io
import secrets
import time
from importlib import import_module
from typing import Any

import numpy as np
import pandas as pd

from . import pages
from .core import compare, panel, risk, store

KEEP = 200  # links
LENT = {"factors": "factor_lab", "volatility": "vol_lab"}  # labs whose cards can stand on a page


def share(name: str, groups: list[dict[str, Any]], page: dict[str, Any], days: int | None = None) -> dict[str, Any]:
    """Works out the cards on portfolios worth 100 and keeps the answers behind a token. Nothing in them says what is held in money."""
    results = {}
    for g in groups:
        if g.get("lab") in LENT:
            lent = import_module(f"app.services.{LENT[g['lab']]}.pages")
            asked = {**g["payload"], "money": 100}
            if isinstance(asked.get("common"), dict):
                asked["common"] = asked["common"] | {"hold": 100}
            got = lent.run(str(g["page"]), asked, None, list(g["cards"]))
            got["meta"]["run"] = {"page": str(g["page"]), "payload": {}, "lab": g["lab"]}
            results[g["key"]] = got
            continue
        pid, feature = str(g["payload"].get("portfolio_id") or ""), str(g["page"])
        payload = {k: v for k, v in g["payload"].items() if k in ("period", "against_all", "slice", "since", "until")} | {"portfolio_id": pid}
        got = pages.run(feature, payload, None, list(g["cards"]), book=panel.without_sums(pid))
        meta = got["meta"]
        meta["portfolio"] |= {"id": "shared"}
        meta["run"] = {"page": feature, "payload": {}}
        results[g["key"]] = got
    token, all_ = secrets.token_urlsafe(18), store.kv("shares") or {}
    all_[token] = {"name": name[:80], "at": time.time(), "until": time.time() + days * 86400 if days else None}
    for old in sorted(all_, key=lambda t: all_[t]["at"])[:-KEEP]:
        all_.pop(old)
        store.drop(f"share:{old}")
    store.kv("shares", all_)
    store.kv(f"share:{token}", {"name": name[:80], "page": page, "results": results})
    return {"token": token}


def shared(token: str) -> dict[str, Any]:
    row = (store.kv("shares") or {}).get(token)
    got = store.kv(f"share:{token}")
    if row is None or got is None or (row["until"] and row["until"] < time.time()):
        raise KeyError("This link is no longer open")
    return got | {"at": row["at"]}


def unshare(token: str) -> dict[str, Any]:
    all_ = store.kv("shares") or {}
    all_.pop(token, None)
    store.drop(f"share:{token}")
    return {"shares": store.kv("shares", all_)}


def workbook(pid: str) -> bytes:
    """Holdings, trades and months as a workbook. Values, weights, gains and orders are formulas, so a changed price or target moves them."""
    import xlsxwriter

    b, doc = panel.book(pid), store.Portfolio(**panel.saved(pid))
    file = io.BytesIO()
    wb = xlsxwriter.Workbook(file, {"in_memory": True, "strings_to_formulas": False})
    head, money, pct, num, date_ = (wb.add_format(f) for f in ({"bold": True, "bottom": 1}, {"num_format": "#,##0.00"}, {"num_format": "0.0%"}, {"num_format": "#,##0.####"}, {"num_format": "yyyy-mm-dd"}))
    s = wb.add_worksheet("Holdings")
    cols = ["Ticker", "Name", "Group", "Account", "Shares", "Price", "Value", "Weight", "Cost a share", "Gain", "Gain on cost", "Target", "Off target", "To trade", "Shares to trade"]
    s.write_row(0, 0, cols, head)
    last = b.prices.ffill().iloc[-1]
    live = [h for h in doc.holdings if not h.off]
    n = len(live)
    end, total = n + 1, f"$G${n + 3}"
    for i, h in enumerate(live, 1):
        r, price = i + 1, float(last[h.ref])
        shares = h.shares if h.shares is not None else (h.weight or 0) * doc.value / price
        s.write_row(i, 0, [panel.label(h.ref), panel.label(h.ref), h.group, h.account])
        s.write_number(i, 4, shares, num)
        s.write_number(i, 5, price, money)
        s.write_formula(i, 6, f"=E{r}*F{r}", money, shares * price)
        s.write_formula(i, 7, f"=G{r}/{total}", pct, shares * price / b.value)
        if h.cost is not None:
            s.write_number(i, 8, h.cost, money)
            s.write_formula(i, 9, f"=G{r}-E{r}*I{r}", money, shares * (price - h.cost))
            s.write_formula(i, 10, f"=F{r}/I{r}-1", pct, price / h.cost - 1 if h.cost else 0)
        if h.target is not None:
            s.write_number(i, 11, h.target, pct)
            s.write_formula(i, 12, f"=H{r}-L{r}", pct, shares * price / b.value - h.target)
            s.write_formula(i, 13, f"=L{r}*{total}-G{r}", money, h.target * b.value - shares * price)
            s.write_formula(i, 14, f"=N{r}/F{r}", num, (h.target * b.value - shares * price) / price)
    s.write_string(n + 1, 0, "Cash")
    s.write_number(n + 1, 6, b.cash_weight * b.value, money)
    s.write_formula(n + 1, 7, f"=G{n + 2}/{total}", pct, b.cash_weight)
    s.write_string(n + 2, 0, "Total", head)
    s.write_formula(n + 2, 6, f"=SUM(G2:G{n + 2})", money, b.value)
    s.write_formula(n + 2, 7, f"=SUM(H2:H{n + 2})", pct, 1.0)
    s.write_formula(n + 2, 9, f"=SUM(J2:J{end})", money, sum((h.shares or 0) * (float(last[h.ref]) - h.cost) for h in live if h.cost is not None))
    s.write_formula(n + 2, 11, f"=SUM(L2:L{end})", pct, sum(h.target or 0 for h in live))
    s.set_column(0, 3, 12)
    s.set_column(4, 14, 13)
    s.freeze_panes(1, 1)
    c = pages.Ctx("overview", {"portfolio_id": pid})
    t = pages.overview.track(c)
    month = pd.DataFrame({"portfolio": np.log1p(np.maximum(t.returns, -0.9999)), "benchmark": np.log1p(t.against)}, index=t.dates).groupby(pd.Grouper(freq="ME")).sum()
    m = wb.add_worksheet("Months")
    m.write_row(0, 0, ["Month", "Portfolio", c.benchmark_name, "Apart", "Portfolio grown", "Benchmark grown"], head)
    up = np.exp(month.cumsum())
    for i, (d, row) in enumerate(month.iterrows(), 1):
        m.write_datetime(i, 0, d.to_pydatetime(), date_)
        m.write_number(i, 1, float(np.expm1(row["portfolio"])), pct)
        m.write_number(i, 2, float(np.expm1(row["benchmark"])), pct)
        m.write_formula(i, 3, f"=B{i + 1}-C{i + 1}", pct, float(np.expm1(row["portfolio"]) - np.expm1(row["benchmark"])))
        for k, (col, name) in enumerate((("B", "portfolio"), ("C", "benchmark"))):
            m.write_formula(i, 4 + k, f"=(1+{col}{i + 1})*{f'{chr(69 + k)}{i}' if i > 1 else '1'}", money, float(up[name].iloc[i - 1]))
    k = len(month) + 1
    f = wb.add_worksheet("Figures")
    for i, (label, formula, how, value) in enumerate((
        ("Months", f"=COUNT(Months!B2:B{k})", num, len(month)), ("Return a year", f"=Months!E{k}^(12/B1)-1", pct, float(up["portfolio"].iloc[-1] ** (12 / len(month)) - 1)), ("Benchmark, a year", f"=Months!F{k}^(12/B1)-1", pct, float(up["benchmark"].iloc[-1] ** (12 / len(month)) - 1)),
        ("Volatility, from months", f"=STDEV(Months!B2:B{k})*SQRT(12)", pct, float(np.expm1(month["portfolio"]).std() * 12**0.5) if len(month) > 1 else 0), ("Best month", f"=MAX(Months!B2:B{k})", pct, float(np.expm1(month["portfolio"]).max())), ("Worst month", f"=MIN(Months!B2:B{k})", pct, float(np.expm1(month["portfolio"]).min())),
        ("Months ahead of the benchmark", f'=COUNTIF(Months!D2:D{k},">0")/B1', pct, float((month["portfolio"] > month["benchmark"]).mean())),
    )):  # fmt: skip
        f.write_string(i, 0, label)
        f.write_formula(i, 1, formula, how, value)
    f.set_column(0, 0, 32)
    if doc.trades:
        w = wb.add_worksheet("Trades")
        w.write_row(0, 0, ["Date", "What", "Ticker", "Shares", "Price", "Amount", "Fee", "Shares now for each then", "Account"], head)
        for i, q in enumerate(doc.trades, 1):
            w.write_datetime(i, 0, pd.Timestamp(q.date).to_pydatetime(), date_)
            w.write_row(i, 1, [q.kind, panel.label(q.ref) if q.ref else ""])
            w.write_number(i, 3, q.shares, num)
            w.write_number(i, 4, q.price, money)
            if q.shares and q.price:
                w.write_formula(i, 5, f"=D{i + 1}*E{i + 1}", money, q.shares * q.price)
            else:
                w.write_number(i, 5, q.amount, money)
            w.write_number(i, 6, q.fee, money)
            w.write_number(i, 7, q.split, num)
            w.write_string(i, 8, q.account)
    wb.close()
    return file.getvalue()


def plain(pid: str, sums: bool = False) -> str:
    """The portfolio on a page of plain text, for an assistant or a note. Sums are left out unless asked for."""
    c = pages.Ctx("overview", {"portfolio_id": pid})
    b, t = c.book, pages.overview.track(c)
    s, z = compare.summary(t.returns[1:], t.cash[1:]), compare.summary(t.against[1:], t.cash[1:])
    share, p = risk.shares(c.cov, c.w), lambda v, d=1: "not known" if v is None else f"{v * 100:.{d}f}%"
    rows = [f"Portfolio: {b.doc.name}", f"Prices to {b.dates[-1].date()}.", ""]
    if sums:
        rows.append(f"Value: ${b.value:,.0f}")
    rows += [f"Benchmark: {c.benchmark_name}", f"Record: {t.dates[0].date()} to {t.dates[-1].date()}, {'from its trades' if t.own else 'today\'s holdings held through the past'}.",
             f"Return a year: {p(s['yearly'])} against {p(z['yearly'])} for the benchmark.", f"Volatility: {p(s['volatility'])} against {p(z['volatility'])}.", f"Sharpe ratio: {s['sharpe']:.2f} against {z['sharpe']:.2f}." if s["sharpe"] is not None and z["sharpe"] is not None else "", f"Worst fall: {p(s['fall'])} against {p(z['fall'])}.",
             f"Volatility now, from the last {len(c.x)} days: {p(c.volatility)}.", f"Independent bets by risk: {risk.bets(c.cov, c.w)['risk'] or 0:.1f}.", "", "Holdings (weight, target, share of the risk, group, account):"]
    target = b.targets
    account = {h.ref: h.account for h in b.doc.holdings}
    for j in np.argsort(-np.abs(c.w)):
        rows.append(f"- {b.names[j]}: {p(c.w[j])}, target {p(target[j]) if target is not None else 'none'}, risk {p(share[j])}{f', {b.groups[j]}' if b.groups[j] else ''}{f', {account.get(b.refs[j])}' if account.get(b.refs[j]) else ''}{f', ${c.w[j] * b.value:,.0f}' if sums else ''}")
    if abs(b.cash_weight) > 5e-4:
        rows.append(f"- Cash: {p(b.cash_weight)}")
    limits = pages.overview.guards(c)
    if limits:
        rows += ["", "Limits:", *(f"- {x['name']}: {p(x['now']) if x['unit'] == 'pct' else f'{x['now']:.2f}'}, limit {p(x['set']) if x['unit'] == 'pct' else f'{x['set']:.2f}'}{'' if x['ok'] else ', broken'}" for x in limits)]
    act = pages.overview.todo(c, {x.key: x.default for x in pages.CARDS["actions"].opts})
    if act:
        rows += ["", "What stands out:", *(f"- {x['what']}{'' if '$' in x['why'] and not sums else f'. {x['why']}'}" for x in act if sums or "$" not in x["what"])]
    if b.doc.views:
        rows += ["", "My views:", *(f"- {panel.label(r)}: likely {v.likely or 'not set'}, if right {v.good or 'not set'}, if wrong {v.bad or 'not set'} within {v.months} months{f'. {v.why}' if v.why else ''}" for r, v in b.doc.views.items())]
    if c.limits():
        rows += ["", "About the data:", *(f"- {x}" for x in c.limits())]
    return "\n".join(rows) + "\n"
