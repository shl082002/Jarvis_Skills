import { useState } from "react";
import { postJson } from "../lib/api";
import { INK } from "../lib/ink";

const MODES = ["discuss", "plan", "build"] as const;

export function ModeSwitch({ current }: { current: string }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  return (
    <div className="flex flex-col items-end gap-1">
      <label className="sr-only" htmlFor="operating-mode">Operating mode</label>
      <select id="operating-mode" value={current} disabled={busy} onChange={(event) => {
        setBusy(true);
        setErr("");
        void postJson("/api/mode", { mode: event.target.value }).catch((e: Error) => setErr(e.message)).finally(() => setBusy(false));
      }} className={`mode-control border ${INK.line}`}>
        {MODES.map((mode) => <option key={mode} value={mode}>{mode}</option>)}
      </select>
      {err ? <p role="alert" className={`max-w-[40vw] text-[0.6rem] ${INK.wait}`}>{err}</p> : null}
    </div>
  );
}
