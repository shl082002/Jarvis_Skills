"""Cockpit API — Mission Control. Files for doctrine; SQLite for Task/Run."""
from __future__ import annotations

import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from watchfiles import Change

from beat import write_beat
from compat import compatibility_summary, normalize_pcr_link, tracker_is_legacy_read_only
from dispatch import deploy_run, explain_run, read_dispatch, stop_run, write_principal_reply
from desktop_fallback import prepare_desktop_fallback
from gauntlet_flag import read_gauntlet, set_gauntlet
from morning_open import read_morning, set_morning
from mode import write_mode
from mission_service import MissionFeatures, MissionService, ProviderUnavailable, configured_mission_service
from mission_ingestor import MissionIngestor
from mission_timeline import project_timeline
from providers.codex.transport import validate_token_file
from project import project
from room import room
from services import control, list_services
from store import (
    create_task,
    append_run_log,
    derive_occasion,
    get_task,
    list_run_events,
    list_runs,
    list_tasks,
    recent_events,
    update_task,
    upsert_run,
)
from tracker_sync import export_tracker, import_tracker_if_empty
from workroom_watcher import SharedWorkroomWatcher

WORKROOM = Path(os.environ.get("JARVIS_WORKROOM", "")).expanduser()
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
BOARD_PORT = os.environ.get("COCKPIT_PORT") or os.environ.get("HEIMDALL_PORT") or "3847"

shared_watcher: SharedWorkroomWatcher | None = None
mission_ingestor: MissionIngestor | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global shared_watcher, mission_ingestor
    if WORKROOM.is_dir():
        ingestion_service = configured_mission_service(WORKROOM)
        mission_ingestor = MissionIngestor(ingestion_service.ingest_once)
        await mission_ingestor.start()
        shared_watcher = SharedWorkroomWatcher(
            WORKROOM, watch_filter=_watch_filter, snapshot=compose, publish=room.broadcast
        )
        await shared_watcher.start()
    try:
        yield
    finally:
        if mission_ingestor:
            await mission_ingestor.stop()
            mission_ingestor = None
        if shared_watcher:
            await shared_watcher.stop()
            shared_watcher = None
        await room.close_all()


app = FastAPI(title="Jarvis Mission Control", docs_url=None, redoc_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://127.0.0.1:{BOARD_PORT}",
        f"http://localhost:{BOARD_PORT}",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _workroom() -> Path:
    if not WORKROOM or not WORKROOM.is_dir():
        raise HTTPException(503, "JARVIS_WORKROOM is not a directory")
    return WORKROOM


def _ensure_store(workroom: Path) -> None:
    import_tracker_if_empty(workroom)


def compose() -> dict:
    wr = _workroom() if WORKROOM.is_dir() else None
    room_state = project(wr) if wr else {}
    if wr:
        _ensure_store(wr)
        tasks = list_tasks(wr)
        control_service = configured_mission_service(wr)
        missions = control_service.missions()
        mission_runs = [_mission_run(item) for item in missions if item["state"] != "draft"]
        runs = [*list_runs(wr), *mission_runs]
        room_state["tasks"] = tasks
        room_state["runs"] = runs
        room_state["events"] = recent_events(wr, 24)
        room_state["missions"] = missions
        room_state["needs_you"] = control_service.interactions()
        room_state["mission_control"] = control_service.health()
        if mission_ingestor is not None:
            room_state["mission_control"]["ingestor"] = mission_ingestor.status()
        room_state["occasion"] = derive_occasion(tasks, runs)
        waiting = next((t for t in tasks if t.get("status") == "waiting_for_user"), None)
        room_state["waiting"] = waiting
        room_state["service_board"] = list_services(wr, tcp_only=True)
        room_state["dispatch"] = read_dispatch(wr)
        room_state["fleet"] = ["dum-e", "u", "jocasta", "friday", "edith", "pepper", "happy"]
        room_state["gauntlet"] = read_gauntlet(wr)
        room_state["morning_open"] = read_morning(wr)
        room_state["compatibility"] = compatibility_summary(wr)
        if tracker_is_legacy_read_only(wr):
            active = next((t for t in tasks if t.get("lane") == "now"), None)
            room_state["mission"] = active.get("title", "") if active else ""
            room_state["next_task"] = active.get("next_action", "") if active else ""
            room_state["lanes"] = {
                "now": [t["title"] for t in tasks if t.get("lane") == "now"],
                "awaiting": [t["title"] for t in tasks if t.get("lane") == "awaiting"],
                "awaiting_count": sum(1 for t in tasks if t.get("lane") == "awaiting"),
            }
    else:
        room_state["tasks"] = []
        room_state["runs"] = []
        room_state["events"] = []
        room_state["missions"] = []
        room_state["needs_you"] = []
        room_state["mission_control"] = {
            "enabled": False, "shadow": False, "commands": False,
            "provider": {"state": "unavailable"}, "queue_depth": 0, "inflight": 0,
            "retries": 0, "orphan_count": 0, "reconciliation_count": 0,
        }
        room_state["occasion"] = "away"
        room_state["waiting"] = None
        room_state["service_board"] = {"items": []}
        room_state["dispatch"] = None
        room_state["fleet"] = []
        room_state["gauntlet"] = {"on": False, "reason": ""}
        room_state["morning_open"] = {"on": False, "hour": 6, "minute": 0}
        room_state["compatibility"] = {"mode": "unavailable"}
    room_state["watching"] = room.watching
    return room_state


def _mission_run(mission: dict) -> dict:
    statuses = {
        "start_queued": "queued", "starting": "queued", "running": "running",
        "needs_input": "waiting_for_user", "interrupt_queued": "running",
        "interrupting": "running", "interrupted": "stopped",
        "continue_queued": "queued", "continuing": "running", "completing": "running",
        "completed": "done", "reported": "done", "failed": "failed",
        "cancelled": "stopped", "uncertain": "unknown", "orphaned": "unknown",
        "provider_disconnected": "signal_lost", "recovery_required": "recovery_required",
    }
    return {
        "id": f"mission:{mission['id']}", "mission_id": mission["id"], "task_id": None,
        "agent_id": mission.get("worker_id") or "jarvis",
        "role": "delegated worker" if mission.get("worker_id") else "legacy mission worker",
        "mission": mission["title"],
        "objective": mission["objective"],
        "phase": "provider control", "status": statuses.get(mission.get("effective_state", mission["state"]), "unknown"),
        "report_path": "", "started_at": mission["created_at"],
        "last_beat_at": mission["last_observed_at"] or mission["updated_at"],
        "ended_at": mission["terminal_at"], "source": mission["source"],
        "provider_state": mission.get("effective_state", mission["state"]),
        "truth_reason": mission.get("truth_reason"),
    }


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "workroom": str(WORKROOM) if WORKROOM else "", "pid": os.getpid()}


