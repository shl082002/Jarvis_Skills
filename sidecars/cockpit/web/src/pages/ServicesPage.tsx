import { HarnessGraph } from "../components/HarnessGraph";
import { ServiceBoard } from "../components/ServiceBoard";
import type { CockpitState } from "../types";

export function ServicesPage({ state }: { state: CockpitState }) {
  const items = state.service_board.items;
  const active = items.filter((item) => item.status === "up").length;
  const blocked = items.filter((item) => item.status === "blocked").length;
  return <div className="mx-auto max-w-[96rem] space-y-5 pb-10 sm:space-y-7">
    <header className="services-heading"><div><p className="eyebrow">Local runtime</p><h1>Services</h1><p>See the full harness, where traffic is active, and what each port really belongs to.</p></div><div className="services-summary"><span><strong>{active}</strong> active</span><span><strong>{items.length - active - blocked}</strong> sleeping</span>{blocked ? <span className="services-summary__warn"><strong>{blocked}</strong> blocked</span> : null}</div></header>
    <HarnessGraph items={items} />
    <section aria-labelledby="registered-services"><div className="services-section-title"><div><p className="eyebrow">Registry</p><h2 id="registered-services">Registered services</h2></div><span>{items.length} total</span></div><ServiceBoard items={items} note={state.service_board.note} /></section>
  </div>;
}
