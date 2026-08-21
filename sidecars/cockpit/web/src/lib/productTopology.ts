import type { ServiceItem } from "../types";
import { normalizeServiceEnvironment } from "./serviceEnvironment.ts";

export type ProductNode = { id: string; label: string; status: string; environment: string; role: string; endpoint: string; detail?: string; synthetic: boolean };
export type ProductEdge = { id: string; source: string; target: string; state: "active" | "idle" | "configured" | "blocked" };
export type ProductRoute = { id: "b2c" | "corporate"; title: string; nodes: ProductNode[]; edges: ProductEdge[] };

function coreNode(item: ServiceItem | undefined, id: string, label: string, role: string): ProductNode {
  return { id, label, status: item?.status || "unobserved", environment: normalizeServiceEnvironment(item?.environment, "local"), role: item?.role || role, endpoint: item?.port != null ? `127.0.0.1:${item.port}` : "No observed endpoint", detail: item ? `${item.name}${item.detail ? ` · ${item.detail}` : ""}` : `${id} not observed`, synthetic: !item };
}

export function usesObservedSharedService(source: ServiceItem | undefined, shared: ServiceItem | undefined): boolean {
  if (shared?.status !== "up" || shared.port == null || !source) return false;
  const upstream = source.upstream_url?.toLowerCase() || "";
  const environment = source.upstream_env?.toLowerCase() || "";
  return environment.startsWith("local") && (upstream.includes(`:${shared.port}`) || upstream.includes("localhost") || upstream.includes("127.0.0.1"));
}

function sharedServicesNode(source: ServiceItem | undefined, shared: ServiceItem | undefined, id: string): ProductNode {
  if (usesObservedSharedService(source, shared)) {
    return { ...coreNode(shared, id, "Local Shared Services", "shared-api"), environment: "local", synthetic: false };
  }
  return { id, label: "Configured Test Services", status: "configured", environment: normalizeServiceEnvironment(source?.upstream_env, "test"), role: "local test plane", endpoint: `${source?.upstream || "Local test plane"} · not observed`, detail: source?.upstream_url, synthetic: true };
}

function observedEdgeState(left: ServiceItem | undefined, right: ServiceItem | undefined): ProductEdge["state"] {
  if (left?.status === "blocked" || right?.status === "blocked") return "blocked";
  return left?.status === "up" && right?.status === "up" ? "active" : "idle";
}

function sharedEdgeState(server: ServiceItem | undefined, source: ServiceItem | undefined, shared: ServiceItem | undefined): ProductEdge["state"] {
  if (server?.status === "blocked" || shared?.status === "blocked") return "blocked";
  if (server?.status === "up" && usesObservedSharedService(source, shared)) return "active";
  return "configured";
}

export function buildActiveProductRoutes(items: readonly ServiceItem[]): ProductRoute[] {
  const byName = new Map(items.map((item) => [item.name, item]));
  const routes: ProductRoute[] = [];
  const shared = byName.get("shared-service");
  const b2cWebsite = byName.get("concierge-website"); const b2cServer = byName.get("concierge-proxy");
  if (b2cWebsite?.status === "up" || b2cServer?.status === "up") routes.push({ id: "b2c", title: "B2C · Local", nodes: [coreNode(b2cWebsite, "concierge-website", "Local Website", "website"), coreNode(b2cServer, "concierge-proxy", "Local API", "server"), sharedServicesNode(b2cServer, shared, "concierge-test-services")], edges: [{ id: "b2c-website-server", source: "concierge-website", target: "concierge-proxy", state: observedEdgeState(b2cWebsite, b2cServer) }, { id: "b2c-server-services", source: "concierge-proxy", target: "concierge-test-services", state: sharedEdgeState(b2cServer, b2cServer, shared) }] });
  const corporateWebsite = byName.get("corporate-frontend"); const corporateServer = byName.get("corporate-backend");
  if (corporateWebsite?.status === "up" || corporateServer?.status === "up") routes.push({ id: "corporate", title: "Corporate · Local", nodes: [coreNode(corporateWebsite, "corporate-frontend", "Local Website", "website"), coreNode(corporateServer, "corporate-backend", "Local API", "server"), sharedServicesNode(corporateServer, shared, "corporate-test-services")], edges: [{ id: "corporate-website-server", source: "corporate-frontend", target: "corporate-backend", state: observedEdgeState(corporateWebsite, corporateServer) }, { id: "corporate-server-services", source: "corporate-backend", target: "corporate-test-services", state: sharedEdgeState(corporateServer, corporateServer, shared) }] });
  return routes;
}