@app.get("/api/state")
def state() -> dict:
    return compose()


class MissionDraftIn(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    objective: str = Field(min_length=1, max_length=4000)
    worker_id: str = Field(min_length=1, max_length=40)
    idempotency_key: str = Field(min_length=1, max_length=160)


class MissionStartIn(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=160)


class QuestionAnswerIn(BaseModel):
    answers: dict[str, list[str]]
    idempotency_key: str = Field(min_length=1, max_length=160)


class ApprovalDecisionIn(BaseModel):
    decision: str
    grantor: str = Field(default="principal", min_length=1, max_length=120)
    idempotency_key: str = Field(min_length=1, max_length=160)


class MissionInterruptIn(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=160)


class MissionContinueIn(BaseModel):
    objective: str = Field(min_length=1, max_length=4000)
    idempotency_key: str = Field(min_length=1, max_length=160)


class MissionRecoveryResolutionIn(BaseModel):
    decision: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=1, max_length=1000)
    grantor: str = Field(min_length=1, max_length=160)
    idempotency_key: str = Field(min_length=1, max_length=160)


class MissionReportIn(BaseModel):
    kind: str
    content: dict
    provenance: dict
    receipt_id: str = Field(min_length=1, max_length=240)


class DesktopFallbackIn(BaseModel):
    continuation: str = Field(default="", max_length=4000)
    open_desktop: bool = True


def _missions() -> MissionService:
    return configured_mission_service(_workroom(), features=MissionFeatures.environment())


def _require_recovery_authority(authorization: str) -> None:
    token_path = Path(os.environ.get(
        "JARVIS_CODEX_SUPERVISOR_TOKEN_FILE", _workroom() / "run/codex-supervisor.token"
    )).expanduser()
    try:
        token = validate_token_file(token_path)
    except (OSError, ValueError, PermissionError) as exc:
        raise HTTPException(503, "local recovery authority is unavailable") from exc
    if not secrets.compare_digest(authorization, f"Bearer {token}"):
        raise HTTPException(401, "local recovery authority required")


def _recovery_action(mission: dict) -> dict:
    available = (mission.get("recovery_state") == "needed"
                 and mission.get("effective_state") in {"provider_disconnected", "recovery_required"})
    return {"available": available,
            "decision": "cancel_lost_evidence" if available else None,
            "reason": ("Operator may acknowledge unrecoverable evidence and cancel without a report."
                       if available else "Mission is not eligible for lost-evidence cancellation.")}


