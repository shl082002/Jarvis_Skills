import { useState } from "react";
import { HiOutlineBolt, HiOutlineCheckCircle, HiOutlineChevronDown, HiOutlineExclamationTriangle } from "react-icons/hi2";
import { ExplainPanel } from "../components/ExplainPanel";
import { RunGrid } from "../components/RunGrid";
import type { AgentRun, CockpitState } from "../types";

function newestFirst(a: AgentRun, b: AgentRun) {
  return Date.parse(b.last_beat_at || b.started_at) - Date.parse(a.last_beat_at || a.started_at);
}

export function RunsPage({ state }: { state: CockpitState }) {
  const [explainId, setExplainId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const runs = [...(state.runs ?? [])].sort(newestFirst);
  const active = runs.filter((run) => run.status === "queued" || run.status === "running");
  const attention = runs.filter((run) => run.status === "failed");
  const history = runs.filter((run) => !active.includes(run) && !attention.includes(run));
  const running = active.filter((run) => run.status === "running").length;
  const queued = active.length - running;

  return <div className="runs-page mx-auto max-w-[96rem] space-y-5 pb-10 sm:space-y-7">
    <header className="runs-heading">
      <div><p className="eyebrow">Fleet activity</p><h1>Runs</h1><p>See what is moving now. History stays quiet until you need it.</p></div>
      <div className="runs-summary" aria-label="Run summary">
        <span className={running ? "runs-summary__active" : ""}><strong>{running}</strong> running</span>
        <span><strong>{queued}</strong> queued</span>
        {attention.length ? <span className="runs-summary__warn"><strong>{attention.length}</strong> failed</span> : null}
      </div>
    </header>
    {explainId ? <ExplainPanel runId={explainId} onClose={() => setExplainId(null)} /> : null}
    <section className="runs-current" aria-labelledby="current-runs">
      <div className="runs-section-title"><div><p className="eyebrow">Now</p><h2 id="current-runs">Current missions</h2></div>{active.length ? <span>{active.length} active</span> : null}</div>
      {active.length ? <RunGrid runs={active} onExplain={setExplainId} variant="active" /> : <div className="runs-clear"><span><HiOutlineCheckCircle /></span><div><strong>Harness clear</strong><p>No agents are running or waiting to start.</p></div></div>}
    </section>
    {attention.length ? <section className="runs-attention" aria-labelledby="attention-runs"><div className="runs-section-title"><div><p className="eyebrow">Attention</p><h2 id="attention-runs"><HiOutlineExclamationTriangle /> Needs review</h2></div><span>{attention.length}</span></div><RunGrid runs={attention} onExplain={setExplainId} variant="attention" /></section> : null}
    <section aria-labelledby="run-history">
      <button type="button" className="run-archive__trigger" aria-expanded={historyOpen} onClick={() => setHistoryOpen((open) => !open)}><span><HiOutlineBolt /><span><strong id="run-history">Run history</strong><small>Completed and stopped missions</small></span></span><span className="run-archive__count">{history.length}<HiOutlineChevronDown className={historyOpen ? "run-archive__chevron--open" : ""} /></span></button>
      {historyOpen ? <div className="run-archive__body">{history.length ? <RunGrid runs={history} onExplain={setExplainId} variant="history" /> : <p className="runs-empty">No archived runs.</p>}</div> : null}
    </section>
  </div>;
}
