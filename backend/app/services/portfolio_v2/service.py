"""What the page does to a saved portfolio: shares from money, holdings from trades, targets, and orders marked as done."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from .core import importer, ledger, panel, store
from .core.store import Holding, Paper, Portfolio, Trade


def _prices(refs: list[str]) -> pd.Series:
    return panel.prices(refs).ffill().iloc[-1]


def settled(doc: Portfolio) -> Portfolio:
    """Money amounts become shares at the last price, so that they move with it."""
    waiting = [h for h in doc.holdings if h.amount is not None]
    for h in doc.holdings:
        if panel.kind(h.ref) == "asset":
            h.ref = panel.data_loader.normalize_symbol(h.ref)
    missing = [panel.label(h.ref) for h in doc.holdings if panel.kind(h.ref) == "asset" and h.ref not in panel.known()]
    if missing:
        raise ValueError(f"No prices for {', '.join(missing[:5])}")
    if waiting:
        last = _prices([h.ref for h in waiting])
        for h in waiting:
            h.shares, h.amount = h.amount / float(last[h.ref]), None
    if doc.by_weight:
        for h in doc.holdings:
            if h.weight is None:
                raise ValueError(f"Give {panel.label(h.ref)} a weight, or give every holding shares")
            h.shares = None
    else:
        for h in doc.holdings:
            h.shares = h.shares or 0.0
    return doc


def create(doc: Portfolio) -> dict[str, Any]:
    doc = settled(doc)
    if doc.trades:
        doc = from_trades(doc)
    return store.create(doc)


def save(pid: str, doc: Portfolio, seen: float | None = None) -> dict[str, Any]:
    """Save edits. Where the portfolio has trades, a changed number of shares is written down as a trade at the last price, so the record and the holdings agree."""
    doc = settled(doc)
    if doc.trades and not doc.by_weight:
        for ref, account, apart in _apart(doc):
            last, day = float(_prices([ref])[ref]), _today()
            kind = "buy" if apart > 0 else "sell"
            doc.trades.append(Trade(id=_id("edit", len(doc.trades), ref, apart, day), date=day, kind=kind, ref=ref, shares=abs(apart), price=last, amount=abs(apart) * last, account=account))
    return store.save(pid, doc, seen)


def _today() -> date:
    return panel.prices([next(m for m in panel.MARKET if m in panel.known())]).index[-1].date() if any(m in panel.known() for m in panel.MARKET) else date.today()


def _id(*parts: Any) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:16]


def _held(trades: list[Trade]) -> tuple[dict[tuple[str, str], tuple[float, float]], ledger.Replay | None]:
    """Shares and average cost by ref and account, from the trades."""
    refs = list(dict.fromkeys(t.ref for t in trades if t.ref))
    if not refs:
        return {}, None
    got = ledger.replay(trades, panel.prices(refs))
    out: dict[tuple[str, str], tuple[float, float]] = {}
    for x in got.open_lots:
        n, paid = out.get((x.ref, x.account), (0.0, 0.0))
        out[(x.ref, x.account)] = (n + x.shares, paid + x.shares * x.cost)
    return {k: (n, paid / n) for k, (n, paid) in out.items() if n > 1e-9}, got


def _apart(doc: Portfolio) -> list[tuple[str, str, float]]:
    held, _ = _held(doc.trades)
    want: dict[tuple[str, str], float] = {}
    for h in doc.holdings:
        want[(h.ref, h.account)] = want.get((h.ref, h.account), 0.0) + (h.shares or 0.0)
    return [(ref, account, d) for ref, account in {**want, **held} if abs(d := want.get((ref, account), 0.0) - held.get((ref, account), (0.0, 0.0))[0]) > 1e-6]


def from_trades(doc: Portfolio) -> Portfolio:
    """The holdings the trades leave, keeping the targets and groups already set."""
    held, got = _held(doc.trades)
    if got is None:
        return doc
    old = {(h.ref, h.account): h for h in doc.holdings} | {(h.ref, ""): h for h in doc.holdings}
    kept = [h for h in doc.holdings if panel.kind(h.ref) != "asset"]
    rows = []
    for (ref, account), (n, cost) in held.items():
        was = old.get((ref, account)) or old.get((ref, ""))
        rows.append(Holding(ref=ref, shares=n, cost=cost, account=account, group=was.group if was else "", tags=was.tags if was else [], rule=was.rule if was else "", target=was.target if was else None))
    doc.holdings = [*rows, *(h for h in kept if (h.ref, h.account) not in held)]
    if got.own_cash:
        doc.cash = float(got.cash[-1])
    return doc


def _already_held(doc: Portfolio, trades: list[Trade]) -> list[Trade]:
    """What a portfolio held that its first trades do not explain, as shares already there when the record opens. Nothing typed in by hand is lost."""
    explained: dict[str, float] = {}
    for (ref, _), (n, _paid) in _held(trades)[0].items():
        explained[ref] = explained.get(ref, 0.0) + n
    first, out = pd.Timestamp(min(t.date for t in trades)), []
    for h in doc.holdings:
        n = h.shares or 0.0
        used = min(explained.get(h.ref, 0.0), n) if n > 0 else 0.0
        explained[h.ref] = explained.get(h.ref, 0.0) - used
        if panel.kind(h.ref) != "asset" or n - used <= 1e-6:
            continue
        close = panel.prices([h.ref])[h.ref].dropna()
        day = max(first, close.index[0])
        price = float(close.asof(day))
        out.append(Trade(id=_id("held", h.ref, h.account, n - used), date=day.date(), kind="open", ref=h.ref, shares=n - used, price=price, amount=(n - used) * price, cost=h.cost, account=h.account))
    return out


def add_trades(pid: str, trades: list[Trade]) -> dict[str, Any]:
    """Add trades that are not there yet. Importing the same file twice adds nothing."""
    saved = store.get(pid)
    doc = Portfolio(**saved)
    if doc.by_weight:
        raise ValueError("This portfolio is kept by weights. Import the trades as a new one.")
    have = {t.id for t in doc.trades}
    new = [t for t in trades if t.id not in have]
    if new and not doc.trades:
        doc.trades = _already_held(doc, new)
    doc.trades = sorted([*doc.trades, *new], key=lambda t: t.date)
    if new:
        doc = from_trades(doc)
        saved = store.save(pid, doc)
    return {"portfolio": saved, "added": len(new), "known": len(trades) - len(new)}


def with_splits(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each trade with the split its price points to: shares today for each share then."""
    refs = list(dict.fromkeys(r["ref"] for r in rows if r["ref"]))
    if not refs:
        return []
    p = panel.prices(refs).ffill()
    out = []
    for r in rows:
        if r["kind"] not in ("buy", "sell", "open") or not r["price"]:
            continue
        k = int(np.clip(p.index.searchsorted(pd.Timestamp(r["date"])), 0, len(p) - 1))
        adj = float(p[r["ref"]].iloc[k])
        years = (p.index[-1] - p.index[k]).days / 365.25
        r["split"] = importer.split_hint(r["price"], adj, years) if np.isfinite(adj) else 1.0
        if abs(r["split"] - 1) > 1e-9:
            out.append(r)
    return [{"ref": k, "name": panel.label(k), "split": s, "trades": sum(1 for r in out if r["ref"] == k and r["split"] == s)} for k, s in dict.fromkeys((r["ref"], r["split"]) for r in out)]


