"""Dedicated loopback service that exclusively owns Codex App Server stdio."""
from __future__ import annotations

import hashlib
import json
import os
import queue
import secrets
import signal
import socket
import threading
import urllib.parse
from concurrent.futures import Future
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping

from providers.base import (
    ProviderContinuationReceipt, ProviderInteractionReceipt, ProviderInterruptReceipt,
    ProviderStartReceipt,
)
from providers.codex.supervisor import CodexStdioSupervisor
from providers.codex.transport import SUPERVISOR_HOST, SUPERVISOR_PORT, validate_token_file

MAX_BODY = 16 * 1024
MAX_QUEUE = 32


class InteractionInbox:
    """Bounded, process-local feed of normalized provider server requests and acknowledgements."""

    def __init__(self, max_items: int = 4096, state_file: Path | None = None) -> None:
        self.max_items = max_items
        self.state_file = state_file
        self._items: list[dict[str, Any]] = []
        self._sequence = 0
        self._lock = threading.Lock()
        if state_file and state_file.exists():
            if state_file.stat().st_mode & 0o077:
                raise PermissionError("supervisor event file must not be group/world accessible")
            stored = json.loads(state_file.read_text(encoding="utf-8"))
            self._sequence = int(stored.get("cursor") or 0)
            self._items = list(stored.get("items") or [])[-max_items:]

    def observe(self, observation: dict[str, Any]) -> None:
        method = observation.get("method")
        if method not in {
            "item/tool/requestUserInput", "item/commandExecution/requestApproval",
            "item/fileChange/requestApproval", "item/permissions/requestApproval",
            "serverRequest/resolved", "item/agentMessage/delta",
            "item/commandExecution/outputDelta", "item/fileChange/outputDelta",
            "item/fileChange/patchUpdated", "thread/tokenUsage/updated",
            "turn/started", "turn/completed", "error", "warning",
            "item/started", "item/completed",
        }:
            return
        with self._lock:
            self._sequence += 1
            self._items.append({"cursor": self._sequence, "observation": observation})
            self._items = self._items[-self.max_items:]
            self._persist()

    def after(self, cursor: int) -> dict[str, Any]:
        with self._lock:
            oldest = self._items[0]["cursor"] if self._items else self._sequence + 1
            epoch = str(self._items[-1]["observation"].get("connection_epoch") or "") if self._items else ""
            return {"cursor": self._sequence, "latest_cursor": self._sequence, "oldest_cursor": oldest,
                    "gap": cursor < oldest - 1, "connection_epoch": epoch,
                    "items": [dict(item) for item in self._items if item["cursor"] > cursor]}

    def _persist(self) -> None:
        if not self.state_file:
            return
        self.state_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.state_file.with_suffix(self.state_file.suffix + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, (json.dumps({"cursor": self._sequence, "items": self._items}, sort_keys=True) + "\n").encode())
        finally:
            os.close(descriptor)
        os.replace(temporary, self.state_file)
        self.state_file.chmod(0o600)


def ensure_token_file(path: Path) -> str:
    if not path.is_absolute():
        raise ValueError("supervisor token path must be absolute")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.parent.chmod(0o700)
    except PermissionError:
        pass
    if path.exists():
        return validate_token_file(path)
    token = secrets.token_urlsafe(48)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(descriptor, (token + "\n").encode("utf-8"))
    finally:
        os.close(descriptor)
    return validate_token_file(path)


