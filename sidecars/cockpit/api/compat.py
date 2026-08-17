"""Compatibility policy for Mission Control workrooms.

The default keeps the original portable tracker behaviour.  A Codex/PCR
installation writes ``control-plane.json`` with ``tracker.mode`` set to
``legacy-read-only``; every tracker sync entrypoint consults this file before
reading or writing the legacy archive.
"""
from __future__ import annotations

import json
from pathlib import Path

CONFIG_NAME = "control-plane.json"
DEFAULT_CONFIG = {
    "version": 1,
    "mode": "portable",
    "durable_authority": ".jarvis",
    "tracker": {"mode": "read-write"},
    "pcr_root": "../PCR_DOCS",
}


def load_config(workroom: Path) -> dict:
    path = workroom / CONFIG_NAME
    if not path.is_file():
        return dict(DEFAULT_CONFIG)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        # Safety first: a present but unreadable policy must never re-enable a
        # legacy tracker writer by accident.
        return {
            **DEFAULT_CONFIG,
            "mode": "invalid-safe",
            "tracker": {"mode": "legacy-read-only"},
        }
    if not isinstance(data, dict):
        return {
            **DEFAULT_CONFIG,
            "mode": "invalid-safe",
            "tracker": {"mode": "legacy-read-only"},
        }
    merged = {**DEFAULT_CONFIG, **data}
    tracker = data.get("tracker")
    merged["tracker"] = tracker if isinstance(tracker, dict) else DEFAULT_CONFIG["tracker"]
    return merged


def tracker_is_legacy_read_only(workroom: Path) -> bool:
    tracker = load_config(workroom).get("tracker") or {}
    return tracker.get("mode") == "legacy-read-only"


def compatibility_summary(workroom: Path) -> dict:
    config = load_config(workroom)
    tracker = config.get("tracker") or {}
    return {
        "mode": config.get("mode", "portable"),
        "durable_authority": config.get("durable_authority", ".jarvis"),
        "tracker_mode": tracker.get("mode", "read-write"),
        "pcr_root": config.get("pcr_root", "../PCR_DOCS"),
    }


def pcr_root(workroom: Path) -> Path:
    configured = str(load_config(workroom).get("pcr_root") or "../PCR_DOCS")
    path = Path(configured).expanduser()
    if not path.is_absolute():
        path = workroom / path
    return path.resolve()


def normalize_pcr_link(workroom: Path, value: str) -> str:
    """Return a stable PCR-root-relative initiative link or raise ValueError."""
    raw = (value or "").strip()
    if not raw:
        return ""
    root = pcr_root(workroom)
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        # API clients may send either an initiative-relative path or the full
        # workspace-relative PCR_DOCS/... path.
        parts = candidate.parts
        if parts and parts[0] == root.name:
            candidate = workroom.parent / candidate
        else:
            candidate = root / candidate
    candidate = candidate.resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("pcr_path must stay inside the configured PCR root") from exc
    if candidate.is_dir():
        initiative = candidate
    elif candidate.is_file():
        initiative = candidate.parent
    else:
        raise ValueError("pcr_path does not exist")
    if not any((initiative / name).is_file() for name in ("PLANNING.md", "PROGRESS.md", "COMPLETION.md")):
        raise ValueError("pcr_path must identify a PCR initiative directory")
    return initiative.relative_to(root).as_posix()
