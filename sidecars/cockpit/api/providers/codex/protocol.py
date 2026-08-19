"""Strict, side-effect-free protocol boundary for Codex App Server JSONL.

Slice 0 intentionally does not spawn App Server.  It freezes the installed
protocol evidence and provides the parser/reducer boundary later slices use.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

PINNED_CODEX_CLI_VERSION = "0.148.0-alpha.9"
SCHEMA_MANIFEST = Path(__file__).with_name("schema-manifest.json")

_SECRET_KEYS = {
    "access_token", "api_key", "authorization", "cookie", "credential", "credentials",
    "encrypted_content", "id_token", "password", "refresh_token", "secret", "token",
}
_NORMALIZED_SECRET_KEYS = {re.sub(r"[^a-z0-9]", "", item) for item in _SECRET_KEYS}
_BEARER = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]+")
_ENV_SECRET = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|API_KEY))=([^\s]+)"
)


class ProtocolError(ValueError):
    """Raised when an upstream frame cannot safely enter the control plane."""


def _redact(value: Any, key: str | None = None) -> Any:
    normalized_key = re.sub(r"[^a-z0-9]", "", key.lower()) if key else ""
    if normalized_key in _NORMALIZED_SECRET_KEYS:
        return "[REDACTED]"
    if isinstance(value, Mapping):
        return {str(k): _redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        value = _BEARER.sub(r"\1[REDACTED]", value)
        return _ENV_SECRET.sub(r"\1=[REDACTED]", value)
    return value


def parse_jsonrpc_line(raw: bytes | str) -> dict[str, Any]:
    """Parse exactly one App Server JSONL frame and reject ambiguous shapes."""
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ProtocolError("frame is not valid UTF-8") from exc
    if not isinstance(raw, str) or not raw.strip():
        raise ProtocolError("frame is empty")
    if "\n" in raw.rstrip("\r\n"):
        raise ProtocolError("expected exactly one JSONL frame")
    try:
        frame = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProtocolError("frame is not valid JSON") from exc
    if not isinstance(frame, dict):
        raise ProtocolError("frame must be a JSON object")

    has_id = "id" in frame
    has_method = "method" in frame
    has_result = "result" in frame
    has_error = "error" in frame
    if has_id and (isinstance(frame["id"], bool) or not isinstance(frame["id"], (str, int))):
        raise ProtocolError("id must be a string or integer")
    if has_method and (not isinstance(frame["method"], str) or not frame["method"]):
        raise ProtocolError("method must be a non-empty string")
    if "params" in frame and frame["params"] is not None and not isinstance(frame["params"], dict):
        raise ProtocolError("params must be an object or null")
    if has_result and has_error:
        raise ProtocolError("response cannot contain both result and error")
    valid = (has_method and not has_result and not has_error) or (
        has_id and not has_method and (has_result ^ has_error)
    )
    if not valid:
        raise ProtocolError("frame is not a request, notification, or response")
    return frame


def _nested_id(params: Mapping[str, Any], camel: str) -> str | None:
    value = params.get(camel)
    return value if isinstance(value, str) and value else None


def normalize_observation(raw: bytes | str, *, connection_epoch: str) -> dict[str, Any]:
    """Return a redacted, correlation-rich, lossless provider observation."""
    if not connection_epoch:
        raise ProtocolError("connection epoch is required")
    frame = parse_jsonrpc_line(raw)
    params = frame.get("params") if isinstance(frame.get("params"), dict) else {}
    method = frame.get("method")
    kind = "response"
    if method is not None:
        kind = "server_request" if "id" in frame else "notification"
    redacted = _redact(frame)
    canonical = json.dumps(redacted, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    fingerprint = hashlib.sha256(
        f"{connection_epoch}\0{method or 'response'}\0{canonical}".encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": 1,
        "source": "codex-app-server",
        "connection_epoch": connection_epoch,
        "kind": kind,
        "method": method,
        "request_id": frame.get("id"),
        "thread_id": _nested_id(params, "threadId"),
        "turn_id": _nested_id(params, "turnId"),
        "item_id": _nested_id(params, "itemId"),
        "dedupe_key": fingerprint,
        "payload": redacted,
    }


@dataclass(frozen=True)
class ProtocolCompatibility:
    """Fail-closed gate for any future command-capable adapter."""

    installed_cli_version: str
    generated_schema_digest: str
    initialized_user_agent: str | None = None

    @classmethod
    def pinned_manifest(cls) -> dict[str, Any]:
        return json.loads(SCHEMA_MANIFEST.read_text(encoding="utf-8"))

    def command_gate(self) -> tuple[bool, str]:
        manifest = self.pinned_manifest()
        if self.installed_cli_version != manifest["codex_cli_version"]:
            return False, "codex CLI version differs from pinned protocol evidence"
        if self.generated_schema_digest != manifest["aggregate_sha256"]:
            return False, "generated App Server schema differs from pinned evidence"
        expected = manifest["codex_cli_version"]
        if self.initialized_user_agent and expected not in self.initialized_user_agent:
            return False, "initialize response user agent differs from pinned runtime"
        return True, "exact version and schema evidence match"
