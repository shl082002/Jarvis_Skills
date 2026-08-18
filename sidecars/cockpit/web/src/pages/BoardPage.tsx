import { ActiveFleet } from "../components/ActiveFleet";
import { JarvisPresence } from "../components/JarvisPresence";
import { ServiceTopologyGlance } from "../components/ServiceTopologyGlance";
import { WaitHero } from "../components/WaitHero";
import { deriveJarvisPresence, mapMissionQueue } from "../lib/missionState";
import type { CockpitState } from "../types";

export function BoardPage({ state }: { state: CockpitState }) {
  const attention = mapMissionQueue(state.tasks ?? [], state.waiting).attention;
  const presence = deriveJarvisPresence(state);
  return <div className="board-command mx-auto max-w-[86rem] space-y-4 pb-10">
    <JarvisPresence presence={presence} />
    {attention ? <WaitHero task={attention} /> : null}
    <ActiveFleet runs={state.runs ?? []} />
    <ServiceTopologyGlance items={state.service_board?.items} />
  </div>;
}
