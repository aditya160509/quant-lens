"""Names this lab found, handed to the Screener."""

from __future__ import annotations

import uuid
from typing import Any

from .pages import Ctx
from .pages.screen import facts_of


def to_screener(payload: dict[str, Any], name: str, pick: str) -> dict[str, Any]:
    from app.services.screener_v2.core.state import save_universe

    t = facts_of(Ctx("screen", payload))
    t = {"loud": lambda: t[t["place"] > 0.9], "quiet": lambda: t[t["place"] < 0.1], "all": lambda: t}[pick]()
    if t.empty:
        raise ValueError("No name is on that list now")
    save_universe(f"volatility-{uuid.uuid4().hex[:8]}", name, t.sort_values("place", ascending=False)["name"].tolist())
    return {"href": "/screener/screen", "said": f"{len(t):,} names, kept as the universe {name}"}

