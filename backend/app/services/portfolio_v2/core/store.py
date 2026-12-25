"""Saved portfolios, own return series and the count of mixes tried, in one SQLite file."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .data_loader import BACKEND_DATA

DB_PATH = BACKEND_DATA / "portfolio_v2" / "portfolios.sqlite"
_LOCK = threading.Lock()
_SCHEMA = """
CREATE TABLE IF NOT EXISTS portfolios (id TEXT PRIMARY KEY, name TEXT NOT NULL, doc TEXT NOT NULL, created REAL, updated REAL, trashed REAL);
CREATE TABLE IF NOT EXISTS series (id TEXT PRIMARY KEY, name TEXT NOT NULL, doc TEXT NOT NULL, created REAL);
CREATE TABLE IF NOT EXISTS tries (portfolio TEXT, hash TEXT, sharpe REAL, at REAL, PRIMARY KEY (portfolio, hash));
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, portfolio TEXT, doc TEXT, at REAL);
CREATE INDEX IF NOT EXISTS history_of ON history (portfolio, id);
"""
TRASH_DAYS = 30
KINDS = ("buy", "sell", "dividend", "interest", "deposit", "withdraw", "fee", "tax", "open")


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


class Holding(_Model):
    """`ref` is a ticker, `s:<strategy id>`, `p:<portfolio id>` or `x:<series id>`. A holding has shares, or a weight in a portfolio kept by weights."""

    ref: str = Field(min_length=1, max_length=80)
    shares: float | None = Field(None, ge=-1e12, le=1e12)
    amount: float | None = Field(None, ge=-1e13, le=1e13)  # money; turned into shares when saved
    weight: float | None = Field(None, ge=-10, le=10)
    cost: float | None = Field(None, ge=0, le=1e9)  # paid for each share
    target: float | None = Field(None, ge=-10, le=10)
    group: str = Field("", max_length=60)
    account: str = Field("", max_length=60)
    tags: list[str] = Field(default_factory=list, max_length=20)  # any words of the reader's own
    start: date | None = None  # counts from this day on; for a strategy
    off: bool = False
    vol: float | None = Field(None, ge=0, le=2)  # own volatility target; for a strategy
    rule: Literal["", "never_sell", "never_buy", "leave"] = ""  # what orders may do with it


class Trade(_Model):
    id: str = Field("", max_length=64)
    date: date
    kind: Literal[KINDS]
    ref: str = Field("", max_length=80)
    shares: float = Field(0, ge=0, le=1e12)
    price: float = Field(0, ge=0, le=1e9)
    amount: float = Field(0, ge=0, le=1e13)
    fee: float = Field(0, ge=0, le=1e9)
    split: float = Field(1, gt=0, le=1000)  # shares today for each share then
    cost: float | None = Field(None, ge=0, le=1e9)  # paid for each share that was already held when the record opens
    since: date | None = None  # when the shares were first bought, where that is not the day of this row
    account: str = Field("", max_length=60)


class Guard(_Model):
    """The reader's own limits; None is off."""

    holding: float | None = Field(None, gt=0, le=10)
    group: float | None = Field(None, gt=0, le=10)
    vol: float | None = Field(None, gt=0, le=5)
    loss: float | None = Field(None, gt=0, le=1)  # 95% daily loss
    fall: float | None = Field(None, gt=0, le=1)  # from the highest value
    beta: float | None = Field(None, gt=0, le=10)
    band: float = Field(0.05, gt=0, le=1)  # how far a weight may be from its target
    own: dict[str, float] = Field(default_factory=dict, max_length=50)  # the reader's own measures, by name


class Measure(_Model):
    """A figure of the reader's own."""

    name: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=2000)
    unit: Literal["pct", "ratio", "money", "count"] = "ratio"
    days: int = Field(756, ge=0, le=10_000)  # 0 is every day there is
    better: Literal["more", "less"] = "more"
    headline: bool = False
    column: bool = False


class View(_Model):
    """What the reader expects of one holding, and what would prove it wrong."""

    good: float | None = Field(None, gt=0, le=1e9)  # price if right
    likely: float | None = Field(None, gt=0, le=1e9)
    bad: float | None = Field(None, ge=0, le=1e9)  # price if wrong
    p_good: float = Field(0.3, ge=0, le=1)
    p_bad: float = Field(0.2, ge=0, le=1)
    months: int = Field(12, ge=1, le=120)
    why: str = Field("", max_length=2000)
    wrong: str = Field("", max_length=300)  # a formula on its price; true means the idea has failed
    look: date | None = None  # look again on this day
    at: date | None = None  # when it was written, set by the server
    price: float | None = None  # the price then


class Decision(_Model):
    """What was decided on a day, with the portfolio as it was."""

    id: str = Field("", max_length=32)
    date: date
    text: str = Field(min_length=1, max_length=2000)
    value: float = 0
    weights: dict[str, float] = Field(default_factory=dict, max_length=500)


class Paper(_Model):
    """A portfolio followed from a day on with the weights and strategy versions it had when it was started."""

    since: date
    started: date
    weights: dict[str, float] = Field(max_length=500)


