import { Component, useCallback, useEffect, useMemo, useRef, useState, type ErrorInfo, type ReactNode } from "react";
import { Background, BackgroundVariant, ReactFlow, ReactFlowProvider, useReactFlow, useUpdateNodeInternals, type Edge, type ReactFlowInstance } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Link } from "react-router-dom";
import { buildActiveProductRoutes, type ProductRoute } from "../lib/productTopology";
import { deriveStateFreshness, toProductFlow, type StateFreshness } from "../lib/systemCognition";
import type { JarvisPresenceView } from "../lib/missionState";
import type { ServiceItem } from "../types";
import { harnessNodeTypes, type GraphNode } from "./HarnessGraphPrimitives";

class RouteViewBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(_error: Error, _info: ErrorInfo) {}
  render() { return this.state.failed ? <div className="system-route__fallback" role="status">Route view unavailable</div> : this.props.children; }
}

function freshnessCopy(freshness: StateFreshness) {
  if (freshness.state === "fresh") return "Live board state";
  if (freshness.state === "stale") return "State is stale · route motion paused";
  return "State freshness unavailable · route motion paused";
}

function RouteCanvas({ route, animate }: { route: ProductRoute; animate: boolean }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const instanceRef = useRef<ReactFlowInstance<GraphNode, Edge> | null>(null);
  const framesRef = useRef<number[]>([]);
  const updateNodeInternals = useUpdateNodeInternals();
  const flow = useReactFlow();
  const graph = useMemo(() => toProductFlow(route, animate), [route, animate]);
  const nodeIds = useMemo(() => graph.nodes.map(({ id }) => id), [graph.nodes]);
  const clearFrames = useCallback(() => { framesRef.current.forEach(cancelAnimationFrame); framesRef.current = []; }, []);
  const settle = useCallback(() => {
    if (!hostRef.current || hostRef.current.getBoundingClientRect().width <= 0) return;
    clearFrames();
    const first = requestAnimationFrame(() => {
      updateNodeInternals(nodeIds);
      const second = requestAnimationFrame(() => { void (instanceRef.current || flow).fitView({ padding: .035, minZoom: .3, maxZoom: 1.08, duration: 0 }); });
      framesRef.current = [second];
    });
    framesRef.current = [first];
  }, [clearFrames, flow, nodeIds, updateNodeInternals]);
  useEffect(() => {
    settle();
    const host = hostRef.current;
    if (!host || typeof ResizeObserver === "undefined") return clearFrames;
    const observer = new ResizeObserver(() => { settle(); });
    observer.observe(host);
    return () => { observer.disconnect(); clearFrames(); };
  }, [clearFrames, settle]);
  return <div ref={hostRef} className="system-route__canvas" aria-hidden="true"><ReactFlow nodes={graph.nodes} edges={graph.edges} nodeTypes={harnessNodeTypes} onInit={(instance) => { instanceRef.current = instance; settle(); }} nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} elementsSelectable={false} panOnDrag={false} panOnScroll={false} zoomOnScroll={false} zoomOnPinch={false} zoomOnDoubleClick={false} preventScrolling={false} minZoom={.28} maxZoom={1.12} proOptions={{ hideAttribution: true }}><Background variant={BackgroundVariant.Dots} gap={18} size={1} color="#23344a" /></ReactFlow></div>;
}

function ProductRouteView({ route, animate }: { route: ProductRoute; animate: boolean }) {
  const summary = route.nodes.map((node) => `${node.label}: ${node.status}, ${node.endpoint}`).join("; ");
  return <article className="system-route"><h3>{route.title}</h3><RouteViewBoundary><ReactFlowProvider><RouteCanvas route={route} animate={animate} /></ReactFlowProvider></RouteViewBoundary><p className="system-route__truth">{route.nodes.map((node) => <span key={node.id}><b>{node.label}</b> · {node.status}{node.synthetic ? " · not observed" : ""}</span>)}</p><p className="system-route__summary">{route.title} local test harness. {summary}.</p></article>;
}

export function SystemCognitionHero({ presence, items, generatedAt }: { presence: JarvisPresenceView; items: ServiceItem[] | null | undefined; generatedAt: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer); }, []);
  const freshness = deriveStateFreshness(generatedAt, now);
  const routes = useMemo(() => buildActiveProductRoutes(items || []).slice(0, 2), [items]);
  const loading = items == null;
  return <section className={`system-cognition system-cognition--${presence.state} system-cognition--${freshness.state}`} aria-labelledby="system-cognition-title"><div className="system-cognition__mind"><div className="system-cognition__orb" aria-hidden="true"><span className="system-cognition__aura" /><img className="system-cognition__portrait" src="/assets/jarvis/fleet/jarvis.png" alt="" /><span className="system-cognition__ring system-cognition__ring--one" /><span className="system-cognition__ring system-cognition__ring--two" /><span className="system-cognition__scan" /></div><div className="system-cognition__copy"><p>Jarvis cognition</p><h2 id="system-cognition-title" aria-live="polite">{presence.label}</h2><span>{presence.copy}</span></div></div><div className="system-cognition__routes"><header><div><p className="eyebrow">Local runtime topology</p><strong>Product routes</strong></div><span className={`freshness-badge freshness-badge--${freshness.state}`}>{freshnessCopy(freshness)}</span></header>{loading ? <div className="system-routes-skeleton" role="status" aria-label="Loading local product routes"><span /><span /></div> : routes.length ? <div className={`system-routes-grid system-routes-grid--${routes.length}`}>{routes.map((route) => <ProductRouteView key={route.id} route={route} animate={freshness.state === "fresh"} />)}</div> : <div className="system-routes-empty"><strong>No B2C or Corporate local route is active.</strong><span>Observed services remain available in Services.</span></div>}<footer><span>{routes.length ? `${routes.length} local ${routes.length === 1 ? "route" : "routes"} observed` : "No active local route"}</span><Link to="/services">Open Services</Link></footer></div></section>;
}
