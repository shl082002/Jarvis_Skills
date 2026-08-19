import { ActiveFleet } from "../components/ActiveFleet";
import { SystemCognitionHero } from "../components/SystemCognitionHero";
import { WaitHero } from "../components/WaitHero";
import { MissionControlStatus } from "../components/MissionControlStatus";
import { NeedsYou } from "../components/NeedsYou";
import { deriveJarvisPresence, mapMissionQueue } from "../lib/missionState";
import type { CockpitState } from "../types";

export function BoardPage({ state }: { state: CockpitState }) {
  const attention = mapMissionQueue(state.tasks ?? [], state.waiting).attention;
  const presence = deriveJarvisPresence(state);
  return <div className="board-command mx-auto max-w-[86rem] space-y-4 pb-10">
    <SystemCognitionHero presence={presence} items={state.service_board?.items} generatedAt={state.generated_at} />
    <MissionControlStatus health={state.mission_control} missions={state.missions} />
    {state.needs_you?.[0] ? <NeedsYou item={state.needs_you[0]} /> : null}
    {attention ? <WaitHero task={attention} /> : null}
    <ActiveFleet runs={state.runs ?? []} />
  </div>;
}
