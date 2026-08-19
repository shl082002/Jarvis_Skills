"""Immutable project-scoped worker identities for provider missions."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

WORKERS = frozenset({"dum-e", "u", "jocasta", "friday", "edith", "pepper", "happy"})
ROUTING_CONTRACT_VERSION = 1
REPORT_CONTRACT_VERSION = 1


def load_worker(workspace: Path, worker_id: str) -> dict[str, Any]:
    worker = worker_id.strip().lower()
    if worker not in WORKERS:
        raise ValueError("worker_id must name a registered fleet worker")
    path = workspace / ".codex" / "agents" / f"{worker}.toml"
    raw = path.read_text(encoding="utf-8")
    name = re.search(r'^name\s*=\s*"([^"]+)"', raw, re.MULTILINE)
    description = re.search(r'^description\s*=\s*"([^"]+)"', raw, re.MULTILINE)
    instructions = re.search(r'^developer_instructions\s*=\s*"""\n?(.*?)\n?"""', raw, re.MULTILINE | re.DOTALL)
    if not name or name.group(1) != worker or not instructions:
        raise ValueError("registered worker definition is invalid")
    prompt = instructions.group(1).strip()
    digest = hashlib.sha256(prompt.encode()).hexdigest()
    return {"id": worker, "role": description.group(1) if description else worker,
            "persona_prompt": prompt, "persona_digest": digest}


def mission_prompt(worker: dict[str, Any], objective: str) -> str:
    return (f"{worker['persona_prompt']}\n\nMISSION\n{objective.strip()}\n\n"
            "TERMINAL REPORT CONTRACT\nEnd with exactly one complete JSON object on its own line: "
            '{"summary":"...","outcome":"...","evidence":["..."],"remaining":"..."}')
