import { useMemo, useState } from "react";
import { Background, BackgroundVariant, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { harnessEdge, harnessNodeTypes, serviceGraphNode, type GraphNode } from "./HarnessGraphPrimitives";
import type { ServiceItem } from "../types";
import { usesObservedSharedService } from "../lib/productTopology";
import { normalizeServiceEnvironment } from "../lib/serviceEnvironment.ts";

export function HarnessGraph({ items }: { items: ServiceItem[] }) {
  const [focusedNode, setFocusedNode] = useState<string | null>(null);
  const { nodes, edges } = useMemo(() => {
    const byName = new Map(items.map((item) => [item.name, item]));
    const ui = byName.get("ai-con-cockpit-ui"); const api = byName.get("ai-con-cockpit-api");
    const website = byName.get("concierge-website"); const proxy = byName.get("concierge-proxy");
    const corporateFrontend = byName.get("corporate-frontend"); const corporateBackend = byName.get("corporate-backend"); const sharedSource = proxy ?? corporateBackend; const shared = byName.get("shared-service");
    const observedShared = usesObservedSharedService(sharedSource, shared);
    const sharedNode = observedShared ? serviceGraphNode(shared, "shared-microservices", 760, 260) : { id: "shared-microservices", type: "harness" as const, position: { x: 760, y: 260 }, data: { label: sharedSource?.upstream || "Shared Microservices", status: "configured", environment: normalizeServiceEnvironment(sharedSource?.upstream_env), role: "microservices", endpoint: "Configured shared plane", detail: sharedSource?.upstream_url } };
    if (observedShared) {
      sharedNode.data.label = "Local Shared Services";
      sharedNode.data.environment = "local";
    }
    const graphNodes: GraphNode[] = [serviceGraphNode(ui, "ai-con-cockpit-ui", 40, 20), serviceGraphNode(api, "ai-con-cockpit-api", 290, 20), { id: "browser", type: "harness", position: { x: 40, y: 180 }, data: { label: "Browser", status: website?.status === "up" ? "up" : "down", environment: "local", role: "client", endpoint: "Active operator session" } }, serviceGraphNode(website, "concierge-website", 250, 180), serviceGraphNode(proxy, "concierge-proxy", 480, 180), serviceGraphNode(corporateFrontend, "corporate-frontend", 250, 340), serviceGraphNode(corporateBackend, "corporate-backend", 480, 340), sharedNode];
    const isUp = (item?: ServiceItem) => item?.status === "up";
    return { nodes: graphNodes, edges: [harnessEdge("mc", "ai-con-cockpit-ui", "ai-con-cockpit-api", isUp(ui) && isUp(api) ? "active" : "idle"), harnessEdge("browser-web", "browser", "concierge-website", isUp(website) ? "active" : "idle"), harnessEdge("web-proxy", "concierge-website", "concierge-proxy", isUp(website) && isUp(proxy) ? "active" : "idle"), harnessEdge("proxy-shared", "concierge-proxy", "shared-microservices", isUp(proxy) && observedShared ? "active" : isUp(proxy) ? "configured" : "idle"), harnessEdge("corp-web-api", "corporate-frontend", "corporate-backend", corporateBackend?.status === "blocked" ? "blocked" : isUp(corporateFrontend) && isUp(corporateBackend) ? "active" : "idle"), harnessEdge("corp-shared", "corporate-backend", "shared-microservices", corporateBackend?.status === "blocked" ? "blocked" : usesObservedSharedService(corporateBackend, shared) && isUp(corporateBackend) ? "active" : "configured")] };
  }, [items]);
  const visibleNodes = nodes.map((node) => ({ ...node, selected: node.id === focusedNode }));
  return <section className="topology-panel graph-panel" aria-labelledby="active-topology"><div className="topology-panel__heading"><div><p className="eyebrow">Harness graph</p><h2 id="active-topology">Runtime topology</h2></div><p>Active traffic animates. Click a service to focus it; the canvas stays fixed.</p></div><div className="harness-graph"><ReactFlow nodes={visibleNodes} edges={edges} nodeTypes={harnessNodeTypes} onNodeClick={(_, node) => setFocusedNode(node.id)} nodesDraggable={false} nodesConnectable={false} edgesFocusable={false} elementsSelectable panOnDrag={false} panOnScroll={false} zoomOnScroll={false} zoomOnPinch={false} zoomOnDoubleClick={false} preventScrolling={false} fitView fitViewOptions={{ padding: 0.18, minZoom: 0.65, maxZoom: 1.1 }} minZoom={0.5} maxZoom={1.35} proOptions={{ hideAttribution: true }}><Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#23344a" /></ReactFlow></div></section>;
}
