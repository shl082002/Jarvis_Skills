import assert from "node:assert/strict";
import test from "node:test";
import { missionControlView } from "../src/lib/missionControlView.ts";
import type { MissionControlHealth, MissionProjection } from "../src/types.ts";

const health = (overrides: Partial<MissionControlHealth> = {}): MissionControlHealth => ({
  enabled: false, shadow: false, commands: false, provider: { state: "disabled" },
  queue_depth: 0, inflight: 0, retries: 0, orphan_count: 0, reconciliation_count: 0,
  ...overrides,
});
const mission = (state: string): MissionProjection => ({
  id: state, schema_version: 1, project_id: "ai-con", title: state, objective: state,
  state, state_revision: 0, reconciliation_state: "clean", provider: null,
  provider_thread_id: null, current_turn_id: null, connection_state: null,
  last_observed_at: null, created_at: "", updated_at: "", terminal_at: null,
  source: "mission-ledger",
});

test("default-off control is honest standby, not failure", () => {
  const view = missionControlView(health(), [mission("draft")]);
  assert.equal(view.tone, "standby");
  assert.match(view.detail, /safely off/i);
  assert.equal(view.active.length, 0);
});

test("only provider-active states count as active", () => {
  const view = missionControlView(health({ enabled: true, commands: true, provider: { state: "ready" } }), [mission("running"), mission("completed"), mission("uncertain")]);
  assert.equal(view.tone, "ready");
  assert.deepEqual(view.active.map(({ state }) => state), ["running"]);
});

test("missing telemetry and reconciliation never look ready", () => {
  assert.equal(missionControlView(undefined).tone, "attention");
  assert.equal(missionControlView(health({ orphan_count: 1 })).tone, "attention");
  assert.equal(missionControlView(health({ provider: { state: "unavailable" } })).tone, "attention");
});
