import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { HiOutlineCommandLine } from "react-icons/hi2";
import { Link } from "react-router-dom";
import { buildActiveFleet, reconcileFleetSelections, type ActiveFleetGroup } from "../lib/activeFleet";
import { runTelemetryLabel } from "../lib/runTelemetry";
import type { AgentRun, RunExplain } from "../types";
import { FleetConsole } from "./FleetConsole";
import { RoleSigil } from "./RoleSigil";

function relativeTime(value: string, now: number) {
  const time = Date.parse(value);
  if (Number.isNaN(time)) return "unavailable";
  const seconds = Math.max(0, Math.floor((now - time) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return minutes < 60 ? `${minutes}m` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

function humanCase(value: string) {
  const clean = value.trim();
  if (!clean) return "Role not recorded";
  return clean.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

type Progress = { runId: string; state: "loading" | "ready" | "empty" | "error"; message: string };

function AgentFleetCard({ group, selectedId, index, onSelect, onOpenConsole }: { group: ActiveFleetGroup; selectedId: string; index: number; onSelect: (id: string) => void; onOpenConsole: (run: AgentRun, opener: HTMLButtonElement) => void }) {
  const [expanded, setExpanded] = useState(false);
  const [clock, setClock] = useState(() => Date.now());
  const selected = group.runs.find((run) => run.id === selectedId) || group.lead;
  const secondary = group.runs.filter((run) => run.id !== selected.id);
  const [progress, setProgress] = useState<Progress>({ runId: selected.id, state: "loading", message: "Loading agent-published progress…" });
  const disclosureId = `fleet-other-${index}`;

  useEffect(() => { const timer = window.setInterval(() => setClock(Date.now()), 10000); return () => window.clearInterval(timer); }, []);
  useEffect(() => {
    const controller = new AbortController();
    const requestedId = selected.id;
    setProgress({ runId: requestedId, state: "loading", message: "Loading agent-published progress…" });
    void fetch(`/api/runs/${encodeURIComponent(requestedId)}/explain`, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error("Published progress unavailable.");
      return response.json() as Promise<RunExplain>;
    }).then((body) => {
      if (body.run.id !== requestedId) return;
      const latest = [...body.events].reverse().find((event) => event.payload.message);
      setProgress(latest?.payload.message ? { runId: requestedId, state: "ready", message: latest.payload.message } : { runId: requestedId, state: "empty", message: selected.source ? "No provider event observed yet." : "No agent-published progress yet." });
    }).catch((error: Error) => { if (error.name !== "AbortError") setProgress({ runId: requestedId, state: "error", message: error.message || "Published progress unavailable." }); });
    return () => controller.abort();
  }, [selected.id, selected.last_beat_at]);

  const shownProgress = progress.runId === selected.id ? progress : { runId: selected.id, state: "loading" as const, message: "Loading agent-published progress…" };
  const leadRunning = group.lead.status === "running";
  return <article className={`active-fleet-card active-fleet-card--${group.lead.status}`} style={{ "--fleet-index": index } as CSSProperties}>
    <header><RoleSigil agentId={group.agentId} status={selected.status} running={leadRunning} large /><div><h3>{group.agentId}</h3><p>{humanCase(selected.role || group.lead.role)}</p></div></header>
    <div className="active-fleet-card__mission"><small>Current mission</small><strong>{selected.mission || "Mission not recorded"}</strong></div>
    <div className="active-fleet-card__meta"><span className={`run-status run-status--${selected.status}`}>{selected.status}</span><span>Phase · {selected.phase || "Not recorded"}</span>{selected.source ? <span>Observed · {selected.source}</span> : null}{runTelemetryLabel(selected) ? <span>{runTelemetryLabel(selected)}</span> : null}<span>Elapsed · {relativeTime(selected.started_at, clock)}</span><span>{selected.source ? "Last event" : "Last observation"} · {relativeTime(selected.last_beat_at || selected.started_at, clock)} ago</span></div>
    <div className={`active-fleet-progress active-fleet-progress--${shownProgress.state}`}><span aria-hidden="true" /><div><small>Latest published progress</small><p>{shownProgress.message}</p></div></div>
    <button type="button" className="fleet-card-console" aria-label={`Open Fleet Console for ${group.agentId}, mission ${selected.mission || selected.id}`} onClick={(event) => onOpenConsole(selected, event.currentTarget)}><HiOutlineCommandLine aria-hidden="true" /><span>Open console</span></button>
    {secondary.length ? <div className="active-fleet-card__others"><button type="button" aria-expanded={expanded} aria-controls={disclosureId} onClick={() => setExpanded((value) => !value)}>{secondary.length} other {secondary.length === 1 ? "mission" : "missions"}</button>{expanded ? <ul id={disclosureId}>{secondary.map((run) => <li key={run.id}><button type="button" className="fleet-mission-select" onClick={() => onSelect(run.id)}><span className={`run-status run-status--${run.status}`}>{run.status}</span><strong>{run.mission || "Mission not recorded"}</strong><small>Phase · {run.phase || "Not recorded"}</small><time>Last observed · {relativeTime(run.last_beat_at || run.started_at, clock)} ago</time></button><button type="button" className="fleet-row-console" aria-label={`Open Fleet Console for ${group.agentId}, mission ${run.mission || run.id}`} onClick={(event) => onOpenConsole(run, event.currentTarget)}><HiOutlineCommandLine aria-hidden="true" /></button></li>)}</ul> : null}</div> : null}
  </article>;
}

export function ActiveFleet({ runs }: { runs: AgentRun[] }) {
  const model = useMemo(() => buildActiveFleet(runs), [runs]);
  const [selections, setSelections] = useState<Record<string, string>>(() => reconcileFleetSelections(model.groups, {}));
  const [consoleState, setConsoleState] = useState<{ runId: string; opener: HTMLButtonElement } | null>(null);
  const [closing, setClosing] = useState(false);
  const modelRef = useRef(model);
  modelRef.current = model;
  useEffect(() => { setSelections((previous) => reconcileFleetSelections(modelRef.current.groups, previous)); }, [model]);

  if (!model.groups.length) return <section className="active-fleet-empty"><p className="eyebrow">Active fleet</p><strong>No active missions right now</strong><span>Attention and completed work remain available in Runs.</span></section>;
  return <section className="active-fleet" aria-labelledby="active-fleet-title"><header className="active-fleet__heading"><div><p className="eyebrow">Observed operations</p><h2 id="active-fleet-title">Active fleet</h2></div>{model.omittedAgents ? <Link to="/runs">+{model.omittedAgents} {model.omittedAgents === 1 ? "agent" : "agents"} in Runs</Link> : null}</header><div className="active-fleet__grid">{model.groups.map((group, index) => <AgentFleetCard key={group.key} group={group} selectedId={selections[group.key] || group.lead.id} index={index} onSelect={(id) => setSelections((current) => ({ ...current, [group.key]: id }))} onOpenConsole={(run, opener) => { setClosing(false); setConsoleState({ runId: run.id, opener }); }} />)}</div>
    {consoleState ? <FleetConsole presentation="modal" runId={consoleState.runId} closeRequested={closing} returnFocus={consoleState.opener} onClosed={() => { setConsoleState(null); setClosing(false); }} /> : null}
  </section>;
}
