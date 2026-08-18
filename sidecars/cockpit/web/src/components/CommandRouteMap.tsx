import { Background, BackgroundVariant, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { AgentRun } from "../types";

export function CommandRouteMap({ run }: { run: AgentRun }) {
  const nodes: Node[] = [
    { id: "agent", position: { x: 8, y: 52 }, data: { label: run.agent_id }, style: { width: 82 } },
    { id: "mission", position: { x: 116, y: 20 }, data: { label: run.task_id || "Mission" }, style: { width: 92 } },
    { id: "phase", position: { x: 238, y: 52 }, data: { label: run.phase || "Observed" }, style: { width: 78 } },
  ];
  const flowing = run.status === "running";
  const edge = (id: string, source: string, target: string): Edge => ({ id, source, target, type: "smoothstep", markerEnd: { type: MarkerType.ArrowClosed, width: 12, height: 12 }, className: `command-route__edge ${flowing ? "command-route__edge--flowing" : ""}` });
  return <div className="command-route"><div className="command-route__canvas" aria-hidden="true"><ReactFlow nodes={nodes} edges={[edge("agent-mission", "agent", "mission"), edge("mission-phase", "mission", "phase")]} nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} elementsSelectable={false} panOnDrag={false} panOnScroll={false} zoomOnScroll={false} zoomOnPinch={false} zoomOnDoubleClick={false} preventScrolling={false} fitView fitViewOptions={{ padding: .08 }} minZoom={1} maxZoom={1} proOptions={{ hideAttribution: true }}><Background variant={BackgroundVariant.Dots} gap={18} size={1} color="#20344a" /></ReactFlow></div><p className="sr-only">Observed command route: {run.agent_id}, linked to {run.task_id || "no task"}, in {run.phase || "an unrecorded phase"}, status {run.status}.</p></div>;
}
