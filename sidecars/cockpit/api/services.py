"""HAPPY via bin/svc. Registry names only — no arbitrary shell."""
from __future__ import annotations

import os
import re
import socket
import subprocess
from pathlib import Path

NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _svc_bin(workroom: Path) -> Path:
    return workroom / "bin" / "svc"


def _names(workroom: Path) -> list[str]:
    registry = workroom / "services.yml"
    if not registry.is_file():
        return []
    names: list[str] = []
    for line in registry.read_text(encoding="utf-8", errors="replace").splitlines():
        if re.match(r"^[A-Za-z0-9_-]+:\s*$", line):
            names.append(line.split(":", 1)[0])
    return names


def _field(workroom: Path, name: str, key: str) -> str:
    registry = workroom / "services.yml"
    if not registry.is_file():
        return ""
    in_s = False
    for line in registry.read_text(encoding="utf-8", errors="replace").splitlines():
        if re.match(rf"^{re.escape(name)}:\s*$", line):
            in_s = True
            continue
        if in_s and re.match(r"^[A-Za-z0-9_-]+:\s*$", line):
            break
        if in_s:
            m = re.match(rf"^\s+{re.escape(key)}:\s*(.*)$", line)
            if m:
                return m.group(1).strip()
    return ""


def _port_listening(port: str) -> bool:
    try:
        p = int(port)
    except ValueError:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.3)
    try:
        sock.connect(("127.0.0.1", p))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _listener(port: str) -> tuple[str, str]:
    """Return the first listener PID and cwd without probing HTTP."""
    if not port.isdigit():
        return "", ""
    try:
        pid_result = subprocess.run(
            ["lsof", "-nP", "-tiTCP:" + port, "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "", ""
    pid = next((line.strip() for line in pid_result.stdout.splitlines() if line.strip()), "")
    if not pid:
        return "", ""
    try:
        cwd_result = subprocess.run(
            ["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"],
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return pid, ""
    cwd = next((line[1:] for line in cwd_result.stdout.splitlines() if line.startswith("n")), "")
    return pid, cwd


def _expected_dir(workroom: Path, name: str) -> str:
    raw = _field(workroom, name, "dir")
    if not raw:
        return ""
    path = Path(raw)
    if not path.is_absolute():
        path = workroom.parent / path
    return str(path.resolve())


def _run(workroom: Path, args: list[str], timeout: int) -> tuple[int, str]:
    binary = _svc_bin(workroom)
    if not binary.is_file():
        return 127, "svc not installed in this workroom"
    try:
        result = subprocess.run(
            [str(binary), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, "svc timed out"
    text = (result.stdout or "") + (result.stderr or "")
    return result.returncode, text.strip()


def list_services(workroom: Path, *, tcp_only: bool = False) -> dict:
    """tcp_only: never HTTP-health (avoids deadlock when compose runs inside the worker)."""
    names = _names(workroom)
    if not names:
        return {"items": [], "note": "Nothing registered — greenfield."}
    if tcp_only:
        items = []
        listener_cache: dict[str, tuple[str, str]] = {}
        expected = {name: _expected_dir(workroom, name) for name in names}
        for name in names:
            port = _field(workroom, name, "port")
            pid, cwd = listener_cache.setdefault(port, _listener(port)) if port else ("", "")
            own_dir = expected[name]
            owns_listener = bool(pid and cwd and own_dir and (cwd == own_dir or cwd.startswith(own_dir + os.sep)))
            external_runtime_owners = [
                candidate
                for candidate in names
                if _field(workroom, candidate, "port") == port and _field(workroom, candidate, "stop")
            ]
            owns_registered_external_runtime = bool(
                pid
                and not any(
                    candidate_dir and cwd and (cwd == candidate_dir or cwd.startswith(candidate_dir + os.sep))
                    for candidate_dir in expected.values()
                )
                and external_runtime_owners == [name]
            )
            if not pid:
                status = "down"
            elif owns_listener or owns_registered_external_runtime:
                status = "up"
            else:
                status = "blocked"
            matches = [
                (candidate, candidate_dir)
                for candidate, candidate_dir in expected.items()
                if candidate_dir and cwd and (cwd == candidate_dir or cwd.startswith(candidate_dir + os.sep))
            ]
            owner = name if owns_listener or owns_registered_external_runtime else max(matches, key=lambda match: len(match[1]))[0] if matches else "external process" if pid else ""
            detail = (
                f"Registered external-runtime listener PID {pid} on 127.0.0.1:{port}"
                if owns_registered_external_runtime
                else f"Owned listener PID {pid} on 127.0.0.1:{port}"
                if status == "up"
                else f"Port {port} held by {owner} (PID {pid})"
                if status == "blocked"
                else f"No listener on 127.0.0.1:{port}"
            )
            items.append(
                {
                    "name": name,
                    "status": status,
                    "detail": detail,
                    "port": int(port) if port.isdigit() else None,
                    "pid": int(pid) if pid.isdigit() else None,
                    "cwd": cwd,
                    "owner": owner,
                    "notes": _field(workroom, name, "notes"),
                    "protected": name.startswith("ai-con-cockpit-"),
                    "environment": _field(workroom, name, "environment") or "local",
                    "role": _field(workroom, name, "role") or "service",
                    "connects": _field(workroom, name, "connects"),
                    "upstream": _field(workroom, name, "upstream"),
                    "upstream_env": _field(workroom, name, "upstream_env"),
                    "upstream_url": _field(workroom, name, "upstream_url"),
                }
            )
        return {"items": items, "ok": True, "raw": "tcp-only"}
    code, text = _run(workroom, ["status"], timeout=8)
    items = []
    for name in names:
        status = "unknown"
        for line in text.splitlines():
            if name in line.split():
                if "UP" in line:
                    status = "up"
                elif "DOWN" in line:
                    status = "down"
                elif "LISTENING" in line:
                    status = "listening"
                else:
                    status = "unknown"
                break
        items.append({"name": name, "status": status, "detail": ""})
    for item in items:
        for line in text.splitlines():
            if item["name"] in line:
                item["detail"] = line.strip()
                break
    return {"items": items, "ok": code == 0, "raw": text[:2000]}


def _board_port() -> str:
    return os.environ.get("COCKPIT_PORT") or os.environ.get("HEIMDALL_PORT") or "3847"


def control(workroom: Path, name: str, action: str) -> dict:
    if not NAME_RE.match(name) or name not in _names(workroom):
        raise ValueError("unknown service")
    if action not in {"up", "down", "restart"}:
        raise ValueError("action must be up, down, or restart")
    port = _field(workroom, name, "port")
    if action in {"down", "restart"} and (port == _board_port() or name.startswith("ai-con-cockpit-")):
        raise ValueError(
            "cannot stop Mission Control from its own face — that kills the board. Use the terminal."
        )
    if action == "up" and port and _port_listening(port):
        state = list_services(workroom, tcp_only=True)
        item = next((item for item in state["items"] if item["name"] == name), None)
        if item and item["status"] == "up":
            return {"ok": True, "output": f"{name} already owns :{port}", **state}
        owner = item.get("owner", "another process") if item else "another process"
        return {**state, "ok": False, "output": f"Cannot start {name}: :{port} is owned by {owner}"}
    timeout = 90 if action != "down" else 30
    code, text = _run(workroom, [action, name], timeout=timeout)
    return {"ok": code == 0, "output": text[:4000], **list_services(workroom, tcp_only=True)}
