import { useState } from "react";
import { Mark } from "./Mark";
import { INK } from "../lib/ink";
import type { ControlTask } from "../types";

export function WaitHero({ task }: { task: ControlTask }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const act = (path: string) => {
    setBusy(true);
    setErr("");
    void fetch(path, { method: "POST" })
      .then((res) => {
        window.dispatchEvent(new Event("jarvis-refresh"));
        if (!res.ok) {
          return res.text().then((text) => {
            throw new Error(text.slice(0, 240) || res.statusText);
          });
        }
      })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  return (
    <section className="attention-card">
      <p className={`mb-[0.8vh] flex items-center gap-[0.5vw] text-[0.65rem] uppercase tracking-[0.16em] ${INK.wait}`}>
        <Mark kind="wait" />
        Needs your decision
      </p>
      <h2 className="text-[1.15rem] font-semibold">
        {task.title}
      </h2>
      <p className={`mt-[0.8vh] text-[0.9rem] ${INK.mute}`}>{task.next_action || "Choose how Jarvis should continue."}</p>
      {err ? <p role="alert" className={`mt-[1vh] text-[0.65rem] ${INK.wait}`}>{err}</p> : null}
      <div className="mt-[1.6vh] flex flex-wrap gap-[0.6vw]">
        <button
          type="button"
          disabled={busy}
          onClick={() => act(`/api/tasks/${task.id}/resume`)}
          className="primary-action"
        >
          {busy ? "Continuing…" : "Continue"}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => act(`/api/tasks/${task.id}/not-now`)}
          className={`rounded-[0.4rem] border ${INK.line} px-[1vw] py-[1vh] text-[0.65rem] uppercase tracking-wider ${INK.mute}`}
        >
          Not now
        </button>
      </div>
    </section>
  );
}
