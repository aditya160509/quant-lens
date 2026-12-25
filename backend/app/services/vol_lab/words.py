"""The day in words, and the lab's numbers for assistants, read only."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from . import pages

SAID = {"now": ("vm_barometer", "vm_state", "vm_changed", "vm_world", "vm_mine", "vm_like"), "options": ("vx_curve", "vx_futures", "vx_family", "vx_premium"), "screen": ("vs_all", "vs_woken", "vs_due")}


def today(payload: Mapping[str, Any]) -> str:
    """What moved, how unusual it is and what is coming, in plain text: the leading figures of the cards that say so."""
    out: list[str] = []
    for page, cards in SAID.items():
        r = pages.run(page, payload, only=list(cards))
        m = r["meta"]
        if not out:
            out = [f"# Volatility, {m['as_of']}", ""]
        for key in cards:
            d = m["detail"].get(key)
            lines = [f"- {lead[1]}: {lead[0]}" for v in (d or {}).get("lead", {}).values() for lead in v.get("leads", [])] + [f"- {v['say']}" for v in (d or {}).get("lead", {}).values() if v.get("say")]
            if lines:
                out += [f"## {next(iter(pages.CARDS[key].outputs.values())).title}", "", *lines, ""]
    c = pages.answer(pages.Ctx("events", payload), "ve_calendar", {"days": 10})
    rows = c["tables"].get("ve_calendar", [])[:12]
    if rows:
        out += ["## Coming up", "", *(f"- {x['date']}: {x['what']}, {x['who']}, usually {x['size']:.1%}" for x in rows), ""]
    return "\n".join(out).strip() + "\n"


def _cards(a: Mapping[str, Any]) -> Any:
    return [{"page": f["id"][2:], "question": f["description"], "settings": [{k: i.get(k) for k in ("key", "label", "default", "unit") if i.get(k) not in (None, "")} for i in f["inputs"]], "cards": [{"card": c.key, "gives": [o.title for o in c.outputs.values()], "how": " ".join((c.run.__doc__ or "").split()), "options": [{"key": o.key, "label": o.label, "default": o.default, **({"one_of": [k for k, _ in o.choices]} if o.choices else {})} for o in c.opts]} for c in pages.CARDS.values() if c.page == f["id"][2:]]} for f in pages.manifest() if a.get("page") in (None, "", f["id"][2:])]


def _ask(a: Mapping[str, Any]) -> Any:
    card = str(a.get("card") or "")
    if card not in pages.CARDS:
        raise KeyError(f"There is no card called {card}. list_cards names them")
    c = pages.CARDS[card]
    got = pages.answer(pages.Ctx(c.page, a.get("settings") or {}), card, a.get("options") or {})
    return {"how": " ".join((c.run.__doc__ or "").split()), "found": {k: v for k, v in got["detail"].get(card, {}).items() if k != "draw"}, "tables": {k: {"rows": v[:200], "of": len(v)} for k, v in got["tables"].items()}, "options": got["options"]}


_SET = {"type": "object", "description": "Settings of the page, by key. `name` is a ticker or a mix such as 0.6 SPY + 0.4 TLT; `chain` is whose options, such as NIFTY or BTC"}
TOOLS: dict[str, tuple[str, dict[str, Any], Any]] = {
    "list_cards": ("Every page of the volatility lab with its settings and cards, and how each card is worked out.", {"page": {"type": "string"}}, _cards),
    "ask": ("One card's answer, with the numbers the page shows.", {"card": {"type": "string"}, "settings": _SET, "options": {"type": "object"}}, _ask),
    "today": ("The day in words: how nervous the market is, what changed, what is coming.", {"settings": _SET}, lambda a: today(a.get("settings") or {})),
}


def rpc(body: Mapping[str, Any]) -> dict[str, Any]:
    """One request of the Model Context Protocol (JSON-RPC 2.0). Nothing here changes anything that is kept."""
    rid, method, params = body.get("id"), body.get("method"), body.get("params") or {}
    ok = lambda result: {"jsonrpc": "2.0", "id": rid, "result": result}
    if method == "initialize":
        return ok({"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "volatility-lab", "version": "1"}})
    if method == "tools/list":
        return ok({"tools": [{"name": k, "description": said, "inputSchema": {"type": "object", "properties": schema}, "annotations": {"readOnlyHint": True}} for k, (said, schema, _) in TOOLS.items()]})
    if method != "tools/call":
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
    if (name := params.get("name")) not in TOOLS:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"Unknown tool {name}"}}
    try:
        got = TOOLS[name][2](params.get("arguments") or {})
    except (KeyError, ValueError) as e:
        return ok({"content": [{"type": "text", "text": str(e.args[0]) if e.args else "Not found"}], "isError": True})
    return ok({"content": [{"type": "text", "text": got if isinstance(got, str) else json.dumps(got, default=str)}], "isError": False})