class CommandQueue:
    def __init__(self, provider: Any, *, state_file: Path, maxsize: int = MAX_QUEUE) -> None:
        self.provider = provider
        self.state_file = state_file
        self.jobs: queue.Queue[tuple[str, dict[str, Any], Future]] = queue.Queue(maxsize=maxsize)
        self.cache = self._load_cache()
        self.inflight: dict[str, tuple[str, Future]] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._worker = threading.Thread(
            target=self._run, name="codex-supervisor-command-worker", daemon=True
        )

    def start(self) -> None:
        self._worker.start()

    def submit(self, operation: str, payload: dict[str, Any], timeout: float = 30.0) -> dict[str, Any]:
        key = payload.get("idempotency_key")
        if not isinstance(key, str) or not key:
            raise ValueError("idempotency_key is required")
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        cache_key = f"{operation}:{key}"
        with self._lock:
            cached = self.cache.get(cache_key)
            if cached:
                if cached["digest"] != digest:
                    raise ValueError("idempotency key already used with different payload")
                return dict(cached["result"])
            pending = self.inflight.get(cache_key)
            if pending:
                if pending[0] != digest:
                    raise ValueError("idempotency key already used with different payload")
                future = pending[1]
            else:
                future = Future()
                self.inflight[cache_key] = (digest, future)
                try:
                    self.jobs.put_nowait((operation, payload, future))
                except queue.Full as exc:
                    self.inflight.pop(cache_key, None)
                    raise RuntimeError("supervisor command queue is full") from exc
        return future.result(timeout=timeout)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                operation, payload, future = self.jobs.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                if operation == "mission.start":
                    receipt: ProviderStartReceipt | ProviderInteractionReceipt = self.provider.start_mission(
                        mission_id=payload["mission_id"], cwd=payload["cwd"],
                        objective=payload["objective"], idempotency_key=payload["idempotency_key"],
                        persona_prompt=payload.get("persona_prompt", ""), persona_digest=payload.get("persona_digest", ""),
                    )
                elif operation == "interaction.respond":
                    receipt = self.provider.respond_interaction(
                        provider_request_id=payload["provider_request_id"],
                        interaction_kind=payload["interaction_kind"], response=payload["response"],
                        idempotency_key=payload["idempotency_key"],
                    )
                elif operation == "mission.interrupt":
                    receipt = self.provider.interrupt_mission(
                        thread_id=payload["thread_id"], turn_id=payload["turn_id"],
                        idempotency_key=payload["idempotency_key"],
                    )
                elif operation == "mission.continue":
                    receipt = self.provider.continue_mission(
                        thread_id=payload["thread_id"], previous_turn_id=payload["previous_turn_id"],
                        objective=payload["objective"], idempotency_key=payload["idempotency_key"],
                    )
                else:
                    raise ValueError("unsupported operation")
                result = asdict(receipt)
                cache_key = f"{operation}:{payload['idempotency_key']}"
                with self._lock:
                    self.cache[cache_key] = {
                        "digest": hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                        "result": result,
                    }
                    self._persist_cache()
                    self.inflight.pop(cache_key, None)
                future.set_result(result)
            except Exception as exc:
                with self._lock:
                    if isinstance(payload.get("idempotency_key"), str):
                        self.inflight.pop(f"{operation}:{payload['idempotency_key']}", None)
                future.set_exception(exc)
            finally:
                self.jobs.task_done()

    def _load_cache(self) -> dict[str, Any]:
        if not self.state_file.exists():
            return {}
        if self.state_file.stat().st_mode & 0o077:
            raise PermissionError("supervisor state file must not be group/world accessible")
        payload = json.loads(self.state_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("supervisor state file must contain an object")
        return payload

    def _persist_cache(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.state_file.with_suffix(self.state_file.suffix + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, (json.dumps(self.cache, sort_keys=True) + "\n").encode())
        finally:
            os.close(descriptor)
        os.replace(temporary, self.state_file)
        self.state_file.chmod(0o600)

    def stop(self) -> None:
        self._stop.set()
        while True:
            try:
                _operation, _payload, future = self.jobs.get_nowait()
            except queue.Empty:
                break
            if not future.done():
                future.set_exception(RuntimeError("supervisor is stopping"))
            self.jobs.task_done()
        self._worker.join(timeout=5)

    def metrics(self) -> dict[str, int]:
        return {"queue_depth": self.jobs.qsize(), "cached_requests": len(self.cache)}


class SupervisorHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # Permit an immediate supervised restart after server_close releases the
    # listener; an actively bound owner still wins and collision still fails.
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler], *,
                 token: str, commands: CommandQueue, provider: Any) -> None:
        self.token = token
        self.commands = commands
        self.provider = provider
        self.interactions = InteractionInbox()
        super().__init__(address, handler, bind_and_activate=True)


