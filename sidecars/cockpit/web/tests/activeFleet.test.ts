import assert from "node:assert/strict";
import test from "node:test";
import { activeAgentKey, buildActiveFleet, reconcileFleetSelections } from "../src/lib/activeFleet.ts";
import type { AgentRun } from "../src/types.ts";

const run = (id: string, status: string, agentId = "friday", beat = "2026-08-18T10:00:00Z"): AgentRun => ({ id, status, agent_id: agentId, last_beat_at: beat, started_at: "2026-08-18T09:00:00Z", ended_at: null, role: "builder", mission: id, phase: "build", task_id: null, report_path: "" });

test("eligibility includes active exceptions and excludes terminal or unrecognized status", () => {
  const model = buildActiveFleet(["failed", "unknown", "waiting_for_user", "running", "queued", "idle", "done", "stopped", "mystery"].map((status) => run(status, status)));
  assert.deepEqual(model.groups[0].runs.map(({ status }) => status), ["failed", "unknown", "waiting_for_user", "running", "queued", "idle"]);
});

test("agent grouping trims and lowercases exact identity with explicit unassigned", () => {
  const model = buildActiveFleet([run("one", "running", " FRIDAY "), run("two", "queued", "friday"), run("empty", "idle", "   ")]);
  assert.equal(activeAgentKey(" FRIDAY "), "friday");
  assert.deepEqual(model.groups.map(({ key, agentId, runs }) => ({ key, agentId, count: runs.length })), [{ key: "friday", agentId: "FRIDAY", count: 2 }, { key: "__unassigned__", agentId: "Unassigned", count: 1 }]);
});

test("exception rank governs runs and cards before recency", () => {
  const model = buildActiveFleet([run("running-new", "running", "friday", "2026-08-18T12:00:00Z"), run("failed-old", "failed", "edith", "2026-08-18T08:00:00Z"), run("unknown", "unknown", "u")]);
  assert.deepEqual(model.groups.map(({ lead }) => lead.id), ["failed-old", "unknown", "running-new"]);
});

test("recency then id breaks equal-priority ties deterministically", () => {
  const group = buildActiveFleet([run("old", "running", "friday", "2026-08-18T09:00:00Z"), run("zeta", "running"), run("alpha", "running")]).groups[0];
  assert.deepEqual(group.runs.map(({ id }) => id), ["alpha", "zeta", "old"]);
});

test("fleet limits to three cards reports omitted agents and does not mutate input", () => {
  const source = [run("d", "idle", "d"), run("c", "queued", "c"), run("b", "running", "b"), run("a", "failed", "a")];
  const before = source.map(({ id }) => id);
  const model = buildActiveFleet(source);
  assert.deepEqual(model.groups.map(({ key }) => key), ["a", "b", "c"]);
  assert.equal(model.omittedAgents, 1);
  assert.deepEqual(source.map(({ id }) => id), before);
});

test("selection preserves eligible run then falls back and cleans removed agents", () => {
  const first = buildActiveFleet([run("lead", "failed"), run("chosen", "running"), run("other", "queued", "edith")]).groups;
  assert.deepEqual(reconcileFleetSelections(first, { friday: "chosen", stale: "gone" }), { friday: "chosen", edith: "other" });
  const refreshed = buildActiveFleet([run("lead", "failed"), run("other", "queued", "edith")]).groups;
  assert.deepEqual(reconcileFleetSelections(refreshed, { friday: "chosen", edith: "other", stale: "gone" }), { friday: "lead", edith: "other" });
});
