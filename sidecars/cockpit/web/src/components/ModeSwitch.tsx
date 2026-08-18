import { useEffect, useRef, useState } from "react";
import { HiCheck, HiChevronDown } from "react-icons/hi2";
import { postJson } from "../lib/api";
import { INK } from "../lib/ink";

const MODES = ["discuss", "plan", "build"] as const;

export function ModeSwitch({ current }: { current: string }) {
  const selected = MODES.includes(current as (typeof MODES)[number]) ? current : "discuss";
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const closeOutside = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open]);

  const choose = (mode: string) => {
    setOpen(false);
    if (mode === selected) return;
    setBusy(true);
    setErr("");
    void postJson("/api/mode", { mode })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };

  return (
    <div ref={rootRef} className="mode-picker">
      <button
        type="button"
        className={`mode-control border ${INK.line}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Operating mode: ${selected}`}
        disabled={busy}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="mode-control__signal" aria-hidden="true" />
        <span className="mode-control__value">{busy ? "Updating" : selected}</span>
        <HiChevronDown className={`mode-control__chevron ${open ? "mode-control__chevron--open" : ""}`} aria-hidden="true" />
      </button>
      {open ? (
        <div className="mode-menu" role="listbox" aria-label="Operating mode">
          <p className="mode-menu__label">Operating mode</p>
          {MODES.map((mode) => (
            <button
              key={mode}
              type="button"
              role="option"
              aria-selected={selected === mode}
              className={`mode-menu__option ${selected === mode ? "mode-menu__option--active" : ""}`}
              onClick={() => choose(mode)}
            >
              <span>{mode}</span>
              {selected === mode ? <HiCheck className="h-4 w-4" aria-hidden="true" /> : null}
            </button>
          ))}
        </div>
      ) : null}
      {err ? <p role="alert" className={`max-w-[40vw] text-[0.6rem] ${INK.wait}`}>{err}</p> : null}
    </div>
  );
}
