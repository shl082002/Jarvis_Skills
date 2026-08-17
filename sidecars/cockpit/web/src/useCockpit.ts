import { useEffect, useState } from "react";
import type { CockpitState } from "./types";
import { CockpitSocketTransport } from "./socketTransport";

function wsUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/api/stream`;
}

export function useCockpit(): CockpitState | null {
  const [state, setState] = useState<CockpitState | null>(null);

  useEffect(() => {
    let cancelled = false;
    const pull = () => {
      void fetch("/api/state")
        .then((r) => r.json())
        .then((next: CockpitState) => {
          if (!cancelled) {
            setState(next);
          }
        })
        .catch(() => undefined);
    };
    pull();
    const transport = new CockpitSocketTransport<CockpitState>({
      url: wsUrl(),
      makeSocket: (url) => new WebSocket(url),
      pull,
      accept: (next) => {
        if (!cancelled) setState(next);
      },
    }).start();
    window.addEventListener("jarvis-refresh", pull);
    const poll = window.setInterval(pull, 4000);
    return () => {
      cancelled = true;
      transport.dispose();
      window.removeEventListener("jarvis-refresh", pull);
      window.clearInterval(poll);
    };
  }, []);

  return state;
}
