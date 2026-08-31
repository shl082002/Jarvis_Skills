"""Phase 4c morning digest — consolidated truth + ruling queue for OPEN."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from janitor_schedule import read_janitor
from dreaming import read_config as read_dream
from project import bullet_items, first_line, read_text, section
from services import list_services
from store import connect
from work_orders import list_work_orders

RULING_STATUSES = ("blocked_on_founder",)


def _meta(workroom: Path, key: str) -> str:
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else ""
    finally:
        conn.close()


def ruling_queue(workroom: Path) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    tracker = read_text(workroom / "TRACKER.md")
    for line in bullet_items(section(tracker, "AWAITING")):
        items.append({"source": "tracker", "text": line})
    for wo in list_work_orders(workroom, limit=100):
        if wo.get("status") in RULING_STATUSES:
            items.append(
                {
                    "source": "work_order",
                    "text": f"{wo['id']} · {wo.get('kind')} · {wo.get('status')} · {wo.get('employee') or '—'}",
                }
            )
    pending = conn_pending_approvals(workroom)
    for row in pending:
        items.append({"source": "approval", "text": row})
    return items[:12]


def conn_pending_approvals(workroom: Path) -> list[str]:
    conn = connect(workroom)
    try:
        rows = conn.execute(
            """SELECT id, kind, reason FROM approvals
               WHERE status = 'pending' AND (expires_at IS NULL OR expires_at > ?)
               ORDER BY opened_at ASC LIMIT 8""",
            (datetime.now(timezone.utc).isoformat(),),
        ).fetchall()
        return [f"{r['kind']} · {r['id']} · {r['reason'][:120]}" for r in rows]
    finally:
        conn.close()


def night_report(workroom: Path) -> dict[str, Any]:
    last_janitor = _meta(workroom, "last_janitor_at")
    exams = [
        w
        for w in list_work_orders(workroom, limit=50)
        if w.get("kind") == "exam" and str(w.get("id", "")).startswith("DREAM-")
    ]
    recent = exams[:8]
    return {
        "last_janitor_at": last_janitor or "never",
        "janitor_on": read_janitor(workroom).get("on"),
        "dream_on": read_dream(workroom).get("on"),
        "exam_runs": [
            {
                "id": w["id"],
                "status": w.get("status"),
                "result": (w.get("payload") or {}).get("result", ""),
            }
            for w in recent
        ],
    }


def compose(workroom: Path, *, kit_root: Path | None = None) -> dict[str, Any]:
    handover = read_text(workroom / "HANDOVER.md")
    tracker = read_text(workroom / "TRACKER.md")
    now_items = bullet_items(section(tracker, "NOW"))
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workroom": str(workroom),
        "next_task": first_line(section(handover, "3. Next first task"))
        or first_line(section(handover, "Next first task")),
        "now": now_items[:6],
        "ruling_queue": ruling_queue(workroom),
        "night": night_report(workroom),
        "services": list_services(workroom, tcp_only=True).get("items", []),
    }


def format_markdown(data: dict[str, Any]) -> str:
    lines = [
        f"# Morning digest — {data['generated_at'][:19]}Z",
        "",
        "Consolidated truth at OPEN. Mode defaults to **discuss**.",
        "",
        "## Next",
        data.get("next_task") or "*(no next task in handover)*",
        "",
    ]
    now = data.get("now") or []
    if now:
        lines.append("## NOW")
        for item in now:
            lines.append(f"- {item}")
        lines.append("")
    ruling = data.get("ruling_queue") or []
    lines.append("## Ruling queue")
    if ruling:
        for item in ruling:
            lines.append(f"- [{item['source']}] {item['text']}")
    else:
        lines.append("*(empty — nothing awaiting the principal)*")
    lines.append("")
    night = data.get("night") or {}
    lines.extend(
        [
            "## Night shift",
            f"- Janitor last tick: {night.get('last_janitor_at', '—')}",
            f"- Janitor armed: {night.get('janitor_on')}",
            f"- Dream armed: {night.get('dream_on')}",
        ]
    )
    for run in night.get("exam_runs") or []:
        lines.append(f"- Exam `{run['id']}` → {run.get('status')}")
    lines.append("")
    services = data.get("services") or []
    if services:
        lines.append("## Services")
        for svc in services[:10]:
            role = svc.get("role") or ""
            port = svc.get("port")
            lines.append(
                f"- {svc['name']} · {svc.get('status')} · {role} · :{port or '—'}"
            )
        lines.append("")
    return "\n".join(lines)


def write_inbox(workroom: Path, *, kit_root: Path | None = None) -> Path:
    data = compose(workroom, kit_root=kit_root)
    body = format_markdown(data)
    dest = workroom / "inbox" / "morning.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(body, encoding="utf-8")
    return dest
