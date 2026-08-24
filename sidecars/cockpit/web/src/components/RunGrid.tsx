import { RoleSigil } from "./RoleSigil";
import type { AgentRun } from "../types";
import { runTelemetryLabel } from "../lib/runTelemetry";

function timeLabel(run: AgentRun) {
  const value = run.ended_at || run.last_beat_at || run.started_at;
  if (!value) return "Time unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Time unknown";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(date);
}

export function RunGrid({ runs, onOpen, selectedId, variant = "active" }: { runs: AgentRun[]; onOpen: (id: string, opener: HTMLButtonElement) => void; selectedId?: string | null; variant?: "active" | "attention" | "history" }) {
  return <div className={`run-list run-list--${variant}`}>
    {runs.map((run) => <article key={run.id} className={`run-card run-card--${run.status} ${selectedId === run.id ? "run-card--selected" : ""}`} aria-current={selectedId === run.id ? "true" : undefined}>
      <div className="run-card__signal"><RoleSigil agentId={run.agent_id} status={run.status} running={run.status === "running"} /></div>
      <div className="run-card__body">
        <div className="run-card__identity"><h3>{run.agent_id}</h3><span>{run.role || run.phase}</span></div>
        <p className="run-card__mission">{run.mission || "Mission not recorded"}</p>
        <div className="run-card__meta"><span className={`run-status run-status--${run.status}`}>{run.status}</span><span>{run.phase}</span>{run.source ? <span className="run-source">Observed · {run.source}</span> : null}{runTelemetryLabel(run) ? <span>{runTelemetryLabel(run)}</span> : null}{run.task_id ? <span>{run.task_id}</span> : null}<time>{timeLabel(run)}</time></div>
      </div>
      <div className="run-card__actions"><button type="button" onClick={(event) => onOpen(run.id, event.currentTarget)} aria-pressed={selectedId === run.id}>Open console</button></div>
    </article>)}
  </div>;
}
