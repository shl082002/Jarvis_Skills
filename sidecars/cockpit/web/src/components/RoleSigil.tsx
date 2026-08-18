import { useId, type ReactNode } from "react";

const PORTRAITS: Record<string, ReactNode> = {
  "dum-e": <>
    <path className="role-avatar__mass" d="M11 21h26v21H11z"/>
    <path className="role-avatar__line" d="M17 17h14v4M24 12v5M8 27h3v9H8M37 27h3v9h-3"/>
    <rect className="role-avatar__visor" x="15" y="26" width="18" height="7" rx="1"/>
    <circle className="role-avatar__detail" cx="19" cy="29.5" r="1.5"/><circle className="role-avatar__detail" cx="29" cy="29.5" r="1.5"/>
    <path className="role-avatar__line" d="M19 38h10"/>
  </>,
  u: <>
    <path className="role-avatar__mass" d="m24 7 12 8-3 25-9 6-9-6-3-25z"/>
    <path className="role-avatar__visor" d="M15 20h18v7c0 7-4 13-9 13s-9-6-9-13z"/>
    <path className="role-avatar__line" d="M19 18v12a5 5 0 0 0 10 0V18M17 18h4M27 18h4"/>
  </>,
  jocasta: <>
    <path className="role-avatar__mass" d="M24 6 38 14v13c0 10-6 16-14 20-8-4-14-10-14-20V14z"/>
    <path className="role-avatar__visor" d="m24 14 9 5-2 14-7 7-7-7-2-14z"/>
    <path className="role-avatar__line" d="m19 26 4 4 7-10M24 14v26"/>
  </>,
  friday: <>
    <path className="role-avatar__mass" d="m24 5 5 6 9 5-5 27-9 4-9-4-5-27 9-5z"/>
    <path className="role-avatar__visor" d="m13 20 11-6 11 6-4 10H17z"/>
    <path className="role-avatar__line" d="m24 14 4 10-4 14-4-14zM16 37l8 4 8-4"/>
  </>,
  edith: <>
    <circle className="role-avatar__mass" cx="24" cy="25" r="17"/>
    <circle className="role-avatar__visor" cx="24" cy="25" r="10"/>
    <circle className="role-avatar__detail" cx="24" cy="25" r="4"/>
    <path className="role-avatar__line" d="M24 4v5M24 41v5M3 25h5M40 25h5M10 11l4 4M38 11l-4 4M10 39l4-4M38 39l-4-4"/>
  </>,
  pepper: <>
    <path className="role-avatar__mass" d="M17 44c-3-6-4-13-2-20 2-9 8-15 16-14 7 1 10 7 8 13-1 4-4 6-7 8l-1 8 6 5z"/>
    <path className="role-avatar__visor" d="M19 18c6-4 12-3 17 2l-5 7-11-2z"/>
    <path className="role-avatar__line" d="M28 29c2 2 4 2 6 0M23 36c3 2 6 2 9 0M17 44h20"/>
  </>,
  happy: <>
    <path className="role-avatar__mass" d="M9 26C10 14 16 7 24 7s14 7 15 19l-4 17H13z"/>
    <path className="role-avatar__visor" d="M13 23h22l-3 10H16z"/>
    <path className="role-avatar__line" d="M10 23h28M18 7l3 8h6l3-8M18 37h12M21 42h6"/>
  </>,
};

function fridayPortrait(status?: string) {
  if (status === "failed" || status === "unknown") return "issue";
  if (status === "waiting_for_user") return "waiting";
  if (status === "running") return "working";
  return "ready";
}

export function RoleSigil({ agentId, status, running = false, large = false }: { agentId: string; status?: string; running?: boolean; large?: boolean }) {
  const gradientId = useId();
  const normalized = agentId.toLowerCase();
  const classes = `role-avatar role-avatar--${normalized} ${running ? "role-avatar--running" : ""} ${large ? "role-avatar--large" : ""}`;

  if (normalized === "friday") {
    return <span className={`${classes} role-avatar--image`} role="img" aria-label={`${agentId} operator avatar`}>
      <img src={`/assets/jarvis/friday-${fridayPortrait(status)}.png`} alt="" />
    </span>;
  }

  return <svg className={classes} viewBox="0 0 48 48" role="img" aria-label={`${agentId} operator avatar`}>
    <defs><linearGradient id={gradientId} x1="8" y1="4" x2="40" y2="44"><stop stopColor="currentColor" stopOpacity=".28"/><stop offset="1" stopColor="currentColor" stopOpacity=".04"/></linearGradient></defs>
    <rect className="role-avatar__frame" x="2" y="2" width="44" height="44" rx="12" fill={`url(#${gradientId})`}/>
    <g className="role-avatar__portrait">{PORTRAITS[normalized] ?? <><circle className="role-avatar__mass" cx="24" cy="25" r="16"/><path className="role-avatar__visor" d="M13 22h22l-3 9H16z"/><path className="role-avatar__line" d="M19 37h10"/></>}</g>
    <path className="role-avatar__scan" d="M7 18h34"/>
    <circle className="role-avatar__core" cx="38" cy="10" r="2"/>
  </svg>;
}
