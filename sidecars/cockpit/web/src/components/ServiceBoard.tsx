import { useState } from "react";
import { HiArrowPath, HiOutlinePlay, HiOutlineStop } from "react-icons/hi2";
import { postJson } from "../lib/api";
import type { ServiceItem } from "../types";

const LABELS: Record<string, string> = {
  "ai-con-cockpit-api": "Mission Control API", "ai-con-cockpit-ui": "Mission Control UI",
  "concierge-proxy": "Concierge Proxy", "concierge-agent": "Concierge Agent",
  "concierge-website": "Concierge Website", "corporate-backend": "Corporate Backend",
  "corporate-frontend": "Corporate Frontend", "concierge-admin-website": "Concierge Admin",
  "concierge-individual-app": "Concierge App",
};

export function serviceLabel(name: string) {
  return LABELS[name] ?? name.split("-").map((part) => part[0]?.toUpperCase() + part.slice(1)).join(" ");
}

function statusCopy(status: string) {
  if (status === "up") return "Active";
  if (status === "blocked") return "Port occupied";
  if (status === "listening") return "Needs attention";
  if (status === "down") return "Sleeping";
  return "Unknown";
}

export function ServiceBoard({ items, note }: { items: ServiceItem[]; note?: string }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState("");
  if (!items.length) return <p className="service-empty">{note || "No services registered."}</p>;

  const act = (service: ServiceItem, action: "up" | "down" | "restart") => {
    setBusy(service.name); setErr("");
    void postJson(`/api/services/${service.name}`, { action })
      .then((response: Response) => {
        if (!response.ok) throw new Error(`Could not ${action} ${serviceLabel(service.name)}.`);
        window.dispatchEvent(new Event("jarvis-refresh"));
      })
      .catch((error: Error) => setErr(error.message))
      .finally(() => setBusy(null));
  };

  return (
    <div>
      {err ? <p role="alert" className="service-error">{err}</p> : null}
      <ul className="service-grid">
        {items.map((service) => {
          const active = service.status === "up"; const blocked = service.status === "blocked"; const working = busy === service.name;
          return (
            <li key={service.name} className={`service-card service-card--${service.status}`}>
              <div className="service-card__head">
                <span className={`service-status service-status--${service.status}`} aria-hidden="true" />
                <div className="min-w-0"><h3>{serviceLabel(service.name)}</h3><p>{active ? "Active now" : statusCopy(service.status)}</p></div>
                <span className="service-port">:{service.port ?? "—"}</span>
              </div>
              <p className="service-detail">{service.detail}</p>
              <div className="service-meta"><span>{service.pid ? `PID ${service.pid}` : "No process"}</span>{blocked && service.owner ? <span>Owner: {serviceLabel(service.owner)}</span> : null}</div>
              <div className="service-actions">
                {service.protected ? <span className="service-protected">Managed outside the board</span> : active ? <>
                  <button type="button" disabled={working} onClick={() => act(service, "restart")}><HiArrowPath aria-hidden="true" />Restart</button>
                  <button type="button" disabled={working} onClick={() => act(service, "down")} className="service-actions__stop"><HiOutlineStop aria-hidden="true" />Stop</button>
                </> : <button type="button" disabled={working || blocked} onClick={() => act(service, "up")}><HiOutlinePlay aria-hidden="true" />{working ? "Starting…" : blocked ? "Port in use" : "Start"}</button>}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
