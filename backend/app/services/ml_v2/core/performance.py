"""Shared numeric helpers for ML V2: rank IC, Sharpe, drawdown, payload normalisation, optional boosters."""

from __future__ import annotations

from typing import Any

from app.services.shared.metrics import max_drawdown, sharpe  # noqa: F401  (canonical; re-exported for this lab)


def _optional(module_name: str, attr: str) -> Any | None:
    try:
        return getattr(__import__(module_name, fromlist=[attr]), attr)
    except ImportError:
        return None


XGBOOST = _optional("xgboost", "XGBRegressor")
LGBM = _optional("lightgbm", "LGBMRegressor")
CATBOOST = _optional("catboost", "CatBoostRegressor")


def normalize_payload(
    payload: dict[str, Any] | None,
    *,
    defaults: dict[str, Any],
    aliases: dict[str, str] | None = None,
) -> dict[str, Any]:
    """P12 — One dict copy + one pass; no intermediate dicts."""
    out = defaults.copy()
    if not payload:
        return out
    al = aliases or {}
    for k, v in payload.items():
        if v is None:
            continue
        out[al.get(k, k)] = v
    return out
