"""Two finished runs side by side: what was set differently, what each statistic became, and the trades that only one of them has, with the money each made."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import analyse, edge

RULES = {"entry_long": "Buy when", "exit_long": "Sell when", "entry_short": "Short when", "exit_short": "Cover when", "score": "Ranked by", "market_filter": "Market rule", "scale_in": "Add when", "frequency": "Entries", "defensive": "Defensive name", "code": "Python code"}


def _flat(d: dict, before: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        out |= _flat(v, f"{before}{k} ") if isinstance(v, dict) else {f"{before}{k}": v}
    return out


def settings(a: dict, b: dict) -> list[dict]:
    """Every setting of the strategy or the run that is not the same."""
    rows, said = [], lambda v: ", ".join(map(str, v)) if isinstance(v, list) else "" if v is None else str(v)
    one, two = a["meta"], b["meta"]
    pairs = [("Strategy", one["strategy"]["name"], two["strategy"]["name"]), ("Version", one["strategy"]["version"], two["strategy"]["version"]), ("Prices", one.get("data_version"), two.get("data_version")), ("Engine", one.get("engine_version"), two.get("engine_version")), ("Days", " to ".join(one["period"]), " to ".join(two["period"]))]
    sa, sb = one.get("spec") or {}, two.get("spec") or {}
    pairs += [(word, sa.get(k), sb.get(k)) for k, word in RULES.items()]
    value = lambda p: p.get("value") if isinstance(p, dict) else p
    params = [{k: value(v) for k, v in (s.get("params") or {}).items()} for s in (sa, sb)]
    pairs += [(f"Setting {k}", params[0].get(k), params[1].get(k)) for k in dict.fromkeys([*params[0], *params[1]])]
    for part, word in (("exits", "Exit"), ("sizing", "Size"), ("risk", "Limit")):
        x, y = sa.get(part) or {}, sb.get(part) or {}
        pairs += [(f"{word} {k.replace('_', ' ')}", x.get(k), y.get(k)) for k in dict.fromkeys([*x, *y])]
    x, y = _flat(one.get("settings") or {}), _flat(two.get("settings") or {})
    pairs += [(k.replace("_", " ").capitalize(), x.get(k), y.get(k)) for k in dict.fromkeys([*x, *y])]
    for name, p, q in pairs:
        if (p or None) != (q or None):
            rows.append({"setting": name, "this": "changed" if name == "Python code" else said(p), "other": "changed" if name == "Python code" else said(q)})
    return rows


def trades(a: list[dict], b: list[dict]) -> list[dict]:
    """The two lists matched: the same entry in the same name first, then entries in it whose days overlap. What is left belongs to one run alone."""
    left: dict[tuple, list[int]] = {}
    for i, t in enumerate(b):
        left.setdefault((t["symbol"], t["side"]), []).append(i)
    pair: dict[int, int] = {}
    free = {k: set(v) for k, v in left.items()}
    for exact in (True, False):
        for i, t in enumerate(a):
            if i in pair:
                continue
            key = (t["symbol"], t["side"])
            fits = [j for j in left.get(key, []) if j in free[key] and (b[j]["entry_date"] == t["entry_date"] if exact else b[j]["entry_date"] <= t["exit_date"] and b[j]["exit_date"] >= t["entry_date"])]
            if fits:
                j = fits[0] if exact else min(fits, key=lambda j: abs(pd.Timestamp(b[j]["entry_date"]) - pd.Timestamp(t["entry_date"])))
                pair[i] = j
                free[key].discard(j)
    rows = []
    for i, t in enumerate(a):
        o = b[pair[i]] if i in pair else None
        same = o is not None and o["entry_date"] == t["entry_date"] and o["exit_date"] == t["exit_date"]
        rows.append({"symbol": t["symbol"], "side": t["side"], "entry_date": t["entry_date"], "exit_date": t["exit_date"], "in": "This run only" if o is None else "Both" if same else "Both, moved", "pnl": t["pnl"], "return": t["return"],
                     "other_pnl": o["pnl"] if o else None, "other_return": o["return"] if o else None, "other_entry": o["entry_date"] if o else None, "other_exit": o["exit_date"] if o else None, "gap": t["pnl"] - (o["pnl"] if o else 0.0)})
    for j in (j for v in free.values() for j in v):
        t = b[j]
        rows.append({"symbol": t["symbol"], "side": t["side"], "entry_date": t["entry_date"], "exit_date": t["exit_date"], "in": "Other run only", "pnl": None, "return": None, "other_pnl": t["pnl"], "other_return": t["return"], "other_entry": t["entry_date"], "other_exit": t["exit_date"], "gap": -t["pnl"]})
    return sorted(rows, key=lambda r: -abs(r["gap"]))


def compare(a: dict, b: dict) -> dict:
    ta, tb = ([t for t in r["tables"].get("trades") or [] if t["exit_reason"] != analyse.OPEN] for r in (a, b))
    rows = trades(ta, tb)
    groups = [{"in": k, "trades": len(x), "pnl": sum(r["pnl"] or 0.0 for r in x), "other_pnl": sum(r["other_pnl"] or 0.0 for r in x), "gap": sum(r["gap"] for r in x)} for k in ("Both", "Both, moved", "This run only", "Other run only") if (x := [r for r in rows if r["in"] == k])]
    lines = [pd.Series({pd.Timestamp(p["date"]): p["strategy"] for p in r["charts"]["equity_curve"]}, dtype=float) for r in (a, b)]
    both = pd.concat(lines, axis=1, keys=["this", "other"], join="inner").dropna()
    out: dict[str, Any] = {"settings": settings(a, b), "statistics": [{"metric": k, "this": v, "other": b["meta"]["metrics"].get(k)} for k, v in a["meta"]["metrics"].items()], "trades": rows[:5000], "groups": groups, "line": [], "better": None, "together": None,
                           "names": [a["meta"]["headline"], b["meta"]["headline"]]}
    if len(both) > 60:
        grown = both / both.iloc[0]
        step = max(1, len(grown) // 700)
        out["line"] = [{"date": str(i.date()), "this": float(r.this), "other": float(r.other)} for i, r in grown.iloc[sorted({*range(0, len(grown), step), len(grown) - 1})].iterrows()]
        r = both.pct_change().dropna().to_numpy()
        pick = edge._blocks(np.random.default_rng(71), len(r), 1000, 10)
        level = lambda x: np.divide(x.mean(1), x.std(1), out=np.zeros(len(x)), where=x.std(1) > 1e-12)
        gap = np.concatenate([level(r[pick[i:i + 250], 0]) - level(r[pick[i:i + 250], 1]) for i in range(0, 1000, 250)])
        out["better"] = float((gap > 0).mean() + (gap == 0).mean() / 2)
        out["together"] = float(np.corrcoef(r.T)[0, 1]) if r.std(0).min() > 1e-12 else None
    return out
