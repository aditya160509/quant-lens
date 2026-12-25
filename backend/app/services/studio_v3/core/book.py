"""A set of strategies at fixed weights (P-20). It never changes once kept; other weights are another set. Portfolio opens each one as a saved portfolio on paper."""

from __future__ import annotations

import hashlib
import time

from . import store
from .backtest import Refusal


def freeze(members: list[dict], name: str, as_of: str | None, actor: str) -> dict:
    """members: [{strategy_id, version, weight}]; weights are normalised to sum to 1."""
    if len(members) < 2:
        raise Refusal("A book needs two or more strategies.", ["choose another"])
    total = sum(max(float(m["weight"]), 0.0) for m in members)
    if total <= 0:
        raise Refusal("Weights sum to zero.", ["give one a weight above zero"])
    today = time.strftime("%Y-%m-%d")
    rows = [{"strategy_id": m["strategy_id"], "version": int(m["version"]), "weight": max(float(m["weight"]), 0.0) / total} for m in members]
    bid = hashlib.sha256(repr(rows).encode()).hexdigest()[:12]
    book = {"id": bid, "name": name or "Portfolio book", "members": rows, "from": as_of or today, "backdated": bool(as_of and as_of < today), "at": time.time(), "actor": actor}
    store.kv_set(f"book:{bid}", book)
    store.kv_set("books", sorted({*store.kv_get("books", []), bid}))
    store.log(actor, "freeze_book", None, book)
    return book


def books() -> list[dict]:
    return [b for b in (store.kv_get(f"book:{i}") for i in store.kv_get("books", [])) if b]
