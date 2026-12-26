"""A lab's numbers for assistants, read only: the Model Context Protocol, one request at a time."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any


def rpc(body: Mapping[str, Any], server: str, tools: Mapping[str, tuple[str, dict[str, Any], Any]]) -> dict[str, Any]:
    """One JSON-RPC 2.0 request. `tools` is what each says it does, what it takes, and what answers."""
    rid, method, params = body.get("id"), body.get("method"), body.get("params") or {}
    ok = lambda result: {"jsonrpc": "2.0", "id": rid, "result": result}
    if method == "initialize":
        return ok({"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": server, "version": "1"}})
    if method == "tools/list":
        return ok({"tools": [{"name": k, "description": said, "inputSchema": {"type": "object", "properties": schema}, "annotations": {"readOnlyHint": True}} for k, (said, schema, _) in tools.items()]})
    if method != "tools/call":
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
    if (name := params.get("name")) not in tools:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"Unknown tool {name}"}}
    try:
        got = tools[name][2](params.get("arguments") or {})
    except (KeyError, ValueError) as e:
        return ok({"content": [{"type": "text", "text": str(e.args[0]) if e.args else "Not found"}], "isError": True})
    return ok({"content": [{"type": "text", "text": got if isinstance(got, str) else json.dumps(got, default=str)}], "isError": False})
