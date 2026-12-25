"""Alerts on a price, seen here whether or not a chart is open, as long as this server runs. Alerts on studies, scripts and drawings are seen by the chart that shows them, which reports them."""

from __future__ import annotations

import time
from threading import Lock, Thread
from typing import Any

from . import keep, names, yahoo

SIGNS = {"crossing": "crosses", "up": "crosses up through", "down": "crosses down through", "above": "is above", "below": "is below", "rises": "rises by", "falls": "falls by", "inside": "enters", "outside": "leaves"}
LOG = "alert-log"
_LAST: dict[str, float] = {}  # the price each alert saw before
_LOCK = Lock()
_RUNNING = False


def said(a: dict[str, Any]) -> str:
    c, v = a.get("when", "crossing"), a.get("value")
    tail = f"{a.get('low')} to {a.get('high')}" if c in ("inside", "outside") else f"{v:g}%" if c in ("rises", "falls") else f"{v:g}" if isinstance(v, int | float) else ""
    return f"{a.get('symbol', '')} {SIGNS.get(c, c)} {tail}".strip()


def hits(a: dict[str, Any], was: float | None, now: float) -> bool:
    """Whether a price moving from `was` to `now` sets it off."""
    c, v = a.get("when", "crossing"), a.get("value")
    if c in ("inside", "outside"):
        lo, hi = sorted((float(a["low"]), float(a["high"])))
        there = lo <= now <= hi
        return was is not None and there == (c == "inside") and (lo <= was <= hi) != there
    if not isinstance(v, int | float):
        return False
    if c in ("rises", "falls"):
        base = a.get("base") or was
        return bool(base) and (now / base - 1 >= v / 100 if c == "rises" else now / base - 1 <= -v / 100)
    if c == "above":
        return now > v
    if c == "below":
        return now < v
    if was is None:
        return False
    up, down = was < v <= now, was > v >= now
    return up if c == "up" else down if c == "down" else up or down


def log() -> list[dict[str, Any]]:
    try:
        return keep.one(LOG)["doc"]["rows"]
    except KeyError:
        return []


def fire(kid: str, price: float | None, words: str) -> dict[str, Any]:
    k = keep.one(kid)
    a, now = k["doc"], time.time()
    if not a.get("on", True):
        return k
    row = {"id": kid, "at": now, "symbol": a.get("symbol", ""), "tf": a.get("tf", ""), "price": price, "said": a.get("message") or words or said(a)}
    keep.save("note", LOG, {"rows": [row, *log()][:300]}, LOG)
    a = a | {"fired": a.get("fired", 0) + 1, "last": now, "on": a.get("again", False)}
    return keep.save("alert", k["name"], a, kid)


def clear() -> None:
    keep.save("note", LOG, {"rows": []}, LOG)


def _check() -> None:
    """Looks once at the prices of every live price alert."""
    live = [k for k in keep.listing("alert", whole=True) if k["doc"].get("on", True) and k["doc"].get("source", "price") == "price"]
    now = time.time()
    for k in live:
        if (until := k["doc"].get("until")) and until < now:
            keep.save("alert", k["name"], k["doc"] | {"on": False, "ended": True}, k["id"])
    asked = sorted({names.clean(k["doc"]["symbol"]) for k in live if k["doc"].get("symbol")})
    q = yahoo.quotes([s for s in asked if not s.startswith(names.LINES)]) if asked else {}
    for k in live:
        x = q.get(names.clean(k["doc"].get("symbol", "")))
        if not x:
            continue
        was, _LAST[k["id"]] = _LAST.get(k["id"], k["doc"].get("seen")), x["last"]
        if k["doc"].get("again") and now - k["doc"].get("last", 0) < 60 * max(float(k["doc"].get("rest", 60)), 1):
            continue
        if hits(k["doc"], was, x["last"]):
            fire(k["id"], x["last"], said(k["doc"]))


def _keep_looking() -> None:
    global _RUNNING
    while True:
        try:
            _check()
        except (OSError, ValueError, KeyError):
            pass
        if not any(k["doc"].get("on", True) for k in keep.listing("alert", whole=True)):
            _RUNNING = False
            return
        time.sleep(60)


def look() -> dict[str, Any]:
    global _RUNNING
    with _LOCK:
        if not _RUNNING and any(k["doc"].get("on", True) for k in keep.listing("alert", whole=True)):
            _RUNNING = True
            Thread(target=_keep_looking, daemon=True).start()
    return {"alerts": [k | {"said": said(k["doc"])} for k in keep.listing("alert", whole=True)], "log": log()}
