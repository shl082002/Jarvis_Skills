export const FLEET_PORTRAITS = Object.freeze({
  "dum-e": "/assets/jarvis/fleet/dum-e.png",
  edith: "/assets/jarvis/fleet/edith.png",
  friday: "/assets/jarvis/fleet/friday.png",
  happy: "/assets/jarvis/fleet/happy.png",
  jarvis: "/assets/jarvis/fleet/jarvis.png",
  jocasta: "/assets/jarvis/fleet/jocasta.png",
  pepper: "/assets/jarvis/fleet/pepper.png",
  u: "/assets/jarvis/fleet/u.png",
} as const);

export function normalizeFleetAgentId(agentId: string) {
  return agentId.trim().toLowerCase();
}

export function getFleetPortrait(agentId: string, _status?: string): string | null {
  const normalized = normalizeFleetAgentId(agentId);
  return Object.prototype.hasOwnProperty.call(FLEET_PORTRAITS, normalized) ? FLEET_PORTRAITS[normalized as keyof typeof FLEET_PORTRAITS] : null;
}
