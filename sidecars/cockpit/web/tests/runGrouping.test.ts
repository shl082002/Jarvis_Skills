import assert from "node:assert/strict";
import test from "node:test";
import { ATTENTION_RUN_STATUSES, DEFAULT_RUN_FILTERS, defaultHistoryWindow, filterRuns, groupHistoricalRuns, groupRunsByLocalDate, orderRuns, runTimestamp } from "../src/lib/runGrouping.ts";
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
  const stale = { ...run("active", "running"), telemetry_freshness: "stale" as const, telemetry_age_seconds: 301 };
  assert.equal(groupHistoricalRuns([stale]).length, 0);
  assert.equal(ATTENTION_RUN_STATUSES.has(stale.status), false);
});

test("filters compose with AND semantics across time status agent and search without mutation", () => {
  const source = [run("match", "failed", "edith", { mission: "Audit checkout", ended_at: "2026-08-18T08:00:00" }), run("wrong-agent", "failed", "friday", { mission: "Audit checkout", ended_at: "2026-08-18T08:00:00" }), run("wrong-status", "done", "edith", { mission: "Audit checkout", ended_at: "2026-08-18T08:00:00" })];
  const before = source.map(({ id }) => id);
  const result = filterRuns(source, { recent: "24h", status: "failed", agent: "edith", search: "checkout", startDate: "", endDate: "" }, new Date("2026-08-18T12:00:00"));
  assert.deepEqual(result.runs.map(({ id }) => id), ["match"]);
  assert.deepEqual(source.map(({ id }) => id), before);
});

test("custom local dates are inclusive and reversed or invalid dates report errors", () => {
  const source = [run("start", "done", "friday", { ended_at: "2026-08-17T00:00:00" }), run("end", "done", "friday", { ended_at: "2026-08-18T23:59:59" }), run("outside", "done", "friday", { ended_at: "2026-08-19T00:00:00" })];
  const base = { recent: "custom" as const, status: "", agent: "", search: "", startDate: "2026-08-17", endDate: "2026-08-18" };
  assert.deepEqual(filterRuns(source, base).runs.map(({ id }) => id), ["start", "end"]);
  assert.match(filterRuns(source, { ...base, startDate: "2026-08-19" }).error, /on or before/);
  assert.match(filterRuns(source, { ...base, startDate: "2026-02-30" }).error, /valid/);
});

test("date groups use Today Yesterday full dates and unavailable last", () => {
  const groups = groupRunsByLocalDate([run("old", "done", "friday", { ended_at: "2026-08-15T12:00:00" }), run("none", "done", "friday", { started_at: "", last_beat_at: "" }), run("today", "done", "friday", { ended_at: "2026-08-18T09:00:00" }), run("yesterday", "done", "friday", { ended_at: "2026-08-17T09:00:00" })], new Date("2026-08-18T12:00:00"), "en-US");
  assert.deepEqual(groups.map(({ label }) => label), ["Today", "Yesterday", "Saturday, August 15, 2026", "Date unavailable"]);
});

test("default history shows eight without mutating while active remains caller-owned", () => {
  const source = Array.from({ length: 10 }, (_, index) => run(`run-${index}`, "done"));
  const result = defaultHistoryWindow(source, DEFAULT_RUN_FILTERS, false);
  assert.equal(result.runs.length, 8);
  assert.equal(result.remaining, 2);
  assert.equal(source.length, 10);
  assert.equal(defaultHistoryWindow(source, DEFAULT_RUN_FILTERS, true).runs.length, 10);
});

test("any deliberate filter shows all matching history", () => {
  const source = Array.from({ length: 10 }, (_, index) => run(`run-${index}`, "done"));
  assert.equal(defaultHistoryWindow(source, { ...DEFAULT_RUN_FILTERS, search: "friday" }, false).runs.length, 10);
  assert.equal(defaultHistoryWindow(source, { ...DEFAULT_RUN_FILTERS, recent: "custom" }, false).runs.length, 10);
  assert.equal(defaultHistoryWindow(source, { ...DEFAULT_RUN_FILTERS, status: "done" }, false).remaining, 0);
});
