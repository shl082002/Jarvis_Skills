"""Loopback-only authenticated transport between Cockpit API and supervisor."""
from __future__ import annotations

import json
import os
import stat
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Mapping

from providers.base import (
    JsonRpcId,
    ProviderContinuationReceipt, ProviderInteractionReceipt, ProviderInterruptReceipt,
    ProviderStartReceipt, ProviderUnavailable,
)

SUPERVISOR_HOST = "127.0.0.1"
SUPERVISOR_PORT = 5681
SUPERVISOR_URL = f"http://{SUPERVISOR_HOST}:{SUPERVISOR_PORT}"
HEALTH_TIMEOUT_SECONDS = 0.4
HEALTH_CACHE_SECONDS = 0.75


class SupervisorHealthCache:
    """Short-lived transport truth; stale success is never returned as ready."""

    def __init__(self, *, ttl: float = HEALTH_CACHE_SECONDS) -> None:
        self.ttl = ttl
        self._lock = threading.Lock()
        self._last_attempt_monotonic = 0.0
        self._last_success_monotonic: float | None = None
        self._last_success_at: str | None = None
        self._last_error: str | None = None
        self._last_error_at: str | None = None
        self._last_payload: dict[str, Any] | None = None

    def current(self, now: float) -> dict[str, Any] | None:
        if not self._last_payload or now - self._last_attempt_monotonic > self.ttl:
            return None
        return self._decorate(dict(self._last_payload), now, probe_state="cached")

    def probe(self, call: Any) -> dict[str, Any]:
        now = time.monotonic()
        current = self.current(now)
        if current:
            return current
        if not self._lock.acquire(blocking=False):
            return self._unavailable(now, "health probe already in flight", "probing")
        try:
            now = time.monotonic()
            current = self.current(now)
            if current:
                return current
            self._last_attempt_monotonic = now
            try:
                payload = call()
                if not isinstance(payload, dict):
                    raise ProviderUnavailable("supervisor returned a non-object health response")
                self._last_success_monotonic = time.monotonic()
                self._last_success_at = _utc_now()
                self._last_error = self._last_error_at = None
                self._last_payload = dict(payload)
                return self._decorate(dict(payload), time.monotonic(), probe_state="fresh")
            except Exception as exc:
                self._last_error = str(exc)
                self._last_error_at = _utc_now()
                failure = self._unavailable(time.monotonic(), str(exc), "error")
                self._last_payload = dict(failure)
                return failure
        finally:
            self._lock.release()

    def _unavailable(self, now: float, error: str, probe_state: str) -> dict[str, Any]:
        last_known = self._last_payload.get("state") if self._last_payload else None
        payload = {"state": "unavailable", "reason": error, "probe_state": probe_state}
        if last_known:
            payload["last_known_state"] = last_known
        return self._decorate(payload, now, probe_state=probe_state)

    def _decorate(self, payload: dict[str, Any], now: float, *, probe_state: str) -> dict[str, Any]:
        payload.update({
            "probe_state": probe_state,
            "last_success_at": self._last_success_at,
            "last_error": self._last_error,
            "last_error_at": self._last_error_at,
            "age_seconds": (
                round(max(0.0, now - self._last_success_monotonic), 3)
                if self._last_success_monotonic is not None else None
            ),
        })
        return payload


def _utc_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


_HEALTH_CACHES: dict[str, SupervisorHealthCache] = {}
_HEALTH_CACHES_LOCK = threading.Lock()


def _shared_health_cache(base_url: str) -> SupervisorHealthCache:
    with _HEALTH_CACHES_LOCK:
        return _HEALTH_CACHES.setdefault(base_url, SupervisorHealthCache())


def validate_token_file(path: Path) -> str:
    if not path.is_absolute():
        raise ValueError("supervisor token path must be absolute")
    link_info = path.lstat()
    if stat.S_ISLNK(link_info.st_mode):
        raise ValueError("supervisor token path must not be a symlink")
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("supervisor token path must be a regular file")
    if stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("supervisor token file must have mode 0600")
    if info.st_uid != os.getuid():
        raise PermissionError("supervisor token file must be owned by the current user")
    token = path.read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise ValueError("supervisor token is missing or too short")
    return token


