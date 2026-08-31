"""Phase 4b dreaming — night exam scheduler (tier b enqueue + claim + bin/exam).

CONSTITUTIONAL:
- kind=exam ONLY
- Never push, deploy, or touch client systems
- Separate from janitor tier (a) — dreamer may enqueue and claim exams
"""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from store import connect, now_iso
from work_orders import (
    claim_work_order,
    create_work_order,
    get_work_order,
    list_work_orders,
    transition_work_order,
)

HOLDER = "dreamer"
CONFIG_NAME = "DREAM.json"
QUEUE_NAME = "dream-queue.json"


def config_path(workroom: Path) -> Path:
    return workroom / "run" / CONFIG_NAME


def queue_path(workroom: Path) -> Path:
    return workroom / QUEUE_NAME


def read_config(workroom: Path) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "on": False,
        "night_start_hour": 22,
        "night_end_hour": 6,
        "max_enqueue_per_night": 3,
        "max_concurrent": 1,
        "interval_seconds": 300,
        "note": "Tier (b) exam dreaming. Off until armed. kind=exam only.",
        "backend": "none",
        "last_error": "",
        "label": "",
    }
    path = config_path(workroom)
    if not path.is_file():
        return defaults
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return defaults
    if not isinstance(data, dict):
        return defaults
    out = {**defaults, **data}
    out["on"] = bool(out.get("on"))
    try:
        out["night_start_hour"] = int(out.get("night_start_hour", 22)) % 24
        out["night_end_hour"] = int(out.get("night_end_hour", 6)) % 24
        out["max_enqueue_per_night"] = max(0, int(out.get("max_enqueue_per_night", 3)))
        out["max_concurrent"] = max(1, int(out.get("max_concurrent", 1)))
        out["interval_seconds"] = max(60, min(3600, int(out.get("interval_seconds", 300))))
    except (TypeError, ValueError):
        pass
    return out


