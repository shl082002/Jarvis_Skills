# Codex App Server Slice 0 evidence

Pinned runtime: `codex-cli 0.148.0-alpha.9`
Ownership decision: one Jarvis supervisor owns one App Server child over stdio.

## Confirmed from generated schema and sanitized, non-inference probe

- Initialize requires client name/version; the response identifies runtime and host, not a negotiated capability list.
- Thread/turn start, read/resume, interrupt, streamed items, native questions, and three distinct approval classes exist in the pinned schema.
- Questions and approvals are server requests answered on the same JSON-RPC connection/request ID.
- Interrupt RPC success is not terminal evidence; `turn/completed` or read reconciliation must confirm it.
- A thread created without a first user turn is not yet materialized or restart-resumable.

## Explicitly unproven and excluded from V1 promises

- Pending server-request replay after a connection breaks.
- Resume/reconnect after a real materialized authenticated turn.
- Exact same-thread takeover in Codex Desktop.
- Live event order and completion behavior for authenticated inference.

The safe Desktop fallback is to open the exact project/worktree and expose copyable
mission/thread identity. Delivery semantics are at-least-once attempt, idempotent
resolution, and observed acknowledgement—not exactly once.

Fixtures in this directory are sanitized contract examples. They are not claims
that authenticated turns were run. Regenerate and verify protocol digests with:

```text
python3 scripts/capture_codex_app_server_schema.py --verify
```
