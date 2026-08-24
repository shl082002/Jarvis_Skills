"""Record explicit Codex collaboration lifecycle events without reading transcripts."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from store import TASK_ID_RE, append_run_log, get_task, upsert_run

FLEET_ROLES = {
    "dum-e": "scout",
    "u": "librarian",
    "jocasta": "researcher",
    "friday": "builder",
    "edith": "verifier",
    "pepper": "product",
    "happy": "ops",
}
PHASES = frozenset({"scout", "build", "verify", "blocked", "idle"})
STATUSES = frozenset({"running", "waiting_for_user", "done", "failed", "stopped"})
ROLE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


def find_workroom(start: Path) -> Path:
    current = start.resolve()
    for candidate in (current, *current.parents):
        if candidate.name == ".jarvis" and candidate.is_dir():
            return candidate
        workroom = candidate / ".jarvis"
        if workroom.is_dir():
            return workroom
    raise ValueError("no .jarvis workroom found; pass --workroom")


def record_codex_event(
    workroom: Path,
    *,
    run_id: str,
    agent_id: str,
    role: str,
    mission: str,
    phase: str,
    status: str,
    task_id: str | None = None,
    progress_log: str = "",
    report_path: str = "",
) -> dict:
    """Persist one observed event; a terminal run can never be resurrected."""
    workroom = workroom.resolve()
    if not workroom.is_dir():
        raise ValueError("workroom is not a directory")
    agent_id = agent_id.strip().lower()
    if agent_id not in FLEET_ROLES:
        raise ValueError(f"agent id must be one of {sorted(FLEET_ROLES)}")
    role = role.strip().lower()
    if not ROLE_RE.fullmatch(role):
        raise ValueError("role must be a short lowercase slug")
    expected_role = FLEET_ROLES[agent_id]
    if role != expected_role:
        raise ValueError(f"role for {agent_id} must be {expected_role}")
    mission = mission.strip()
    if not mission:
        raise ValueError("mission required")
    phase = phase.strip().lower()
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {sorted(PHASES)}")
    status = status.strip().lower()
    if status not in STATUSES:
        raise ValueError(f"status must be one of {sorted(STATUSES)}")
    if task_id:
        task_id = task_id.strip().upper()
        if not TASK_ID_RE.fullmatch(task_id):
            raise ValueError("task id must look like T-12")
        if not get_task(workroom, task_id):
            raise ValueError("unknown task")
    run = upsert_run(
        workroom,
        run_id=run_id,
        agent_id=agent_id,
        task_id=task_id,
        role=role,
        mission=mission[:240],
        phase=phase,
        status=status,
        report_path=report_path.strip()[:400],
        terminal_monotonic=True,
    )
    if progress_log:
        append_run_log(workroom, run["id"], progress_log, "progress")
    return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Record an observed Codex collaboration lifecycle event."
    )
    parser.add_argument("--workroom", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--agent-id", required=True, choices=sorted(FLEET_ROLES))
    parser.add_argument("--role", required=True)
    parser.add_argument("--mission", required=True)
    parser.add_argument("--phase", required=True, choices=sorted(PHASES))
    parser.add_argument("--status", required=True, choices=sorted(STATUSES))
    parser.add_argument("--task-id")
    parser.add_argument("--progress-log", default="", help="Agent-authored progress entry (never transcript-derived).")
    parser.add_argument("--report-path", default="", help="Optional published report path.")
    args = parser.parse_args(argv)
    try:
        workroom = args.workroom.resolve() if args.workroom else find_workroom(Path.cwd())
        run = record_codex_event(
            workroom,
            run_id=args.run_id,
            agent_id=args.agent_id,
            role=args.role,
            mission=args.mission,
            phase=args.phase,
            status=args.status,
            task_id=args.task_id,
            progress_log=args.progress_log,
            report_path=args.report_path,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(run, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
