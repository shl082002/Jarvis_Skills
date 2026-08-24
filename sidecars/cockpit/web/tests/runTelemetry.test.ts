import assert from "node:assert/strict";
import test from "node:test";
import { runTelemetryLabel } from "../src/lib/runTelemetry.ts";
import type { AgentRun } from "../src/types.ts";

const run = (status: string, telemetry_freshness: AgentRun["telemetry_freshness"]): AgentRun => ({ id: "native", status, telemetry_freshness, telemetry_age_seconds: 301, agent_id: "friday", task_id: null, role: "builder", mission: "Build", phase: "build", report_path: "", started_at: "", last_beat_at: "", ended_at: null });

test("native quiet telemetry is calm secondary truth", () => {
  assert.equal(runTelemetryLabel(run("running", "stale")), "Thinking · observation quiet");
  assert.equal(runTelemetryLabel(run("waiting_for_user", "stale")), "Waiting for you · observation quiet");
  assert.equal(runTelemetryLabel(run("running", "unavailable")), "Observation unavailable · lifecycle preserved");
  assert.equal(runTelemetryLabel(run("running", "fresh")), null);
  assert.equal(runTelemetryLabel({ ...run("running", "stale"), source: "codex-app-server" }), null);
});