def _lesson(shape: str) -> dict[str, Any]:
    """What the reader taught about files with these columns, with every name explained so far."""
    return {**(store.kv("imports") or {}).get(shape, {}), "names": store.kv("import_names") or {}}


def teach(shape: str, columns: dict[str, int] | None, names: dict[str, str], account: str | None) -> dict[str, Any]:
    """Keep how a file was read, so the next one like it needs no help. Names hold for every file."""
    known = panel.known()
    if strange := [v for v in names.values() if v not in known]:
        raise ValueError(f"No prices for {strange[0]}")
    all_ = store.kv("imports") or {}
    old = all_.pop(shape, {})
    all_[shape] = {"columns": columns if columns is not None else old.get("columns"), "account": account if account is not None else old.get("account", "")}
    store.kv("imports", dict(list(all_.items())[-200:]))
    if names:
        store.kv("import_names", dict(list(((store.kv("import_names") or {}) | {k.upper(): v for k, v in names.items()}).items())[-2000:]))
    return _lesson(shape)


def preview(data: bytes | str, reading: str | None = None, columns: dict[str, int] | None = None, names: dict[str, str] | None = None, account: str | None = None) -> dict[str, Any]:
    """What a file or pasted text would become, before anything is saved."""
    got = importer.read(data, panel.known() | panel.inner(), reading, _lesson, columns, names)
    if whose := account if account is not None else got.get("account", ""):
        got["account"] = whose
        for r in got["rows"]:
            r["account"] = r.get("account") or whose
    if got["kind"] == "trades":
        got["splits"] = with_splits(got["rows"])
        doc = from_trades(Portfolio(name="Import", trades=[Trade(**r) for r in got["rows"]])) if got["rows"] else None
        got["holdings"] = [h.model_dump(mode="json") | {"name": panel.label(h.ref)} for h in doc.holdings] if doc else []
        got["cash"] = doc.cash if doc else 0
        got["from"], got["to"] = (got["rows"][0]["date"], got["rows"][-1]["date"]) if got["rows"] else (None, None)
    elif got["kind"] == "holdings":
        refs = [r["ref"] for r in got["rows"]]
        last = _prices(refs) if refs else {}
        for r in got["rows"]:
            r["name"], r["price"] = panel.label(r["ref"]), float(last[r["ref"]])
            if got["reading"] == "value":
                r["shares"] = r.pop("value") / r["price"]
            r["value"] = r["shares"] * r["price"] if r.get("shares") is not None else None
    return got


