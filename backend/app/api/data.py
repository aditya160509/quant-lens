"""Names and name lists every lab's pickers read, under /api/labs/data."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.services.research import universes
from app.services.research.data_loader import available_symbols, static_sectors, us_equity_symbols

router = APIRouter(prefix="/labs/data", tags=["data"])


@router.get("/symbols")
def search_symbols(q: str = Query("", max_length=40), limit: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
    query = q.strip().upper().replace(".", "_").replace("-", "_")
    sectors = static_sectors()
    hits = [s for s in available_symbols() if s.startswith(query)] if query else []
    hits += [s for s in available_symbols() if query and query in s and s not in hits]
    return {"results": [{"ticker": s, "sector": sectors.get(s)} for s in hits[:limit]]}


@router.get("/universe")
def universe() -> dict[str, Any]:
    """US common equities in coverage order with their sector, for building custom universes in the UI."""
    sectors = static_sectors()
    return {"symbols": [{"ticker": s, "sector": sectors.get(s), "rank": i + 1} for i, s in enumerate(us_equity_symbols())]}


@router.get("/universes")
def list_universes() -> list[dict[str, Any]]:
    return universes.list_universes()