@app.get("/api/projects")
def mission_projects() -> dict:
    return {"items": _missions().projects()}


@app.post("/api/missions/drafts")
def mission_draft(body: MissionDraftIn) -> dict:
    try:
        return {"ok": True, "mission": _missions().create_draft(
            title=body.title, objective=body.objective, worker_id=body.worker_id,
            idempotency_key=body.idempotency_key
        )}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/missions/{mission_id}")
def mission_detail(mission_id: str) -> dict:
    mission = _missions().mission(mission_id)
    if not mission:
        raise HTTPException(404, "unknown mission")
    return {"ok": True, "mission": mission, "actions": {"resolve_recovery": _recovery_action(mission)}}


@app.get("/api/missions/{mission_id}/events")
def mission_events(mission_id: str, after: int = 0) -> dict:
    try:
        return {"ok": True, "items": _missions().events(mission_id, after=after)}
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/missions/{mission_id}/start")
def mission_start(mission_id: str, body: MissionStartIn) -> dict:
    try:
        return {"ok": True, "mission": _missions().start(
            mission_id, idempotency_key=body.idempotency_key
        )}
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/needs-you")
def needs_you() -> dict:
    return {"ok": True, "items": _missions().interactions()}


@app.post("/api/questions/{request_id}/continue")
def question_continue(request_id: str, body: QuestionAnswerIn) -> dict:
    try:
        return {"ok": True, **_missions().answer_question(
            request_id, answers=body.answers, idempotency_key=body.idempotency_key,
        )}
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/approvals/{request_id}/decision")
def approval_decision(request_id: str, body: ApprovalDecisionIn) -> dict:
    try:
        return {"ok": True, **_missions().decide_approval(
            request_id, decision=body.decision, grantor=body.grantor,
            idempotency_key=body.idempotency_key,
        )}
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/missions/{mission_id}/interrupt")
def mission_interrupt(mission_id: str, body: MissionInterruptIn) -> dict:
    try:
        return {"ok": True, "mission": _missions().interrupt(mission_id, idempotency_key=body.idempotency_key)}
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/missions/{mission_id}/continue")
def mission_continue(mission_id: str, body: MissionContinueIn) -> dict:
    try:
        return {"ok": True, "mission": _missions().continue_mission(
            mission_id, objective=body.objective, idempotency_key=body.idempotency_key,
        )}
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/missions/{mission_id}/resolve-recovery")
def mission_resolve_recovery(mission_id: str, body: MissionRecoveryResolutionIn,
                             authorization: str = Header(default="")) -> dict:
    _require_recovery_authority(authorization)
    try:
        return {"ok": True, **_missions().resolve_recovery(
            mission_id, decision=body.decision, reason=body.reason,
            grantor=body.grantor, idempotency_key=body.idempotency_key,
        )}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/missions/{mission_id}/reports")
def mission_reports(mission_id: str) -> dict:
    return {"ok": True, **_missions().reports(mission_id)}


@app.post("/api/missions/{mission_id}/reports")
def mission_report(mission_id: str, body: MissionReportIn) -> dict:
    try:
        return {"ok": True, "report": _missions().publish_report(
            mission_id, report_kind=body.kind, content=body.content,
            provenance=body.provenance, receipt_id=body.receipt_id,
        )}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/missions/{mission_id}/desktop-fallback")
def mission_desktop_fallback(mission_id: str, body: DesktopFallbackIn) -> dict:
    service = _missions()
    mission = service.mission(mission_id)
    project_row = service.project_for_mission(mission_id)
    if not mission or not project_row:
        raise HTTPException(404, "unknown mission")
    try:
        handoff = prepare_desktop_fallback(
            mission=mission, project=project_row, reports=service.reports(mission_id),
            continuation=body.continuation, open_folder=body.open_desktop,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True, "handoff": handoff}


class BeatIn(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    role: str = ""
    mission: str = ""
    phase: str = "build"
    status: str = "running"
    task_id: Optional[str] = None


@app.post("/api/live/beat")
def live_beat(body: BeatIn) -> dict:
    wr = _workroom()
    try:
        path = write_beat(
            wr,
            agent_id=body.id,
            role=body.role,
            mission=body.mission,
            phase=body.phase,
            status=body.status if body.status != "waiting_for_user" else "running",
        )
        run = upsert_run(
            wr,
            run_id=body.id,
            agent_id=body.id,
            task_id=body.task_id,
            role=body.role,
            mission=body.mission,
            phase=body.phase,
            status=body.status,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "path": str(path), "run": run}


class ModeIn(BaseModel):
    mode: str


@app.post("/api/mode")
def set_mode(body: ModeIn) -> dict:
    try:
        path = write_mode(_workroom(), body.mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "path": str(path), "mode": body.mode.strip().lower()}


class GauntletIn(BaseModel):
    on: bool
    reason: str = ""


@app.post("/api/gauntlet")
def set_gauntlet_switch(body: GauntletIn) -> dict:
    try:
        state = set_gauntlet(_workroom(), body.on, body.reason)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **state}