def in_night_window(cfg: dict[str, Any], *, now: datetime | None = None) -> bool:
    now = now or datetime.now().astimezone()
    hour = now.hour
    start = int(cfg.get("night_start_hour", 22))
    end = int(cfg.get("night_end_hour", 6))
    if start == end:
        return True
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def _today_key(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return now.astimezone().date().isoformat()


def _resolve_rubric(kit_root: Path | None, rel: str) -> str:
    rel = rel.strip()
    if not rel:
        raise ValueError("rubric_path required")
    path = Path(rel)
    if path.is_file():
        return str(path.resolve())
    if kit_root:
        candidate = kit_root / "academy" / "exams" / rel
        if candidate.is_file():
            return str(candidate.resolve())
        candidate = kit_root / rel
        if candidate.is_file():
            return str(candidate.resolve())
    raise FileNotFoundError(f"rubric not found: {rel}")


def load_queue(workroom: Path, kit_root: Path | None) -> list[dict[str, Any]]:
    path = queue_path(workroom)
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data.get("items", [])
    out: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        exam_id = str(raw.get("exam_id") or "").strip()
        employee = str(raw.get("employee") or "").strip()
        rubric = str(raw.get("rubric_path") or "").strip()
        if not exam_id or not employee or not rubric:
            continue
        out.append(
            {
                "exam_id": exam_id,
                "employee": employee,
                "rubric_path": _resolve_rubric(kit_root, rubric),
                "enabled": raw.get("enabled", True),
            }
        )
    return [i for i in out if i.get("enabled", True)]


def _tonight_enqueued(workroom: Path, day: str) -> int:
    conn = connect(workroom)
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS n FROM work_orders
               WHERE kind = 'exam' AND dedup_key LIKE ?""",
            (f"dream:{day}:%",),
        ).fetchone()
        return int(row["n"]) if row else 0
    finally:
        conn.close()


def _dedup_exists(workroom: Path, dedup_key: str) -> bool:
    conn = connect(workroom)
    try:
        row = conn.execute(
            "SELECT id FROM work_orders WHERE dedup_key = ? LIMIT 1",
            (dedup_key,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def _wo_json_path(workroom: Path, wo_id: str) -> Path:
    return workroom / "run" / "exams" / f"{wo_id}.json"


def write_work_order_json(workroom: Path, wo: dict[str, Any]) -> Path:
    dest = _wo_json_path(workroom, wo["id"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "work_order_id": wo["id"],
        "kind": wo["kind"],
        "status": wo["status"],
        "exam_id": wo.get("exam_id") or "",
        "employee": wo.get("employee") or "",
        "rubric_path": wo.get("rubric_path") or "",
        "attempt_id": wo.get("attempt_id") or "",
        "sandbox_path": wo.get("sandbox_path") or "",
        "verdict_path": wo.get("verdict_path") or "",
    }
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest


def enqueue_exams(
    workroom: Path,
    kit_root: Path | None,
    *,
    cfg: dict[str, Any],
    day: str | None = None,
) -> list[str]:
    day = day or _today_key()
    cap = int(cfg.get("max_enqueue_per_night", 3))
    if cap <= 0:
        return []
    already = _tonight_enqueued(workroom, day)
    if already >= cap:
        return []
    promoted: list[str] = []
    for item in load_queue(workroom, kit_root):
        if already + len(promoted) >= cap:
            break
        exam_id = item["exam_id"]
        dedup_key = f"dream:{day}:{exam_id}"
        if _dedup_exists(workroom, dedup_key):
            continue
        wo_id = f"DREAM-{exam_id}-{day.replace('-', '')}"
        if get_work_order(workroom, wo_id):
            continue
        wo = create_work_order(
            workroom,
            work_order_id=wo_id,
            kind="exam",
            status="queued",
            employee=item["employee"],
            exam_id=exam_id,
            rubric_path=item["rubric_path"],
            dedup_key=dedup_key,
            payload={"source": "dream-queue", "day": day},
        )
        write_work_order_json(workroom, wo)
        promoted.append(wo_id)
    return promoted


def _find_dream_bin(workroom: Path, kit_root: Path | None) -> Path:
    for cand in (
        workroom / "bin" / "exam",
        workroom / "kit" / "bin" / "exam",
        (kit_root / "bin" / "exam") if kit_root else None,
    ):
        if cand and cand.is_file():
            return cand
    raise FileNotFoundError("exam binary missing — kit install required")


def run_exam_cli(
    workroom: Path,
    kit_root: Path | None,
    wo_id: str,
    *,
    runner: Callable[[list[str], dict[str, str]], subprocess.CompletedProcess] | None = None,
) -> dict[str, Any]:
    json_path = _wo_json_path(workroom, wo_id)
    if not json_path.is_file():
        wo = get_work_order(workroom, wo_id)
        if not wo:
            raise ValueError(f"unknown work order {wo_id}")
        write_work_order_json(workroom, wo)
    exam_bin = _find_dream_bin(workroom, kit_root)
    env = os.environ.copy()
    env["CLAUDE_PROJECT_DIR"] = str(workroom.parent)
    cmd = [str(exam_bin), "run", str(json_path)]
    if runner:
        proc = runner(cmd, env)
    else:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "exam run failed")[:500])
    data = json.loads(json_path.read_text(encoding="utf-8"))
    verdict_path = data.get("verdict_path") or ""
    result = "unknown"
    if verdict_path and Path(verdict_path).is_file():
        result = json.loads(Path(verdict_path).read_text(encoding="utf-8")).get("result", "unknown")
    attempt_id = str(data.get("attempt_id") or "")
    sandbox_path = str(data.get("sandbox_path") or "")
    for step, fields in (
        ("reported", {}),
        ("evidenced", {}),
        ("verdicted", {"verdict_path": verdict_path}),
    ):
        transition_work_order(
            workroom,
            wo_id,
            status=step,
            attempt_id=attempt_id,
            sandbox_path=sandbox_path,
            **fields,
        )
    return {"work_order_id": wo_id, "verdict_path": verdict_path, "result": result}


def tick(
    workroom: Path,
    *,
    kit_root: Path | None = None,
    force: bool = False,
    runner: Callable[[list[str], dict[str, str]], subprocess.CompletedProcess] | None = None,
) -> dict[str, Any]:
    cfg = read_config(workroom)
    report: dict[str, Any] = {
        "at": now_iso(),
        "skipped": None,
        "promoted": [],
        "claimed": [],
        "executed": [],
        "errors": [],
    }
    if not cfg.get("on") and not force:
        report["skipped"] = "disabled"
        return report
    if not force and not in_night_window(cfg):
        report["skipped"] = "daytime"
        return report

    report["promoted"] = enqueue_exams(workroom, kit_root, cfg=cfg)

    running = list_work_orders(workroom, status="running", limit=50)
    exam_running = [w for w in running if w.get("kind") == "exam" and w.get("lease_holder") == HOLDER]
    if len(exam_running) >= int(cfg.get("max_concurrent", 1)):
        return report

    wo = claim_work_order(workroom, holder=HOLDER, kind="exam", lease_seconds=3600)
    if not wo:
        return report
    report["claimed"] = [wo["id"]]
    try:
        outcome = run_exam_cli(workroom, kit_root, wo["id"], runner=runner)
        report["executed"] = [outcome]
    except Exception as exc:  # noqa: BLE001 — record honest failure
        report["errors"].append({"work_order_id": wo["id"], "error": str(exc)[:400]})
        try:
            transition_work_order(workroom, wo["id"], status="failed")
        except ValueError:
            pass
    return report
