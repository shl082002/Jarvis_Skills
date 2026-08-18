import assert from "node:assert/strict";
import test from "node:test";
import { deriveJarvisPresence, mapMissionQueue, selectPrimaryActiveRun } from "../src/lib/missionState.ts";
import type { AgentRun, CockpitState, ControlTask } from "../src/types.ts";

const task = (lane: string, id = lane): ControlTask => ({
  id,
  title: id,
  lane,
  status: "queued",
  owner: "jarvis",
  next_action: "",
  pcr_path: "",
  created_at: "",
  updated_at: "",
});

const healthy = (overrides: Partial<CockpitState> = {}): CockpitState => ({
  generated_at: "",
  workroom: "",
  mission: "",
  next_task: "",
  mode: "discuss",
  watching: 0,
  lanes: { now: [], awaiting: [], awaiting_count: 0 },
  branches: [],
  services: "",
  service_board: { items: [{ name: "api", status: "up", detail: "" }] },
  reports: [],
  live: [],
  runs: [],
  kit_health: { stale: false, status: "healthy", beat_fresh_seconds: 30 },
  ...overrides,
});

test("actual service failure takes precedence over attention and work", () => {
  const waiting = task("awaiting");
  const running = [{ id: "run", task_id: null, agent_id: "friday", role: "builder", mission: "", phase: "", status: "running", report_path: "", started_at: "", last_beat_at: "", ended_at: null }];

  assert.equal(deriveJarvisPresence(healthy({ waiting, runs: running, service_board: { items: [{ name: "api", status: "failed", detail: "" }] } })).state, "issue");
  assert.equal(deriveJarvisPresence(healthy({ waiting, runs: running })).state, "attention");
  assert.equal(deriveJarvisPresence(healthy({ runs: running })).state, "working");
  assert.equal(deriveJarvisPresence(healthy()).state, "ready");
});

test("queued runs do not imply working", () => {
  const state = healthy({ runs: [{ id: "run", task_id: null, agent_id: "friday", role: "builder", mission: "", phase: "", status: "queued", report_path: "", started_at: "", last_beat_at: "", ended_at: null }] });
  assert.equal(deriveJarvisPresence(state).state, "ready");
});

test("missing, unknown, and failed-detail health never imply ready", () => {
  assert.equal(deriveJarvisPresence(healthy({ service_board: { items: [] } })).state, "issue");
  assert.equal(deriveJarvisPresence(healthy({ service_board: { items: [{ name: "api", status: "unknown", detail: "" }] } })).state, "issue");
  assert.equal(deriveJarvisPresence(healthy({ service_board: { items: [{ name: "api", status: "listening", detail: "health check failed" }] } })).state, "issue");
});

test("deliberately down services and stale legacy kit do not create an issue", () => {
  const staleKit = { stale: true, status: "STALE", beat_fresh_seconds: 30 };
  const downService = { items: [{ name: "hotel", status: "down", detail: "hotel down by choice" }] };
  const running = [{ id: "run", task_id: null, agent_id: "friday", role: "builder", mission: "", phase: "", status: "running", report_path: "", started_at: "", last_beat_at: "", ended_at: null }];

  assert.equal(deriveJarvisPresence(healthy({ waiting: task("awaiting"), runs: running, service_board: downService, kit_health: staleKit })).state, "attention");
  assert.equal(deriveJarvisPresence(healthy({ runs: running, service_board: downService, kit_health: staleKit })).state, "working");
  assert.equal(deriveJarvisPresence(healthy({ service_board: downService, kit_health: staleKit })).state, "ready");
});

test("queue maps customer language and selects at most one attention task", () => {
  const tasks = [task("now", "n"), task("next", "x"), task("parked", "p"), task("awaiting", "a"), task("awaiting", "b"), task("done", "d")];
  const queue = mapMissionQueue(tasks);
  assert.deepEqual(queue.now.map(({ id }) => id), ["n"]);
  assert.deepEqual(queue.next.map(({ id }) => id), ["x"]);
  assert.deepEqual(queue.later.map(({ id }) => id), ["p"]);
  assert.equal(queue.attention?.id, "a");
});

const activeRun = (id: string, status: string, beat = "2026-08-18T10:00:00Z"): AgentRun => ({ id, status, last_beat_at: beat, started_at: "2026-08-18T09:00:00Z", ended_at: null, agent_id: "friday", role: "builder", mission: id, phase: "build", task_id: null, report_path: "" });

test("primary active run honors lifecycle priority before recency", () => {
  const selected = selectPrimaryActiveRun([activeRun("wait", "waiting_for_user", "2026-08-18T12:00:00Z"), activeRun("idle", "idle"), activeRun("queue", "queued"), activeRun("run", "running", "2026-08-18T08:00:00Z")]);
  assert.equal(selected?.id, "run");
});

test("primary active run uses newest heartbeat then stable id tie", () => {
  assert.equal(selectPrimaryActiveRun([activeRun("old", "running", "2026-08-18T09:00:00Z"), activeRun("new", "running", "2026-08-18T11:00:00Z")])?.id, "new");
  assert.equal(selectPrimaryActiveRun([activeRun("zeta", "queued"), activeRun("alpha", "queued")])?.id, "alpha");
});

test("primary active run handles invalid time and no active run", () => {
  assert.equal(selectPrimaryActiveRun([activeRun("invalid", "running", "not-a-date"), activeRun("valid", "running", "2026-08-18T11:00:00Z")])?.id, "valid");
  assert.equal(selectPrimaryActiveRun([activeRun("done", "done")]), null);
  assert.equal(selectPrimaryActiveRun([]), null);
});
