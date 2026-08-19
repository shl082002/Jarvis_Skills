import { HiOutlineBolt, HiOutlineCpuChip } from "react-icons/hi2";
import { missionControlView } from "../lib/missionControlView";
import type { MissionControlHealth, MissionProjection } from "../types";

export function MissionControlStatus({ health, missions = [] }: { health?: MissionControlHealth; missions?: MissionProjection[] }) {
  const view = missionControlView(health, missions);
  return <section className={`mission-control-status mission-control-status--${view.tone}`} aria-label="Codex mission control status">
    <div className="mission-control-status__mark"><HiOutlineCpuChip aria-hidden="true" /></div>
    <div className="mission-control-status__copy"><p className="eyebrow">Codex control plane</p><strong>{view.label}</strong><span>{view.detail}</span></div>
    <div className="mission-control-status__metrics"><span><b>{view.active.length}</b> active</span><span><b>{health?.queue_depth ?? 0}</b> queued</span><span><b>{health?.inflight ?? 0}</b> in flight</span></div>
    <span className="mission-control-status__mode"><HiOutlineBolt aria-hidden="true" />{health?.commands ? "Command path" : "Observe only"}</span>
  </section>;
}
