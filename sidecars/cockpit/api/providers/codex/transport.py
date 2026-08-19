"""Loopback-only authenticated transport between Cockpit API and supervisor."""
from __future__ import annotations

import json
import os
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Mapping

from providers.base import ProviderStartReceipt, ProviderUnavailable

SUPERVISOR_HOST = "127.0.0.1"
SUPERVISOR_PORT = 5681
SUPERVISOR_URL = f"http://{SUPERVISOR_HOST}:{SUPERVISOR_PORT}"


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
                 attempts: int = 2, timeout: float = 25.0, allow_test_port: bool = False) -> None:
        parsed = urllib.parse.urlparse(base_url)
        valid_port = parsed.port == SUPERVISOR_PORT or (allow_test_port and isinstance(parsed.port, int))
        if parsed.scheme != "http" or parsed.hostname != SUPERVISOR_HOST or not valid_port:
            raise ValueError("supervisor URL must be fixed loopback http://127.0.0.1:5681")
        self.token_file = token_file
        self.base_url = base_url.rstrip("/")
        self.attempts = max(1, min(int(attempts), 3))
        self.timeout = timeout

    def health(self) -> Mapping[str, Any]:
        try:
            return self._request("GET", "/health", authenticated=False)
        except ProviderUnavailable as exc:
            return {"state": "unavailable", "reason": str(exc)}

    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str) -> ProviderStartReceipt:
        payload = self._request("POST", "/v1/missions/start", body={
            "mission_id": mission_id, "cwd": cwd, "objective": objective,
            "idempotency_key": idempotency_key,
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

    def _request(self, method: str, path: str, *, body: Mapping[str, Any] | None = None,
                 authenticated: bool = True) -> dict[str, Any]:
        data = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
        headers = {"Content-Type": "application/json"}
        if authenticated:
            headers["Authorization"] = f"Bearer {validate_token_file(self.token_file)}"
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        last: Exception | None = None
        for attempt in range(self.attempts):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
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
            if attempt + 1 < self.attempts:
                time.sleep(0.05 * (attempt + 1))
        raise ProviderUnavailable(f"supervisor unavailable after {self.attempts} attempts: {last}")