class MorningIn(BaseModel):
    on: bool
    hour: int = 6
    minute: int = 0


@app.post("/api/morning-open")
def set_morning_switch(body: MorningIn) -> dict:
    try:
        state = set_morning(_workroom(), body.on, body.hour, body.minute)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **state}


@app.get("/api/services")
def services() -> dict:
    return list_services(_workroom(), tcp_only=True)


class ServiceIn(BaseModel):
    action: str


@app.post("/api/services/{name}")
def service_control(name: str, body: ServiceIn) -> dict:
    try:
        return control(_workroom(), name, body.action)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    lane: str = "now"
    status: str = "queued"
    owner: str = "assistant"
    next_action: str = ""
    pcr_path: str = ""


class TaskPatch(BaseModel):
    title: Optional[str] = None
    lane: Optional[str] = None
    status: Optional[str] = None
    owner: Optional[str] = None
    next_action: Optional[str] = None
    pcr_path: Optional[str] = None


@app.get("/api/tasks")
def tasks() -> dict:
    wr = _workroom()
    _ensure_store(wr)
    return {"items": list_tasks(wr)}


@app.post("/api/tasks")
def task_create(body: TaskIn) -> dict:
    wr = _workroom()
    _ensure_store(wr)
    try:
        task = create_task(
            wr,
            title=body.title,
            lane=body.lane,
            status=body.status,
            owner=body.owner,
            next_action=body.next_action,
            pcr_path=normalize_pcr_link(wr, body.pcr_path),
        )
        export_tracker(wr)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "task": task}


@app.post("/api/tasks/{task_id}")
def task_patch(task_id: str, body: TaskPatch) -> dict:
    wr = _workroom()
    try:
        task = update_task(
            wr,
            task_id,
            title=body.title or None,
            lane=body.lane or None,
            status=body.status or None,
            owner=body.owner or None,
            next_action=body.next_action or None,
            pcr_path=normalize_pcr_link(wr, body.pcr_path) if body.pcr_path is not None else None,
        )
        export_tracker(wr)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "task": task}


@app.post("/api/tasks/{task_id}/wait")
def task_wait(task_id: str) -> dict:
    wr = _workroom()
    if not get_task(wr, task_id):
        raise HTTPException(404, "unknown task")
    try:
        task = update_task(
            wr,
            task_id,
            status="waiting_for_user",
            lane="awaiting",
            next_action="principal decision",
        )
        export_tracker(wr)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "task": task}


@app.post("/api/tasks/{task_id}/not-now")
def task_not_now(task_id: str) -> dict:
    wr = _workroom()
    if not get_task(wr, task_id):
        raise HTTPException(404, "unknown task")
    try:
        task = update_task(
            wr,
            task_id,
            status="parked",
            lane="parked",
            next_action="revisit: principal said not now",
        )
        export_tracker(wr)
        write_principal_reply(
            wr, task_id=task_id, text="not now", parked=True
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "task": task}


@app.post("/api/tasks/{task_id}/resume")
def task_resume(task_id: str) -> dict:
    wr = _workroom()
    if not get_task(wr, task_id):
        raise HTTPException(404, "unknown task")
    try:
        task = update_task(
            wr,
            task_id,
            status="running",
            lane="now",
            next_action="resumed",
        )
        export_tracker(wr)
        write_principal_reply(wr, task_id=task_id, text="resumed from the board")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "task": task}


class AnswerIn(BaseModel):
    text: str = Field(default="", max_length=2000)
    park: bool = False


@app.post("/api/tasks/{task_id}/answer")
def task_answer(task_id: str, body: AnswerIn) -> dict:
    wr = _workroom()
    if not get_task(wr, task_id):
        raise HTTPException(404, "unknown task")
    clipped = (body.text or "").strip()[:2000]
    try:
        if body.park:
            task = update_task(
                wr,
                task_id,
                status="parked",
                lane="parked",
                next_action="revisit: principal said not now",
            )
            inbox = write_principal_reply(
                wr, task_id=task_id, text=clipped or "not now", parked=True
            )
        else:
            if not clipped:
                raise HTTPException(400, "empty ruling")
            task = update_task(
                wr,
                task_id,
                status="running",
                lane="now",
                next_action=clipped[:500],
            )
            inbox = write_principal_reply(wr, task_id=task_id, text=clipped)
        export_tracker(wr)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "task": task, "dispatch": inbox}