def set_targets(pid: str, targets: dict[str, float], cash: float | None = None) -> dict[str, Any]:
    """Weights become the targets of the holdings. A new ref joins with no shares; what is left out aims at 0."""
    doc = Portfolio(**store.get(pid))
    if any(not np.isfinite(v) or abs(v) > 10 for v in targets.values()):
        raise ValueError("Targets are shares of the portfolio")
    at = {h.ref: h for h in doc.holdings}
    for h in doc.holdings:
        h.target = 0.0
    for ref, v in targets.items():
        if abs(v) < 5e-7 and ref not in at:
            continue
        if ref in at:
            at[ref].target = round(float(v), 6)
        else:
            doc.holdings.append(Holding(ref=ref, shares=None if doc.by_weight else 0.0, weight=0.0 if doc.by_weight else None, target=round(float(v), 6)))
    doc.cash_target = cash if cash is not None else round(1 - sum(targets.values()), 6)
    return store.save(pid, doc)


def mark_done(pid: str, orders: list[dict[str, Any]], cost: float = 0.0, money: float = 0.0) -> dict[str, Any]:
    """The orders as filled: holdings and cash follow, and with a record of trades they join it."""
    doc = Portfolio(**store.get(pid))
    day = _today()
    if doc.by_weight:
        for h in doc.holdings:
            h.weight = h.target if h.target is not None else h.weight
        doc.value = max(doc.value + money - cost, 1.0)
        return store.save(pid, doc)
    gross = sum(abs(o["shares"] * o["price"]) for o in orders) or 1.0
    if doc.trades:
        if money:
            doc.trades.append(Trade(id=_id("money", len(doc.trades), day, money), date=day, kind="deposit" if money > 0 else "withdraw", amount=abs(money)))
        for o in orders:
            n, price = float(o["shares"]), float(o["price"])
            doc.trades.append(Trade(id=_id("done", len(doc.trades), o["ref"], n, price, day), date=day, kind="buy" if n > 0 else "sell", ref=o["ref"], shares=abs(n), price=price, amount=abs(n * price), fee=cost * abs(n * price) / gross))
        return store.save(pid, from_trades(doc))
    for o in orders:
        n, price = float(o["shares"]), float(o["price"])
        mine = [h for h in doc.holdings if h.ref == o["ref"]]
        if n > 0:
            h = mine[0] if mine else Holding(ref=o["ref"], shares=0.0)
            if not mine:
                doc.holdings.append(h)
            have = h.shares or 0.0
            if h.cost is not None or have == 0:
                h.cost = (have * (h.cost or 0.0) + n * price) / (have + n)
            h.shares = have + n
        else:
            left = -n
            for h in mine:
                take = min(left, h.shares or 0.0)
                h.shares = (h.shares or 0.0) - take
                left -= take
        doc.cash -= n * price
    doc.cash += money - cost
    doc.holdings = [h for h in doc.holdings if (h.shares or 0) > 1e-9 or (h.target or 0) != 0]
    return store.save(pid, doc)


