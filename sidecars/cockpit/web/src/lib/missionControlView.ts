import type { MissionControlHealth, MissionProjection } from "../types";

export type MissionControlView = {
  tone: "ready" | "standby" | "attention";
  label: string;
  detail: string;
  active: MissionProjection[];
};

const ACTIVE = new Set(["start_queued", "starting", "running", "needs_input", "interrupt_queued", "interrupting", "continue_queued", "continuing", "completing"]);

export function missionControlView(health?: MissionControlHealth, missions: MissionProjection[] = []): MissionControlView {
  const active = missions.filter((mission) => ACTIVE.has(mission.effective_state ?? mission.state));
  if (!health) return { tone: "attention", label: "Control status unavailable", detail: "Mission telemetry has not loaded.", active };
  if (health.default_path && !health.default_path.safe) {
    return { tone: health.commands ? "attention" : "standby", label: "Delegation path guarded", detail: health.default_path.reason, active };
  }
  if (health.orphan_count || health.reconciliation_count || health.provider.state === "unavailable") {
    return { tone: "attention", label: "Control needs reconciliation", detail: `${health.reconciliation_count + health.orphan_count} mission signals need review.`, active };
  }
  if (!health.enabled || !health.commands) {
    return { tone: "standby", label: "Codex control prepared", detail: "Commands are safely off. Legacy dispatch remains available.", active };
  }
  return { tone: "ready", label: health.inflight ? "Codex request in flight" : "Codex control ready", detail: `${health.queue_depth} queued · ${health.inflight} in flight`, active };
}
