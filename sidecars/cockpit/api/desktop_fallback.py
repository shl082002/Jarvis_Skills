"""Honest Codex Desktop fallback; never claims same-thread attachment."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Callable, Mapping


OpenFolder = Callable[[Path], None]


def _open_codex(folder: Path) -> None:
    subprocess.run(["open", "-a", "Codex", str(folder)], check=True, timeout=10)


def prepare_desktop_fallback(
    *, mission: Mapping[str, Any], project: Mapping[str, Any], reports: Mapping[str, Any],
    continuation: str = "", open_folder: bool = False, opener: OpenFolder = _open_codex,
) -> dict[str, Any]:
    working_root = Path(str(project["working_root"])).expanduser().resolve()
    if not working_root.is_dir():
        raise ValueError("registered project/worktree is not an available directory")

    synthesized = reports.get("synthesized")
    report_status = "structured receipt available" if synthesized else "no structured report receipt observed"
    identity = {
        "mission_id": mission["id"],
        "project_id": mission["project_id"],
        "provider_thread_id": mission.get("provider_thread_id"),
        "current_turn_id": mission.get("current_turn_id"),
    }
    next_instruction = continuation.strip() or "Review the mission evidence and continue from the safest next step."
    prompt = "\n".join([
        "Continue this Jarvis mission as a NEW Codex Desktop task.",
        "Same-thread attachment is unproven; do not claim or assume seamless takeover.",
        f"Project/worktree: {working_root}",
        f"Mission: {mission['id']} — {mission['title']}",
        f"Objective: {mission['objective']}",
        f"Ledger status: {mission['state']}",
        f"Report truth: {report_status}",
        f"Provider thread identity: {mission.get('provider_thread_id') or 'not recorded'}",
        f"Provider turn identity: {mission.get('current_turn_id') or 'not recorded'}",
        f"Continuation: {next_instruction}",
        "Treat the mission ledger and observed report receipt as authoritative; re-verify current state before acting.",
    ])

    opened = False
    open_error = ""
    if open_folder:
        try:
            opener(working_root)
            opened = True
        except (OSError, subprocess.SubprocessError) as exc:
            open_error = str(exc)[:500]

    return {
        "mode": "new-desktop-task-fallback",
        "same_thread_attachment": "unproven",
        "seamless_takeover": False,
        "project": {
            "id": project["id"], "name": project["name"],
            "working_root": str(working_root),
            "repository_root": project["repository_root"],
        },
        "identity": identity,
        "status": mission["state"],
        "report": {"status": reports.get("status", "missing"), "truth": report_status,
                   "receipt_id": synthesized.get("receipt_id") if synthesized else None},
        "continuation_prompt": prompt,
        "desktop": {"requested": open_folder, "opened": opened, "error": open_error},
    }
