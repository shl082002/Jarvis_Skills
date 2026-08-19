import assert from "node:assert/strict";
import test from "node:test";
import { recoveryControls } from "../src/lib/recoveryView.ts";
import type { RunExplain } from "../src/types.ts";

function view(state: string, interrupt: boolean, continuation: boolean, synthesized = false): RunExplain {
  return {
    ok: true, run: { id: "mission:M-1", task_id: null, agent_id: "jarvis", role: "", mission: "",
      phase: "", status: state, report_path: "", started_at: "", last_beat_at: "", ended_at: null,
      mission_id: "M-1", source: "codex-app-server" }, task: null, live: null, events: [],
    report: { path: "", available: synthesized, status: synthesized ? "available" : "missing",
      synthesized: synthesized ? { id: "R-1", mission_id: "M-1", kind: "synthesized", content: {
        summary: "Done", outcome: "pass", evidence: [], remaining: "none" }, provenance: {},
        receipt_id: "receipt-1", created_at: "" } : null },
    actions: { interrupt: { available: interrupt, reason: "" }, continue: { available: continuation, reason: "" } },
  };
}

test("provider mission exposes Interrupt and Continue only from observed backend truth", () => {
  assert.equal(recoveryControls(view("running", true, false)).interruptDisabled, false);
  assert.equal(recoveryControls(view("stopped", false, true)).continueDisabled, false);
  assert.equal(recoveryControls(view("unknown", false, false)).interruptDisabled, true);
});

test("report copy never promotes a missing receipt", () => {
  assert.match(recoveryControls(view("done", false, false)).reportLabel, /Missing/);
  assert.equal(recoveryControls(view("done", false, false, true)).reportLabel, "Jarvis synthesis available");
});
