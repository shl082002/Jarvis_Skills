import { useState } from "react";
import { HiOutlineCheckCircle, HiOutlineChevronDown, HiOutlineExclamationTriangle } from "react-icons/hi2";
import { FleetConsole } from "../components/FleetConsole";
import { RoleSigil } from "../components/RoleSigil";
import { RunGrid } from "../components/RunGrid";
import { ACTIVE_RUN_STATUSES, ATTENTION_RUN_STATUSES, groupHistoricalRuns, orderRuns } from "../lib/runGrouping";
import type { CockpitState } from "../types";

export function RunsPage({ state }: { state: CockpitState }) {
  const [consoleId, setConsoleId] = useState<string | null>(null);
  const runs = orderRuns(state.runs ?? []);
  const active = runs.filter((run) => ACTIVE_RUN_STATUSES.has(run.status));
  const attention = runs.filter((run) => ATTENTION_RUN_STATUSES.has(run.status));
  const history = runs.filter((run) => !ACTIVE_RUN_STATUSES.has(run.status) && !ATTENTION_RUN_STATUSES.has(run.status));
  const clusters = groupHistoricalRuns(history);
  const dates = clusters.reduce<Array<{ date: string; clusters: typeof clusters }>>((groups, cluster) => {
    const existing = groups.find((group) => group.date === cluster.date);
    if (existing) existing.clusters.push(cluster);
    else groups.push({ date: cluster.date, clusters: [cluster] });
    return groups;
  }, []);
  const running = active.filter((run) => run.status === "running").length;
  const queued = active.filter((run) => run.status === "queued").length;

  return <div className="runs-page mx-auto max-w-[96rem] space-y-5 pb-10 sm:space-y-7">
    {consoleId ? <FleetConsole runId={consoleId} onClose={() => setConsoleId(null)} /> : null}
    <header className="runs-heading">
      <div><p className="eyebrow">Fleet operations</p><h1>Runs</h1><p>Observed missions first. Agent-published progress and lifecycle evidence stay attached to each run.</p></div>
      <div className="runs-summary" aria-label="Run summary"><span className={running ? "runs-summary__active" : ""}><strong>{running}</strong> running</span><span><strong>{queued}</strong> queued</span>{attention.length ? <span className="runs-summary__warn"><strong>{attention.length}</strong> attention</span> : null}</div>
    </header>
    <section className="runs-current" aria-labelledby="current-runs">
      <div className="runs-section-title"><div><p className="eyebrow">Now</p><h2 id="current-runs">Current missions</h2></div>{active.length ? <span>{active.length} active</span> : null}</div>
      {active.length ? <RunGrid runs={active} onOpen={setConsoleId} /> : <div className="runs-clear"><span><HiOutlineCheckCircle /></span><div><strong>Harness clear</strong><p>No agents are running or waiting to start.</p></div></div>}
    </section>
    {attention.length ? <section className="runs-attention" aria-labelledby="attention-runs"><div className="runs-section-title"><div><p className="eyebrow">Attention</p><h2 id="attention-runs"><HiOutlineExclamationTriangle /> Needs review</h2></div><span>{attention.length}</span></div><RunGrid runs={attention} onOpen={setConsoleId} variant="attention" /></section> : null}
    <section className="run-history" aria-labelledby="run-history"><div className="runs-section-title"><div><p className="eyebrow">Archive</p><h2 id="run-history">History</h2></div><span>{history.length} runs</span></div>
      {dates.length ? <div className="history-dates">{dates.map((date) => <section key={date.date} className="history-date"><h3>{date.date}</h3><div className="history-groups">{date.clusters.map((cluster) => <details key={cluster.key} className="history-cluster" open={cluster.runs.length === 1}><summary><span className="history-cluster__identity"><RoleSigil agentId={cluster.agentId} /><span><strong>{cluster.agentId}</strong><small>{cluster.runs.length === 1 ? "1 run" : `${cluster.runs.length} runs`}</small></span></span><span className="history-cluster__mix">{Object.entries(cluster.statuses).map(([status, count]) => `${count} ${status}`).join(" · ")}<HiOutlineChevronDown /></span></summary><div className="history-cluster__runs"><RunGrid runs={cluster.runs} onOpen={setConsoleId} variant="history" /></div></details>)}</div></section>)}</div> : <p className="runs-empty">No archived runs.</p>}
    </section>
  </div>;
}
