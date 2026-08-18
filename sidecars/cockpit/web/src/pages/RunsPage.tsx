import { useEffect, useMemo, useState } from "react";
import { HiOutlineArrowUp, HiOutlineCheckCircle, HiOutlineExclamationTriangle } from "react-icons/hi2";
import { FleetConsole } from "../components/FleetConsole";
import { FleetConsoleEmpty } from "../components/FleetConsoleEmpty";
import { RunGrid } from "../components/RunGrid";
import { ACTIVE_RUN_STATUSES, ATTENTION_RUN_STATUSES, DEFAULT_RUN_FILTERS, defaultHistoryWindow, filterRuns, groupRunsByLocalDate, orderRuns, type RecentFilter, type RunFilters } from "../lib/runGrouping";
import type { CockpitState } from "../types";

export function RunsPage({ state }: { state: CockpitState }) {
  const allRuns = state.runs ?? [];
  const [filters, setFilters] = useState<RunFilters>(DEFAULT_RUN_FILTERS);
  const [historyExpanded, setHistoryExpanded] = useState(false);
  const [selection, setSelection] = useState<{ id: string; opener: HTMLButtonElement | null } | null>(null);
  const [closeRequested, setCloseRequested] = useState(false);
  const [showBackToTop, setShowBackToTop] = useState(false);
  const filtered = useMemo(() => filterRuns(allRuns, filters), [allRuns, filters]);
  const runs = orderRuns(filtered.runs);
  const active = runs.filter((run) => ACTIVE_RUN_STATUSES.has(run.status));
  const attention = runs.filter((run) => ATTENTION_RUN_STATUSES.has(run.status));
  const history = runs.filter((run) => !ACTIVE_RUN_STATUSES.has(run.status) && !ATTENTION_RUN_STATUSES.has(run.status));
  const historyWindow = defaultHistoryWindow(history, filters, historyExpanded);
  const historyDates = groupRunsByLocalDate(historyWindow.runs);
  const visibleRuns = [...active, ...attention, ...historyWindow.runs];
  const agents = [...new Set(allRuns.map((run) => run.agent_id))].sort();
  const statuses = [...new Set(allRuns.map((run) => run.status))].sort();
  const totalAttention = allRuns.filter((run) => ATTENTION_RUN_STATUSES.has(run.status)).length;
  const hiddenAttention = Math.max(0, totalAttention - attention.length);
  useEffect(() => { if (selection && !visibleRuns.some((run) => run.id === selection.id)) setCloseRequested(true); }, [visibleRuns, selection]);
  useEffect(() => {
    const scroller = document.querySelector<HTMLElement>(".mission-scroll");
    if (!scroller) return;
    const update = () => setShowBackToTop(scroller.scrollTop > 360);
    update(); scroller.addEventListener("scroll", update, { passive: true });
    return () => scroller.removeEventListener("scroll", update);
  }, []);
  const openRun = (id: string, opener: HTMLButtonElement) => { setCloseRequested(false); setSelection({ id, opener }); };
  const clear = () => { setFilters(DEFAULT_RUN_FILTERS); setHistoryExpanded(false); };
  const updateFilters = (next: RunFilters) => { setFilters(next); setHistoryExpanded(false); };

  return <div className="runs-page mx-auto max-w-[80rem] pb-10">
    <header className="runs-heading"><h1>Runs</h1><div className="runs-summary" aria-label="Run summary"><span className={active.some((run) => run.status === "running") ? "runs-summary__active" : ""}><strong>{active.filter((run) => run.status === "running").length}</strong> running</span><span><strong>{active.filter((run) => run.status === "queued").length}</strong> queued</span>{totalAttention ? <span className="runs-summary__warn"><strong>{totalAttention}</strong> attention</span> : null}</div></header>
    <section className="runs-filters" aria-label="Filter runs">
      <div className="runs-filter-row"><label><span>Recent</span><select value={filters.recent} onChange={(event) => updateFilters({ ...filters, recent: event.target.value as RecentFilter })}><option value="24h">24 hours</option><option value="7d">7 days</option><option value="30d">30 days</option><option value="all">All</option><option value="custom">Custom</option></select></label><label><span>Status</span><select value={filters.status} onChange={(event) => updateFilters({ ...filters, status: event.target.value })}><option value="">All statuses</option>{statuses.map((status) => <option key={status}>{status}</option>)}</select></label><label><span>Agent</span><select value={filters.agent} onChange={(event) => updateFilters({ ...filters, agent: event.target.value })}><option value="">All agents</option>{agents.map((agent) => <option key={agent}>{agent}</option>)}</select></label><label className="runs-filter-search"><span>Search</span><input type="search" value={filters.search} placeholder="Mission, task, run…" onChange={(event) => updateFilters({ ...filters, search: event.target.value })} /></label></div>
      {filters.recent === "custom" ? <div className="runs-custom-dates"><label><span>Start date</span><input type="date" value={filters.startDate} onChange={(event) => updateFilters({ ...filters, startDate: event.target.value })} /></label><label><span>End date</span><input type="date" value={filters.endDate} onChange={(event) => updateFilters({ ...filters, endDate: event.target.value })} /></label></div> : null}
      <div className="runs-filter-result"><span>{filtered.error ? "No results" : `${visibleRuns.length} visible · ${runs.length} matched · ${allRuns.length} total`}</span><button type="button" onClick={clear}>Clear filters</button></div>{filtered.error ? <p className="runs-filter-error" role="alert">{filtered.error}</p> : null}{hiddenAttention ? <p className="runs-hidden-attention"><HiOutlineExclamationTriangle /> {hiddenAttention} attention {hiddenAttention === 1 ? "run is" : "runs are"} hidden by filters.</p> : null}
    </section>
    <div className={`runs-workspace ${selection ? "runs-workspace--selected" : ""}`}>
      <div className="runs-navigator" aria-label="Run navigator">
        {active.length ? <section className="runs-current" aria-labelledby="current-runs"><div className="runs-section-title"><div><p className="eyebrow">Now</p><h2 id="current-runs">Current missions</h2></div><span>{active.length}</span></div><RunGrid runs={active} onOpen={openRun} selectedId={selection?.id} /></section> : null}
        {attention.length ? <section className="runs-attention" aria-labelledby="attention-runs"><div className="runs-section-title"><div><p className="eyebrow">Attention</p><h2 id="attention-runs"><HiOutlineExclamationTriangle /> Needs review</h2></div><span>{attention.length}</span></div><RunGrid runs={attention} onOpen={openRun} selectedId={selection?.id} variant="attention" /></section> : null}
        {!runs.length && !filtered.error ? <div className="runs-clear"><span><HiOutlineCheckCircle /></span><div><strong>No matching runs</strong><p>Adjust or clear the current filters.</p></div></div> : null}
        {historyDates.map((group) => <section key={group.key} className="history-date"><h3>{group.label}</h3><RunGrid runs={group.runs} onOpen={openRun} selectedId={selection?.id} variant="history" /></section>)}
        {historyWindow.remaining ? <button type="button" className="runs-history-reveal" onClick={() => setHistoryExpanded(true)}>Show remaining {historyWindow.remaining}</button> : historyExpanded && history.length > 8 ? <button type="button" className="runs-history-reveal" onClick={() => setHistoryExpanded(false)}>Show less</button> : null}
      </div>
      {selection ? <FleetConsole runId={selection.id} closeRequested={closeRequested} returnFocus={selection.opener} onClosed={() => { setSelection(null); setCloseRequested(false); }} /> : <FleetConsoleEmpty />}
    </div>
    <button type="button" className={`runs-back-to-top ${showBackToTop ? "runs-back-to-top--visible" : ""}`} aria-label="Back to top" tabIndex={showBackToTop ? 0 : -1} onClick={() => { const scroller = document.querySelector<HTMLElement>(".mission-scroll"); scroller?.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }}><HiOutlineArrowUp /><span>Top</span></button>
  </div>;
}
