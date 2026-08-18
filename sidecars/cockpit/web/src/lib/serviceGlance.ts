import type { ServiceItem } from "../types";

export type ServiceGlanceEdge = { source: string; target: string | null; destination: string; flowing: boolean };
export type ServiceGlance = { items: ServiceItem[]; edges: ServiceGlanceEdge[]; omitted: number; emptyReason: "unavailable" | "none" | null };

function statusRank(status: string) {
  const value = status.trim().toLowerCase();
  if (value === "blocked") return 0;
  if (value !== "up" && value !== "down") return 1;
  return value === "up" ? 2 : 3;
}

function cockpitRank(name: string) {
  const value = name.toLowerCase();
  if (value === "ai-con-cockpit-ui" || value === "cockpit-ui") return 0;
  if (value === "ai-con-cockpit-api" || value === "cockpit-api") return 1;
  return 2;
}

export function buildServiceGlance(items: ServiceItem[] | null | undefined, limit = 4): ServiceGlance {
  if (!items) return { items: [], edges: [], omitted: 0, emptyReason: "unavailable" };
  if (!items.length) return { items: [], edges: [], omitted: 0, emptyReason: "none" };
  const ordered = [...items].sort((a, b) => statusRank(a.status || "") - statusRank(b.status || "") || cockpitRank(a.name) - cockpitRank(b.name) || Number(Boolean(b.connects)) - Number(Boolean(a.connects)) || a.name.localeCompare(b.name));
  const selected = ordered.slice(0, Math.max(0, limit));
  const byName = new Map(selected.map((item) => [item.name, item]));
  const edges = selected.flatMap((source) => {
    const destination = source.connects?.trim();
    if (!destination) return [];
    const target = byName.get(destination);
    return [{ source: source.name, target: target?.name ?? null, destination, flowing: Boolean(target && source.status === "up" && target.status === "up") }];
  });
  return { items: selected, edges, omitted: Math.max(0, ordered.length - selected.length), emptyReason: null };
}
