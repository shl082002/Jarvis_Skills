import { useMemo } from "react";
import { Background, BackgroundVariant, ReactFlow } from "@xyflow/react";
import { Link } from "react-router-dom";
import { buildActiveProductRoutes, type ProductRoute } from "../lib/productTopology";
import type { ServiceItem } from "../types";
import { harnessEdge, harnessNodeTypes, type GraphNode } from "./HarnessGraphPrimitives";

function ProductRouteGraph({ route }: { route: ProductRoute }) {
  const { nodes, edges } = useMemo(() => ({
    nodes: route.nodes.map((node, index): GraphNode => ({ id: node.id, type: "harness", position: { x: index * 220, y: 20 }, data: { label: node.label, status: node.status, environment: node.environment, role: node.role, endpoint: node.endpoint, detail: node.detail } })),
    edges: route.edges.map((edge) => harnessEdge(edge.id, edge.source, edge.target, edge.state)),
  }), [route]);
  const summary = route.nodes.map((node) => `${node.label}: ${node.status}, ${node.endpoint}`).join("; ");
  return <article className="product-route">
    <h3>{route.title}</h3>
    <div className="product-route__graph" aria-hidden="true">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={harnessNodeTypes} nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} elementsSelectable={false} panOnDrag={false} panOnScroll={false} zoomOnScroll={false} zoomOnPinch={false} zoomOnDoubleClick={false} preventScrolling={false} fitView fitViewOptions={{ padding: 0.12, minZoom: 0.45, maxZoom: 0.78 }} minZoom={0.4} maxZoom={0.8} proOptions={{ hideAttribution: true }}>
        <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="#23344a" />
      </ReactFlow>
    </div>
    <p className="product-route__summary">{route.title} local test harness. {summary}. Configured Test Services do not imply observed test traffic.</p>
  </article>;
}

export function ServiceTopologyGlance({ items }: { items: ServiceItem[] | null | undefined }) {
  const routes = buildActiveProductRoutes(items || []);
  return <section className="service-glance product-topology" aria-labelledby="service-glance-title">
    <header><div><p className="eyebrow">Local test harness</p><h2 id="service-glance-title">Product routes</h2></div><Link to="/services">Open Services</Link></header>
    {routes.length ? <div className={`product-topology__routes product-topology__routes--${routes.length}`}>{routes.map((route) => <ProductRouteGraph key={route.id} route={route} />)}</div> : <p className="product-topology__empty">No B2C or Corporate local test route is active.</p>}
  </section>;
}
