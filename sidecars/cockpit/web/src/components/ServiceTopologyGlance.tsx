import { Link } from "react-router-dom";
import { buildServiceGlance } from "../lib/serviceGlance";
import type { ServiceItem } from "../types";

function shownStatus(status: string) { return status.trim() || "unknown"; }

export function ServiceTopologyGlance({ items }: { items: ServiceItem[] | null | undefined }) {
  const glance = buildServiceGlance(items);
  return <section className="service-glance" aria-labelledby="service-glance-title"><header><div><p className="eyebrow">Observed services</p><h2 id="service-glance-title">Service topology</h2></div><Link to="/services">Open Services</Link></header>
    {glance.emptyReason ? <div className="service-glance__empty"><strong>{glance.emptyReason === "unavailable" ? "Service status unavailable" : "No registered services observed"}</strong></div> : <div className="service-glance__map"><svg viewBox="0 0 100 38" preserveAspectRatio="none" aria-hidden="true">{glance.edges.filter((edge) => edge.target).map((edge) => { const source = glance.items.findIndex((item) => item.name === edge.source); const target = glance.items.findIndex((item) => item.name === edge.target); return <line key={`${edge.source}-${edge.destination}`} className={edge.flowing ? "service-glance__edge service-glance__edge--flowing" : "service-glance__edge"} x1={12.5 + source * 25} y1="19" x2={12.5 + target * 25} y2="19" />; })}</svg><div className="service-glance__nodes">{glance.items.map((item) => <article key={item.name} className={`service-glance__node service-glance__node--${shownStatus(item.status).toLowerCase()}`}><strong>{item.name}</strong><div><span>{shownStatus(item.status)}</span><span>{item.port != null ? `:${item.port}` : "port unknown"}</span></div>{item.connects && !glance.items.some((target) => target.name === item.connects) ? <small>→ {item.connects}</small> : null}</article>)}</div></div>}
    {glance.omitted ? <p className="service-glance__more">+{glance.omitted} services</p> : null}
  </section>;
}
