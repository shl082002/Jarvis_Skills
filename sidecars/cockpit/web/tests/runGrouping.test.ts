import assert from "node:assert/strict";
import test from "node:test";
import { groupHistoricalRuns, orderRuns, runTimestamp } from "../src/lib/runGrouping.ts";
import type { AgentRun } from "../src/types.ts";

const run = (id: string, status: string, agent_id = "friday", times: Partial<AgentRun> = {}): AgentRun => ({ id, status, agent_id, task_id: null, role: "builder", mission: id, phase: "build", report_path: "", started_at: "2026-08-17T08:00:00Z", last_beat_at: "2026-08-17T09:00:00Z", ended_at: null, ...times });

test("runs order active first, then unknown and failed attention, then history", () => {
  const ordered = orderRuns([run("done", "done"), run("unknown", "unknown"), run("queued", "queued"), run("running", "running"), run("failed", "failed")]);
  assert.deepEqual(ordered.map(({ id }) => id), ["queued", "running", "unknown", "failed", "done"]);
});

test("history timestamp prefers ended, then beat, then start", () => {
  assert.equal(runTimestamp(run("ended", "done", "friday", { ended_at: "2026-08-18T10:00:00Z" })), "2026-08-18T10:00:00Z");
  assert.equal(runTimestamp(run("beat", "done")), "2026-08-17T09:00:00Z");
  assert.equal(runTimestamp(run("start", "done", "friday", { last_beat_at: "" })), "2026-08-17T08:00:00Z");
});

test("same-agent same-local-date history collapses with status mix while agents stay separate", () => {
  const groups = groupHistoricalRuns([run("a", "done"), run("b", "failed"), run("c", "done", "edith")], "en-CA");
  const friday = groups.find((group) => group.agentId === "friday");
  assert.equal(friday?.runs.length, 2);
  assert.deepEqual(friday?.statuses, { done: 1, failed: 1 });
  assert.equal(groups.find((group) => group.agentId === "edith")?.runs.length, 1);
});

test("active runs are never collapsed into history", () => {
  assert.equal(groupHistoricalRuns([run("active", "running")]).length, 0);
});
