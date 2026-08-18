import { useMemo, useState } from "react";
import {
  Background, BackgroundVariant, Handle, MarkerType, Position, ReactFlow,
  type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { serviceLabel } from "./ServiceBoard";
import type { ServiceItem } from "../types";

type GraphData = { label: string; status: string; environment: string; role: string; endpoint: string; detail?: string };
type GraphNode = Node<GraphData, "harness">;

function HarnessNode({ data }: NodeProps<GraphNode>) {
  return <div className={`graph-node graph-node--${data.status}`} title={data.detail}>
    <Handle type="target" position={Position.Left} />
    <div className="graph-node__top"><span>{data.role}</span><b className={`environment-badge environment-badge--${data.environment}`}>{data.environment}</b></div>
    <strong>{data.label}</strong><small>{data.endpoint}</small>
    <em>{data.status === "up" ? "Active now" : data.status === "down" ? "Sleeping" : data.status === "blocked" ? "Port blocked" : "Configured"}</em>
    <Handle type="source" position={Position.Right} />
  </div>;
}

const nodeTypes = { harness: HarnessNode };

function fromService(item: ServiceItem | undefined, id: string, x: number, y: number): GraphNode {
  return { id, type: "harness", position: { x, y }, data: { label: item ? serviceLabel(item.name) : serviceLabel(id), status: item?.status || "unknown", environment: item?.environment || "local", role: item?.role || "service", endpoint: item?.port ? `127.0.0.1:${item.port}` : "No active endpoint", detail: item?.detail } };
}

function edge(id: string, source: string, target: string, state: "active" | "idle" | "configured" | "blocked"): Edge {
  return { id, source, target, type: "smoothstep", animated: state === "active", className: `graph-edge graph-edge--${state}`, markerEnd: { type: MarkerType.ArrowClosed, width: 15, height: 15 }, style: { strokeWidth: state === "active" ? 2 : 1.4 } };
}

export function HarnessGraph({ items }: { items: ServiceItem[] }) {
  const [focusedNode, setFocusedNode] = useState<string | null>(null);
  const { nodes, edges } = useMemo(() => {
    const byName = new Map(items.map((item) => [item.name, item]));
    const ui = byName.get("ai-con-cockpit-ui"); const api = byName.get("ai-con-cockpit-api");
    const website = byName.get("concierge-website"); const proxy = byName.get("concierge-proxy");
    const corporateFrontend = byName.get("corporate-frontend"); const corporateBackend = byName.get("corporate-backend");
    const sharedSource = proxy ?? corporateBackend;
    const graphNodes: GraphNode[] = [
      fromService(ui, "ai-con-cockpit-ui", 40, 20), fromService(api, "ai-con-cockpit-api", 290, 20),
      { id: "browser", type: "harness", position: { x: 40, y: 180 }, data: { label: "Browser", status: website?.status === "up" ? "up" : "down", environment: "local", role: "client", endpoint: "Active operator session" } },
      fromService(website, "concierge-website", 250, 180), fromService(proxy, "concierge-proxy", 480, 180),
      fromService(corporateFrontend, "corporate-frontend", 250, 340), fromService(corporateBackend, "corporate-backend", 480, 340),
      { id: "shared-microservices", type: "harness", position: { x: 760, y: 260 }, data: { label: sharedSource?.upstream || "Shared Microservices", status: "configured", environment: sharedSource?.upstream_env || "unknown", role: "microservices", endpoint: "Configured shared plane", detail: sharedSource?.upstream_url } },
    ];
    const isUp = (item?: ServiceItem) => item?.status === "up";
    const graphEdges = [
      edge("mc", "ai-con-cockpit-ui", "ai-con-cockpit-api", isUp(ui) && isUp(api) ? "active" : "idle"),
      edge("browser-web", "browser", "concierge-website", isUp(website) ? "active" : "idle"),
      edge("web-proxy", "concierge-website", "concierge-proxy", isUp(website) && isUp(proxy) ? "active" : "idle"),
      edge("proxy-shared", "concierge-proxy", "shared-microservices", isUp(proxy) ? "configured" : "idle"),
      edge("corp-web-api", "corporate-frontend", "corporate-backend", corporateBackend?.status === "blocked" ? "blocked" : isUp(corporateFrontend) && isUp(corporateBackend) ? "active" : "idle"),
      edge("corp-shared", "corporate-backend", "shared-microservices", corporateBackend?.status === "blocked" ? "blocked" : "configured"),
    ];
    return { nodes: graphNodes, edges: graphEdges };
  }, [items]);

  const visibleNodes = nodes.map((node) => ({ ...node, selected: node.id === focusedNode }));

  return <section className="topology-panel graph-panel" aria-labelledby="active-topology"><div className="topology-panel__heading"><div><p className="eyebrow">Harness graph</p><h2 id="active-topology">Runtime topology</h2></div><p>Active traffic animates. Click a service to focus it; the canvas stays fixed.</p></div><div className="harness-graph"><ReactFlow nodes={visibleNodes} edges={edges} nodeTypes={nodeTypes} onNodeClick={(_, node) => setFocusedNode(node.id)} nodesDraggable={false} nodesConnectable={false} edgesFocusable={false} elementsSelectable panOnDrag={false} panOnScroll={false} zoomOnScroll={false} zoomOnPinch={false} zoomOnDoubleClick={false} preventScrolling={false} fitView fitViewOptions={{ padding: 0.18, minZoom: 0.65, maxZoom: 1.1 }} minZoom={0.5} maxZoom={1.35} proOptions={{ hideAttribution: true }}><Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#23344a" /></ReactFlow></div></section>;
}
