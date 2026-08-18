import type { JarvisPresenceView } from "../lib/missionState";

export function JarvisPresence({ presence }: { presence: JarvisPresenceView }) {
  return (
    <section className={`jarvis-presence cognition-strip jarvis-presence--${presence.state}`} aria-labelledby="jarvis-state">
      <div className="jarvis-orb cognition-strip__orb" aria-hidden="true">
        <span className="jarvis-orb__core" />
        <span className="jarvis-orb__ring jarvis-orb__ring--one" />
        <span className="jarvis-orb__ring jarvis-orb__ring--two" />
      </div>
      <div className="cognition-strip__copy">
        <p>Jarvis cognition</p>
        <h2 id="jarvis-state">{presence.label}</h2>
        <span>{presence.copy}</span>
      </div>
    </section>
  );
}