class CodexSupervisorClient:
    """Provider client. It cannot import or spawn CodexStdioSupervisor."""

    def __init__(self, *, token_file: Path, base_url: str = SUPERVISOR_URL,
                 attempts: int = 2, timeout: float = 25.0, allow_test_port: bool = False,
                 health_cache: SupervisorHealthCache | None = None) -> None:
        parsed = urllib.parse.urlparse(base_url)
        valid_port = parsed.port == SUPERVISOR_PORT or (allow_test_port and isinstance(parsed.port, int))
        if parsed.scheme != "http" or parsed.hostname != SUPERVISOR_HOST or not valid_port:
            raise ValueError("supervisor URL must be fixed loopback http://127.0.0.1:5681")
        self.token_file = token_file
        self.base_url = base_url.rstrip("/")
        self.attempts = max(1, min(int(attempts), 3))
        self.timeout = timeout
        self.health_cache = health_cache or _shared_health_cache(self.base_url)

    def health(self) -> Mapping[str, Any]:
        return self.health_cache.probe(lambda: self._request(
            "GET", "/health", authenticated=False, attempts=1, timeout=HEALTH_TIMEOUT_SECONDS
        ))

    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str, persona_prompt: str = "",
                      persona_digest: str = "") -> ProviderStartReceipt:
        payload = self._request("POST", "/v1/missions/start", body={
            "mission_id": mission_id, "cwd": cwd, "objective": objective,
            "idempotency_key": idempotency_key, "persona_prompt": persona_prompt,
            "persona_digest": persona_digest,
        })
        try:
            return ProviderStartReceipt(
                provider=payload["provider"], protocol_version=payload["protocol_version"],
                thread_id=payload["thread_id"], turn_id=payload["turn_id"],
                connection_epoch=payload["connection_epoch"],
                initialized_user_agent=payload["initialized_user_agent"],
                schema_digest=payload["schema_digest"], observations=tuple(payload.get("observations") or ()),
            )
        except (KeyError, TypeError) as exc:
            raise ProviderUnavailable("supervisor returned an invalid start receipt") from exc

    def respond_interaction(self, *, provider_request_id: JsonRpcId, interaction_kind: str,
                            response: Mapping[str, Any], idempotency_key: str) -> ProviderInteractionReceipt:
        payload = self._request("POST", "/v1/interactions/respond", body={
            "provider_request_id": provider_request_id, "interaction_kind": interaction_kind,
            "response": dict(response), "idempotency_key": idempotency_key,
        })
        try:
            return ProviderInteractionReceipt(
                provider_request_id=payload["provider_request_id"],
                connection_epoch=payload["connection_epoch"], written=bool(payload["written"]),
                observed_ack=bool(payload.get("observed_ack", False)), receipt=str(payload.get("receipt") or ""),
            )
        except (KeyError, TypeError) as exc:
            raise ProviderUnavailable("supervisor returned an invalid interaction receipt") from exc

    def interactions(self, *, after: int = 0) -> Mapping[str, Any]:
        return self._request("GET", f"/v1/interactions?after={max(0, int(after))}")

    def interrupt_mission(self, *, thread_id: str, turn_id: str,
                          idempotency_key: str) -> ProviderInterruptReceipt:
        payload = self._request("POST", "/v1/missions/interrupt", body={
            "thread_id": thread_id, "turn_id": turn_id, "idempotency_key": idempotency_key,
        })
        return ProviderInterruptReceipt(
            thread_id=str(payload["thread_id"]), turn_id=str(payload["turn_id"]),
            connection_epoch=str(payload["connection_epoch"]), written=bool(payload["written"]),
            observed_interrupted=bool(payload.get("observed_interrupted", False)),
        )

    def continue_mission(self, *, thread_id: str, previous_turn_id: str, objective: str,
                         idempotency_key: str) -> ProviderContinuationReceipt:
        payload = self._request("POST", "/v1/missions/continue", body={
            "thread_id": thread_id, "previous_turn_id": previous_turn_id,
            "objective": objective, "idempotency_key": idempotency_key,
        })
        return ProviderContinuationReceipt(
            thread_id=str(payload["thread_id"]), previous_turn_id=str(payload["previous_turn_id"]),
            turn_id=str(payload["turn_id"]), connection_epoch=str(payload["connection_epoch"]),
            materialized=bool(payload["materialized"]),
        )

    def _request(self, method: str, path: str, *, body: Mapping[str, Any] | None = None,
                 authenticated: bool = True, attempts: int | None = None,
                 timeout: float | None = None) -> dict[str, Any]:
        data = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
        headers = {"Content-Type": "application/json"}
        if authenticated:
            try:
                token = validate_token_file(self.token_file)
            except (OSError, ValueError, PermissionError) as exc:
                raise ProviderUnavailable("supervisor authentication material is unavailable") from exc
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        last: Exception | None = None
        request_attempts = self.attempts if attempts is None else max(1, min(int(attempts), 3))
        request_timeout = self.timeout if timeout is None else timeout
        for attempt in range(request_attempts):
            try:
                with urllib.request.urlopen(request, timeout=request_timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ProviderUnavailable("supervisor returned a non-object response")
                    return payload
            except urllib.error.HTTPError as exc:
                detail = "supervisor request rejected"
                try:
                    parsed = json.loads(exc.read().decode("utf-8"))
                    if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                        detail = parsed["error"]
                except Exception:
                    pass
                if exc.code < 500:
                    raise ProviderUnavailable(detail) from exc
                last = ProviderUnavailable(detail)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last = exc
            if attempt + 1 < request_attempts:
                time.sleep(0.05 * (attempt + 1))
        raise ProviderUnavailable(f"supervisor unavailable after {request_attempts} attempts: {last}")