def start_paper(pid: str, since: date | None = None) -> dict[str, Any]:
    """Follow the portfolio from a day on with today's weights and the strategy versions of today."""
    doc, book = Portfolio(**store.get(pid)), panel.book(pid)
    pinned = {r: _pinned(r) for r in book.refs}
    doc.paper = Paper(since=since or _today(), started=_today(), weights={pinned[r]: float(w) for r, w in zip(book.refs, book.weights)})
    return store.save(pid, doc)


def stop_paper(pid: str) -> dict[str, Any]:
    doc = Portfolio(**store.get(pid))
    doc.paper = None
    return store.save(pid, doc)


def _pinned(ref: str) -> str:
    if panel.kind(ref) != "strategy" or "@" in ref:
        return ref
    from app.services.studio_v3.core import store as studio

    return f"{ref}@{studio.get(ref[2:])['version']}"


def _studio_set(name: str, members: list[dict[str, Any]], **more: Any) -> Portfolio:
    """Strategies and their shares, as Studio kept them, as a portfolio."""
    return Portfolio(name=(name or "Strategies")[:80], holdings=[Holding(ref=f"p:b{m['book_id']}" if m.get("book_id") else f"s:{m['strategy_id']}@{m['version']}", weight=m["weight"], target=m["weight"]) for m in members], **more)


def bring_books() -> None:
    """Sets of strategies that Studio saved as paper books become portfolios, once each, still running from their day."""
    from app.services.studio_v3.core import store as studio

    ids = studio.kv_get("books", [])
    brought = store.kv("books_brought") or []
    for bid in ids:
        if bid in brought:
            continue
        if b := studio.kv_get(f"book:{bid}"):
            doc = _studio_set(b["name"], b["members"])
            doc.paper = Paper(since=b["from"], started=date.fromtimestamp(b["at"]), weights={h.ref: h.weight for h in doc.holdings})
            store.create(doc, f"b{bid}")
        brought = store.kv("books_brought", [*brought, bid])


def from_run(job: str) -> dict[str, Any]:
    """The portfolio of an old run of Studio's own Portfolio page, for links that point to one."""
    pid = f"r{job[:11]}"
    try:
        return store.get(pid)
    except KeyError:
        pass
    path = panel.data_loader.BACKEND_DATA / "studio_v3" / "results" / f"{job}.json"
    if not job.isalnum() or not path.is_file():
        raise KeyError("That run is no longer kept")
    meta = json.loads(path.read_text()).get("meta", {})
    members = [m if m.get("version") else {"book_id": m["strategy_id"], "weight": m["weight"]} for m in meta.get("member_ids") or []]
    if not members:
        raise KeyError("That run has no strategies in it")
    return store.create(_studio_set("Strategies", members, value=float(meta.get("settings", {}).get("capital") or 100_000)), pid)


def cards(trashed: bool = False) -> list[dict[str, Any]]:
    """Every saved portfolio with what it is worth, and its accounts after it where it has more than one. One that cannot be priced says why."""
    out = []
    listed = [q for p in store.listing(trashed) for q in (p, *([] if trashed else (p | {"id": f"{p['id']}@{key}", "name": f"{p['name']}, {name or 'no account'}", "parent": p["id"], "holdings": [h for h in p["holdings"] if h["account"] == name]} for key, name in panel.accounts(p).items())))]
    for p in listed:
        row: dict[str, Any] = {"id": p["id"], "name": p["name"], "parent": p.get("parent"), "updated": p["updated"], "holdings": len(p["holdings"]), "trades": len(p["trades"]), "value": None, "day": None, "error": None}
        if p["holdings"] and not trashed:
            try:
                b = panel.book(p["id"])
                row |= {"value": b.value, "day": float(np.nan_to_num(b.returns[-1]) @ b.weights + b.cash[-1] * b.cash_weight), "as_of": str(b.dates[-1].date())}
            except (ValueError, KeyError) as e:
                row["error"] = str(e)
        out.append(row)
    return out


