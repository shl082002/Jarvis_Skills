import { MarkerType, type Edge, type Node } from "@xyflow/react";
import type { ProductRoute } from "./productTopology";

export type StateFreshness = { state: "fresh" | "stale" | "unavailable"; ageMs: number | null };
type ProductGraphNode = Node<{ label: string; status: string; environment: string; role: string; endpoint: string; detail?: string }, "harness">;

export function deriveStateFreshness(generatedAt: string | null | undefined, now = Date.now()): StateFreshness {
  const generated = Date.parse(generatedAt || "");
  if (Number.isNaN(generated)) return { state: "unavailable", ageMs: null };
  const ageMs = Math.max(0, now - generated);
  return { state: ageMs <= 12_000 ? "fresh" : "stale", ageMs };
}

export function toProductFlow(route: ProductRoute, allowAnimation: boolean): { nodes: ProductGraphNode[]; edges: Edge[] } {
  const nodes = route.nodes.map((node, index): ProductGraphNode => ({ id: node.id, type: "harness", position: { x: index * 220, y: 20 }, initialWidth: 180, initialHeight: 92, data: { label: node.label, status: node.status, environment: node.environment, role: node.role, endpoint: node.endpoint, detail: node.detail } }));
  const nodeIds = new Set(nodes.map(({ id }) => id));
  const edges = route.edges.filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target)).map((edge): Edge => ({ id: edge.id, source: edge.source, target: edge.target, type: "smoothstep", animated: allowAnimation && edge.state === "active", className: `graph-edge graph-edge--${edge.state}`, markerEnd: { type: MarkerType.ArrowClosed, width: 15, height: 15 }, style: { strokeWidth: edge.state === "active" ? 2 : 1.4 } }));
  return { nodes, edges };
}
