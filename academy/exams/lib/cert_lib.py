#!/usr/bin/env python3
"""Issue or check personnel-file certificates (EX-8). Minimal YAML — no PyYAML."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from exam_lib import validate_verdict, load_json


def parse_simple_yaml(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {"certificates": [], "failure_history": []}
    section: str | None = None
    item: dict[str, Any] | None = None

    def flush_item() -> None:
        nonlocal item
        if item is None or section is None:
            item = None
            return
        data[section].append(item)
        item = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" ") and line.endswith(":"):
            flush_item()
            key = line[:-1]
            if key in ("certificates", "failure_history"):
                section = key
            else:
                section = None
                data[key] = ""
            continue
        if line.startswith("  - ") and section in ("certificates", "failure_history"):
            flush_item()
            item = {}
            rest = line[4:].strip()
            if ":" in rest:
                k, v = rest.split(":", 1)
                item[k.strip()] = _scalar(v.strip())
            continue
        if line.startswith("    ") and item is not None:
            k, v = line.strip().split(":", 1)
            key = k.strip()
            val = _scalar(v.strip())
            if key == "scope_tags":
                item[key] = _parse_tags(val)
            else:
                item[key] = val
            continue
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            data[k.strip()] = _scalar(v.strip())

    flush_item()
    return data


def _scalar(val: str) -> Any:
    if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
        return val[1:-1]
    return val


def _parse_tags(val: Any) -> list[str]:
    if isinstance(val, list):
        return val
    if not isinstance(val, str):
        return [str(val)]
    s = val.strip()
    if s.startswith("["):
        return [x.strip() for x in s.strip("[]").split(",") if x.strip()]
    return [s]


def dump_simple_yaml(data: dict[str, Any]) -> str:
    out: list[str] = []
    for key in ("employee", "version", "model", "mission"):
        if key not in data:
            continue
        val = data[key]
        out.append(f'{key}: "{val}"' if isinstance(val, str) and " " in val else f"{key}: {val}")
    out.append("")
    out.append("certificates:")
    for cert in data.get("certificates", []):
        out.append(f"  - exam_id: {cert.get('exam_id', '')}")
        for ck in ("passed_at", "rubric_version", "employee_version", "model", "attempt_id", "verdict_path"):
            if ck in cert:
                out.append(f"    {ck}: {cert[ck]}")
        if cert.get("scope_tags"):
            tags = ", ".join(cert["scope_tags"])
            out.append(f"    scope_tags: [{tags}]")
    out.append("")
    out.append("failure_history:")
    for fh in data.get("failure_history", []):
        out.append(f"  - date: {fh.get('date', '')}")
        out.append(f'    note: "{fh.get("note", "")}"')
    return "\n".join(out) + "\n"


def issue_from_verdict(personnel_path: Path, verdict_path: Path, scope_tags: list[str]) -> None:
    verdict = load_json(verdict_path)
    errors = validate_verdict(verdict)
    if errors:
        print("; ".join(errors), file=sys.stderr)
        raise SystemExit(1)
    if verdict["result"] not in ("pass", "pass_with_findings"):
        print(f"verdict not passing: {verdict['result']}", file=sys.stderr)
        raise SystemExit(1)
    if not verdict.get("certificate_eligible"):
        print("certificate_eligible is false", file=sys.stderr)
        raise SystemExit(1)

    vpath = str(verdict_path)
    if "/tests/tmp/" in vpath or "tests/tmp/" in vpath:
        print("refusing cert issue: verdict_path is ephemeral test scratch", file=sys.stderr)
        raise SystemExit(1)
    if not verdict_path.is_file():
        print(f"verdict file missing: {verdict_path}", file=sys.stderr)
        raise SystemExit(1)

    if personnel_path.is_file():
        data = parse_simple_yaml(personnel_path.read_text(encoding="utf-8"))
    else:
        data = {
            "employee": verdict["employee"],
            "version": "1.1.0",
            "model": verdict["model"],
            "certificates": [],
            "failure_history": [],
        }

    for existing in data.get("certificates", []):
        if existing.get("exam_id") == verdict["exam_id"] and existing.get("model") == verdict["model"]:
            print(f"certificate already exists for {verdict['exam_id']} @ {verdict['model']}", file=sys.stderr)
            raise SystemExit(1)

    data.setdefault("certificates", []).append(
        {
            "exam_id": verdict["exam_id"],
            "passed_at": verdict["graded_at"],
            "rubric_version": verdict["rubric_version"],
            "employee_version": verdict["employee_version"],
            "model": verdict["model"],
            "attempt_id": verdict["attempt_id"],
            "verdict_path": str(verdict_path),
            "scope_tags": scope_tags,
        }
    )
    data["version"] = "1.1.0"
    personnel_path.parent.mkdir(parents=True, exist_ok=True)
    personnel_path.write_text(dump_simple_yaml(data), encoding="utf-8")
    print(str(personnel_path))


def check_cert(personnel_path: Path, employee: str, scope: str, model: str) -> int:
    if not personnel_path.is_file():
        print("missing personnel file", file=sys.stderr)
        return 1
    data = parse_simple_yaml(personnel_path.read_text(encoding="utf-8"))
    for cert in data.get("certificates", []):
        if cert.get("model") != model:
            continue
        tags = _parse_tags(cert.get("scope_tags") or [])
        if scope in tags or scope == "*":
            vpath = cert.get("verdict_path", "")
            if vpath and not Path(vpath).is_file():
                print(f"certificate verdict artifact missing: {vpath}", file=sys.stderr)
                return 1
            print(json.dumps(cert, indent=2))
            return 0
    print(f"no valid certificate for scope={scope} model={model}", file=sys.stderr)
    return 1


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: cert_lib.py issue <personnel.yaml> <verdict.json> <scope,...>", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "issue":
        tags = sys.argv[4].split(",") if len(sys.argv) > 4 else []
        issue_from_verdict(Path(sys.argv[2]), Path(sys.argv[3]), tags)
        return 0
    if cmd == "check":
        return check_cert(Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5])
    print(f"unknown: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
