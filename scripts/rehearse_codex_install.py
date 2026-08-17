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
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

DENIED_DIR_NAMES = {
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".cache",
    ".tox",
    ".nox",
    ".vite",
    ".parcel-cache",
    ".turbo",
}
CODEX_SKILLS = (
    "browse",
    "ideate",
    "investigate",
    "judgment-library",
    "mission-control",
    "qa",
    "review",
    "services",
    "verify-live",
)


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


def run_result(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def copy_existing(source: Path, target: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, target)
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    else:
        raise FileNotFoundError(source)


def populate_target(source: Path, target: Path, pcr_paths: list[str]) -> None:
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
    pcr_root = (source / "PCR_DOCS").resolve()
    for relative in pcr_paths:
        pcr_source = (pcr_root / relative).resolve()
        pcr_source.relative_to(pcr_root)
        copy_existing(pcr_source, target / "PCR_DOCS" / relative)


def machine_local_artifacts(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    found: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part in DENIED_DIR_NAMES for part in relative.parts):
            found.append(relative.as_posix())
        elif path.is_file() and path.suffix in {".pyc", ".pyo"}:
            found.append(relative.as_posix())
    return found


def symlink_targets(root: Path) -> dict[str, str]:
    if not root.is_dir():
        return {}
    links: dict[str, str] = {}
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        kept_dirs: list[str] = []
        for name in sorted(dirnames):
            path = current_path / name
            if name in DENIED_DIR_NAMES:
                continue
            if path.is_symlink():
                links[path.relative_to(root).as_posix()] = os.readlink(path)
            else:
                kept_dirs.append(name)
        dirnames[:] = kept_dirs
        for name in sorted(filenames):
            path = current_path / name
            if name.endswith((".pyc", ".pyo")):
                continue
            if path.is_symlink():
                links[path.relative_to(root).as_posix()] = os.readlink(path)
    return links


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
    env["JARVIS_COCKPIT_PORT"] = "5678"

    with tempfile.TemporaryDirectory(prefix="jarvis-kit-rehearsal-", dir="/private/tmp") as tmp:
        target = Path(tmp) / "AI_Con_rehearsal"
        populate_target(source, target, args.pcr)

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
            "  cmd: env COCKPIT_PORT=5678 .jarvis/bin/cockpit serve .jarvis\n"
            "  port: 5678\n"
            "  wait: 90\n"
        )

        mismatch_target = Path(tmp) / "mismatch_target"
        populate_target(source, mismatch_target, args.pcr)
        mismatch_registry = mismatch_target / ".jarvis/services.yml"
        mismatch_registry.write_text(
            mismatch_registry.read_text(encoding="utf-8")
            + "\ncockpit:\n"
            + "  dir: .\n"
            + "  cmd: env COCKPIT_PORT=3847 .jarvis/bin/cockpit serve .jarvis\n"
            + "  port: 3847\n",
            encoding="utf-8",
        )
        mismatch_before = tree_digests(mismatch_target)
        mismatch_result = run_result(
            [str(installer), "codex", str(mismatch_target)], cwd=kit, env=env
        )
        mismatch_refused = (
            mismatch_result.returncode != 0
            and mismatch_before == tree_digests(mismatch_target)
            and "does not match requested port 5678" in mismatch_result.stderr
        )

        invalid_ports_refused = True
        invalid_port_results: dict[str, int] = {}
        for index, invalid in enumerate(("0", "65536", "not-a-port")):
            invalid_target = Path(tmp) / f"invalid_port_{index}"
            populate_target(source, invalid_target, args.pcr)
            invalid_before = tree_digests(invalid_target)
            invalid_env = {**env, "JARVIS_COCKPIT_PORT": invalid}
            invalid_result = run_result(
                [str(installer), "codex", str(invalid_target)], cwd=kit, env=invalid_env
            )
            invalid_port_results[invalid] = invalid_result.returncode
            invalid_ports_refused = invalid_ports_refused and (
                invalid_result.returncode != 0
                and invalid_before == tree_digests(invalid_target)
                and "JARVIS_COCKPIT_PORT" in invalid_result.stderr
            )

        default_target = Path(tmp) / "default_port_target"
        populate_target(source, default_target, args.pcr)
        default_env = dict(env)
        default_env.pop("JARVIS_COCKPIT_PORT", None)
        run([str(installer), "codex", str(default_target)], cwd=kit, env=default_env)
        default_services = (default_target / ".jarvis/services.yml").read_text(encoding="utf-8")
        default_port_preserved = (
            "cmd: env COCKPIT_PORT=3847 .jarvis/bin/cockpit serve .jarvis" in default_services
            and "port: 3847" in default_services
        )

        launch_target = Path(tmp) / "svc_launch_target"
        populate_target(source, launch_target, args.pcr)
        run([str(installer), "codex", str(launch_target)], cwd=kit, env=env)
        launch_registry = launch_target / ".jarvis/services.yml"
        launch_registry.write_text(
            launch_registry.read_text(encoding="utf-8").replace(
                expected_cockpit,
                expected_cockpit.replace("  wait: 90\n", "  wait: 1\n"),
            ),
            encoding="utf-8",
        )
        launch_probe = launch_target / ".jarvis/bin/cockpit"
        launch_probe.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "[[ \"${1:-}\" == \"serve\" ]]\n"
            "[[ \"${2:-}\" == \".jarvis\" ]]\n"
            "printf '%s\\n' \"${COCKPIT_PORT:-}\" > .jarvis/run/cockpit-launch-port\n",
            encoding="utf-8",
        )
        launch_probe.chmod(0o755)
        launch_up_result = run_result(
            [str(launch_target / ".jarvis/bin/svc"), "up", "cockpit"],
            cwd=launch_target,
            env=env,
        )
        launch_up = (launch_up_result.stdout or "") + (launch_up_result.stderr or "")
        launch_down_result = run_result(
            [str(launch_target / ".jarvis/bin/svc"), "down", "cockpit"],
            cwd=launch_target,
            env=env,
        )
        launch_down = (launch_down_result.stdout or "") + (launch_down_result.stderr or "")
        launch_marker = launch_target / ".jarvis/run/cockpit-launch-port"
        svc_launch_path_valid = (
            launch_up_result.returncode != 0
            and launch_marker.is_file()
            and launch_marker.read_text(encoding="utf-8").strip() == "5678"
            and "starting cockpit — (env COCKPIT_PORT=5678" in launch_up
            and "BOOT TIMEOUT" in launch_up
            and "not found" not in launch_up
            and launch_down_result.returncode == 0
            and "DOWN" in launch_down
        )

        portable_artifacts = machine_local_artifacts(workroom / "kit")
        projected_artifacts = {
            name: machine_local_artifacts(target / ".agents/skills" / name)
            for name in CODEX_SKILLS
        }
        source_dist = tree_digests(kit / "sidecars/cockpit/web/dist")
        installed_dist = tree_digests(workroom / "kit/sidecars/cockpit/web/dist")
        source_bin_modes = {
            path.name: stat.S_IMODE(path.stat().st_mode)
            for path in sorted((kit / "bin").iterdir())
            if path.is_file()
        }
        installed_bin_modes = {
            path.name: stat.S_IMODE(path.stat().st_mode)
            for path in sorted((workroom / "kit/bin").iterdir())
            if path.is_file()
        }
        service_text = services.read_text(encoding="utf-8")
        checks = {
            "tracker_645_lines": len(tracker.read_text(encoding="utf-8", errors="replace").splitlines()) == 645,
            "protected_files_unchanged": protected_before == protected_after,
            "registry_original_prefix_preserved": registry_after_one.startswith(registry_before),
            "cockpit_registered_once": service_text.splitlines().count("cockpit:") == 1,
            "cockpit_registry_contract_valid": expected_cockpit in service_text,
            "svc_parser_sees_cockpit": "cockpit" in service_list and ":5678" in service_list and ":3847" not in next((line for line in service_list.splitlines() if "cockpit" in line), ""),
            "second_install_registry_identical": service_hash_one == service_hash_two,
            "task_count_matches_explicit_seeds": restart_count == str(len(seed_payload)) == final_count,
            "task_crud_persisted": any(row.get("next_action") == "manual review after rehearsal" for row in task_rows),
            "tracker_guard_active": config.get("tracker", {}).get("mode") == "legacy-read-only",
            "pcr_is_authority": config.get("durable_authority") == "PCR_DOCS",
            "control_db_created": (workroom / "control.db").is_file(),
            "first_install_reported_safety": "legacy tracker read-only" in install_one,
            "second_install_reported_idempotence": "already present" in install_two,
            "portable_stage_has_no_machine_local_artifacts": portable_artifacts == [],
            "codex_projection_has_no_machine_local_artifacts": all(
                artifacts == [] for artifacts in projected_artifacts.values()
            ),
            "tracked_cockpit_dist_preserved": bool(source_dist)
            and source_dist == installed_dist
            and (workroom / "kit/sidecars/cockpit/web/dist/index.html").is_file(),
            "mismatched_existing_port_refused_prewrite": mismatch_refused,
            "invalid_port_refused_prewrite": invalid_ports_refused,
            "portable_default_port_3847_preserved": default_port_preserved,
            "installed_svc_executes_env_prefixed_command": svc_launch_path_valid,
            "portable_modes_and_symlinks_preserved": source_bin_modes == installed_bin_modes
            and symlink_targets(kit) == symlink_targets(workroom / "kit"),
        }
        evidence = {
            "verdict": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "tracker_sha256": protected_after["tracker"],
            "services_sha256_after_install": service_hash_two,
            "seeded_pcr_paths": args.pcr,
            "task_rows": task_rows,
            "requested_cockpit_port": 5678,
            "portable_stage_artifacts": portable_artifacts,
            "projected_skill_artifacts": projected_artifacts,
            "invalid_port_exit_codes": invalid_port_results,
            "temporary_target_removed_on_exit": str(target),
        }
        print(json.dumps(evidence, indent=2, sort_keys=True))
        return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