class Handler(BaseHTTPRequestHandler):
    server: SupervisorHTTPServer

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/v1/interactions":
            if self.headers.get("Authorization") != f"Bearer {self.server.token}":
                self._send(401, {"error": "authentication required"})
                return
            try:
                cursor = max(0, int(urllib.parse.parse_qs(parsed.query).get("after", ["0"])[0]))
            except ValueError:
                self._send(400, {"error": "after must be an integer"})
                return
            self._send(200, self.server.interactions.after(cursor))
            return
        if parsed.path != "/health":
            self._send(404, {"error": "not found"})
            return
        health = dict(self.server.provider.health())
        health.update(self.server.commands.metrics())
        self._send(200, health)

    def do_POST(self) -> None:
        paths = {
            "/v1/missions/start": ("mission.start", ("mission_id", "cwd", "objective", "idempotency_key")),
            "/v1/interactions/respond": ("interaction.respond", ("provider_request_id", "interaction_kind", "idempotency_key")),
            "/v1/missions/interrupt": ("mission.interrupt", ("thread_id", "turn_id", "idempotency_key")),
            "/v1/missions/continue": ("mission.continue", ("thread_id", "previous_turn_id", "objective", "idempotency_key")),
        }
        if self.path not in paths:
            self._send(404, {"error": "not found"})
            return
        if self.headers.get("Authorization") != f"Bearer {self.server.token}":
            self._send(401, {"error": "authentication required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                raise ValueError("invalid request size")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be an object")
            operation, required = paths[self.path]
            string_fields = tuple(key for key in required if key != "provider_request_id")
            if any(not isinstance(payload.get(key), str) or not payload[key].strip() for key in string_fields):
                raise ValueError("required interaction fields are missing")
            if operation == "interaction.respond":
                request_id = payload.get("provider_request_id")
                if (isinstance(request_id, bool) or not isinstance(request_id, (str, int))
                        or (isinstance(request_id, str) and not request_id)):
                    raise ValueError("provider request id must be a string or integer")
                if payload["interaction_kind"] not in {"question", "approval"} or not isinstance(payload.get("response"), dict):
                    raise ValueError("interaction kind and response are invalid")
            result = self.server.commands.submit(operation, payload)
            self._send(200, result)
        except ValueError as exc:
            self._send(409, {"error": str(exc)})
        except Exception:
            self._send(503, {"error": "supervisor command unavailable"})

    def _send(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        # Method/path/status only; headers and bodies are never logged.
        print(f"codex-supervisor http {self.command} {self.path} {args[1] if len(args) > 1 else '-'}")


def build_server(*, provider: Any, token_file: Path, state_file: Path,
                 host: str = SUPERVISOR_HOST, port: int = SUPERVISOR_PORT,
                 allow_test_port: bool = False, interactions: InteractionInbox | None = None) -> SupervisorHTTPServer:
    if host != SUPERVISOR_HOST:
        raise ValueError("supervisor must bind to 127.0.0.1")
    if port != SUPERVISOR_PORT and not allow_test_port:
        raise ValueError("supervisor production port is fixed at 5681")
    if not state_file.is_absolute():
        raise ValueError("supervisor state path must be absolute")
    token = ensure_token_file(token_file)
    commands = CommandQueue(provider, state_file=state_file)
    try:
        server = SupervisorHTTPServer((host, port), Handler, token=token, commands=commands, provider=provider)
        if interactions is not None:
            server.interactions = interactions
    except OSError as exc:
        raise RuntimeError(f"supervisor refuses occupied port {host}:{port}") from exc
    commands.start()
    return server


def serve(server: SupervisorHTTPServer, provider: Any) -> None:
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
        provider.stop()
        server.commands.stop()


def run() -> None:
    workroom = Path(os.environ.get("JARVIS_WORKROOM", "")).expanduser()
    if not workroom.is_absolute() or not workroom.is_dir():
        raise SystemExit("JARVIS_WORKROOM must be an existing absolute directory")
    token_file = Path(os.environ.get("JARVIS_CODEX_SUPERVISOR_TOKEN_FILE", workroom / "run/codex-supervisor.token"))
    state_file = Path(os.environ.get("JARVIS_CODEX_SUPERVISOR_STATE_FILE", workroom / "run/codex-supervisor-state.json"))
    event_file = Path(os.environ.get("JARVIS_CODEX_SUPERVISOR_EVENT_FILE", workroom / "run/codex-supervisor-events.json"))
    os.environ["JARVIS_CODEX_SUPERVISOR_PROCESS"] = "1"
    interactions = InteractionInbox(state_file=event_file)
    provider = CodexStdioSupervisor(interactions.observe)
    server = build_server(
        provider=provider, token_file=token_file, state_file=state_file, interactions=interactions
    )
    try:
        provider.start()
    except Exception:
        server.server_close()
        provider.stop()
        server.commands.stop()
        raise

    def stop(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, name="codex-supervisor-shutdown", daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    serve(server, provider)


if __name__ == "__main__":
    run()
