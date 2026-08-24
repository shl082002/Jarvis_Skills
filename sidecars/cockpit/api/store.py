"""SQLite control plane. Workroom file is portable truth for Task/Run/Event/Approval."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from mission_ledger import MISSION_SCHEMA_VERSION, backup_control_db, database_needs_mission_migration, ensure_mission_schema

LANES = ("now", "awaiting", "next", "parked", "done")
TASK_STATUSES = (
    "queued",
    "running",
    "waiting_for_user",
    "verifying",
    "completed",
    "failed",
    "parked",
)
RUN_STATUSES = ("queued", "running", "idle", "done", "failed", "waiting_for_user", "stopped")
RUN_ACTIVE_STATUSES = frozenset({"queued", "running", "idle", "waiting_for_user"})
RUN_TERMINAL_STATUSES = frozenset({"done", "failed", "stopped"})
RUN_FRESH_SECONDS = 90
TASK_ID_RE = re.compile(r"^T-\d+$")
RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._:/-]{0,127}$")
RUN_LOG_LEVELS = frozenset({"info", "progress", "warning", "error"})

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  lane TEXT NOT NULL,
  status TEXT NOT NULL,
  owner TEXT NOT NULL DEFAULT 'assistant',
  next_action TEXT NOT NULL DEFAULT '',
  pcr_path TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_runs (
  id TEXT PRIMARY KEY,
  task_id TEXT,
  agent_id TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT '',
  mission TEXT NOT NULL DEFAULT '',
  phase TEXT NOT NULL DEFAULT 'build',
  status TEXT NOT NULL DEFAULT 'running',
  report_path TEXT NOT NULL DEFAULT '',
  started_at TEXT NOT NULL,
  last_beat_at TEXT NOT NULL,
  ended_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  task_id TEXT,
  run_id TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  status TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  task_id TEXT,
  opened_at TEXT NOT NULL,
  expires_at TEXT,
  consumed_at TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_path(workroom: Path) -> Path:
    return workroom / "control.db"


def connect(workroom: Path) -> sqlite3.Connection:
    workroom.mkdir(parents=True, exist_ok=True)
    path = db_path(workroom)
    if database_needs_mission_migration(path):
        base = workroom / f"control.db.pre-mission-v{MISSION_SCHEMA_VERSION}.bak"
        destination = base
        suffix = 1
        while destination.exists():
            destination = workroom / f"{base.name}.{suffix}"
            suffix += 1
        backup_control_db(workroom, destination)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.executescript(SCHEMA)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(tasks)")}
    if "pcr_path" not in columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN pcr_path TEXT NOT NULL DEFAULT ''")
    ensure_mission_schema(conn)
    conn.commit()
    return conn


def _next_task_n(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM meta WHERE key = 'next_task_n'").fetchone()
    if row:
        return int(row["value"])
    n = 1
    for (tid,) in conn.execute("SELECT id FROM tasks"):
        m = re.match(r"^T-(\d+)$", tid)
        if m:
            n = max(n, int(m.group(1)) + 1)
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('next_task_n', ?)",
        (str(n),),
    )
    return n


def emit(conn: sqlite3.Connection, typ: str, payload: dict, task_id: str | None = None, run_id: str | None = None) -> None:
    conn.execute(
        "INSERT INTO events(type, payload, task_id, run_id, created_at) VALUES (?,?,?,?,?)",
        (typ, json.dumps(payload), task_id, run_id, now_iso()),
    )


def task_row(row: sqlite3.Row) -> dict:
    return dict(row)


def list_tasks(workroom: Path) -> list[dict]:
    conn = connect(workroom)
    try:
        rows = conn.execute(
            "SELECT * FROM tasks ORDER BY updated_at DESC"
        ).fetchall()
        return [task_row(r) for r in rows]
    finally:
        conn.close()


def get_task(workroom: Path, task_id: str) -> dict | None:
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return task_row(row) if row else None
    finally:
        conn.close()


def create_task(
    workroom: Path,
    *,
    title: str,
    lane: str = "now",
    status: str = "queued",
    owner: str = "assistant",
    next_action: str = "",
    pcr_path: str = "",
    task_id: str | None = None,
) -> dict:
    title = title.strip()
    if not title:
        raise ValueError("title required")
    lane = lane.strip().lower()
    status = status.strip().lower()
    if lane not in LANES:
        raise ValueError(f"lane must be one of {LANES}")
    if status not in TASK_STATUSES:
        raise ValueError(f"status must be one of {TASK_STATUSES}")
    conn = connect(workroom)
    try:
        if task_id:
            if not TASK_ID_RE.match(task_id):
                raise ValueError("id must look like T-12")
        else:
            n = _next_task_n(conn)
            task_id = f"T-{n}"
            conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES ('next_task_n', ?)",
                (str(n + 1),),
            )
        ts = now_iso()
        conn.execute(
            """INSERT INTO tasks(id, title, lane, status, owner, next_action, pcr_path, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (task_id, title[:240], lane, status, owner[:80], next_action[:240], pcr_path[:500], ts, ts),
        )
        emit(conn, "TASK_UPSERT", {"id": task_id, "title": title, "lane": lane, "status": status}, task_id)
        conn.commit()
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return task_row(row)
    finally:
        conn.close()


