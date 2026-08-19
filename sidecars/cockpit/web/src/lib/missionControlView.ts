import type { MissionControlHealth, MissionProjection } from "../types";

export type MissionControlView = {
  tone: "ready" | "standby" | "attention";
  label: string;
  detail: string;
  active: MissionProjection[];
  recovery: number;
};

const ACTIVE = new Set(["start_queued", "starting", "running", "needs_input", "interrupt_queued", "interrupting", "continue_queued", "continuing", "completing"]);

export function missionControlView(health?: MissionControlHealth, missions: MissionProjection[] = []): MissionControlView {
  const active = missions.filter((mission) => ACTIVE.has(mission.effective_state ?? mission.state));
  const recovery = (health?.reconciliation_count ?? 0) + (health?.orphan_count ?? 0);
  const workers = [...new Set(active.map((mission) => mission.worker_id?.trim()).filter(Boolean))];
  const activeDetail = workers.length
    ? `${workers.slice(0, 3).join(" · ")}${workers.length > 3 ? ` · +${workers.length - 3}` : ""}`
    : "Codex agents are executing now.";
  if (!health) return { tone: "attention", label: "Control status unavailable", detail: "Mission telemetry has not loaded.", active, recovery };
  if (health.default_path && !health.default_path.safe) {
    return { tone: health.commands ? "attention" : "standby", label: "Delegation path guarded", detail: health.default_path.reason, active, recovery };
  }
  if (health.orphan_count || health.reconciliation_count || health.provider.state === "unavailable") {
    return { tone: "attention", label: "Control needs reconciliation", detail: `${recovery} mission signals need review.`, active, recovery };
  }
  if (!health.enabled || !health.commands) {
    return { tone: "standby", label: "Codex control prepared", detail: "Commands are safely off. Legacy dispatch remains available.", active, recovery };
  }
  if (active.length) {
    return { tone: "ready", label: `${active.length} ${active.length === 1 ? "mission" : "missions"} running`, detail: activeDetail, active, recovery };
  }
  return { tone: "ready", label: health.inflight ? "Command being delivered" : "Codex control ready", detail: "No agent missions are executing.", active, recovery };
}
