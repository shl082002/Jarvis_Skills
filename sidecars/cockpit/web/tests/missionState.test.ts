import assert from "node:assert/strict";
import test from "node:test";
import { deriveJarvisPresence, mapMissionQueue } from "../src/lib/missionState.ts";
import type { CockpitState, ControlTask } from "../src/types.ts";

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
