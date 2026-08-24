import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { postJson } from "../lib/api";
import { ACTIVE_RUN_STATUSES } from "../lib/runGrouping";
import { recoveryControls } from "../lib/recoveryView";
import { desktopFallbackNotice, isHonestDesktopFallback } from "../lib/desktopFallback";
import { runTelemetryLabel } from "../lib/runTelemetry";
import type { DesktopHandoff, RunExplain } from "../types";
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
  const [missionAction, setMissionAction] = useState<"" | "interrupt" | "continue">("");
  const [continuationOpen, setContinuationOpen] = useState(false);
  const [continuation, setContinuation] = useState("");
  const [desktopAction, setDesktopAction] = useState(false);
  const [handoff, setHandoff] = useState<DesktopHandoff | null>(null);
  const [traceOpen, setTraceOpen] = useState(false);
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
  const telemetryLabel = currentData ? runTelemetryLabel(currentData.run) : null;
  const active = Boolean(currentData && ACTIVE_RUN_STATUSES.has(currentData.run.status));
  const timeline = useMemo(() => currentData?.events ?? [], [currentData]);
  const missionId = currentData?.run.mission_id;
  const controls = currentData ? recoveryControls(currentData, Boolean(missionAction)) : null;
  const missionAct = (action: "interrupt" | "continue") => {
    if (!missionId) return;
    setMissionAction(action); setError("");
    const body = action === "interrupt"
      ? { idempotency_key: `interrupt-${missionId}-${Date.now().toString(36)}` }
      : { objective: continuation.trim(), idempotency_key: `continue-${missionId}-${Date.now().toString(36)}` };
    void postJson(`/api/missions/${encodeURIComponent(missionId)}/${action}`, body)
      .then(() => { setContinuationOpen(false); setContinuation(""); window.dispatchEvent(new Event("jarvis-refresh")); })
      .catch((reason: Error) => setError(reason.message)).finally(() => setMissionAction(""));
  };
  const prepareDesktop = () => {
    if (!missionId) return;
    setDesktopAction(true); setError(""); setHandoff(null);
    void postJson(`/api/missions/${encodeURIComponent(missionId)}/desktop-fallback`, { continuation, open_desktop: true })
      .then((result: { handoff: DesktopHandoff }) => {
        if (!isHonestDesktopFallback(result.handoff)) throw new Error("Desktop fallback returned an unsafe continuity claim.");
        setHandoff(result.handoff);
        void navigator.clipboard?.writeText(result.handoff.continuation_prompt).catch(() => undefined);
      }).catch((reason: Error) => setError(reason.message)).finally(() => setDesktopAction(false));
  };
  const content = <section ref={panelRef} className="fleet-console__panel">
    <header><div className="fleet-console__identity">{currentData ? <RoleSigil agentId={currentData.run.agent_id} status={currentData.run.status} running={active} large /> : null}<div><p className="eyebrow">Fleet Console · {currentData?.run.agent_id || "Jarvis"}</p><h2 id="fleet-console-title">{currentData?.run.mission || "Run details"}</h2></div></div><button ref={closeRef} type="button" onClick={finishClose} aria-label="Close Fleet Console">Close</button></header>
    {!currentData && !error ? <p className="console-state" role="status">Loading observed run data…</p> : null}{error ? <p className="console-state console-state--error" role="alert">{error}</p> : null}{telemetryLabel ? <p className="console-live">{telemetryLabel} · last observed {formatTime(currentData?.run.last_beat_at)}</p> : null}
    {currentData ? <div className="fleet-console__content"><div className="console-status"><span className={`run-status run-status--${currentData.run.status}`}>{currentData.run.status}</span><strong>{currentData.run.mission || "Mission not recorded"}</strong>{currentData.run.source ? <small className="console-source">Observed · {currentData.run.source}</small> : null}</div><dl className="console-metadata"><div><dt>Role</dt><dd>{currentData.run.role || "Not recorded"}</dd></div><div><dt>Phase</dt><dd>{currentData.run.phase || "Not recorded"}</dd></div><div><dt>Task</dt><dd>{currentData.task ? `${currentData.task.id} · ${currentData.task.title}` : "No linked task"}</dd></div><div><dt>Duration</dt><dd>{duration(currentData.run.started_at, currentData.run.ended_at || currentData.run.last_beat_at)}</dd></div><div><dt>Started</dt><dd>{formatTime(currentData.run.started_at)}</dd></div><div><dt>Last observed</dt><dd>{formatTime(currentData.run.last_beat_at)}</dd></div><div><dt>Ended</dt><dd>{formatTime(currentData.run.ended_at)}</dd></div><div><dt>Report truth</dt><dd>{currentData.report.status === "available" ? "Structured receipt available" : currentData.report.path ? `Legacy path · ${currentData.report.path}` : controls?.reportLabel}</dd></div></dl><section className="console-timeline" aria-labelledby="run-timeline"><h3 id="run-timeline">Mission timeline</h3>{timeline.length ? <ol>{timeline.map((event) => <li key={event.id}><time>{formatTime(event.created_at)}</time><div><strong>{event.type === "RUN_LOG" ? event.payload.level || "progress" : event.payload.status || event.type}</strong><p>{event.payload.message || `${event.payload.agent_id || currentData.run.agent_id} · ${event.payload.status || "lifecycle observed"}`}</p>{event.payload.source ? <small>Source · {event.payload.source}</small> : null}</div></li>)}</ol> : <p>{currentData.run.source ? "No meaningful provider milestone observed yet." : "No agent-published events recorded."}</p>}</section>{currentData.run.source && currentData.provider_trace ? <section className="provider-trace"><button type="button" onClick={() => setTraceOpen((open) => !open)} aria-expanded={traceOpen}><span>Provider trace</span><small>{currentData.provider_trace.total} raw events{currentData.provider_trace.truncated ? ` · newest ${currentData.provider_trace.limit} shown` : ""}</small><b>{traceOpen ? "Hide" : "Show"}</b></button>{traceOpen ? <div className="provider-trace__body">{currentData.run.objective ? <details><summary>Exact mission objective</summary><pre>{currentData.run.objective}</pre></details> : null}<ol>{currentData.provider_trace.items.map((event) => <li key={event.id}><div><strong>{event.event_type}</strong><time>{formatTime(event.observed_at)}</time></div><pre>{JSON.stringify(event.payload, null, 2)}</pre></li>)}</ol></div> : null}</section> : null}{currentData.report.synthesized ? <section className="console-report"><p className="eyebrow">Jarvis synthesis · receipt {currentData.report.synthesized.receipt_id}</p><h3>{currentData.report.synthesized.content.summary}</h3><p>{currentData.report.synthesized.content.outcome}</p><small>Remaining · {currentData.report.synthesized.content.remaining}</small></section> : currentData.run.source ? <p className="console-report console-report--missing">No structured report receipt has been observed.</p> : null}{currentData.run.source ? <p className="console-live">Provider truth · {currentData.run.provider_state || currentData.run.status} · last event {formatTime(currentData.run.last_beat_at)}</p> : currentData.live ? <p className="console-live">Live observation available · last beat {formatTime(currentData.live.last_beat)}</p> : <p className="console-live">No live observation available.</p>}{active && !currentData.run.source ? <button type="button" className="console-stop" disabled={stopping} onClick={() => { setStopping(true); void postJson(`/api/runs/${encodeURIComponent(runId)}/stop`, {}).then(finishClose).catch((reason: Error) => setError(reason.message)).finally(() => setStopping(false)); }}>{stopping ? "Stopping…" : "Stop active run"}</button> : null}{currentData.run.source ? <section className="console-controls"><div><button type="button" className="console-stop" disabled={controls?.interruptDisabled} onClick={() => missionAct("interrupt")}>{missionAction === "interrupt" ? "Interrupting…" : "Interrupt"}</button><button type="button" className="console-continue" disabled={controls?.continueDisabled} onClick={() => setContinuationOpen(true)}>Continue</button></div>{continuationOpen ? <div className="console-continuation"><label htmlFor="continuation-objective">Continuation instruction</label><textarea id="continuation-objective" value={continuation} onChange={(event) => setContinuation(event.target.value)} placeholder="Tell Jarvis what should happen next…" /><button type="button" disabled={!continuation.trim() || Boolean(missionAction)} onClick={() => missionAct("continue")}>{missionAction === "continue" ? "Restoring thread…" : "Resume same mission"}</button></div> : null}{!currentData.actions?.interrupt?.available && !currentData.actions?.continue?.available ? <p>{currentData.actions?.interrupt?.reason || currentData.actions?.continue?.reason}</p> : null}<div className="console-desktop-fallback"><p className="eyebrow">Codex Desktop fallback</p><strong>New task, exact project and mission evidence</strong><p>Same-thread attachment is unproven. This does not claim seamless takeover.</p><button type="button" className="console-continue" disabled={desktopAction} onClick={prepareDesktop}>{desktopAction ? "Preparing…" : "Open in Codex Desktop"}</button>{handoff ? <div className="console-handoff" role="status"><p>{desktopFallbackNotice(handoff)}</p><dl><div><dt>Project/worktree</dt><dd>{handoff.project.working_root}</dd></div><div><dt>Mission</dt><dd>{handoff.identity.mission_id}</dd></div><div><dt>Status</dt><dd>{handoff.status}</dd></div><div><dt>Report</dt><dd>{handoff.report.truth}</dd></div></dl><label htmlFor="desktop-continuation-prompt">Continuation prompt</label><textarea id="desktop-continuation-prompt" readOnly value={handoff.continuation_prompt} /></div> : null}</div></section> : null}</div> : null}
  </section>;
  if (!modal) return <aside className="fleet-console fleet-console--inline" role="complementary" aria-labelledby="fleet-console-title">{content}</aside>;
  return <aside className={`fleet-console fleet-console--modal fleet-console--${phase}`} role="dialog" aria-modal="true" aria-labelledby="fleet-console-title"><button type="button" className="fleet-console__backdrop" onClick={finishClose} aria-label="Close Fleet Console" />{content}</aside>;
}