def update_task(workroom: Path, task_id: str, **fields: str) -> dict:
    allowed = {"title", "lane", "status", "owner", "next_action", "pcr_path"}
    patch = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "lane" in patch and patch["lane"] not in LANES:
        raise ValueError(f"lane must be one of {LANES}")
    if "status" in patch and patch["status"] not in TASK_STATUSES:
        raise ValueError(f"status must be one of {TASK_STATUSES}")
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise ValueError("unknown task")
        if not patch:
            return task_row(row)
        sets = ", ".join(f"{k} = ?" for k in patch)
        vals = list(patch.values()) + [now_iso(), task_id]
        conn.execute(f"UPDATE tasks SET {sets}, updated_at = ? WHERE id = ?", vals)
        emit(conn, "TASK_UPSERT", {"id": task_id, **patch}, task_id)
        conn.commit()
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return task_row(row)
    finally:
        conn.close()


def _project_run(row: sqlite3.Row) -> dict:
    item = dict(row)
    try:
        last_beat = datetime.fromisoformat(
            str(item.get("last_beat_at") or "").replace("Z", "+00:00")
        )
        if last_beat.tzinfo is None:
            last_beat = last_beat.replace(tzinfo=timezone.utc)
        age = max(0, int((datetime.now(timezone.utc) - last_beat).total_seconds()))
    except (TypeError, ValueError):
        item["telemetry_freshness"] = "unavailable"
        item["telemetry_age_seconds"] = None
        return item
    item["telemetry_freshness"] = "fresh" if age <= RUN_FRESH_SECONDS else "stale"
    item["telemetry_age_seconds"] = age
    return item


