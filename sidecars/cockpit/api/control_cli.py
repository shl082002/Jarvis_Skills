#!/usr/bin/env python3
"""CLI backend for bin/control — invoked with workroom, kit, subcommand args."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    api = Path(__file__).resolve().parent
    sys.path.insert(0, str(api))
    wr = Path(sys.argv[1])
    kit = Path(sys.argv[2])
    cmd = sys.argv[3]
    args = sys.argv[4:]

    if cmd == "get-next-work":
        from work_orders import claim_work_order

        kind = args[0] or None
        holder = args[1] if len(args) > 1 else "dispatcher"
        row = claim_work_order(wr, holder=holder, kind=kind or None)
        print(json.dumps(row or {}, indent=2))
        return

    if cmd == "dispatch-list":
        from dispatch_queue import list_dispatches

        unconsumed = bool(int(args[0])) if args else False
        rows = list_dispatches(wr, unconsumed_only=unconsumed)
        print(json.dumps(rows, indent=2))
        return

    if cmd == "dispatch-consume":
        from dispatch_queue import consume_dispatch, project_dispatch_inbox

        row = consume_dispatch(wr, int(args[0]))
        project_dispatch_inbox(wr)
        print(json.dumps(row or {}, indent=2))
        return

    if cmd == "push-grant-open":
        from store import open_approval

        reason = " ".join(args)
        row = open_approval(wr, kind="pre_push", reason=reason)
        grant = wr / "run" / "PUSH_GRANT"
        grant.parent.mkdir(parents=True, exist_ok=True)
        grant.write_text(reason + "\n", encoding="utf-8")
        print(json.dumps(row, indent=2))
        return

    if cmd == "push-grant-consume":
        # Same order as hooks/guard-push-ssh.sh: DB approval first, then file.
        from store import consume_approval

        row = consume_approval(wr, kind="pre_push")
        grant = wr / "run" / "PUSH_GRANT"
        if grant.is_file():
            grant.unlink()
        print(json.dumps(row or {}, indent=2))
        return

    if cmd == "work-order-list":
        from work_orders import list_work_orders

        status = args[0] if args and args[0] else None
        rows = list_work_orders(wr, status=status or None)
        print(json.dumps(rows, indent=2))
        return

    if cmd == "work-order-sync":
        from work_orders import upsert_from_json

        wo = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        row = upsert_from_json(wr, wo)
        print(json.dumps(row, indent=2))
        return

    raise SystemExit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
