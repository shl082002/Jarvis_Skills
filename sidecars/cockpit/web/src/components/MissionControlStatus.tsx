import { Link } from "react-router-dom";
import { HiOutlineArrowRight, HiOutlineBolt, HiOutlineCpuChip } from "react-icons/hi2";
import { missionControlView } from "../lib/missionControlView";
import type { MissionControlHealth, MissionProjection } from "../types";

export function MissionControlStatus({ health, missions = [] }: { health?: MissionControlHealth; missions?: MissionProjection[] }) {
  const view = missionControlView(health, missions);
  return <section className={`mission-control-status mission-control-status--${view.tone}`} aria-label="Codex mission control status">
    <div className="mission-control-status__mark"><HiOutlineCpuChip aria-hidden="true" /></div>
    <div className="mission-control-status__copy"><p className="eyebrow">Codex control plane</p><strong>{view.label}</strong><span>{view.detail}</span></div>
    <div className="mission-control-status__metrics">
      <span className="mission-control-status__metric--active"><b>{view.active.length}</b> missions running</span>
      <span className="mission-control-status__metric--delivery"><b>{health?.queue_depth ?? 0}</b> commands queued</span>
      <span className="mission-control-status__metric--delivery"><b>{health?.inflight ?? 0}</b> delivering</span>
      {view.recovery > 0 && <span className="mission-control-status__metric--recovery"><b>{view.recovery}</b> recovery</span>}
    </div>
    <div className="mission-control-status__actions">
      <span className="mission-control-status__mode"><HiOutlineBolt aria-hidden="true" />{health?.commands ? "Command path live" : "Observe only"}</span>
      <Link className="mission-control-status__open" to="/runs">View missions <HiOutlineArrowRight aria-hidden="true" /></Link>
    </div>
  </section>;
}