def exported(pid: str) -> str:
    """The holdings as CSV that this page, and most others, can read back."""
    doc, b = Portfolio(**panel.saved(pid)), panel.book(pid)
    last = b.prices.ffill().iloc[-1]
    text = io.StringIO()
    w = csv.writer(text)
    w.writerow(["Ticker", "Shares", "Price", "Value", "Weight %", "Cost per share", "Target %", "Group", "Account", "Name"])
    for h in doc.holdings:
        if h.off:
            continue
        price = float(last[h.ref])
        n = h.shares if h.shares is not None else (h.weight or 0) * doc.value / price
        w.writerow([_plain(panel.label(h.ref) if panel.kind(h.ref) == "asset" else h.ref), f"{n:.6f}".rstrip("0").rstrip("."), f"{price:.4f}", f"{n * price:.2f}", f"{n * price / b.value * 100:.4f}", "" if h.cost is None else f"{h.cost:.4f}", "" if h.target is None else f"{h.target * 100:.4f}", _plain(h.group), _plain(h.account), _plain(panel.label(h.ref))])
    w.writerow(["Cash", "", "", f"{b.cash_weight * b.value:.2f}", f"{b.cash_weight * 100:.4f}", "", "", "", "", ""])
    return text.getvalue()


def _plain(text: str) -> str:
    """A cell a spreadsheet will not run as a formula."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text


def search(q: str, limit: int = 25) -> list[dict[str, Any]]:
    """Tickers for what was typed: the exact one, then those that begin with it, then those that hold it. Names with more history come first. Factors that match keep three of the places, and `F:` lists them all."""
    from app.services.factor_lab.core import symbols

    factors = symbols.matching(q)
    if q.strip().upper().startswith(symbols.MARK):
        return factors[:limit]
    key = panel.data_loader.normalize_symbol(q)
    every = panel.data_loader.available_symbols()
    rank = {s: i for i, s in enumerate(every)}
    found = [s for s in every if key in s] if key else list(every)
    found.sort(key=lambda s: (s != key, not s.startswith(key), len(s) if key else 0, rank[s]))
    kept = factors[: max(3, limit - len(found))] if key else []
    return [*({"symbol": s, "name": panel.label(s)} for s in found[: limit - len(kept)]), *kept]


def made_line(ref: str, *, times: float = 1.0, fee: float = 0.0, borrow: float = 0.015, most: float | None = None, least: float | None = None, lag: int = 0, before: str = "") -> dict[str, Any]:
    """A return line changed before use: multiplied, with a fee, capped, read days later, or with a stand-in for the time before it began. Says how well the stand-in fits where both exist."""
    refs = [r for r in dict.fromkeys((ref, before)) if r]
    x = panel.prices(refs).pct_change(fill_method=None)
    own = x[ref].dropna()
    if len(own) < 20:
        raise ValueError("That line has less than 20 days")
    out: dict[str, Any] = {"from": str(own.index[0].date())}
    if before:
        other = x[before].dropna()
        both = pd.concat([own, other], axis=1, join="inner").dropna().to_numpy()
        if len(both) < 60:
            raise ValueError("The stand-in and the line share less than 60 days")
        earlier = other[other.index < own.index[0]]
        gap = both[:, 0] - both[:, 1]
        out["fit"] = {"days": len(both), "correlation": float(np.corrcoef(both.T)[0, 1]), "beta": float(np.cov(both.T)[0, 1] / both[:, 1].var(ddof=1)), "apart": float(gap.std(ddof=1) * np.sqrt(252)), "lead": float(gap.mean() * 252), "added": len(earlier)}
        own = pd.concat([earlier, own])
    r = own.to_numpy(float)
    if most is not None or least is not None:
        r = np.clip(r, -1.0 if least is None else least, np.inf if most is None else most)
    cash = panel.cash_returns(own.index)
    r = times * r - (times - 1) * (cash + (borrow / 252 if times > 1 else 0.0)) - fee / 252
    if lag:
        r = np.r_[np.zeros(lag), r[:-lag]]
    r = np.maximum(r, -0.9999)
    v = np.cumprod(1 + r)
    out |= {"dates": [str(d.date()) for d in own.index], "returns": [float(q) for q in r], "yearly": float(v[-1] ** (252 / len(v)) - 1), "volatility": float(r.std(ddof=1) * np.sqrt(252)), "fall": float((v / np.maximum.accumulate(np.maximum(v, 1.0)) - 1).min())}
    return out


def set_inside(ref: str, text: str) -> dict[str, dict[str, float]]:
    """What a fund holds, as pasted from its page: a name and a share on each line. What is missing from 100% stays unnamed."""
    kept = store.kv("inside") or {}
    kept.pop(ref, None)
    if text.strip():
        got: dict[str, float] = {}
        for row in importer.cells(text):
            cells = [str(x).strip() for x in row if str(x).strip()]
            size = next((v for x in reversed(cells) if (v := importer.number(x)) is not None), None)
            words = " ".join(x for x in cells if importer.number(x) is None)
            if size is None or not words:
                continue
            name = panel.data_loader.normalize_symbol(words.upper()) if panel.data_loader.normalize_symbol(words.upper()) in panel.known() else words[:60]
            got[name] = got.get(name, 0.0) + size
        if not got:
            raise ValueError("Give a name and a share on each line, for example: AAPL 7.1")
        total = sum(got.values())
        scale = 100.0 if total > 1.5 else 1.0
        if total / scale > 1.02:
            raise ValueError(f"These add up to {total / scale:.0%}")
        kept[ref] = {k: v / scale for k, v in got.items()}
    return store.kv("inside", kept)


def set_view(pid: str, ref: str, view: store.View | None) -> dict[str, Any]:
    """Write down, change or forget what the reader expects of a holding. The day and the price are the last ones known here."""
    doc = Portfolio(**store.get(pid))
    if (before := doc.views.get(ref)) is not None and (view is None or any(getattr(before, k) != getattr(view, k) for k in ("good", "likely", "bad", "p_good", "p_bad", "months"))):
        doc.past_views = [*doc.past_views, (ref, before)][-5000:]
    if view is None:
        doc.views.pop(ref, None)
    else:
        if view.p_good + view.p_bad > 1 + 1e-9:
            raise ValueError("The chances add up to more than 100%")
        marks = [x for x in (view.bad, view.likely, view.good) if x is not None]
        if marks != sorted(marks):
            raise ValueError("The price if wrong is the lowest and the price if right the highest")
        last, was = float(_prices([ref])[ref]), doc.views.get(ref)
        same = was is not None and all(getattr(was, k) == getattr(view, k) for k in ("good", "likely", "bad", "p_good", "p_bad", "months"))
        view.at, view.price = (was.at, was.price) if same and was is not None else (_today(), last)  # a reworded reason does not make the numbers fresh
        doc.views[ref] = view
    return store.save(pid, doc)


def decide(pid: str, text: str) -> dict[str, Any]:
    doc, b = Portfolio(**store.get(pid)), panel.book(pid)
    doc.decisions.append(store.Decision(id=uuid.uuid4().hex[:12], date=b.dates[-1].date(), text=text.strip(), value=b.value, weights={r: round(float(w), 6) for r, w in zip(b.refs, b.weights)}))
    return store.save(pid, doc)


def forget_decision(pid: str, did: str) -> dict[str, Any]:
    doc = Portfolio(**store.get(pid))
    left = [d for d in doc.decisions if d.id != did]
    if len(left) == len(doc.decisions):
        raise KeyError("No such decision")
    doc.decisions = left
    return store.save(pid, doc)