class Portfolio(_Model):
    name: str = Field(min_length=1, max_length=80)
    value: float = Field(100_000, gt=0, le=1e13)  # what a portfolio kept by weights is worth
    cash: float = Field(0, ge=-1e13, le=1e13)
    cash_target: float | None = Field(None, ge=-5, le=1)
    benchmark: str = Field("SPY", min_length=1, max_length=80)
    holdings: list[Holding] = Field(default_factory=list, max_length=500)
    trades: list[Trade] = Field(default_factory=list, max_length=20_000)
    limits: Guard = Field(default_factory=Guard)
    paper: Paper | None = None
    views: dict[str, View] = Field(default_factory=dict, max_length=500)
    past_views: list[tuple[str, View]] = Field(default_factory=list, max_length=5000)  # what was thought before, to be judged one day
    decisions: list[Decision] = Field(default_factory=list, max_length=2000)

    @field_validator("name")
    @classmethod
    def _trim(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Give the portfolio a name")
        return v.strip()

    @property
    def by_weight(self) -> bool:
        return any(h.weight is not None for h in self.holdings)


@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        try:
            con.executescript(_SCHEMA)
            yield con
            con.commit()
        finally:
            con.close()


class Changed(ValueError):
    """Someone else saved this portfolio since it was opened."""


def _row(r: sqlite3.Row) -> dict[str, Any]:
    return {"id": r["id"], "created": r["created"], "updated": r["updated"], **json.loads(r["doc"]), "name": r["name"]}


def listing(trashed: bool = False) -> list[dict[str, Any]]:
    with db() as con:
        con.execute("DELETE FROM portfolios WHERE trashed < ?", (time.time() - TRASH_DAYS * 86400,))
        rows = con.execute(f"SELECT * FROM portfolios WHERE trashed IS {'NOT ' if trashed else ''}NULL ORDER BY created DESC").fetchall()
    return [_row(r) for r in rows]


def get(pid: str) -> dict[str, Any]:
    if "@" in pid:
        raise ValueError("This is one account of a portfolio. Open the whole portfolio to change it.")
    with db() as con:
        r = con.execute("SELECT * FROM portfolios WHERE id = ?", (pid,)).fetchone()
    if r is None:
        raise KeyError("No such portfolio")
    return _row(r)


def create(doc: Portfolio, pid: str = "") -> dict[str, Any]:
    pid, now = pid or uuid.uuid4().hex[:12], time.time()
    with db() as con:
        con.execute("INSERT INTO portfolios VALUES (?,?,?,?,?,NULL)", (pid, doc.name, doc.model_dump_json(), now, now))
    return get(pid)


KEPT = 100  # versions of each portfolio


def save(pid: str, doc: Portfolio, seen: float | None = None, step: str = "") -> dict[str, Any]:
    """Replace a portfolio. `seen` is the `updated` the caller started from; a newer one is refused."""
    with db() as con:
        r = con.execute("SELECT updated, doc FROM portfolios WHERE id = ?", (pid,)).fetchone()
        if r is None:
            raise KeyError("No such portfolio")
        if seen is not None and abs(r["updated"] - seen) > 1e-3:
            raise Changed("This portfolio was changed somewhere else. Reload it first.")
        text = doc.model_dump_json()
        if text != r["doc"] and step != "undo":
            con.execute("INSERT INTO history (portfolio, doc, at) VALUES (?,?,?)", (pid, r["doc"], r["updated"]))
            con.execute("DELETE FROM history WHERE portfolio = ? AND id NOT IN (SELECT id FROM history WHERE portfolio = ? ORDER BY id DESC LIMIT ?)", (pid, pid, KEPT))
        if step == "":
            con.execute("DELETE FROM kv WHERE key = ?", (f"undone:{pid}",))
        con.execute("UPDATE portfolios SET name = ?, doc = ?, updated = ? WHERE id = ?", (doc.name, doc.model_dump_json(), max(time.time(), r["updated"] + 0.01), pid))
    return get(pid)


def undo(pid: str) -> dict[str, Any]:
    """Back to the version before the last change. The one left can be brought back with `redo` until something else is saved."""
    with db() as con:
        r = con.execute("SELECT * FROM history WHERE portfolio = ? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        now = con.execute("SELECT doc FROM portfolios WHERE id = ?", (pid,)).fetchone()
        if now is None:
            raise KeyError("No such portfolio")
        if r is None:
            raise ValueError("There is nothing to undo")
        con.execute("DELETE FROM history WHERE id = ?", (r["id"],))
    left = kv(f"undone:{pid}") or []
    kv(f"undone:{pid}", [*left, json.loads(now["doc"])][-KEPT:])
    return save(pid, Portfolio(**json.loads(r["doc"])), step="undo")


def redo(pid: str) -> dict[str, Any]:
    left = kv(f"undone:{pid}") or []
    if not left:
        raise ValueError("There is nothing to bring back")
    got = save(pid, Portfolio(**left[-1]), step="redo")
    kv(f"undone:{pid}", left[:-1])
    return got


def steps(pid: str) -> dict[str, int]:
    """How many changes can be undone, and how many brought back."""
    with db() as con:
        n = con.execute("SELECT COUNT(*) AS n FROM history WHERE portfolio = ?", (pid,)).fetchone()["n"]
    return {"undo": n, "redo": len(kv(f"undone:{pid}") or [])}


def version(pid: str, at: float) -> dict[str, Any] | None:
    """The portfolio as it was saved at a moment, or None before the first version still kept."""
    with db() as con:
        now = con.execute("SELECT * FROM portfolios WHERE id = ?", (pid,)).fetchone()
        if now is not None and now["updated"] <= at:
            return json.loads(now["doc"])
        r = con.execute("SELECT doc FROM history WHERE portfolio = ? AND at <= ? ORDER BY id DESC LIMIT 1", (pid, at)).fetchone()
    return json.loads(r["doc"]) if r else None


def trash(pid: str, back: bool = False) -> None:
    get(pid)
    with db() as con:
        con.execute("UPDATE portfolios SET trashed = ? WHERE id = ?", (None if back else time.time(), pid))


def add_series(name: str, dates: list[str], returns: list[float]) -> dict[str, Any]:
    sid = uuid.uuid4().hex[:12]
    with db() as con:
        con.execute("INSERT INTO series VALUES (?,?,?,?)", (sid, name[:80], json.dumps({"dates": dates, "returns": returns}), time.time()))
    return {"id": sid, "name": name[:80], "from": dates[0], "to": dates[-1], "days": len(dates)}


def series(sid: str) -> dict[str, Any]:
    with db() as con:
        r = con.execute("SELECT * FROM series WHERE id = ?", (sid,)).fetchone()
    if r is None:
        raise KeyError("No such return series")
    return {"id": sid, "name": r["name"], **json.loads(r["doc"])}


def all_series() -> list[dict[str, Any]]:
    with db() as con:
        return [{"id": r["id"], "name": r["name"]} for r in con.execute("SELECT id, name FROM series ORDER BY created DESC")]


def count_tries(pid: str, tried: list[tuple[str, float]]) -> list[float]:
    """Add the mixes just tried for a portfolio and give back the daily Sharpe ratios of all of them. The same mix twice counts once."""
    now = time.time()
    with db() as con:
        con.executemany("INSERT OR REPLACE INTO tries VALUES (?,?,?,?)", [(pid, h, s, now) for h, s in tried])
        return [r["sharpe"] for r in con.execute("SELECT sharpe FROM tries WHERE portfolio = ?", (pid,))]


def kv(key: str, value: Any = None) -> Any:
    """Read a note, or write one when a value is given."""
    with db() as con:
        if value is not None:
            con.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value)))
            return value
        r = con.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return json.loads(r["value"]) if r else None


