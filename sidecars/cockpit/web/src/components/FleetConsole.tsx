import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { postJson } from "../lib/api";
import { ACTIVE_RUN_STATUSES } from "../lib/runGrouping";
import type { RunExplain } from "../types";
import { RoleSigil } from "./RoleSigil";

function formatTime(value?: string | null) { if (!value) return "Not recorded"; const date = new Date(value); return Number.isNaN(date.getTime()) ? "Not recorded" : date.toLocaleString(); }
function duration(start?: string, end?: string | null) { const a = Date.parse(start || ""); const b = Date.parse(end || ""); if (Number.isNaN(a) || Number.isNaN(b)) return "In progress"; const seconds = Math.max(0, Math.round((b - a) / 1000)); if (seconds < 60) return `${seconds}s`; const minutes = Math.floor(seconds / 60); return minutes < 60 ? `${minutes}m ${seconds % 60}s` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`; }

function useDesktop() {
  const [desktop, setDesktop] = useState(() => typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches);
  useEffect(() => { const query = window.matchMedia("(min-width: 1024px)"); const update = () => setDesktop(query.matches); update(); query.addEventListener("change", update); return () => query.removeEventListener("change", update); }, []);
  return desktop;
}

export function FleetConsole({ runId, closeRequested, returnFocus, onClosed, presentation = "auto" }: { runId: string; closeRequested: boolean; returnFocus: HTMLButtonElement | null; onClosed: () => void; presentation?: "auto" | "modal" }) {
  const [data, setData] = useState<RunExplain | null>(null);
  const [error, setError] = useState("");
  const [stopping, setStopping] = useState(false);
  const [phase, setPhase] = useState<"enter" | "open" | "exit">("enter");
  const panelRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const desktop = useDesktop();
  const modal = presentation === "modal" || !desktop;
  const finishClose = useCallback(() => { if (phase === "exit") return; setPhase("exit"); window.setTimeout(onClosed, !modal || window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 320); }, [modal, onClosed, phase]);

  useEffect(() => { const frame = requestAnimationFrame(() => setPhase("open")); return () => cancelAnimationFrame(frame); }, []);
  useEffect(() => { if (closeRequested) finishClose(); }, [closeRequested, finishClose]);
  useEffect(() => {
    const controller = new AbortController(); setData(null); setError("");
    void fetch(`/api/runs/${encodeURIComponent(runId)}/explain`, { signal: controller.signal }).then(async (response) => { if (!response.ok) throw new Error(response.status === 404 ? "Run not found." : "Fleet Console could not load this run."); return response.json() as Promise<RunExplain>; }).then(setData).catch((reason: Error) => { if (reason.name !== "AbortError") setError(reason.message); });
    return () => controller.abort();
  }, [runId]);
  useEffect(() => {
    if (!modal) return;
    const previousOverflow = document.body.style.overflow; document.body.style.overflow = "hidden"; closeRef.current?.focus();
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); finishClose(); return; }
      if (event.key !== "Tab" || !panelRef.current) return;
      const focusable = [...panelRef.current.querySelectorAll<HTMLElement>('button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])')];
      if (!focusable.length) return;
      const first = focusable[0]; const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", keydown);
    return () => { document.body.style.overflow = previousOverflow; document.removeEventListener("keydown", keydown); returnFocus?.focus(); };
  }, [modal, finishClose, returnFocus]);
  const currentData = data?.run.id === runId ? data : null;
  const active = Boolean(currentData && ACTIVE_RUN_STATUSES.has(currentData.run.status));
  const timeline = useMemo(() => currentData?.events ?? [], [currentData]);
  const content = <section ref={panelRef} className="fleet-console__panel">
    <header><div className="fleet-console__identity">{currentData ? <RoleSigil agentId={currentData.run.agent_id} status={currentData.run.status} running={active} large /> : null}<div><p className="eyebrow">Fleet Console</p><h2 id="fleet-console-title">{currentData?.run.agent_id || "Run details"}</h2></div></div><button ref={closeRef} type="button" onClick={finishClose} aria-label="Close Fleet Console">Close</button></header>
    {!currentData && !error ? <p className="console-state" role="status">Loading observed run data…</p> : null}{error ? <p className="console-state console-state--error" role="alert">{error}</p> : null}
    {currentData ? <div className="fleet-console__content"><div className="console-status"><span className={`run-status run-status--${currentData.run.status}`}>{currentData.run.status}</span><strong>{currentData.run.mission || "Mission not recorded"}</strong>{currentData.run.source ? <small className="console-source">Observed · {currentData.run.source}</small> : null}</div><dl className="console-metadata"><div><dt>Role</dt><dd>{currentData.run.role || "Not recorded"}</dd></div><div><dt>Phase</dt><dd>{currentData.run.phase || "Not recorded"}</dd></div><div><dt>Task</dt><dd>{currentData.task ? `${currentData.task.id} · ${currentData.task.title}` : "No linked task"}</dd></div><div><dt>Duration</dt><dd>{duration(currentData.run.started_at, currentData.run.ended_at || currentData.run.last_beat_at)}</dd></div><div><dt>Started</dt><dd>{formatTime(currentData.run.started_at)}</dd></div><div><dt>Last observed</dt><dd>{formatTime(currentData.run.last_beat_at)}</dd></div><div><dt>Ended</dt><dd>{formatTime(currentData.run.ended_at)}</dd></div><div><dt>Published report</dt><dd>{currentData.report.available ? `Available · ${currentData.report.path}` : currentData.report.path ? `Not available · ${currentData.report.path}` : "Not published"}</dd></div></dl><section className="console-timeline" aria-labelledby="run-timeline"><h3 id="run-timeline">Observed timeline</h3>{timeline.length ? <ol>{timeline.map((event) => <li key={event.id}><time>{formatTime(event.created_at)}</time><div><strong>{event.type === "RUN_LOG" ? event.payload.level || "progress" : event.payload.status || event.type}</strong><p>{event.payload.message || `${event.payload.agent_id || currentData.run.agent_id} · ${event.payload.status || "lifecycle observed"}`}</p>{event.payload.source ? <small>Source · {event.payload.source}</small> : null}</div></li>)}</ol> : <p>{currentData.run.source ? "No provider event observed yet." : "No agent-published events recorded."}</p>}</section>{currentData.run.source ? <p className="console-live">Provider truth · {currentData.run.provider_state || currentData.run.status} · last event {formatTime(currentData.run.last_beat_at)}</p> : currentData.live ? <p className="console-live">Live observation available · last beat {formatTime(currentData.live.last_beat)}</p> : <p className="console-live">No live observation available.</p>}{active && !currentData.run.source ? <button type="button" className="console-stop" disabled={stopping} onClick={() => { setStopping(true); void postJson(`/api/runs/${encodeURIComponent(runId)}/stop`, {}).then(finishClose).catch((reason: Error) => setError(reason.message)).finally(() => setStopping(false)); }}>{stopping ? "Stopping…" : "Stop active run"}</button> : null}{active && currentData.run.source ? <p className="console-action-placeholder">Interrupt is unavailable until provider recovery controls are verified.</p> : null}</div> : null}
  </section>;
  if (!modal) return <aside className="fleet-console fleet-console--inline" role="complementary" aria-labelledby="fleet-console-title">{content}</aside>;
  return <aside className={`fleet-console fleet-console--modal fleet-console--${phase}`} role="dialog" aria-modal="true" aria-labelledby="fleet-console-title"><button type="button" className="fleet-console__backdrop" onClick={finishClose} aria-label="Close Fleet Console" />{content}</aside>;
}