def list_runs(workroom: Path, task_id: str | None = None) -> list[dict]:
    conn = connect(workroom)
    try:
        if task_id:
            rows = conn.execute(
                "SELECT * FROM agent_runs WHERE task_id = ? ORDER BY last_beat_at DESC",
                (task_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY last_beat_at DESC"
            ).fetchall()
        return [_project_run(r) for r in rows]
    finally:
        conn.close()


def get_run(workroom: Path, run_id: str) -> dict | None:
    conn = connect(workroom)
    try:
        row = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        return _project_run(row) if row else None
    finally:
        conn.close()


def list_run_events(workroom: Path, run_id: str, limit: int = 200) -> list[dict]:
    if not RUN_ID_RE.fullmatch(run_id):
        raise ValueError("invalid run id")
    limit = max(1, min(int(limit), 500))
    conn = connect(workroom)
    try:
        if not conn.execute("SELECT 1 FROM agent_runs WHERE id = ?", (run_id,)).fetchone():
            raise ValueError("unknown run")
        rows = conn.execute(
            "SELECT id, type, payload, task_id, run_id, created_at FROM events WHERE run_id = ? ORDER BY id ASC LIMIT ?",
            (run_id, limit),
        ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            try:
                item["payload"] = json.loads(item["payload"])
            except json.JSONDecodeError:
                item["payload"] = {}
            out.append(item)
        return out
    finally:
        conn.close()


def append_run_log(workroom: Path, run_id: str, message: str, level: str = "progress") -> dict:
    if not RUN_ID_RE.fullmatch(run_id):
        raise ValueError("invalid run id")
    message = message.strip()
    if not message:
        raise ValueError("log message required")
    if len(message) > 2000:
        raise ValueError("log message must be 2000 characters or fewer")
    level = level.strip().lower()
    if level not in RUN_LOG_LEVELS:
        raise ValueError(f"log level must be one of {sorted(RUN_LOG_LEVELS)}")
    conn = connect(workroom)
    try:
        run = conn.execute("SELECT task_id FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        if not run:
            raise ValueError("unknown run")
        created_at = now_iso()
        payload = {"message": message, "level": level}
        conn.execute(
            "INSERT INTO events(type, payload, task_id, run_id, created_at) VALUES (?,?,?,?,?)",
            ("RUN_LOG", json.dumps(payload), run["task_id"], run_id, created_at),
        )
        event_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.commit()
        return {"id": event_id, "type": "RUN_LOG", "payload": payload, "task_id": run["task_id"], "run_id": run_id, "created_at": created_at}
    finally:
        conn.close()


def upsert_run(
    workroom: Path,
    *,
    run_id: str,
    agent_id: str,
    task_id: str | None = None,
    role: str = "",
    mission: str = "",
    phase: str = "build",
    status: str = "running",
    report_path: str = "",
    terminal_monotonic: bool = False,
) -> dict:
    slug = run_id.strip().lower()
    if not RUN_ID_RE.fullmatch(slug):
        raise ValueError("run id must be a short lowercase lifecycle slug")
    status = status if status in RUN_STATUSES else "running"
    ts = now_iso()
    conn = connect(workroom)
    try:
        existing = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (slug,)).fetchone()
        if existing:
            if terminal_monotonic and existing["status"] in RUN_TERMINAL_STATUSES:
                if status != existing["status"]:
                    raise ValueError(
                        f"terminal run {slug} is already {existing['status']} and cannot become {status}"
                    )
                return dict(existing)
            if terminal_monotonic and existing["agent_id"] != agent_id.strip():
                raise ValueError("run id already belongs to a different fleet agent")
            new_cycle = (
                not terminal_monotonic
                and existing["status"] in RUN_TERMINAL_STATUSES
                and status in RUN_ACTIVE_STATUSES
            )
            next_task_id = task_id if new_cycle or task_id is not None else existing["task_id"]
            ended = ts if status in RUN_TERMINAL_STATUSES else None
            started = ts if new_cycle else existing["started_at"]
            conn.execute(
                """UPDATE agent_runs SET task_id=?, role=COALESCE(NULLIF(?,''), role),
                   mission=COALESCE(NULLIF(?,''), mission), phase=?, status=?,
                   report_path=COALESCE(NULLIF(?,''), report_path), last_beat_at=?,
                   started_at=?, ended_at=?
                   WHERE id=?""",
                (next_task_id, role, mission, phase, status, report_path, ts, started, ended, slug),
            )
        else:
            ended = ts if status in RUN_TERMINAL_STATUSES else None
            conn.execute(
                """INSERT INTO agent_runs(id, task_id, agent_id, role, mission, phase, status, report_path, started_at, last_beat_at, ended_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (slug, task_id, agent_id.strip()[:64], role[:80], mission[:240], phase[:40], status, report_path[:400], ts, ts, ended),
            )
        emit(conn, "RUN_BEAT", {"id": slug, "status": status, "agent_id": agent_id}, task_id, slug)
        conn.commit()
        row = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (slug,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def recent_events(workroom: Path, limit: int = 40) -> list[dict]:
    conn = connect(workroom)
    try:
        rows = conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            try:
                item["payload"] = json.loads(item["payload"])
            except json.JSONDecodeError:
                pass
            out.append(item)
        return out
    finally:
        conn.close()


def derive_occasion(tasks: list[dict], runs: list[dict]) -> str:
    """Locked mix: crisis if waiting, deep if a run is live, else away. Showcase is not auto."""
    if any(t.get("status") == "waiting_for_user" for t in tasks):
        return "crisis"
    if any(r.get("status") in {"running", "queued"} for r in runs):
        return "deep"
    return "away"
