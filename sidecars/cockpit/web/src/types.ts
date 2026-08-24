export type LiveAgent = {
  id: string;
  role: string;
  mission: string;
  phase: string;
  status: string;
  freshness: "fresh" | "stale" | "unknown";
  last_beat: string;
};

export type ServiceItem = {
  name: string;
  status: string;
  detail: string;
  port?: number | null;
  pid?: number | null;
  cwd?: string;
  owner?: string;
  notes?: string;
  protected?: boolean;
  environment?: string;
  role?: string;
  connects?: string;
  upstream?: string;
  upstream_env?: string;
  upstream_url?: string;
};

export type ControlTask = {
  id: string;
  title: string;
  lane: string;
  status: string;
  owner: string;
  next_action: string;
  pcr_path: string;
  created_at: string;
  updated_at: string;
};

export type AgentRun = {
  id: string;
  task_id: string | null;
  agent_id: string;
  role: string;
  mission: string;
  phase: string;
  status: string;
  report_path: string;
  started_at: string;
  last_beat_at: string;
  ended_at: string | null;
  telemetry_freshness?: "fresh" | "stale" | "unavailable";
  telemetry_age_seconds?: number | null;
  mission_id?: string;
  objective?: string;
  source?: "codex-app-server" | "mission-ledger" | string;
  provider_state?: string;
};

export type RunEvent = { id: number | string; type: string; payload: { message?: string; level?: string; status?: string; agent_id?: string; source?: string }; task_id: string | null; run_id: string; created_at: string };
export type ProviderTraceEvent = { id: number; source: string; event_type: string; observed_at: string; payload: unknown };
export type StructuredReport = { id: string; mission_id: string; kind: "worker" | "synthesized"; content: { summary: string; outcome: string; evidence: string[]; remaining: string }; provenance: Record<string, unknown>; receipt_id: string; created_at: string };
export type RunExplain = { ok: boolean; run: AgentRun; task: ControlTask | null; live: LiveAgent | null; events: RunEvent[]; provider_trace?: { items: ProviderTraceEvent[]; total: number; truncated: number; limit: number }; report: { path: string; available: boolean; status?: "available" | "missing"; items?: StructuredReport[]; synthesized?: StructuredReport | null }; source?: string; actions?: { interrupt?: { available: boolean; reason: string }; continue?: { available: boolean; reason: string } } };

export type DesktopHandoff = {
  mode: "new-desktop-task-fallback"; same_thread_attachment: "unproven"; seamless_takeover: false;
  project: { id: string; name: string; working_root: string; repository_root: string };
  identity: { mission_id: string; project_id: string; provider_thread_id: string | null; current_turn_id: string | null };
  status: string; report: { status: string; truth: string; receipt_id: string | null };
  continuation_prompt: string; desktop: { requested: boolean; opened: boolean; error: string };
};

export type MissionProjection = {
  id: string; schema_version: number; project_id: string; title: string; objective: string;
  state: string; state_revision: number; reconciliation_state: string;
  provider: string | null; provider_thread_id: string | null; current_turn_id: string | null;
  connection_state: string | null; last_observed_at: string | null; created_at: string;
  updated_at: string; terminal_at: string | null; source: string;
  worker_id?: string | null; effective_state?: string; truth_reason?: string | null;
};

export type MissionControlHealth = {
  enabled: boolean; shadow: boolean; commands: boolean;
  provider: { state: string; reason?: string; provider?: string };
  queue_depth: number; inflight: number; retries: number; orphan_count: number;
  reconciliation_count: number;
  default_path?: { safe: boolean; reason: string; routing_contract_version: number; report_contract_version: number };
};

export type NeedsYouRequest = {
  id: string; mission_id: string; provider_request_id: string; turn_id: string; item_id: string;
  kind: "question" | "approval"; state: "pending" | "queued" | "sent" | "resolved" | "expired" | "uncertain";
  expires_at?: string | null; created_at: string; updated_at: string;
  question?: { questions?: { id: string; header?: string; question: string; options?: { label: string; description?: string }[]; isOther?: boolean }[] };
  action?: { type?: string; target?: unknown }; consequence?: string; scope?: { mode?: string };
  decision?: string | null; grantor?: string | null; consumed_at?: string | null;
};

export type CockpitState = {
  generated_at: string;
  workroom: string;
  mission: string;
  next_task: string;
  mode: string;
  watching: number;
  occasion?: "deep" | "away" | "showcase" | "crisis";
  waiting?: ControlTask | null;
  tasks?: ControlTask[];
  runs?: AgentRun[];
  lanes: { now: string[]; awaiting: string[]; awaiting_count: number };
  branches: string[];
  services: string;
  service_board: { items: ServiceItem[]; note?: string };
  reports: { name: string; mtime: string | null }[];
  live: LiveAgent[];
  fleet?: string[];
  dispatch?: {
    action: string;
    run_id: string;
    task_id?: string;
    agent_id: string;
    mission?: string;
    hands?: string;
    at?: string;
  } | null;
  kit_health: {
    stale: boolean;
    status: string;
    beat_fresh_seconds: number;
  };
  gauntlet?: { on: boolean; reason: string };
  morning_open?: {
    on: boolean;
    hour: number;
    minute: number;
    note?: string;
    backend?: string;
    last_error?: string;
  };
  compatibility?: {
    mode: string;
    durable_authority?: string;
    tracker_mode?: string;
    pcr_root?: string;
  };
  missions?: MissionProjection[];
  needs_you?: NeedsYouRequest[];
  mission_control?: MissionControlHealth;
};
