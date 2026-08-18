import type { AgentRun } from "../types";

export const ACTIVE_FLEET_STATUSES = new Set(["failed", "unknown", "waiting_for_user", "running", "queued", "idle"]);
const STATUS_RANK: Record<string, number> = { failed: 0, unknown: 1, waiting_for_user: 2, running: 3, queued: 4, idle: 5 };
export const UNASSIGNED_AGENT_KEY = "__unassigned__";

export type ActiveFleetGroup = { key: string; agentId: string; runs: AgentRun[]; lead: AgentRun };
export type ActiveFleetModel = { groups: ActiveFleetGroup[]; omittedAgents: number };

function observedAt(run: AgentRun) {
  const parsed = Date.parse(run.last_beat_at || run.started_at);
  return Number.isNaN(parsed) ? 0 : parsed;
}

export function compareActiveRuns(a: AgentRun, b: AgentRun) {
  return STATUS_RANK[a.status] - STATUS_RANK[b.status] || observedAt(b) - observedAt(a) || a.id.localeCompare(b.id);
}

export function activeAgentKey(agentId: string) {
  return agentId.trim().toLowerCase() || UNASSIGNED_AGENT_KEY;
}

export function buildActiveFleet(runs: readonly AgentRun[], limit = 3): ActiveFleetModel {
  const buckets = new Map<string, AgentRun[]>();
  for (const run of runs) {
    if (!ACTIVE_FLEET_STATUSES.has(run.status)) continue;
    const key = activeAgentKey(run.agent_id);
    const bucket = buckets.get(key) || [];
    bucket.push(run);
    buckets.set(key, bucket);
  }
  const all = [...buckets.entries()].map(([key, bucket]) => {
    const ordered = [...bucket].sort(compareActiveRuns);
    return { key, agentId: key === UNASSIGNED_AGENT_KEY ? "Unassigned" : bucket[0].agent_id.trim(), runs: ordered, lead: ordered[0] };
  }).sort((a, b) => compareActiveRuns(a.lead, b.lead) || a.key.localeCompare(b.key));
  const safeLimit = Math.max(0, limit);
  return { groups: all.slice(0, safeLimit), omittedAgents: Math.max(0, all.length - safeLimit) };
}

export function reconcileFleetSelections(groups: readonly ActiveFleetGroup[], previous: Readonly<Record<string, string>>) {
  const next: Record<string, string> = {};
  for (const group of groups) next[group.key] = group.runs.some((run) => run.id === previous[group.key]) ? previous[group.key] : group.lead.id;
  return next;
}
