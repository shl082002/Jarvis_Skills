import { Handle, MarkerType, Position, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { serviceLabel } from "./ServiceBoard";
import type { ServiceItem } from "../types";
import { normalizeServiceEnvironment } from "../lib/serviceEnvironment.ts";

export type GraphData = { label: string; status: string; environment: string; role: string; endpoint: string; detail?: string };
export type GraphNode = Node<GraphData, "harness">;
export type GraphEdgeState = "active" | "idle" | "configured" | "blocked";
export function HarnessNode({ data }: NodeProps<GraphNode>) { return <div className={`graph-node graph-node--${data.status}`} title={data.detail}><Handle type="target" position={Position.Left} /><div className="graph-node__top"><span>{data.role}</span><b className={`environment-badge environment-badge--${data.environment}`}>{data.environment}</b></div><strong>{data.label}</strong><small>{data.endpoint}</small><em>{data.status === "up" ? "Active now" : data.status === "down" ? "Sleeping" : data.status === "blocked" ? "Port blocked" : data.status === "unobserved" ? "Unobserved" : "Configured"}</em><Handle type="source" position={Position.Right} /></div>; }
export const harnessNodeTypes = { harness: HarnessNode };
export function serviceGraphNode(item: ServiceItem | undefined, id: string, x: number, y: number): GraphNode { return { id, type: "harness", position: { x, y }, data: { label: item ? serviceLabel(item.name) : serviceLabel(id), status: item?.status || "unknown", environment: normalizeServiceEnvironment(item?.environment, "local"), role: item?.role || "service", endpoint: item?.port ? `127.0.0.1:${item.port}` : "No active endpoint", detail: item?.detail } }; }
export function harnessEdge(id: string, source: string, target: string, state: GraphEdgeState): Edge { return { id, source, target, type: "smoothstep", animated: state === "active", className: `graph-edge graph-edge--${state}`, markerEnd: { type: MarkerType.ArrowClosed, width: 15, height: 15 }, style: { strokeWidth: state === "active" ? 2 : 1.4 } }; }
