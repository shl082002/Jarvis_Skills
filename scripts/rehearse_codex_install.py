#!/usr/bin/env python3
"""Rehearse a Codex/PCR install against an isolated AI_Con-shaped copy.

The source workspace is only read at a fixed set of project-relative paths.
Every mutation occurs below a TemporaryDirectory in /private/tmp.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digests(root: Path) -> dict[str, str]:
    if not root.is_dir():
        return {}
    return {
        path.relative_to(root).as_posix(): digest(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def run(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> str:
    result = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return (result.stdout or "") + (result.stderr or "")


def copy_existing(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target)
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    else:
        raise FileNotFoundError(source)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-workspace", required=True, type=Path)
    parser.add_argument("--kit", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--pcr", action="append", default=[], help="PCR-root-relative initiative directory")
    args = parser.parse_args()

    source = args.source_workspace.resolve()
    kit = args.kit.resolve()
    if not args.pcr:
        raise SystemExit("at least one explicit --pcr current initiative is required")
    installer = kit / "adapters" / "install.sh"
    env = dict(os.environ)
    env["PYTHONPYCACHEPREFIX"] = "/private/tmp/jarvis-kit-pycache"

    with tempfile.TemporaryDirectory(prefix="jarvis-kit-rehearsal-", dir="/private/tmp") as tmp:
        target = Path(tmp) / "AI_Con_rehearsal"
        target.mkdir()

        fixed_files = (
            Path("JARVIS.md"),
            Path(".jarvis/TRACKER.md"),
            Path(".jarvis/services.yml"),
            Path(".codex/config.toml"),
        )
        for relative in fixed_files:
            copy_existing(source / relative, target / relative)
        copy_existing(source / ".codex/agents", target / ".codex/agents")
        copy_existing(source / ".agents/skills", target / ".agents/skills")
        for relative in args.pcr:
            pcr_source = (source / "PCR_DOCS" / relative).resolve()
            pcr_root = (source / "PCR_DOCS").resolve()
            pcr_source.relative_to(pcr_root)
            copy_existing(pcr_source, target / "PCR_DOCS" / relative)

        tracker = target / ".jarvis/TRACKER.md"
        services = target / ".jarvis/services.yml"
        protected_before = {
            "tracker": digest(tracker),
            "jarvis": digest(target / "JARVIS.md"),
            "codex_config": digest(target / ".codex/config.toml"),
            "codex_agents": tree_digests(target / ".codex/agents"),
            "existing_skills": tree_digests(target / ".agents/skills"),
            "pcr": tree_digests(target / "PCR_DOCS"),
        }
        registry_before = services.read_bytes()

        install_one = run([str(installer), "codex", str(target)], cwd=kit, env=env)
        registry_after_one = services.read_bytes()
        service_hash_one = digest(services)
        service_list = run([str(target / ".jarvis/bin/svc"), "list"], cwd=target, env=env)

        api = target / ".jarvis/kit/sidecars/cockpit/api"
        workroom = target / ".jarvis"
        seed_payload = [
            {
                "title": Path(relative).name.replace("_", " ").title(),
                "pcr_path": relative,
            }
            for relative in args.pcr
        ]
        task_script = r'''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from compat import normalize_pcr_link
from store import create_task, list_tasks, update_task
from tracker_sync import export_tracker, import_tracker_if_empty
wr = Path(sys.argv[2])
seeds = json.loads(sys.argv[3])
assert import_tracker_if_empty(wr) == 0
for seed in seeds:
    link = normalize_pcr_link(wr, seed["pcr_path"])
    create_task(wr, title=seed["title"], lane="now", status="running", owner="friday", pcr_path=link)
tasks = list_tasks(wr)
assert len(tasks) == len(seeds)
update_task(wr, tasks[0]["id"], next_action="manual review after rehearsal")
assert export_tracker(wr) is False
print(json.dumps(list_tasks(wr), sort_keys=True))
'''
        task_output = run(
            [sys.executable, "-c", task_script, str(api), str(workroom), json.dumps(seed_payload)],
            cwd=target,
            env=env,
        )

        restart_script = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from store import list_tasks
from tracker_sync import export_tracker, import_tracker_if_empty
wr = Path(sys.argv[2])
assert import_tracker_if_empty(wr) == 0
assert export_tracker(wr) is False
print(len(list_tasks(wr)))
'''
        restart_count = run(
            [sys.executable, "-c", restart_script, str(api), str(workroom)],
            cwd=target,
            env=env,
        ).strip()

        install_two = run([str(installer), "codex", str(target)], cwd=kit, env=env)
        service_hash_two = digest(services)
        api = target / ".jarvis/kit/sidecars/cockpit/api"
        final_count = run(
            [sys.executable, "-c", restart_script, str(api), str(workroom)],
            cwd=target,
            env=env,
        ).strip()

        protected_after = {
            "tracker": digest(tracker),
            "jarvis": digest(target / "JARVIS.md"),
            "codex_config": digest(target / ".codex/config.toml"),
            "codex_agents": tree_digests(target / ".codex/agents"),
            "existing_skills": {
                key: digest(target / ".agents/skills" / key)
                for key in protected_before["existing_skills"]
            },
            "pcr": tree_digests(target / "PCR_DOCS"),
        }

        config = json.loads((workroom / "control-plane.json").read_text(encoding="utf-8"))
        task_rows = json.loads(task_output)
        expected_cockpit = (
            "cockpit:\n"
            "  dir: .\n"
            "  cmd: .jarvis/bin/cockpit serve .jarvis\n"
            "  port: 3847\n"
            "  wait: 90\n"
        )
        checks = {
            "tracker_645_lines": len(tracker.read_text(encoding="utf-8", errors="replace").splitlines()) == 645,
            "protected_files_unchanged": protected_before == protected_after,
            "registry_original_prefix_preserved": registry_after_one.startswith(registry_before),
            "cockpit_registered_once": services.read_text(encoding="utf-8").splitlines().count("cockpit:") == 1,
            "cockpit_registry_contract_valid": expected_cockpit in services.read_text(encoding="utf-8"),
            "svc_parser_sees_cockpit": "cockpit" in service_list and ":3847" in service_list,
            "second_install_registry_identical": service_hash_one == service_hash_two,
            "task_count_matches_explicit_seeds": restart_count == str(len(seed_payload)) == final_count,
            "task_crud_persisted": any(row.get("next_action") == "manual review after rehearsal" for row in task_rows),
            "tracker_guard_active": config.get("tracker", {}).get("mode") == "legacy-read-only",
            "pcr_is_authority": config.get("durable_authority") == "PCR_DOCS",
            "control_db_created": (workroom / "control.db").is_file(),
            "first_install_reported_safety": "legacy tracker read-only" in install_one,
            "second_install_reported_idempotence": "already present" in install_two,
        }
        evidence = {
            "verdict": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "tracker_sha256": protected_after["tracker"],
            "services_sha256_after_install": service_hash_two,
            "seeded_pcr_paths": args.pcr,
            "task_rows": task_rows,
            "temporary_target_removed_on_exit": str(target),
        }
        print(json.dumps(evidence, indent=2, sort_keys=True))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