def drop(key: str) -> None:
    with db() as con:
        con.execute("DELETE FROM kv WHERE key = ?", (key,))


TEMPLATES: list[tuple[str, list[tuple[tuple[str, ...], float, str]]]] = [
    ("60/40", [(("SPY", "VTI"), 0.6, "Shares"), (("AGG", "BND"), 0.4, "Bonds")]),
    ("Three funds", [(("VTI", "SPY"), 0.5, "Shares"), (("VXUS", "EFA"), 0.3, "Shares"), (("BND", "AGG"), 0.2, "Bonds")]),
    ("All weather", [(("VTI", "SPY"), 0.3, "Shares"), (("TLT",), 0.4, "Bonds"), (("IEF",), 0.15, "Bonds"), (("GLD",), 0.075, "Real assets"), (("DBC", "GSG", "USO"), 0.075, "Real assets")]),
    ("Permanent", [(("SPY", "VTI"), 0.25, "Shares"), (("TLT",), 0.25, "Bonds"), (("GLD",), 0.25, "Real assets"), (("BIL", "SHY"), 0.25, "Cash")]),
    ("Golden butterfly", [(("VTI", "SPY"), 0.2, "Shares"), (("IJS", "IWM"), 0.2, "Shares"), (("TLT",), 0.2, "Bonds"), (("SHY", "BIL"), 0.2, "Bonds"), (("GLD",), 0.2, "Real assets")]),
    ("Equal sectors", [((s,), 1 / 11, g) for s, g in (("XLB", "Materials"), ("XLC", "Communication"), ("XLE", "Energy"), ("XLF", "Financials"), ("XLI", "Industrials"), ("XLK", "Technology"), ("XLP", "Staples"), ("XLRE", "Real estate"), ("XLU", "Utilities"), ("XLV", "Health care"), ("XLY", "Consumer"))]),
]


def templates(known: set[str]) -> list[dict[str, Any]]:
    """Ready-made portfolios, each with the first fund of every slot that has prices here. One with an empty slot is left out."""
    out = []
    for name, slots in TEMPLATES:
        picks = [next((r for r in refs if r in known), None) for refs, _, _ in slots]
        if None not in picks:
            out.append({"name": name, "holdings": [{"ref": r, "weight": w, "target": w, "group": g} for r, (_, w, g) in zip(picks, slots)]})
    return out
