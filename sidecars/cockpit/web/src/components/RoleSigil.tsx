import { useId, type ReactNode } from "react";
import { getFleetPortrait, normalizeFleetAgentId } from "../lib/fleetPortraits";

const VECTOR_PORTRAITS: Record<string, ReactNode> = {
  u: <>
    <path className="role-avatar__mass" d="m24 7 12 8-3 25-9 6-9-6-3-25z"/>
    <path className="role-avatar__visor" d="M15 20h18v7c0 7-4 13-9 13s-9-6-9-13z"/>
    <path className="role-avatar__line" d="M19 18v12a5 5 0 0 0 10 0V18M17 18h4M27 18h4"/>
  </>,
};

export function RoleSigil({ agentId, status, running = false, large = false }: { agentId: string; status?: string; running?: boolean; large?: boolean }) {
  const gradientId = useId();
  const normalized = normalizeFleetAgentId(agentId);
  const portrait = getFleetPortrait(agentId, status);
  const classes = `role-avatar role-avatar--${normalized || "unknown"} ${running ? "role-avatar--running" : ""} ${large ? "role-avatar--large" : ""}`;

  if (portrait) {
    return <span className={`${classes} role-avatar--image`} role="img" aria-label={`${agentId} operator avatar`}>
      <img src={portrait} alt="" />
    </span>;
  }

  return <svg className={classes} viewBox="0 0 48 48" role="img" aria-label={`${agentId || "Unknown"} operator avatar`}>
    <defs><linearGradient id={gradientId} x1="8" y1="4" x2="40" y2="44"><stop stopColor="currentColor" stopOpacity=".28"/><stop offset="1" stopColor="currentColor" stopOpacity=".04"/></linearGradient></defs>
    <rect className="role-avatar__frame" x="2" y="2" width="44" height="44" rx="12" fill={`url(#${gradientId})`}/>
    <g className="role-avatar__portrait">{VECTOR_PORTRAITS[normalized] ?? <><circle className="role-avatar__mass" cx="24" cy="25" r="16"/><path className="role-avatar__visor" d="M13 22h22l-3 9H16z"/><path className="role-avatar__line" d="M19 37h10"/></>}</g>
    <path className="role-avatar__scan" d="M7 18h34"/>
    <circle className="role-avatar__core" cx="38" cy="10" r="2"/>
  </svg>;
}
