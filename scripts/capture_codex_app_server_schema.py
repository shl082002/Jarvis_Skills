#!/usr/bin/env python3
"""Generate a deterministic digest manifest for the installed App Server schema."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "sidecars/cockpit/api/providers/codex/schema-manifest.json"
PINNED = "0.148.0-alpha.9"


def cli_version() -> str:
    output = subprocess.run(
        ["codex", "--version"], check=True, text=True, capture_output=True
    ).stdout.strip()
    prefix = "codex-cli "
    if not output.startswith(prefix):
        raise SystemExit(f"unexpected codex version output: {output!r}")
    return output[len(prefix):]


def generate() -> dict:
    version = cli_version()
    if version != PINNED:
        raise SystemExit(f"refusing drift: installed {version}, pinned {PINNED}")
    with tempfile.TemporaryDirectory(prefix="jarvis-codex-schema-") as tmp:
        subprocess.run(
            ["codex", "app-server", "generate-json-schema", "--experimental", "--out", tmp],
            check=True,
        )
        root = Path(tmp)
        files = {}
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    aggregate = hashlib.sha256(
        "".join(f"{name}\0{digest}\n" for name, digest in files.items()).encode("utf-8")
    ).hexdigest()
    return {
        "manifest_version": 1,
        "codex_cli_version": version,
        "generator": "codex app-server generate-json-schema --experimental",
        "file_count": len(files),
        "aggregate_sha256": aggregate,
        "files": files,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    generated = generate()
    if args.verify:
        expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
        if generated != expected:
            raise SystemExit("generated App Server schema does not match pinned manifest")
        print(f"verified {generated['file_count']} schemas: {generated['aggregate_sha256']}")
        return
    MANIFEST.write_text(json.dumps(generated, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST}")


if __name__ == "__main__":
    main()
