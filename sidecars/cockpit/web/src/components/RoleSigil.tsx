import { useId, type ReactNode } from "react";

const MARKS: Record<string, ReactNode> = {
  "dum-e": <><path d="M17 25h14v12H17z"/><path d="M21 20h6v5M14 29h3M31 29h3"/><circle cx="21" cy="31" r="1"/><circle cx="27" cy="31" r="1"/></>,
  u: <><path d="M18 24v8a6 6 0 0 0 12 0v-8"/><path d="M16 24h4M28 24h4"/></>,
  jocasta: <><path d="M24 19 15 24v8c0 6 4 10 9 12 5-2 9-6 9-12v-8z"/><path d="m20 31 3 3 6-8"/></>,
  friday: <><path d="m24 18 10 7-3 13H17l-3-13z"/><path d="m24 24 3 6-3 7-3-7z"/></>,
  edith: <><circle cx="24" cy="30" r="10"/><circle cx="24" cy="30" r="3"/><path d="M24 17v4M24 39v4M11 30h4M33 30h4"/></>,
  pepper: <><path d="M24 18c7 0 11 5 11 11 0 8-6 13-11 17-5-4-11-9-11-17 0-6 4-11 11-11Z"/><path d="M19 29c3-3 7-3 10 0M20 35c3 2 5 2 8 0"/></>,
  happy: <><path d="M14 37 24 18l10 19"/><path d="M18 32h12M21 38h6"/></>,
};

export function RoleSigil({ agentId, running = false, large = false }: { agentId: string; running?: boolean; large?: boolean }) {
  const gradientId = useId();
  const normalized = agentId.toLowerCase();
  return <svg className={`role-avatar role-avatar--${normalized} ${running ? "role-avatar--running" : ""} ${large ? "role-avatar--large" : ""}`} viewBox="0 0 48 48" role="img" aria-label={`${agentId} operator avatar`}>
    <defs><linearGradient id={gradientId} x1="8" y1="4" x2="40" y2="44"><stop stopColor="currentColor" stopOpacity=".28"/><stop offset="1" stopColor="currentColor" stopOpacity=".04"/></linearGradient></defs>
    <rect className="role-avatar__frame" x="2" y="2" width="44" height="44" rx="12" fill={`url(#${gradientId})`}/>
    <path className="role-avatar__shoulders" d="M8 46c1-9 7-14 16-14s15 5 16 14"/>
    <path className="role-avatar__head" d="M15 22c0-8 3-14 9-14s9 6 9 14v7c0 7-4 12-9 12s-9-5-9-12z"/>
    <path className="role-avatar__visor" d="M16 23c5-3 11-3 16 0l-2 6H18z"/>
    <path className="role-avatar__face-line" d="M21 35h6M24 29v3"/>
    <g className="role-avatar__mark" fill="none" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round">{MARKS[normalized] ?? <><circle cx="24" cy="29" r="10"/><path d="M19 29h10M24 24v10"/></>}</g>
    <path className="role-avatar__scan" d="M7 18h34"/>
    <circle className="role-avatar__core" cx="38" cy="10" r="2"/>
  </svg>;
}
