import type { JarvisPresenceView } from "../lib/missionState";

export function JarvisPresence({ presence }: { presence: JarvisPresenceView }) {
  return (
    <section className={`jarvis-presence jarvis-presence--${presence.state}`} aria-labelledby="jarvis-state">
      <div className="jarvis-orb" aria-hidden="true">
        <span className="jarvis-orb__core" />
        <span className="jarvis-orb__ring jarvis-orb__ring--one" />
        <span className="jarvis-orb__ring jarvis-orb__ring--two" />
      </div>
      <div>
        <p className="eyebrow">Jarvis status</p>
        <h2 id="jarvis-state" className="mt-2 text-[clamp(1.7rem,3vw,2.8rem)] font-medium tracking-[-0.035em]">{presence.label}</h2>
        <p className="mt-2 max-w-[32rem] text-sm text-[#8b95a8] sm:text-base">{presence.copy}</p>
      </div>
    </section>
  );
}
