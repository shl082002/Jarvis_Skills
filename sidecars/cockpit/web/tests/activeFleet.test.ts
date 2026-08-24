import assert from "node:assert/strict";
import test from "node:test";
import { activeAgentKey, buildActiveFleet, reconcileFleetSelections } from "../src/lib/activeFleet.ts";
import type { AgentRun } from "../src/types.ts";

const run = (id: string, status: string, agentId = "friday", beat = "2026-08-18T10:00:00Z"): AgentRun => ({ id, status, agent_id: agentId, last_beat_at: beat, started_at: "2026-08-18T09:00:00Z", ended_at: null, role: "builder", mission: id, phase: "build", task_id: null, report_path: "" });

test("eligibility includes only genuinely active or waiting runs", () => {
  const model = buildActiveFleet(["failed", "unknown", "waiting_for_user", "running", "queued", "idle", "done", "stopped", "mystery"].map((status) => run(status, status)));
  assert.deepEqual(model.groups[0].runs.map(({ status }) => status), ["waiting_for_user", "running"]);
});

test("agent grouping trims and lowercases exact identity with explicit unassigned", () => {
  const model = buildActiveFleet([run("one", "running", " FRIDAY "), run("two", "waiting_for_user", "friday"), run("empty", "running", "   ")]);
  assert.equal(activeAgentKey(" FRIDAY "), "friday");
  assert.deepEqual(model.groups.map(({ key, agentId, runs }) => ({ key, agentId, count: runs.length })), [{ key: "friday", agentId: "FRIDAY", count: 2 }, { key: "__unassigned__", agentId: "Unassigned", count: 1 }]);
});

test("waiting for the principal is prioritized before running work", () => {
  const model = buildActiveFleet([run("running-new", "running", "friday", "2026-08-18T12:00:00Z"), run("waiting-old", "waiting_for_user", "edith", "2026-08-18T08:00:00Z"), run("failed", "failed", "u")]);
  assert.deepEqual(model.groups.map(({ lead }) => lead.id), ["waiting-old", "running-new"]);
});

test("stale telemetry keeps running and waiting runs on the active board", () => {
  const stale = { ...run("quiet", "running"), telemetry_freshness: "stale" as const, telemetry_age_seconds: 301 };
  const waiting = { ...run("answer", "waiting_for_user"), telemetry_freshness: "stale" as const, telemetry_age_seconds: 601 };
  assert.deepEqual(buildActiveFleet([stale, waiting]).groups[0].runs.map(({ id }) => id), ["answer", "quiet"]);
});

test("recency then id breaks equal-priority ties deterministically", () => {
  const group = buildActiveFleet([run("old", "running", "friday", "2026-08-18T09:00:00Z"), run("zeta", "running"), run("alpha", "running")]).groups[0];
  assert.deepEqual(group.runs.map(({ id }) => id), ["alpha", "zeta", "old"]);
});

test("fleet shows every active agent by default and only limits when explicitly requested", () => {
  const source = [run("d", "running", "d"), run("c", "waiting_for_user", "c"), run("b", "running", "b"), run("a", "running", "a")];
  const before = source.map(({ id }) => id);
  const model = buildActiveFleet(source);
  assert.deepEqual(model.groups.map(({ key }) => key), ["c", "a", "b", "d"]);
  assert.equal(model.omittedAgents, 0);
  assert.equal(buildActiveFleet(source, 3).omittedAgents, 1);
  assert.deepEqual(source.map(({ id }) => id), before);
});

test("selection preserves eligible run then falls back and cleans removed agents", () => {
  const first = buildActiveFleet([run("lead", "waiting_for_user"), run("chosen", "running"), run("other", "running", "edith")]).groups;
  assert.deepEqual(reconcileFleetSelections(first, { friday: "chosen", stale: "gone" }), { friday: "chosen", edith: "other" });
  const refreshed = buildActiveFleet([run("lead", "waiting_for_user"), run("other", "running", "edith")]).groups;
  assert.deepEqual(reconcileFleetSelections(refreshed, { friday: "chosen", edith: "other", stale: "gone" }), { friday: "lead", edith: "other" });
});
