import type { AgentRun } from "../types";

export const ACTIVE_RUN_STATUSES = new Set(["queued", "running", "idle", "waiting_for_user"]);
export const ATTENTION_RUN_STATUSES = new Set(["failed", "unknown"]);

export function runTimestamp(run: AgentRun): string {
  return run.ended_at || run.last_beat_at || run.started_at;
}

function stamp(run: AgentRun): number {
  const value = Date.parse(runTimestamp(run));
  return Number.isNaN(value) ? 0 : value;
}

export function orderRuns(runs: AgentRun[]): AgentRun[] {
  const rank = (run: AgentRun) => ACTIVE_RUN_STATUSES.has(run.status) ? 0 : ATTENTION_RUN_STATUSES.has(run.status) ? 1 : 2;
  return [...runs].sort((a, b) => rank(a) - rank(b) || stamp(b) - stamp(a));
}

export type HistoryCluster = { key: string; date: string; agentId: string; runs: AgentRun[]; statuses: Record<string, number> };

export function localDateKey(run: AgentRun, locale = "en-CA"): string {
  const date = new Date(runTimestamp(run));
  return Number.isNaN(date.getTime()) ? "Date unknown" : new Intl.DateTimeFormat(locale, { year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}

export function groupHistoricalRuns(runs: AgentRun[], locale = "en-CA"): HistoryCluster[] {
  const groups = new Map<string, HistoryCluster>();
  for (const run of runs.filter((item) => !ACTIVE_RUN_STATUSES.has(item.status))) {
    const date = localDateKey(run, locale);
    const key = `${date}:${run.agent_id}`;
    const group = groups.get(key) ?? { key, date, agentId: run.agent_id, runs: [], statuses: {} };
    group.runs.push(run);
    group.statuses[run.status] = (group.statuses[run.status] ?? 0) + 1;
    groups.set(key, group);
  }
  return [...groups.values()].map((group) => ({ ...group, runs: [...group.runs].sort((a, b) => stamp(b) - stamp(a)) })).sort((a, b) => stamp(b.runs[0]) - stamp(a.runs[0]));
}
