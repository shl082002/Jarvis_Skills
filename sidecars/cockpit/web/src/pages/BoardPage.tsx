import { ActiveWorkHero } from "../components/ActiveWorkHero";
import { JarvisPresence } from "../components/JarvisPresence";
import { ServiceTopologyGlance } from "../components/ServiceTopologyGlance";
import { WaitHero } from "../components/WaitHero";
import { deriveJarvisPresence, mapMissionQueue, selectPrimaryActiveRun } from "../lib/missionState";
import type { CockpitState } from "../types";

export function BoardPage({ state }: { state: CockpitState }) {
  const attention = mapMissionQueue(state.tasks ?? [], state.waiting).attention;
  const presence = deriveJarvisPresence(state);
  const primaryRun = selectPrimaryActiveRun(state.runs ?? []);
  return <div className="board-command mx-auto max-w-[86rem] space-y-4 pb-10">
    <JarvisPresence presence={presence} />
    {attention ? <WaitHero task={attention} /> : null}
    {primaryRun ? <ActiveWorkHero run={primaryRun} /> : <section className="active-work-empty"><p className="eyebrow">Primary active work</p><strong>No observed active run</strong><span>Jarvis is ready for the next command.</span></section>}
    <ServiceTopologyGlance items={state.service_board?.items} />
  </div>;
}
