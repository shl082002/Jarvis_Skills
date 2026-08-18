import type { AgentRun } from "../types";

export const ACTIVE_RUN_STATUSES = new Set(["queued", "running", "idle", "waiting_for_user"]);
export const ATTENTION_RUN_STATUSES = new Set(["failed", "unknown"]);
export type RecentFilter = "24h" | "7d" | "30d" | "all" | "custom";
export type RunFilters = { recent: RecentFilter; status: string; agent: string; search: string; startDate: string; endDate: string };
export const DEFAULT_RUN_FILTERS: RunFilters = { recent: "24h", status: "", agent: "", search: "", startDate: "", endDate: "" };

export function runTimestamp(run: AgentRun): string {
  return run.ended_at || run.last_beat_at || run.started_at;
}

function stamp(run: AgentRun): number {
  const value = Date.parse(runTimestamp(run));
  return Number.isNaN(value) ? 0 : value;
}

function localBoundary(value: string, end = false): number | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  const [, year, month, day] = match;
  const date = new Date(Number(year), Number(month) - 1, Number(day), end ? 23 : 0, end ? 59 : 0, end ? 59 : 0, end ? 999 : 0);
  return date.getFullYear() === Number(year) && date.getMonth() === Number(month) - 1 && date.getDate() === Number(day) ? date.getTime() : null;
}

export function filterRuns(runs: AgentRun[], filters: RunFilters, now = new Date()): { runs: AgentRun[]; error: string } {
  let earliest = Number.NEGATIVE_INFINITY;
  let latest = Number.POSITIVE_INFINITY;
  if (filters.recent === "custom") {
    const start = filters.startDate ? localBoundary(filters.startDate) : null;
    const end = filters.endDate ? localBoundary(filters.endDate, true) : null;
    if ((filters.startDate && start == null) || (filters.endDate && end == null)) return { runs: [], error: "Enter valid start and end dates." };
    if (start != null) earliest = start;
    if (end != null) latest = end;
    if (earliest > latest) return { runs: [], error: "Start date must be on or before end date." };
  } else if (filters.recent !== "all") {
    const hours = filters.recent === "24h" ? 24 : filters.recent === "7d" ? 168 : 720;
    earliest = now.getTime() - hours * 60 * 60 * 1000;
  }
  const query = filters.search.trim().toLowerCase();
  return { runs: runs.filter((run) => {
    const time = stamp(run);
    const searchable = [run.agent_id, run.role, run.mission, run.phase, run.task_id, run.id, run.status].filter(Boolean).join(" ").toLowerCase();
    return time >= earliest && time <= latest && (!filters.status || run.status === filters.status) && (!filters.agent || run.agent_id === filters.agent) && (!query || searchable.includes(query));
  }), error: "" };
}

export function defaultHistoryWindow(runs: AgentRun[], filters: RunFilters, expanded: boolean, limit = 8): { runs: AgentRun[]; remaining: number } {
  const isDefault = filters.recent === DEFAULT_RUN_FILTERS.recent && !filters.status && !filters.agent && !filters.search.trim() && !filters.startDate && !filters.endDate;
  if (!isDefault || expanded) return { runs: [...runs], remaining: 0 };
  return { runs: runs.slice(0, limit), remaining: Math.max(0, runs.length - limit) };
}

export type DateRunGroup = { key: string; label: string; runs: AgentRun[] };

export function groupRunsByLocalDate(runs: AgentRun[], now = new Date(), locale?: string): DateRunGroup[] {
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startYesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1).getTime();
  const groups = new Map<string, DateRunGroup>();
  for (const run of runs) {
    const time = stamp(run);
    const date = time ? new Date(time) : null;
    const key = date ? `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}` : "unavailable";
    const day = date ? new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime() : 0;
    const label = !date ? "Date unavailable" : day === startToday ? "Today" : day === startYesterday ? "Yesterday" : new Intl.DateTimeFormat(locale, { weekday: "long", month: "long", day: "numeric", year: "numeric" }).format(date);
    const group = groups.get(key) ?? { key, label, runs: [] };
    group.runs.push(run); groups.set(key, group);
  }
  return [...groups.values()].map((group) => ({ ...group, runs: [...group.runs].sort((a, b) => stamp(b) - stamp(a)) })).sort((a, b) => {
    if (a.key === "unavailable") return 1;
    if (b.key === "unavailable") return -1;
    return stamp(b.runs[0]) - stamp(a.runs[0]);
  });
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
