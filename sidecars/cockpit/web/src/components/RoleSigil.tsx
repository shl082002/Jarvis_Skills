import type { ReactNode } from "react";

const PATHS: Record<string, ReactNode> = {
  "dum-e": <><path d="M8 7h8v10H8z"/><path d="M10 4h4M12 4v3M6 10H3v5h3M18 10h3v5h-3"/></>,
  u: <><path d="M7 5v8a5 5 0 0 0 10 0V5"/><path d="M5 5h4M15 5h4"/></>,
  jocasta: <><path d="M12 3 5 7v6c0 4 3 7 7 8 4-1 7-4 7-8V7z"/><path d="m9 12 2 2 4-5"/></>,
  friday: <><path d="m12 3 7 5-2.5 9H7.5L5 8z"/><path d="m12 7 2 4-2 5-2-5z"/></>,
  edith: <><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></>,
  pepper: <><path d="M12 3c4 0 7 3 7 7 0 5-4 9-7 11-3-2-7-6-7-11 0-4 3-7 7-7Z"/><path d="M9 10c2-2 4-2 6 0"/></>,
  happy: <><path d="M5 17 12 4l7 13"/><path d="M8 14h8M10 18h4"/></>,
};

export function RoleSigil({ agentId, running = false }: { agentId: string; running?: boolean }) {
  return <svg className={`role-sigil ${running ? "role-sigil--running" : ""}`} viewBox="0 0 24 24" role="img" aria-label={`${agentId} role sigil`} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
    {PATHS[agentId] ?? <><circle cx="12" cy="12" r="8"/><path d="M8 12h8M12 8v8"/></>}
  </svg>;
}
