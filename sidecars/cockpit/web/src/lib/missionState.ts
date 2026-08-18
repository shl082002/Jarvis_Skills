import type { AgentRun, CockpitState, ControlTask } from "../types";

export type JarvisPresence = "issue" | "attention" | "working" | "ready";

export type JarvisPresenceView = {
  state: JarvisPresence;
  label: "Issue detected" | "Needs you" | "Working" | "Ready";
  copy: string;
};

const BAD_HEALTH = new Set(["failed", "failure", "unhealthy", "error"]);
const UNKNOWN_HEALTH = new Set(["", "unknown", "unavailable", "unobserved"]);
const FAILED_DETAIL = /\b(failed|failure|unhealthy|error)\b/i;

function normalized(value: unknown): string {
  return typeof value === "string" ? value.trim().toLowerCase() : "";
}

export function deriveJarvisPresence(state: CockpitState): JarvisPresenceView {
  const services = state.service_board?.items;
  const serviceHealthMissing = !services?.length;
  const serviceHasIssue = services?.some((service) => {
    const health = normalized(service.status);
    return BAD_HEALTH.has(health) || UNKNOWN_HEALTH.has(health) || FAILED_DETAIL.test(service.detail ?? "");
  });

  if (serviceHealthMissing || serviceHasIssue) {
    return {
      state: "issue",
      label: "Issue detected",
      copy: "A system health signal needs attention.",
    };
  }
  if (state.waiting) {
    return {
      state: "attention",
      label: "Needs you",
      copy: "Jarvis is holding at a decision point.",
    };
  }
  if ((state.runs ?? []).some((run) => normalized(run.status) === "running")) {
    return {
      state: "working",
      label: "Working",
      copy: "Jarvis is actively advancing a mission.",
    };
  }
  return {
    state: "ready",
    label: "Ready",
    copy: "Systems are healthy. Jarvis is standing by.",
  };
}

export type MissionQueue = {
  now: ControlTask[];
  next: ControlTask[];
  later: ControlTask[];
  attention: ControlTask | null;
};

export function mapMissionQueue(tasks: ControlTask[], waiting?: ControlTask | null): MissionQueue {
  const awaiting = tasks.filter((task) => task.lane === "awaiting");
  return {
    now: tasks.filter((task) => task.lane === "now"),
    next: tasks.filter((task) => task.lane === "next"),
    later: tasks.filter((task) => task.lane === "parked"),
    attention: waiting ?? awaiting[0] ?? null,
  };
}

const ACTIVE_PRIORITY: Record<string, number> = { running: 0, queued: 1, idle: 2, waiting_for_user: 3 };

export function selectPrimaryActiveRun(runs: AgentRun[]): AgentRun | null {
  const active = runs.filter((run) => run.status in ACTIVE_PRIORITY);
  if (!active.length) return null;
  return [...active].sort((a, b) => {
    const priority = ACTIVE_PRIORITY[a.status] - ACTIVE_PRIORITY[b.status];
    if (priority) return priority;
    const aTime = Date.parse(a.last_beat_at || a.started_at) || 0;
    const bTime = Date.parse(b.last_beat_at || b.started_at) || 0;
    return bTime - aTime || a.id.localeCompare(b.id);
  })[0];
}
