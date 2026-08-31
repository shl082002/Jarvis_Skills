"""Dream clock — tier (b) launchd arm. Off until principal arms."""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import Any

CONFIG_NAME = "DREAM.json"
DEFAULT_INTERVAL = 300


def config_path(workroom: Path) -> Path:
    return workroom / "run" / CONFIG_NAME


def read_dream(workroom: Path) -> dict[str, Any]:
    from dreaming import read_config

    return read_config(workroom)


def _script(workroom: Path) -> Path:
    for cand in (
        workroom / "bin" / "dream",
        workroom / "kit" / "bin" / "dream",
    ):
        if cand.is_file():
            return cand
    raise FileNotFoundError("dream binary missing — re-run kit install")


def _label(workroom: Path) -> str:
    digest = hashlib.sha256(str(workroom.resolve()).encode()).hexdigest()[:12]
    return f"com.jarvis.dream.{digest}"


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


def set_dream(
    workroom: Path,
    on: bool,
    *,
    interval_seconds: int = DEFAULT_INTERVAL,
) -> dict[str, Any]:
    workroom = workroom.resolve()
    path = config_path(workroom)
    path.parent.mkdir(parents=True, exist_ok=True)
    label = _label(workroom)
    plist = _plist_path(workroom)
    state = read_dream(workroom)
    state["interval_seconds"] = max(60, min(3600, interval_seconds))
    state["label"] = label
    state["backend"] = "launchd" if on and sys.platform == "darwin" else "none"
    state["last_error"] = ""
    if on and sys.platform != "darwin":
        state["on"] = False
        state["last_error"] = "launchd only on macOS — use dream tick manually"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return state
    if on:
        script = _script(workroom)
        log_out = workroom / "logs" / "dream.launchd.out.log"
        log_err = workroom / "logs" / "dream.launchd.err.log"
        log_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "Label": label,
            "ProgramArguments": [str(script), "tick"],
            "WorkingDirectory": str(workroom.parent),
            "EnvironmentVariables": {"JARVIS_WORKROOM": str(workroom)},
            "StartInterval": state["interval_seconds"],
            "StandardOutPath": str(log_out),
            "StandardErrorPath": str(log_err),
            "RunAtLoad": True,
        }
        plist.write_bytes(plistlib.dumps(payload))
        uid = os.getuid()
        subprocess.run(
            ["launchctl", "bootstrap", f"gui/{uid}", str(plist)],
            check=True,
            capture_output=True,
            text=True,
        )
        state["on"] = True
    else:
        _unload_darwin(label, plist)
        state["on"] = False
        state["backend"] = "none"
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state
