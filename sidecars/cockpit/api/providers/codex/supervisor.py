"""Dedicated stdio App Server owner. This module must run outside Uvicorn."""
from __future__ import annotations

import json
import hashlib
import os
import queue
import subprocess
import threading
import tempfile
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from pathlib import Path

from .protocol import (
    PINNED_CODEX_CLI_VERSION,
    ProtocolCompatibility,
    ProtocolError,
    normalize_observation,
    parse_jsonrpc_line,
)
from providers.base import (
    JsonRpcId,
    ProviderContinuationReceipt, ProviderInteractionReceipt, ProviderInterruptReceipt,
    ProviderStartReceipt,
)


@dataclass(frozen=True)
class SupervisorMetrics:
    state: str
    queue_depth: int
    inflight: int
    retries: int
    reconnects: int
    malformed_frames: int
    unknown_events: int
    orphan_responses: int


class CodexStdioSupervisor:
    """Own one child and one JSON-RPC request-ID space.

    Uvicorn imports are deliberately absent. Construction fails unless the
    dedicated process marker is present, preventing accidental reload ownership.
    """

    def __init__(self, observation_sink: Callable[[dict[str, Any]], None]) -> None:
        if os.environ.get("JARVIS_CODEX_SUPERVISOR_PROCESS") != "1":
            raise RuntimeError("Codex supervisor must run in its dedicated process")
        self._sink = observation_sink
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._pending: dict[int, queue.Queue[dict[str, Any]]] = {}
        self._write_lock = threading.Lock()
        self._next_id = 1
        self._epoch = ""
        self._schema_digest = ""
        self._user_agent = ""
        self._state = "stopped"
        self._retries = self._reconnects = self._malformed = self._unknown = self._orphans = 0

    def start(self) -> None:
        if self._process is not None:
            return
        version_output = subprocess.run(
            ["codex", "--version"], check=True, capture_output=True, text=True
        ).stdout.strip()
        version = version_output.removeprefix("codex-cli ")
        if version != PINNED_CODEX_CLI_VERSION:
            raise RuntimeError("installed Codex CLI differs from pinned protocol")
        self._process = subprocess.Popen(
            ["codex", "app-server", "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, bufsize=1,
        )
        self._epoch = str(uuid.uuid4())
        self._state = "initializing"
        self._reader = threading.Thread(target=self._read_loop, name="codex-app-server-reader", daemon=True)
        self._reader.start()
        response = self.request("initialize", {
            "clientInfo": {"name": "jarvis-mission-control", "version": "1"},
            "capabilities": {"experimentalApi": True},
        })
        user_agent = str(response.get("userAgent") or "")
        installed_digest = _installed_schema_digest()
        compatible, reason = ProtocolCompatibility(
            version, installed_digest, user_agent
        ).command_gate()
        if not compatible:
            self.stop()
            raise RuntimeError(reason)
        self.notify("initialized", {})
        self._schema_digest = installed_digest
        self._user_agent = user_agent
        self._state = "ready"

    def health(self) -> dict[str, Any]:
        metrics = self.metrics()
        return {**metrics.__dict__, "provider": "codex", "protocol_version": PINNED_CODEX_CLI_VERSION,
                "connection_epoch": self._epoch}

    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str, persona_prompt: str = "",
                      persona_digest: str = "") -> ProviderStartReceipt:
        if self._state != "ready":
            raise RuntimeError("App Server supervisor is not ready")
        thread_result = self.request("thread/start", {
            "cwd": cwd, "sandbox": "workspace-write", "approvalPolicy": "on-request",
            "ephemeral": False,
        })
        thread = thread_result.get("thread") or {}
        thread_id = thread.get("id")
        if not isinstance(thread_id, str) or not thread_id:
            raise RuntimeError("thread/start did not acknowledge a thread id")
        turn_result = self.request("turn/start", {
            "threadId": thread_id,
            "input": [{"type": "text", "text": objective}],
            "clientUserMessageId": idempotency_key,
        })
        turn = turn_result.get("turn") or {}
        turn_id = turn.get("id")
        if not isinstance(turn_id, str) or not turn_id:
            raise RuntimeError("turn/start did not acknowledge a turn id")
        return ProviderStartReceipt(
            provider="codex", protocol_version=PINNED_CODEX_CLI_VERSION,
            thread_id=thread_id, turn_id=turn_id, connection_epoch=self._epoch,
            initialized_user_agent=self._user_agent, schema_digest=self._schema_digest,
            observations=(
                {"method": "thread/started", "params": {"threadId": thread_id, "thread": thread}},
                {"method": "turn/started", "params": {"threadId": thread_id, "turn": turn}},
            ),
        )

    def request(self, method: str, params: dict[str, Any], timeout: float = 20.0) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1
        result_queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=1)
        self._pending[request_id] = result_queue
        self._write({"id": request_id, "method": method, "params": params})
        try:
            response = result_queue.get(timeout=timeout)
        except queue.Empty as exc:
            self._pending.pop(request_id, None)
            raise TimeoutError(f"App Server request timed out: {method}") from exc
        if "error" in response:
            raise RuntimeError(f"App Server {method} failed: {response['error']}")
        return response.get("result") or {}

    def notify(self, method: str, params: dict[str, Any]) -> None:
        self._write({"method": method, "params": params})

    def respond_interaction(self, *, provider_request_id: JsonRpcId, interaction_kind: str,
                            response: dict[str, Any], idempotency_key: str) -> ProviderInteractionReceipt:
        if self._state != "ready":
            raise RuntimeError("App Server supervisor is not ready")
        if interaction_kind not in {"question", "approval"}:
            raise ValueError("interaction kind must be question or approval")
        # A server request is answered with the exact JSON-RPC request id. Writing
        # the frame is not the same as observing serverRequest/resolved.
        self._write({"id": provider_request_id, "result": response})
        return ProviderInteractionReceipt(
            provider_request_id=provider_request_id, connection_epoch=self._epoch,
            written=True, observed_ack=False, receipt=f"stdio-written:{provider_request_id}",
        )

    def interrupt_mission(self, *, thread_id: str, turn_id: str,
                          idempotency_key: str) -> ProviderInterruptReceipt:
        if self._state != "ready":
            raise RuntimeError("App Server supervisor is not ready")
        self.request("turn/interrupt", {"threadId": thread_id, "turnId": turn_id})
        return ProviderInterruptReceipt(
            thread_id=thread_id, turn_id=turn_id, connection_epoch=self._epoch,
            written=True, observed_interrupted=False,
        )

    def continue_mission(self, *, thread_id: str, previous_turn_id: str, objective: str,
                         idempotency_key: str) -> ProviderContinuationReceipt:
        if self._state != "ready":
            raise RuntimeError("App Server supervisor is not ready")
        resumed = self.request("thread/resume", {"threadId": thread_id})
        materialized = (resumed.get("thread") or {}).get("id") == thread_id
        if not materialized:
            raise RuntimeError("thread/resume did not materialize the bound thread")
        result = self.request("turn/start", {
            "threadId": thread_id, "input": [{"type": "text", "text": objective}],
            "clientUserMessageId": idempotency_key,
        })
        turn_id = (result.get("turn") or {}).get("id")
        if not isinstance(turn_id, str) or not turn_id:
            raise RuntimeError("turn/start did not acknowledge a continuation turn")
        return ProviderContinuationReceipt(
            thread_id=thread_id, previous_turn_id=previous_turn_id, turn_id=turn_id,
            connection_epoch=self._epoch, materialized=True,
        )

    def _write(self, frame: dict[str, Any]) -> None:
        process = self._process
        if process is None or process.stdin is None or process.poll() is not None:
            raise RuntimeError("App Server is not connected")
        with self._write_lock:
            process.stdin.write(json.dumps(frame, separators=(",", ":")) + "\n")
            process.stdin.flush()

    def _read_loop(self) -> None:
        process = self._process
        assert process and process.stdout
        for raw in process.stdout:
            try:
                frame = parse_jsonrpc_line(raw)
                observation = normalize_observation(raw, connection_epoch=self._epoch)
            except ProtocolError:
                self._malformed += 1
                self._state = "degraded"
                continue
            if observation["kind"] == "response":
                pending = self._pending.pop(frame["id"], None)
                if pending:
                    pending.put(frame)
                else:
                    self._orphans += 1
            else:
                if observation["method"] not in _KNOWN_EVENTS and observation["kind"] == "notification":
                    self._unknown += 1
                self._sink(observation)
        if self._state != "stopped":
            self._state = "disconnected"

    def stop(self) -> None:
        process = self._process
        self._state = "stopped"
        pending, self._pending = self._pending, {}
        for result_queue in pending.values():
            try:
                result_queue.put_nowait({"error": {"message": "supervisor stopping"}})
            except queue.Full:
                pass
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        self._process = None

    def metrics(self) -> SupervisorMetrics:
        return SupervisorMetrics(
            state=self._state, queue_depth=0, inflight=len(self._pending), retries=self._retries,
            reconnects=self._reconnects, malformed_frames=self._malformed,
            unknown_events=self._unknown, orphan_responses=self._orphans,
        )


_KNOWN_EVENTS = {
    "thread/started", "thread/status/changed", "thread/tokenUsage/updated", "turn/started",
    "turn/completed", "turn/diff/updated", "turn/plan/updated", "item/started",
    "item/completed", "item/agentMessage/delta", "item/commandExecution/outputDelta",
    "item/fileChange/outputDelta", "item/fileChange/patchUpdated", "serverRequest/resolved",
    "item/tool/requestUserInput", "item/commandExecution/requestApproval",
    "item/fileChange/requestApproval", "item/permissions/requestApproval",
    "error", "warning",
}


def _installed_schema_digest() -> str:
    """Regenerate the exact installed schema so same-version drift fails closed."""
    with tempfile.TemporaryDirectory(prefix="jarvis-codex-schema-") as tmp:
        subprocess.run(
            ["codex", "app-server", "generate-json-schema", "--experimental", "--out", tmp],
            check=True, stdout=subprocess.DEVNULL,
        )
        root = Path(tmp)
        files = {
            path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(item for item in root.rglob("*") if item.is_file())
        }
    return hashlib.sha256(
        "".join(f"{name}\0{digest}\n" for name, digest in files.items()).encode("utf-8")
    ).hexdigest()
