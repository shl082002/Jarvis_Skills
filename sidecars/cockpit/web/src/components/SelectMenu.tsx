import { useEffect, useId, useRef, useState } from "react";
import { HiCheck, HiChevronDown } from "react-icons/hi2";

export type SelectOption = { value: string; label: string };

export function SelectMenu({ label, value, options, onChange, className = "" }: { label: string; value: string; options: SelectOption[]; onChange: (value: string) => void; className?: string }) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const listboxId = useId();
  const selectedIndex = Math.max(0, options.findIndex((option) => option.value === value));
  const selected = options[selectedIndex] ?? options[0];

  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => { if (!rootRef.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") { setOpen(false); triggerRef.current?.focus(); } };
    document.addEventListener("mousedown", outside); document.addEventListener("keydown", escape);
    const frame = requestAnimationFrame(() => optionRefs.current[selectedIndex]?.focus());
    return () => { cancelAnimationFrame(frame); document.removeEventListener("mousedown", outside); document.removeEventListener("keydown", escape); };
  }, [open, selectedIndex]);

  const choose = (next: string) => { onChange(next); setOpen(false); requestAnimationFrame(() => triggerRef.current?.focus()); };
  const move = (event: React.KeyboardEvent, index: number) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === "Home" ? 0 : event.key === "End" ? options.length - 1 : (index + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
    optionRefs.current[next]?.focus();
  };

  return <div ref={rootRef} className={`select-menu ${className}`}>
    <button ref={triggerRef} type="button" className="select-menu__trigger" aria-label={`${label}: ${selected?.label ?? value}`} aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? listboxId : undefined} onClick={() => setOpen((current) => !current)} onKeyDown={(event) => { if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); setOpen(true); } }}>
      <span>{selected?.label ?? value}</span><HiChevronDown className={open ? "select-menu__chevron--open" : ""} aria-hidden="true" />
    </button>
    {open ? <div id={listboxId} className="select-menu__list" role="listbox" aria-label={label}>{options.map((option, index) => <button key={option.value} ref={(element) => { optionRefs.current[index] = element; }} type="button" className={`select-menu__option ${option.value === value ? "select-menu__option--active" : ""}`} role="option" aria-selected={option.value === value} onKeyDown={(event) => move(event, index)} onClick={() => choose(option.value)}><span>{option.label}</span>{option.value === value ? <HiCheck aria-hidden="true" /> : null}</button>)}</div> : null}
  </div>;
}
