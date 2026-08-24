import type { AgentRun } from "../types";

export function runTelemetryLabel(run: AgentRun): string | null {
  if (run.source || !run.telemetry_freshness || run.telemetry_freshness === "fresh") return null;
  if (run.telemetry_freshness === "unavailable") return "Observation unavailable · lifecycle preserved";
  if (run.status === "waiting_for_user") return "Waiting for you · observation quiet";
  if (run.status === "running") return "Thinking · observation quiet";
  return "Observation quiet";
}
