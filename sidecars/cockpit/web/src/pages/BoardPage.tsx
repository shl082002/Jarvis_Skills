import { ActiveWorkHero } from "../components/ActiveWorkHero";
import { JarvisPresence } from "../components/JarvisPresence";
import { WaitHero } from "../components/WaitHero";
import { deriveJarvisPresence, mapMissionQueue, selectPrimaryActiveRun } from "../lib/missionState";
import type { CockpitState, ControlTask } from "../types";

function Lane({ title, tasks, limit, compact = false, collapseEmpty = false }: { title: string; tasks: ControlTask[]; limit: number; compact?: boolean; collapseEmpty?: boolean }) {
  const visible = tasks.slice(0, limit); const remaining = Math.max(0, tasks.length - limit);
  return <section className={`command-lane command-lane--${compact ? "compact" : "full"}`} aria-labelledby={`lane-${title.toLowerCase()}`}><header><h2 id={`lane-${title.toLowerCase()}`}>{title}</h2><span>{tasks.length}</span></header>{!tasks.length && collapseEmpty ? null : visible.length ? <ul>{visible.map((task) => <li key={task.id}><strong>{task.title}</strong>{task.next_action ? <p>{task.next_action}</p> : null}</li>)}</ul> : <p className="command-lane__empty">Nothing queued.</p>}{remaining ? <p className="command-lane__more">+{remaining} more</p> : null}</section>;
}

export function BoardPage({ state }: { state: CockpitState }) {
  const queue = mapMissionQueue(state.tasks ?? [], state.waiting);
  const presence = deriveJarvisPresence(state);
  const primaryRun = selectPrimaryActiveRun(state.runs ?? []);
  return <div className="board-command mx-auto max-w-[86rem] space-y-4 pb-10">
    <JarvisPresence presence={presence} />
    {queue.attention ? <WaitHero task={queue.attention} /> : null}
    {primaryRun ? <ActiveWorkHero run={primaryRun} /> : <section className="active-work-empty"><p className="eyebrow">Primary active work</p><strong>No observed active run</strong><span>Jarvis is ready for the next command.</span></section>}
    <div className="command-queue"><Lane title="Now" tasks={queue.now} limit={3} /><Lane title="Next" tasks={queue.next} limit={5} compact /><Lane title="Later" tasks={queue.later} limit={4} compact collapseEmpty /></div>
  </div>;
}
