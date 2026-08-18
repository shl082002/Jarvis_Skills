import { HiArrowLongRight } from "react-icons/hi2";
import { ServiceBoard, serviceLabel } from "../components/ServiceBoard";
import type { CockpitState, ServiceItem } from "../types";

const TOPOLOGIES = [
  ["ai-con-cockpit-ui", "ai-con-cockpit-api"],
  ["concierge-website", "concierge-proxy", "concierge-agent"],
  ["corporate-frontend", "corporate-backend"],
] as const;

function ActiveTopology({ items }: { items: ServiceItem[] }) {
  const byName = new Map(items.map((item) => [item.name, item]));
  const paths = TOPOLOGIES.map((path) => path.map((name) => byName.get(name)).filter((item): item is ServiceItem => item?.status === "up")).filter((path) => path.length > 0);
  return <section className="topology-panel" aria-labelledby="active-topology"><div><p className="eyebrow">Live routing</p><h2 id="active-topology">Active topology</h2></div>{paths.length ? <div className="topology-paths">{paths.map((path) => <div key={path[0].name} className="topology-path">{path.map((service, index) => <span key={service.name} className="contents">{index ? <HiArrowLongRight className="topology-arrow" aria-hidden="true" /> : null}<span className="topology-node"><strong>{serviceLabel(service.name)}</strong><small>127.0.0.1:{service.port}</small></span></span>)}</div>)}</div> : <p className="service-empty">No registered route is active.</p>}</section>;
}

export function ServicesPage({ state }: { state: CockpitState }) {
  const items = state.service_board.items; const active = items.filter((item) => item.status === "up").length; const blocked = items.filter((item) => item.status === "blocked").length;
  return <div className="mx-auto max-w-[96rem] space-y-5 pb-10 sm:space-y-7">
    <header className="services-heading"><div><p className="eyebrow">Local runtime</p><h1>Services</h1><p>See what owns each port, follow the active route, and act without guessing.</p></div><div className="services-summary"><span><strong>{active}</strong> active</span><span><strong>{items.length - active - blocked}</strong> sleeping</span>{blocked ? <span className="services-summary__warn"><strong>{blocked}</strong> blocked</span> : null}</div></header>
    <ActiveTopology items={items} />
    <section aria-labelledby="registered-services"><div className="services-section-title"><div><p className="eyebrow">Registry</p><h2 id="registered-services">Registered services</h2></div><span>{items.length} total</span></div><ServiceBoard items={items} note={state.service_board.note} /></section>
  </div>;
}
