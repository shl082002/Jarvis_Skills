import { useEffect, useRef, useState } from "react";
import { HiOutlineCommandLine } from "react-icons/hi2";
import type { AgentRun, RunExplain } from "../types";
import { CommandRouteMap } from "./CommandRouteMap";
import { FleetConsole } from "./FleetConsole";
import { RoleSigil } from "./RoleSigil";

function since(value: string, now: number) {
  const time = Date.parse(value);
  if (Number.isNaN(time)) return "time unavailable";
  const seconds = Math.max(0, Math.floor((now - time) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return minutes < 60 ? `${minutes}m` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

export function ActiveWorkHero({ run }: { run: AgentRun }) {
  const [clock, setClock] = useState(() => Date.now());
  const [progress, setProgress] = useState<{ state: "loading" | "ready" | "empty" | "error"; message: string }>({ state: "loading", message: "Loading agent-published progress…" });
  const [consoleOpen, setConsoleOpen] = useState(false);
  const [closing, setClosing] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  useEffect(() => { const timer = window.setInterval(() => setClock(Date.now()), 10000); return () => window.clearInterval(timer); }, []);
  useEffect(() => {
    const controller = new AbortController(); setProgress({ state: "loading", message: "Loading agent-published progress…" });
    void fetch(`/api/runs/${encodeURIComponent(run.id)}/explain`, { signal: controller.signal }).then(async (response) => { if (!response.ok) throw new Error("Progress unavailable."); return response.json() as Promise<RunExplain>; }).then((body) => {
      const latest = [...body.events].reverse().find((event) => event.type === "RUN_LOG");
      setProgress(latest?.payload.message ? { state: "ready", message: latest.payload.message } : { state: "empty", message: "No agent-published progress yet." });
    }).catch((error: Error) => { if (error.name !== "AbortError") setProgress({ state: "error", message: error.message || "Progress unavailable." }); });
    return () => controller.abort();
  }, [run.id, run.last_beat_at]);
  const running = run.status === "running";
  return <section className={`active-work-hero active-work-hero--${run.status}`} aria-labelledby="active-work-title">
    <div className="active-work-hero__main"><div className="active-work-hero__identity"><RoleSigil agentId={run.agent_id} running={running} large /><div><p className="eyebrow">Primary active work</p><h2 id="active-work-title">{run.agent_id}</h2><span>{run.role || "Role not recorded"}</span></div></div><p className="active-work-hero__mission">{run.mission || "Mission not recorded"}</p><div className="active-work-hero__meta"><span className={`run-status run-status--${run.status}`}>{run.status}</span><span>{run.phase || "Phase unavailable"}</span><span>Elapsed {since(run.started_at, clock)}</span><span>Heartbeat {since(run.last_beat_at || run.started_at, clock)} ago</span></div><div className={`active-progress active-progress--${progress.state}`}><span aria-hidden="true" /> <div><small>Latest published progress</small><p>{progress.message}</p></div></div></div>
    <div className="active-work-hero__route"><CommandRouteMap run={run} /></div>
    <button ref={opener} type="button" className="terminal-expand" aria-label={`Open Fleet Console for ${run.agent_id}`} onClick={() => { setClosing(false); setConsoleOpen(true); }}><HiOutlineCommandLine aria-hidden="true"/><span>Open console</span></button>
    {consoleOpen ? <FleetConsole presentation="modal" runId={run.id} closeRequested={closing} returnFocus={opener.current} onClosed={() => { setConsoleOpen(false); setClosing(false); }} /> : null}
  </section>;
}
