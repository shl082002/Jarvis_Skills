import type { CockpitState, ControlTask } from "../types";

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