class DeployIn(BaseModel):
    task_id: str = Field(min_length=1, max_length=32)
    agent_id: str = Field(min_length=1, max_length=64)
    mission: str = ""


class RunLogIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    level: str = "progress"


@app.post("/api/runs/deploy")
def runs_deploy(body: DeployIn) -> dict:
    wr = _workroom()
    _ensure_store(wr)
    try:
        out = deploy_run(wr, task_id=body.task_id, agent_id=body.agent_id, mission=body.mission)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **out}


@app.post("/api/runs/{run_id}/stop")
def runs_stop(run_id: str) -> dict:
    wr = _workroom()
    try:
        out = stop_run(wr, run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **out}


@app.post("/api/runs/{run_id}/logs")
def runs_log(run_id: str, body: RunLogIn) -> dict:
    try:
        event = append_run_log(_workroom(), run_id, body.message, body.level)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "event": event}


@app.get("/api/runs/{run_id}/events")
def runs_events(run_id: str) -> dict:
    try:
        return {"ok": True, "items": list_run_events(_workroom(), run_id)}
    except ValueError as exc:
        raise HTTPException(404 if str(exc) == "unknown run" else 400, str(exc)) from exc


@app.get("/api/runs/{run_id}/explain")
def runs_explain(run_id: str) -> dict:
    wr = _workroom()
    if run_id.startswith("mission:"):
        mission_id = run_id.removeprefix("mission:")
        service = configured_mission_service(wr)
        mission = service.mission(mission_id)
        if not mission:
            raise HTTPException(404, "unknown mission")
        events = service.events(mission_id)
        interactions = service.interaction_history(mission_id)
        reports = service.reports(mission_id)
        projected = project_timeline(events, run_id=run_id, interactions=interactions, reports=reports["items"])
        return {
            "ok": True, "run": _mission_run(mission), "task": None, "live": None,
            "events": projected["timeline"], "provider_trace": projected["provider_trace"],
            "report": {"path": "", "available": reports["status"] == "available",
                       "status": reports["status"], "items": reports["items"],
                       "synthesized": reports["synthesized"]}, "source": mission["source"],
            "actions": {
                "interrupt": {"available": service.features.app_server_enabled and mission["state"] in {"running", "needs_input"},
                              "reason": "" if service.features.app_server_enabled and mission["state"] in {"running", "needs_input"} else "Provider controls disabled or mission not interruptible"},
                "continue": {"available": service.features.app_server_enabled and mission["state"] == "interrupted",
                             "reason": "" if service.features.app_server_enabled and mission["state"] == "interrupted" else "Provider controls disabled or observed interruption required"},
                "resolve_recovery": _recovery_action(mission),
            },
        }
    try:
        return {"ok": True, **explain_run(wr, run_id)}
    except ValueError as exc:
        raise HTTPException(404 if str(exc) == "unknown run" else 400, str(exc)) from exc


def _event_summary(event: dict) -> str:
    payload = event.get("payload") or {}
    observation = payload.get("payload") if isinstance(payload, dict) else None
    params = observation.get("params") if isinstance(observation, dict) else None
    if isinstance(params, dict):
        for key in ("delta", "message", "error"):
            if isinstance(params.get(key), str) and params[key].strip():
                return params[key][:1000]
    return f"Observed from {event['source']}"


WATCH_FILES = {
    "MODE.md",
    "HANDOVER.md",
    "TRACKER.md",
    "MEMORY.md",
    "LEDGER.md",
    "services.yml",
    "control.db",
    "dispatch.json",
    "GAUNTLET_ACTIVE",
}
WATCH_DIRS = {"live", "reports"}


def _watch_filter(_change: Change, path: str) -> bool:
    name = Path(path).name
    if name.endswith(("-journal", ".pyc", ".log")):
        return False
    if name in WATCH_FILES:
        return True
    return any(part in WATCH_DIRS for part in Path(path).parts)


@app.websocket("/api/stream")
async def stream(ws: WebSocket) -> None:
    await ws.accept()
    if not WORKROOM.is_dir():
        await ws.close(code=1011)
        return
    await room.join(ws)
    await ws.send_json(await asyncio.to_thread(compose))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await room.leave(ws)


if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="ui")
