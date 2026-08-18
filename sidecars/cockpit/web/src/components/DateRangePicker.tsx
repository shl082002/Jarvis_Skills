import { useEffect, useMemo, useRef, useState } from "react";
import { HiChevronLeft, HiChevronRight, HiOutlineCalendarDays } from "react-icons/hi2";

const WEEKDAYS = ["S", "M", "T", "W", "T", "F", "S"];
const iso = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const monthStart = (date: Date) => new Date(date.getFullYear(), date.getMonth(), 1);
const shiftMonth = (date: Date, amount: number) => new Date(date.getFullYear(), date.getMonth() + amount, 1);
const pretty = (value: string) => value ? new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(new Date(`${value}T12:00:00`)) : "";

function monthDays(month: Date) {
  const leading = month.getDay();
  const count = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  return Array.from({ length: 42 }, (_, index) => {
    const day = index - leading + 1;
    return day > 0 && day <= count ? new Date(month.getFullYear(), month.getMonth(), day) : null;
  });
}

function CalendarMonth({ month, start, end, onSelect }: { month: Date; start: string; end: string; onSelect: (value: string) => void }) {
  const days = useMemo(() => monthDays(month), [month]);
  const title = new Intl.DateTimeFormat(undefined, { month: "long", year: "numeric" }).format(month);
  return <section className="date-range__month" aria-label={title}><h3>{title}</h3><div className="date-range__weekdays" aria-hidden="true">{WEEKDAYS.map((day, index) => <span key={`${day}-${index}`}>{day}</span>)}</div><div className="date-range__days">{days.map((date, index) => {
    if (!date) return <span key={`blank-${index}`} />;
    const value = iso(date); const edge = value === start || value === end; const within = Boolean(start && end && value > start && value < end); const today = value === iso(new Date());
    return <button key={value} type="button" className={`${edge ? "date-range__day--edge" : ""} ${within ? "date-range__day--within" : ""} ${today ? "date-range__day--today" : ""}`} aria-label={new Intl.DateTimeFormat(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" }).format(date)} aria-pressed={edge || within} onClick={() => onSelect(value)}>{date.getDate()}</button>;
  })}</div></section>;
}

export function DateRangePicker({ start, end, onChange }: { start: string; end: string; onChange: (start: string, end: string) => void }) {
  const [open, setOpen] = useState(true);
  const [view, setView] = useState(() => monthStart(start ? new Date(`${start}T12:00:00`) : new Date()));
  const rootRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => { if (!rootRef.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", outside); document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("mousedown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);
  const select = (value: string) => {
    if (!start || end) onChange(value, "");
    else if (value < start) onChange(value, start);
    else onChange(start, value);
  };
  const summary = start ? end ? `${pretty(start)} — ${pretty(end)}` : `${pretty(start)} — choose end` : "Choose date range";
  return <div ref={rootRef} className="date-range"><button type="button" className="date-range__trigger" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen((current) => !current)}><HiOutlineCalendarDays aria-hidden="true"/><span>{summary}</span></button>{open ? <div className="date-range__popover" role="dialog" aria-label="Custom date range"><header><div><p>Custom range</p><strong>{summary}</strong></div><div className="date-range__nav"><button type="button" aria-label="Previous month" onClick={() => setView((month) => shiftMonth(month, -1))}><HiChevronLeft /></button><button type="button" aria-label="Next month" onClick={() => setView((month) => shiftMonth(month, 1))}><HiChevronRight /></button></div></header><div className="date-range__calendars"><CalendarMonth month={view} start={start} end={end} onSelect={select}/><CalendarMonth month={shiftMonth(view, 1)} start={start} end={end} onSelect={select}/></div><footer><button type="button" onClick={() => onChange("", "")}>Clear</button><span aria-live="polite">{summary}</span><button type="button" className="date-range__apply" onClick={() => setOpen(false)}>Apply</button></footer></div> : null}</div>;
}
