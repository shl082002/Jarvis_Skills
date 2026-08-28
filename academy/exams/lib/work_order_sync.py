"""Sync JSON exam work-orders into control.db."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _api_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "sidecars" / "cockpit" / "api"


def sync_work_order_json(workroom: Path, wo_path: Path) -> dict:
    sys.path.insert(0, str(_api_dir()))
    from work_orders import upsert_from_json

    wo = json.loads(wo_path.read_text(encoding="utf-8"))
    return upsert_from_json(workroom, wo)


if __name__ == "__main__":
    wr = Path(sys.argv[1])
    path = Path(sys.argv[2])
    row = sync_work_order_json(wr, path)
    print(json.dumps(row, indent=2))
