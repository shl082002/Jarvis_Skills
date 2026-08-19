import type { RunExplain } from "../types";

export function recoveryControls(data: RunExplain, busy = false) {
  return {
    interruptDisabled: busy || !data.actions?.interrupt?.available,
    continueDisabled: busy || !data.actions?.continue?.available,
    reportLabel: data.report.synthesized ? "Jarvis synthesis available" : "Missing — no receipt observed",
  };
}
