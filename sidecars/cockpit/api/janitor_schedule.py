"""Janitor clock — tier (a) launchd arm. Off until principal arms. Never executes work."""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import Any

CONFIG_NAME = "JANITOR.json"
DEFAULT_INTERVAL = 30


def config_path(workroom: Path) -> Path:
    return workroom / "run" / CONFIG_NAME


def read_janitor(workroom: Path) -> dict[str, Any]:
    path = config_path(workroom)
    defaults = {
        "on": False,
        "interval_seconds": DEFAULT_INTERVAL,
        "telegram_alerts": False,
        "note": "Tier (a) reap-only. Off until armed. Never promotes work.",
        "backend": "none",
        "last_error": "",
        "label": "",
    }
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
    out["telegram_alerts"] = bool(out.get("telegram_alerts"))
    try:
        out["interval_seconds"] = max(15, min(3600, int(out.get("interval_seconds", DEFAULT_INTERVAL))))
    except (TypeError, ValueError):
        out["interval_seconds"] = DEFAULT_INTERVAL
    return out


def _script(workroom: Path) -> Path:
    for cand in (
        workroom / "bin" / "janitor",
        workroom / "kit" / "bin" / "janitor",
    ):
        if cand.is_file():
            return cand
    raise FileNotFoundError("janitor binary missing — re-run kit install / copy bin/janitor")


def _label(workroom: Path) -> str:
    digest = hashlib.sha256(str(workroom.resolve()).encode()).hexdigest()[:12]
    return f"com.jarvis.janitor.{digest}"


def _plist_path(workroom: Path) -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{_label(workroom)}.plist"


def _unload_darwin(label: str, plist: Path) -> None:
    uid = os.getuid()
    subprocess.run(
        ["launchctl", "bootout", f"gui/{uid}/{label}"],
        check=False,
        capture_output=True,
        text=True,
    )
    if plist.is_file():
        plist.unlink()


def _load_darwin(workroom: Path, interval: int) -> str:
    script = _script(workroom).resolve()
    label = _label(workroom)
    agents = Path.home() / "Library" / "LaunchAgents"
    agents.mkdir(parents=True, exist_ok=True)
    plist = _plist_path(workroom)
    # bash script — ProgramArguments must invoke shell
    payload = {
        "Label": label,
        "ProgramArguments": ["/bin/bash", str(script), "tick"],
        "EnvironmentVariables": {
            "JARVIS_WORKROOM": str(workroom.resolve()),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin:/usr/local/bin"),
        },
        "StartInterval": int(interval),
        "StandardOutPath": str(workroom / "logs" / "janitor.launchd.out.log"),
        "StandardErrorPath": str(workroom / "logs" / "janitor.launchd.err.log"),
        "RunAtLoad": True,
    }
    (workroom / "logs").mkdir(parents=True, exist_ok=True)
    with plist.open("wb") as fh:
        plistlib.dump(payload, fh)
    uid = os.getuid()
    subprocess.run(
        ["launchctl", "bootstrap", f"gui/{uid}", str(plist)],
        check=True,
        capture_output=True,
        text=True,
    )
    return "launchd"


def set_janitor(
    workroom: Path,
    on: bool,
    *,
    interval_seconds: int = DEFAULT_INTERVAL,
    telegram_alerts: bool = False,
) -> dict[str, Any]:
    """Arm/disarm. telegram_alerts is stored but unused in 4a (P4-2 Off)."""
    run = workroom / "run"
    run.mkdir(parents=True, exist_ok=True)
    interval_seconds = max(15, min(3600, int(interval_seconds)))
    err = ""
    backend = "none"
    label = _label(workroom)
    plist = _plist_path(workroom)
    if sys.platform == "darwin":
        try:
            _unload_darwin(label, plist)
            if on:
                backend = _load_darwin(workroom, interval_seconds)
        except (OSError, subprocess.CalledProcessError, FileNotFoundError) as exc:
            detail = getattr(exc, "stderr", None) or getattr(exc, "stdout", None) or str(exc)
            err = str(detail)[:400]
            on = False
            backend = "none"
    elif on:
        err = "Janitor timer is launchd (macOS). Arm on a Mac, or run bin/janitor tick from cron yourself."
        on = False
    data = {
        "on": on,
        "interval_seconds": interval_seconds,
        "telegram_alerts": bool(telegram_alerts),
        "note": "Tier (a) reap-only. Never promotes/claims work. Telegram Off until P4-2 flip.",
        "backend": backend,
        "last_error": err,
        "label": label if on else "",
    }
    config_path(workroom).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return read_janitor(workroom)
