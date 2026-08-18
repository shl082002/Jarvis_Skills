import { JarvisPresence } from "../components/JarvisPresence";
import { WaitHero } from "../components/WaitHero";
import { deriveJarvisPresence, mapMissionQueue } from "../lib/missionState";
import type { CockpitState, ControlTask } from "../types";

function MissionCard({ task }: { task: ControlTask }) {
  return (
    <li className="mission-card">
      <h3 className="text-sm font-medium text-[#e8edf7] sm:text-base">{task.title}</h3>
      {task.next_action ? <p className="mt-2 text-sm leading-relaxed text-[#7f8ba0]">{task.next_action}</p> : null}
    </li>
  );
}

function MissionLane({ title, tasks, empty }: { title: string; tasks: ControlTask[]; empty: string }) {
  return (
    <section aria-labelledby={`lane-${title.toLowerCase()}`}>
      <div className="mb-3 flex items-center justify-between">
        <h2 id={`lane-${title.toLowerCase()}`} className="eyebrow">{title}</h2>
        {tasks.length ? <span className="text-xs tabular-nums text-[#657187]">{tasks.length}</span> : null}
      </div>
      {tasks.length ? <ul className="space-y-3">{tasks.map((task) => <MissionCard key={task.id} task={task} />)}</ul> : <p className="empty-lane">{empty}</p>}
    </section>
  );
}

export function BoardPage({ state }: { state: CockpitState }) {
  const queue = mapMissionQueue(state.tasks ?? [], state.waiting);
  const presence = deriveJarvisPresence(state);
  return (
    <div className="mx-auto max-w-[86rem] space-y-5 pb-10 sm:space-y-7">
      <JarvisPresence presence={presence} />
      {queue.attention ? <WaitHero task={queue.attention} /> : null}
      <div className="mission-queue">
        <MissionLane title="Now" tasks={queue.now} empty="Nothing active." />
        <MissionLane title="Next" tasks={queue.next} empty="No mission queued." />
        <MissionLane title="Later" tasks={queue.later} empty="Nothing held for later." />
      </div>
    </div>
  );
}
