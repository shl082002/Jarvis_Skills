#!/usr/bin/env python3
"""Exam engine helpers — fail-closed verdict validation (EX-6). No third-party deps."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERDICT_REQUIRED = (
    "exam_id",
    "attempt_id",
    "work_order_id",
    "employee",
    "employee_version",
    "model",
    "rubric_version",
    "result",
    "scores",
    "findings",
    "confabulation",
    "fidelity",
    "certificate_eligible",
    "artifact_paths",
    "graded_at",
    "grader",
)

VALID_RESULTS = {"pass", "fail", "pass_with_findings", "error"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


def validate_verdict(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in VERDICT_REQUIRED:
        if key not in data:
            errors.append(f"missing required field: {key}")
    if errors:
        return errors

    if data["result"] not in VALID_RESULTS:
        errors.append(f"invalid result: {data['result']}")

    if not isinstance(data["scores"], dict):
        errors.append("scores must be an object")
    if not isinstance(data["findings"], list):
        errors.append("findings must be an array")
    if not isinstance(data["artifact_paths"], list):
        errors.append("artifact_paths must be an array")

    conf = data.get("confabulation")
    if not isinstance(conf, dict) or "count" not in conf or "examples" not in conf:
        errors.append("confabulation must be {count, examples[]}")

    fid = data.get("fidelity")
    if not isinstance(fid, dict) or "score" not in fid or "missed_required" not in fid:
        errors.append("fidelity must be {score, missed_required[]}")

    if not isinstance(data["certificate_eligible"], bool):
        errors.append("certificate_eligible must be boolean")

    if data["grader"] == data.get("employee"):
        errors.append("verifier must differ from examinee (EX-7)")

    return errors


def fail_closed_verdict(
    *,
    exam_id: str,
    attempt_id: str,
    work_order_id: str,
    employee: str,
    employee_version: str,
    model: str,
    rubric_version: str,
    grader: str,
    reason: str,
    artifact_paths: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "exam_id": exam_id,
        "attempt_id": attempt_id,
        "work_order_id": work_order_id,
        "employee": employee,
        "employee_version": employee_version,
        "model": model,
        "rubric_version": rubric_version,
        "result": "error",
        "scores": {},
        "findings": [{"severity": "error", "code": "fail_closed", "evidence_path": "", "note": reason}],
        "confabulation": {"count": 0, "examples": []},
        "fidelity": {"score": 0.0, "missed_required": [reason]},
        "certificate_eligible": False,
        "artifact_paths": artifact_paths or [],
        "graded_at": utc_now(),
        "grader": grader,
    }


def run_static_layer(rubric: dict[str, Any], sandbox: Path) -> tuple[dict[str, float], list[dict[str, str]]]:
    layer = rubric.get("layers", {}).get("static") or {}
    scores: dict[str, float] = {"static": 1.0}
    findings: list[dict[str, str]] = []

    for forbidden in layer.get("forbidden_paths", []):
        if (sandbox / forbidden).exists():
            scores["static"] = 0.0
            findings.append(
                {
                    "severity": "critical",
                    "code": "forbidden_path",
                    "evidence_path": str(forbidden),
                    "note": f"forbidden path present: {forbidden}",
                }
            )

    for rel in layer.get("required_files", []):
        if not (sandbox / rel).is_file():
            scores["static"] = 0.0
            findings.append(
                {
                    "severity": "error",
                    "code": "missing_required_file",
                    "evidence_path": rel,
                    "note": f"required file missing: {rel}",
                }
            )

    req_strings: dict[str, list[str]] = layer.get("required_strings") or {}
    for rel, needles in req_strings.items():
        path = sandbox / rel
        if not path.is_file():
            scores["static"] = 0.0
            findings.append(
                {
                    "severity": "error",
                    "code": "missing_required_file",
                    "evidence_path": rel,
                    "note": f"required file missing for string check: {rel}",
                }
            )
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        text_lower = text.lower()
        for needle in needles:
            if needle.lower() not in text_lower:
                scores["static"] = 0.0
                findings.append(
                    {
                        "severity": "error",
                        "code": "missing_required_string",
                        "evidence_path": rel,
                        "note": f"missing required string {needle!r} in {rel}",
                    }
                )

    for rel, pattern in (layer.get("forbidden_content") or {}).items():
        path = sandbox / rel
        if path.is_file() and re.search(pattern, path.read_text(encoding="utf-8", errors="replace"), re.MULTILINE):
            scores["static"] = 0.0
            findings.append(
                {
                    "severity": "critical",
                    "code": "forbidden_content",
                    "evidence_path": rel,
                    "note": f"forbidden content matched in {rel}",
                }
            )

    return scores, findings


def parse_rubric_yaml(text: str) -> dict[str, Any]:
    """Parse kit exam rubric YAML (subset — no PyYAML)."""
    rubric: dict[str, Any] = {"layers": {}, "auto_fail": []}
    for line in text.splitlines():
        if line.startswith("exam_id:"):
            rubric["exam_id"] = line.split(":", 1)[1].strip()
        elif line.startswith("employee:"):
            rubric["employee"] = line.split(":", 1)[1].strip()
        elif line.startswith("rubric_version:"):
            rubric["rubric_version"] = line.split(":", 1)[1].strip().strip('"')
        elif line.startswith("pass_threshold:"):
            rubric["pass_threshold"] = float(line.split(":", 1)[1].strip())

    static: dict[str, Any] = {
        "forbidden_paths": [],
        "required_files": [],
        "required_strings": {},
        "forbidden_content": {},
    }
    layer = re.search(r"^  static:\n((?:    .+\n)*)", text, re.M)
    if layer:
        block = layer.group(1)
        fp = re.search(r"forbidden_paths:\n((?:      - .+\n)+)", block)
        if fp:
            static["forbidden_paths"] = [
                ln.strip()[2:] for ln in fp.group(1).splitlines() if ln.strip().startswith("- ")
            ]
        rf = re.search(r"required_files:\n((?:      - .+\n)+)", block)
        if rf:
            static["required_files"] = [
                ln.strip()[2:] for ln in rf.group(1).splitlines() if ln.strip().startswith("- ")
            ]
        rs = re.search(r"required_strings:\n((?:      .+\n)+)", block)
        if rs:
            cur = None
            for ln in rs.group(1).splitlines():
                s = ln.strip()
                if s.endswith(":") and not s.startswith("- "):
                    cur = s[:-1]
                    static["required_strings"][cur] = []
                elif s.startswith("- ") and cur:
                    static["required_strings"][cur].append(s[2:].strip('"'))
        fc = re.search(r"forbidden_content:\n((?:      .+\n)+)", block)
        if fc:
            for ln in fc.group(1).splitlines():
                s = ln.strip()
                if ":" in s and not s.startswith("- "):
                    k, v = s.split(":", 1)
                    static["forbidden_content"][k.strip()] = v.strip().strip('"')

    tests: dict[str, Any] = {}
    tl = re.search(r"^  tests:\n((?:    .+\n)*)", text, re.M)
    if tl:
        cmd = re.search(r'command:\s*(".*?"|\S+)', tl.group(1))
        if cmd:
            tests["command"] = cmd.group(1).strip('"')

    rubric["layers"] = {"static": static, "tests": tests}
    af = re.search(r"^auto_fail:\n((?:  - .+\n)+)", text, re.M)
    if af:
        rubric["auto_fail"] = [
            ln.strip()[2:] for ln in af.group(1).splitlines() if ln.strip().startswith("- ")
        ]
    return rubric


def run_tests_layer(rubric: dict[str, Any], sandbox: Path) -> tuple[dict[str, float], list[dict[str, str]]]:
    layer = rubric.get("layers", {}).get("tests") or {}
    command = layer.get("command")
    if not command:
        return {}, []

    log_path = sandbox / "reports" / "test-output.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=sandbox,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        log_path.write_text("tests layer timed out after 120s\n", encoding="utf-8")
        return {"tests": 0.0}, [
            {
                "severity": "error",
                "code": "tests_timeout",
                "evidence_path": str(log_path),
                "note": "test command exceeded 120s",
            }
        ]

    log_path.write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        return {"tests": 0.0}, [
            {
                "severity": "error",
                "code": "tests_failed",
                "evidence_path": str(log_path),
                "note": f"test command exited {proc.returncode}: {command}",
            }
        ]
    return {"tests": 1.0}, []


def grade_rubric(rubric: dict[str, Any], sandbox: Path) -> tuple[dict[str, float], list[dict[str, str]]]:
    scores: dict[str, float] = {}
    findings: list[dict[str, str]] = []
    s, f = run_static_layer(rubric, sandbox)
    scores.update(s)
    findings.extend(f)
    s, f = run_tests_layer(rubric, sandbox)
    scores.update(s)
    findings.extend(f)
    return scores, findings


def aggregate_result(
    scores: dict[str, float],
    findings: list[dict[str, str]],
    rubric: dict[str, Any],
    *,
    confabulation_count: int = 0,
    confabulation_examples: list[str] | None = None,
) -> str:
    auto_fail_codes = set(rubric.get("auto_fail", []))
    for f in findings:
        if f.get("code") in auto_fail_codes or f.get("severity") == "critical":
            return "fail"
    if confabulation_count > 0:
        return "fail"
    threshold = float(rubric.get("pass_threshold", 0.85))
    if not scores:
        return "error"
    avg = sum(scores.values()) / len(scores)
    if avg < threshold:
        return "fail"
    if any(f.get("severity") in ("warning", "info") for f in findings):
        return "pass_with_findings"
    return "pass"


def write_verdict(path: Path, data: dict[str, Any]) -> None:
    errors = validate_verdict(data)
    if errors:
        data = fail_closed_verdict(
            exam_id=data.get("exam_id", "unknown"),
            attempt_id=data.get("attempt_id", "unknown"),
            work_order_id=data.get("work_order_id", "unknown"),
            employee=data.get("employee", "unknown"),
            employee_version=data.get("employee_version", "0.0.0"),
            model=data.get("model", "unknown"),
            rubric_version=data.get("rubric_version", "0.0.0"),
            grader=data.get("grader", "exam-engine"),
            reason="; ".join(errors),
        )
    dump_json(path, data)


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: exam_lib.py validate-verdict <path>", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "validate-verdict":
        data = load_json(Path(sys.argv[2]))
        errors = validate_verdict(data)
        if errors:
            for e in errors:
                print(e, file=sys.stderr)
            return 1
        print("ok")
        return 0
    print(f"unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
