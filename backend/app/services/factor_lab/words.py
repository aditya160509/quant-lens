"""The day in words: what moved, what it did to the reader, and what is unusual. For a page, for paper, or for an assistant."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import pages

NEWS = {"line": "crossed a line of yours"}


def today(payload: Mapping[str, Any]) -> str:
    """The Overview in plain text."""
    r = pages.run("now", payload, only=["f_ranked", "f_mine", "f_news", "f_swings", "f_crowd", "f_cheap", "f_alerts"])
    t, d, m = r["tables"], r["meta"]["detail"], r["meta"]
    pct = lambda v: f"{v:+.1%}"
    out = [f"# Factors, {m['as_of']}", ""]
    rows = sorted(t.get("f_ranked", []), key=lambda x: -x["made"])
    if rows:
        out += ["## What moved over the last month", "", *(f"- {x['name']}: {pct(x['made'])}" for x in rows[:5]), "- ...", *(f"- {x['name']}: {pct(x['made'])}" for x in rows[-5:]), ""]
    if mine := d.get("f_mine"):
        out += [f"## What it did to {mine.get('name', 'you')}", "", f"The factors it holds added {pct(mine['all'])} over the last week.", *(f"- {x['said'].rstrip('.')}: {x['made']:+.2%}" for x in t.get("f_mine", [])[:5]), ""]
    odd = [x["what"] if x["what"].endswith(".") else f"{x['what']}." for x in t.get("f_news", [])]
    wild = [x["name"] for x in t.get("f_swings", []) if x.get("share", 0) > 0.9]
    odd += [f"{len(wild)} factors swing more than on 90% of earlier days: {', '.join(wild[:6])}."] if wild else []
    if c := d.get("f_cheap"):
        odd.append(f"{c['cheapest']} is cheaper than in {c['cheapest_share']:.0%} of its past; {c['dearest']} is dearer than in {1 - c['dearest_share']:.0%}.")
    full = [x["name"] for x in t.get("f_crowd", []) if x.get("score", 0) > 1.5]
    odd += [f"Most crowded: {', '.join(full[:5])}."] if full else []
    on = [x["name"] for x in t.get("f_alerts", []) if x.get("on")]
    odd += [f"Past a line you set: {', '.join(on)}."] if on else []
    if odd:
        out += ["## What is unusual", "", *(f"- {x}" for x in odd), ""]
    return "\n".join([*out, *(f"Note: {x}" for x in m["research_caveats"])]).strip() + "\n"


# --- for assistants: read only ------------------------------------------------


def _cards(a: Mapping[str, Any]) -> Any:
    return [{"page": f["id"][2:], "question": f["description"], "settings": [{k: i.get(k) for k in ("key", "label", "default", "unit") if i.get(k) not in (None, "")} for i in f["inputs"]], "cards": [{"card": c.key, "gives": [o.title for o in c.outputs.values()], "how": pages.how_of(c.key), "options": [{"key": o.key, "label": o.label, "default": o.default} for o in c.opts]} for c in pages.CARDS.values() if c.page == f["id"][2:]]} for f in pages.manifest() if not a.get("page") or f["id"][2:] == a["page"]]


def _factors(a: Mapping[str, Any]) -> Any:
    words = str(a.get("q") or "").lower().split()
    keys = [*pages.library.ALL, *pages.published.factors("india" if a.get("where") == "india" else "usa")]
    rows = ({k: v for k, v in pages.about(key).items() if k in ("key", "name", "theme", "says", "paper", "year", "ours")} for key in keys)
    return [r for r in rows if all(w in f"{r['key']} {r['name']} {r['theme']} {r['paper']}".lower() for w in words)][:100]


def _ask(a: Mapping[str, Any]) -> Any:
    card = str(a.get("card") or "")
    if card not in pages.CARDS:
        raise KeyError(f"There is no card called {card}. list_cards names them")
    page = pages.CARDS[card].page
    got = pages.answer(pages.Ctx(page, a.get("settings") or {}), card, a.get("options") or {})
    return {"how": pages.how_of(card), "found": got["detail"].get(card), "tables": {k: {"rows": v[:200], "of": len(v)} for k, v in got["tables"].items()}, "options": got["options"]}


def _page(a: Mapping[str, Any]) -> Any:
    page = str(a.get("page") or "now")
    if page not in pages.PAGES:
        raise KeyError(f"There is no page called {page}: {', '.join(pages.PAGES)}")
    r = pages.run(page, a.get("settings") or {})
    return {"headline": r["meta"]["headline"], "limits": r["meta"]["research_caveats"], "as_of": r["meta"]["as_of"], "figures": r["meta"]["figures"], "found": r["meta"]["detail"], "not_answered": r["meta"]["refused"], "files": r["meta"]["files"]}


_SET = {"type": "object", "description": "Settings of the page, by key. `factor` is a factor's key; `list` is tickers with weights, such as AAPL 40, MSFT 60"}
TOOLS: dict[str, tuple[str, dict[str, Any], Any]] = {
    "list_cards": ("Every page of the factor lab with its settings and cards, and how each card is worked out.", {"page": {"type": "string"}}, _cards),
    "list_factors": ("Factors by key: those built here and the published ones.", {"q": {"type": "string"}, "where": {"type": "string", "enum": ["usa", "india"]}}, _factors),
    "ask": ("One card's answer, with the numbers the page shows.", {"card": {"type": "string"}, "settings": _SET, "options": {"type": "object"}}, _ask),
    "page": ("What a whole page found: its headline, main figures and what it could not answer.", {"page": {"type": "string"}, "settings": _SET}, _page),
    "today": ("The day in words: what moved, what it did to a portfolio, what is unusual.", {"settings": _SET}, lambda a: today(a.get("settings") or {})),
}


def rpc(body: Mapping[str, Any]) -> dict[str, Any]:
    """One request of the Model Context Protocol (JSON-RPC 2.0). Nothing here changes anything that is kept."""
    import json

    rid, method, params = body.get("id"), body.get("method"), body.get("params") or {}
    ok = lambda result: {"jsonrpc": "2.0", "id": rid, "result": result}
    if method == "initialize":
        return ok({"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "factor-lab", "version": "1"}})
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
