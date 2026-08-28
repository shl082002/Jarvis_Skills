#!/usr/bin/env python3
"""MCP facade v0 — stdio JSON-RPC over cockpit substrate (thin, no business logic)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


def _api_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "api"


def _workroom() -> Path:
    wr = os.environ.get("JARVIS_WORKROOM", "").strip()
    if wr:
        return Path(wr).expanduser()
    for parent in Path.cwd().parents:
        candidate = parent / ".jarvis"
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parents[3] / ".jarvis"


def _kit_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _tools() -> list[dict[str, Any]]:
    return [
        {
            "name": "recall",
            "description": "FTS search over brain.db (workroom + kit + chronicle)",
            "inputSchema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
        {
            "name": "get_next_work",
            "description": "Atomically claim the next queued work order",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string"},
                    "holder": {"type": "string"},
                },
            },
        },
        {
            "name": "get_state",
            "description": "Snapshot tasks, runs, dispatch inbox, stale tracker flag",
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]


def _handle_tool(name: str, arguments: dict[str, Any]) -> Any:
    api = _api_dir()
    sys.path.insert(0, str(api))
    wr = _workroom()
    kit = _kit_root()

    if name == "recall":
        from brain import recall, reindex

        query = str(arguments.get("query") or "").strip()
        if not (wr / "brain.db").is_file():
            reindex(wr, kit_root=kit, project_root=wr.parent)
        return recall(wr, query, limit=10)

    if name == "get_next_work":
        from work_orders import claim_work_order

        kind = arguments.get("kind")
        holder = str(arguments.get("holder") or "mcp-client")
        return claim_work_order(wr, holder=holder, kind=str(kind) if kind else None)

    if name == "get_state":
        from dispatch import read_dispatch
        from store import derive_occasion, list_runs, list_tasks
        from tracker_sync import tracker_is_stale

        tasks = list_tasks(wr)
        runs = list_runs(wr)
        return {
            "tasks": tasks,
            "runs": runs,
            "occasion": derive_occasion(tasks, runs),
            "dispatch": read_dispatch(wr),
            "stale_tracker": tracker_is_stale(wr),
        }

    raise ValueError(f"unknown tool: {name}")


def _respond(msg_id: Any, result: Any = None, error: str | None = None) -> None:
    if error:
        payload = {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32000, "message": error}}
    else:
        payload = {"jsonrpc": "2.0", "id": msg_id, "result": result}
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        if method == "initialize":
            _respond(
                msg_id,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "jarvis-mcp", "version": "0.1.0"},
                },
            )
            continue

        if method == "tools/list":
            _respond(msg_id, {"tools": _tools()})
            continue

        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            try:
                content = _handle_tool(str(name), arguments)
                _respond(msg_id, {"content": [{"type": "text", "text": json.dumps(content, indent=2)}]})
            except Exception as exc:  # noqa: BLE001 — MCP error surface
                _respond(msg_id, error=str(exc))
            continue

        if method == "notifications/initialized":
            continue

        if msg_id is not None:
            _respond(msg_id, error=f"unsupported method: {method}")


if __name__ == "__main__":
    main()
