import { useEffect, useMemo, useState } from "react";
import { postJson } from "../lib/api";
import { ACTIVE_RUN_STATUSES } from "../lib/runGrouping";
import type { RunExplain } from "../types";
import { RoleSigil } from "./RoleSigil";

function formatTime(value?: string | null) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Not recorded" : date.toLocaleString();
}

function duration(start?: string, end?: string | null) {
  const a = Date.parse(start || "");
  const b = Date.parse(end || "");
  if (Number.isNaN(a) || Number.isNaN(b)) return "In progress";
  const seconds = Math.max(0, Math.round((b - a) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return minutes < 60 ? `${minutes}m ${seconds % 60}s` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

export function FleetConsole({ runId, onClose }: { runId: string; onClose: () => void }) {
  const [data, setData] = useState<RunExplain | null>(null);
  const [error, setError] = useState("");
  const [stopping, setStopping] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null); setError("");
    void fetch(`/api/runs/${encodeURIComponent(runId)}/explain`, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error(response.status === 404 ? "Run not found." : "Fleet Console could not load this run.");
      return response.json() as Promise<RunExplain>;
    }).then(setData).catch((reason: Error) => { if (reason.name !== "AbortError") setError(reason.message); });
    return () => controller.abort();
  }, [runId]);
  const active = Boolean(data && ACTIVE_RUN_STATUSES.has(data.run.status));
  const timeline = useMemo(() => data?.events ?? [], [data]);
  return <aside className="fleet-console" role="dialog" aria-modal="true" aria-labelledby="fleet-console-title">
    <div className="fleet-console__backdrop" onClick={onClose} aria-hidden="true" />
    <section className="fleet-console__panel">
      <header><div className="fleet-console__identity">{data ? <RoleSigil agentId={data.run.agent_id} running={active} large /> : null}<div><p className="eyebrow">Fleet Console</p><h2 id="fleet-console-title">{data?.run.agent_id || "Run details"}</h2></div></div><button type="button" onClick={onClose} aria-label="Close Fleet Console">Close</button></header>
      {!data && !error ? <p className="console-state" role="status">Loading observed run data…</p> : null}
      {error ? <p className="console-state console-state--error" role="alert">{error}</p> : null}
      {data ? <div className="fleet-console__content">
        <div className="console-status"><span className={`run-status run-status--${data.run.status}`}>{data.run.status}</span><strong>{data.run.mission || "Mission not recorded"}</strong></div>
        <dl className="console-metadata">
          <div><dt>Role</dt><dd>{data.run.role || "Not recorded"}</dd></div><div><dt>Phase</dt><dd>{data.run.phase || "Not recorded"}</dd></div>
          <div><dt>Task</dt><dd>{data.task ? `${data.task.id} · ${data.task.title}` : "No linked task"}</dd></div><div><dt>Duration</dt><dd>{duration(data.run.started_at, data.run.ended_at || data.run.last_beat_at)}</dd></div>
          <div><dt>Started</dt><dd>{formatTime(data.run.started_at)}</dd></div><div><dt>Last observed</dt><dd>{formatTime(data.run.last_beat_at)}</dd></div><div><dt>Ended</dt><dd>{formatTime(data.run.ended_at)}</dd></div>
          <div><dt>Published report</dt><dd>{data.report.available ? `Available · ${data.report.path}` : data.report.path ? `Not available · ${data.report.path}` : "Not published"}</dd></div>
        </dl>
        <section className="console-timeline" aria-labelledby="run-timeline"><h3 id="run-timeline">Observed timeline</h3>{timeline.length ? <ol>{timeline.map((event) => <li key={event.id}><time>{formatTime(event.created_at)}</time><div><strong>{event.type === "RUN_LOG" ? event.payload.level || "progress" : event.payload.status || event.type}</strong><p>{event.type === "RUN_LOG" ? event.payload.message : `${event.payload.agent_id || data.run.agent_id} · ${event.payload.status || "lifecycle observed"}`}</p></div></li>)}</ol> : <p>No agent-published events recorded.</p>}</section>
        {data.live ? <p className="console-live">Live observation available · last beat {formatTime(data.live.last_beat)}</p> : <p className="console-live">No live observation available.</p>}
        {active ? <button type="button" className="console-stop" disabled={stopping} onClick={() => { setStopping(true); void postJson(`/api/runs/${encodeURIComponent(runId)}/stop`, {}).then(onClose).catch((reason: Error) => setError(reason.message)).finally(() => setStopping(false)); }}>{stopping ? "Stopping…" : "Stop active run"}</button> : null}
      </div> : null}
    </section>
  </aside>;
}
