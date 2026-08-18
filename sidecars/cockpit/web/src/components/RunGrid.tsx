import { useState } from "react";
import { HiOutlineBolt, HiOutlineCheckCircle, HiOutlineXCircle } from "react-icons/hi2";
import { postJson } from "../lib/api";
import type { AgentRun } from "../types";

function statusIcon(status: string) {
  if (status === "failed" || status === "stopped") return HiOutlineXCircle;
  if (status === "done") return HiOutlineCheckCircle;
  return HiOutlineBolt;
}

function timeLabel(run: AgentRun) {
  const value = run.ended_at || run.last_beat_at || run.started_at;
  if (!value) return "Time unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Time unknown";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(date);
}

export function RunGrid({ runs, onExplain, variant = "active" }: { runs: AgentRun[]; onExplain: (id: string) => void; variant?: "active" | "attention" | "history" }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState("");
  return <div>
    {err ? <p className="run-error">{err}</p> : null}
    <div className={`run-list run-list--${variant}`}>
      {runs.map((run) => {
        const live = run.status === "queued" || run.status === "running";
        const Glyph = statusIcon(run.status);
        return <article key={run.id} className={`run-card run-card--${run.status}`}>
          <div className="run-card__signal"><Glyph /></div>
          <div className="run-card__body">
            <div className="run-card__identity"><h3>{run.agent_id}</h3><span>{run.role || run.phase}</span></div>
            <p className="run-card__mission">{run.mission || "Mission not recorded"}</p>
            <div className="run-card__meta"><span className={`run-status run-status--${run.status}`}>{run.status}</span><span>{run.phase}</span>{run.task_id ? <span>{run.task_id}</span> : null}<time>{timeLabel(run)}</time></div>
          </div>
          <div className="run-card__actions">
            <button type="button" onClick={() => onExplain(run.id)}>Explain</button>
            {live ? <button type="button" className="run-card__stop" disabled={busy === run.id} onClick={() => { setBusy(run.id); setErr(""); void postJson(`/api/runs/${run.id}/stop`, {}).catch((e: Error) => setErr(e.message)).finally(() => setBusy(null)); }}>{busy === run.id ? "Stopping…" : "Stop"}</button> : null}
          </div>
        </article>;
      })}
    </div>
  </div>;
}
