"""Human mission timeline projection. Raw provider events remain untouched."""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Mapping

TRACE_LIMIT = 300
TEXT_LIMIT = 2400
COMMAND_LIMIT = 180


def _params(event: Mapping[str, Any]) -> Mapping[str, Any]:
    normalized = event.get("payload")
    if not isinstance(normalized, Mapping):
        return {}
    raw = normalized.get("payload")
    if not isinstance(raw, Mapping):
        return {}
    params = raw.get("params")
    return params if isinstance(params, Mapping) else {}


def _item_id(event: Mapping[str, Any]) -> str:
    normalized = event.get("payload")
    if isinstance(normalized, Mapping) and normalized.get("item_id"):
        return str(normalized["item_id"])
    return str(_params(event).get("itemId") or "")


def _clip(value: str, limit: int = TEXT_LIMIT) -> str:
    value = value.strip()
    return value if len(value) <= limit else value[:limit].rstrip() + "…"


def project_timeline(events: list[dict[str, Any]], *, run_id: str,
                     interactions: list[dict[str, Any]] | None = None,
                     reports: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Aggregate fragments without deleting or rewriting the raw evidence."""
    messages: OrderedDict[str, dict[str, Any]] = OrderedDict()
    commands: OrderedDict[str, dict[str, Any]] = OrderedDict()
    milestones: OrderedDict[str, dict[str, Any]] = OrderedDict()
    prominent: list[dict[str, Any]] = []

    def projected(source: Mapping[str, Any], kind: str, message: str, level: str = "observed") -> dict[str, Any]:
        return {"id": f"human:{kind}:{source.get('id')}", "type": kind,
                "payload": {"message": _clip(message), "level": level,
                            "status": kind, "source": source.get("source", "mission-ledger")},
                "task_id": None, "run_id": run_id,
                "created_at": source.get("observed_at") or source.get("created_at") or source.get("updated_at")}

    for event in events:
        method = str(event.get("event_type") or "")
        params = _params(event)
        item_id = _item_id(event)
        if method == "item/agentMessage/delta" and item_id:
            group = messages.setdefault(item_id, {"event": event, "parts": []})
            delta = params.get("delta")
            if isinstance(delta, str):
                group["parts"].append(delta)
            continue
        if method in {"item/commandExecution/outputDelta", "item/started", "item/completed"} and item_id:
            item = params.get("item") if isinstance(params.get("item"), Mapping) else {}
            item_type = str(item.get("type") or "")
            if method == "item/commandExecution/outputDelta" or "command" in item_type.lower() or item.get("command"):
                group = commands.setdefault(item_id, {"event": event, "command": "", "parts": [], "status": ""})
                group["event"] = group.get("event") or event
                command = item.get("command") or params.get("command")
                if isinstance(command, str) and command.strip():
                    group["command"] = command.strip()
                delta = params.get("delta")
                if isinstance(delta, str):
                    group["parts"].append(delta)
                status = item.get("status") or params.get("status")
                exit_code = item.get("exitCode", params.get("exitCode"))
                if exit_code is not None:
                    group["status"] = f"exit {exit_code}"
                elif status:
                    group["status"] = str(status)
                continue
        if method in {"error", "warning"}:
            detail = params.get("message") or params.get("error") or "Provider error observed"
            prominent.append(projected(event, method, str(detail), "error" if method == "error" else "warning"))
            continue
        if method.startswith("item/fileChange"):
            target = params.get("path") or item_id or "file change"
            prominent.append(projected(event, "file", f"File activity · {target}"))
            continue
        milestone_labels = {
            "thread/started": "Mission thread created", "turn/started": "Work started",
            "turn/completed": "Turn completed", "mission.transition": "Mission state changed",
            "thread/tokenUsage/updated": "Usage updated",
        }
        if method in milestone_labels:
            turn = params.get("turn") if isinstance(params.get("turn"), Mapping) else {}
            status = str(turn.get("status") or params.get("status") or "")
            message = milestone_labels[method] + (f" · {status}" if status else "")
            key = f"{method}:{status}"
            milestones.setdefault(key, projected(event, "milestone", message))

    human = list(milestones.values()) + prominent
    for item_id, group in messages.items():
        text = _clip("".join(group["parts"]))
        if text:
            human.append(projected(group["event"], "message", text))
    for item_id, group in commands.items():
        command = _clip(group["command"], COMMAND_LIMIT) if group["command"] else "Command executed"
        # Provider stdout is evidence, not a human milestone. It remains intact
        # in provider_trace and must never flood the default mission timeline.
        suffix = group["status"]
        human.append(projected(group["event"], "command", f"{command}{' · ' + suffix if suffix else ''}"))

    for interaction in interactions or []:
        kind = interaction.get("kind", "interaction")
        message = interaction.get("consequence") or ("Jarvis requested your answer" if kind == "question" else "Authority decision requested")
        human.append(projected(interaction, str(kind), f"{message} · {interaction.get('state', 'pending')}", "needs-you"))
    for report in reports or []:
        content = report.get("content") if isinstance(report.get("content"), Mapping) else {}
        human.append(projected(report, "report", f"{report.get('kind', 'worker')} report · {content.get('summary', 'receipt observed')}", "report"))

    human.sort(key=lambda item: (str(item.get("created_at") or ""), str(item["id"])))
    trace = events[-TRACE_LIMIT:]
    return {"timeline": human, "provider_trace": {
        "items": trace, "total": len(events), "truncated": max(0, len(events) - len(trace)), "limit": TRACE_LIMIT,
    }}
