import { HiArrowLongRight } from "react-icons/hi2";
import { ServiceBoard, serviceLabel } from "../components/ServiceBoard";
import type { CockpitState, ServiceItem } from "../types";

type TopologyNode = {
  id: string; label: string; status: string; environment: string; role: string; port?: number | null; detail?: string;
};

function serviceNode(item: ServiceItem | undefined, fallback: string): TopologyNode {
  return item ? { id: item.name, label: serviceLabel(item.name), status: item.status, environment: item.environment || "local", role: item.role || "service", port: item.port, detail: item.detail } : { id: fallback, label: serviceLabel(fallback), status: "unknown", environment: "unknown", role: "service" };
}

function upstreamNode(source: ServiceItem | undefined): TopologyNode {
  return { id: "shared-microservices", label: source?.upstream || "Shared Microservices", status: source?.upstream ? "configured" : "unknown", environment: source?.upstream_env || "unknown", role: "microservices", detail: source?.upstream_url || "Connection not recorded" };
}

function connectorState(left: TopologyNode, right: TopologyNode) {
  if (left.status === "up" && right.status === "up") return "active";
  if (right.status === "configured") return left.status === "up" ? "configured" : "idle";
  if (left.status === "blocked" || right.status === "blocked") return "blocked";
  return "idle";
}

function TopologyNodeView({ node }: { node: TopologyNode }) {
  return <div className={`topology-node topology-node--${node.status}`} title={node.detail}>
    <div className="topology-node__top"><span className="topology-node__role">{node.role}</span><span className={`environment-badge environment-badge--${node.environment}`}>{node.environment}</span></div>
    <strong>{node.label}</strong>
    <small>{node.port ? `127.0.0.1:${node.port}` : node.status === "configured" ? "Configured upstream" : "No active endpoint"}</small>
    <span className="topology-node__state">{node.status === "up" ? "Active now" : node.status === "down" ? "Sleeping" : node.status === "blocked" ? "Port blocked" : node.status}</span>
  </div>;
}

function TopologyRoute({ label, nodes }: { label: string; nodes: TopologyNode[] }) {
  return <div className="topology-route"><p>{label}</p><div className="topology-route__flow">{nodes.map((node, index) => <span key={node.id} className="contents">{index ? <span className={`topology-connector topology-connector--${connectorState(nodes[index - 1], node)}`}><HiArrowLongRight aria-hidden="true" /></span> : null}<TopologyNodeView node={node} /></span>)}</div></div>;
}

function FullTopology({ items }: { items: ServiceItem[] }) {
  const byName = new Map(items.map((item) => [item.name, item]));
  const website = byName.get("concierge-website"); const proxy = byName.get("concierge-proxy"); const corporateBackend = byName.get("corporate-backend");
  const browser: TopologyNode = { id: "browser", label: "Browser", status: website?.status === "up" ? "up" : "down", environment: "local", role: "client" };
  const harness = [serviceNode(byName.get("ai-con-cockpit-ui"), "ai-con-cockpit-ui"), serviceNode(byName.get("ai-con-cockpit-api"), "ai-con-cockpit-api")];
  const concierge = [browser, serviceNode(website, "concierge-website"), serviceNode(proxy, "concierge-proxy")];
  const corporate = [serviceNode(byName.get("corporate-frontend"), "corporate-frontend"), serviceNode(corporateBackend, "corporate-backend")];
  const shared = upstreamNode(proxy ?? corporateBackend);
  return <section className="topology-panel topology-panel--full" aria-labelledby="active-topology"><div className="topology-panel__heading"><div><p className="eyebrow">Harness map</p><h2 id="active-topology">Runtime topology</h2></div><p>Active flow glows. Both application paths converge on one shared TEST service plane.</p></div><div className="topology-routes"><TopologyRoute label="Harness control plane" nodes={harness} /><div className="topology-mesh"><div className="topology-mesh__paths"><TopologyRoute label="Concierge request path" nodes={concierge} /><TopologyRoute label="Corporate request path" nodes={corporate} /></div><div className="topology-mesh__merge" aria-hidden="true"><HiArrowLongRight /><HiArrowLongRight /></div><div className="topology-mesh__shared"><TopologyNodeView node={shared} /><span>Shared by Concierge and Corporate</span></div></div></div></section>;
}

export function ServicesPage({ state }: { state: CockpitState }) {
  const items = state.service_board.items; const active = items.filter((item) => item.status === "up").length; const blocked = items.filter((item) => item.status === "blocked").length;
  return <div className="mx-auto max-w-[96rem] space-y-5 pb-10 sm:space-y-7">
    <header className="services-heading"><div><p className="eyebrow">Local runtime</p><h1>Services</h1><p>See the full harness, where traffic is active, and what each port really belongs to.</p></div><div className="services-summary"><span><strong>{active}</strong> active</span><span><strong>{items.length - active - blocked}</strong> sleeping</span>{blocked ? <span className="services-summary__warn"><strong>{blocked}</strong> blocked</span> : null}</div></header>
    <FullTopology items={items} />
    <section aria-labelledby="registered-services"><div className="services-section-title"><div><p className="eyebrow">Registry</p><h2 id="registered-services">Registered services</h2></div><span>{items.length} total</span></div><ServiceBoard items={items} note={state.service_board.note} /></section>
  </div>;
}
