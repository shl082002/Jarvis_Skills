import { NavLink, Outlet } from "react-router-dom";
import { HiOutlineMap, HiOutlineQueueList, HiOutlineServer } from "react-icons/hi2";
import { deriveJarvisPresence } from "../lib/missionState";
import { ModeSwitch } from "./ModeSwitch";
import type { CockpitState } from "../types";

const NAV = [
  { to: "/", label: "Board", icon: HiOutlineMap, end: true },
  { to: "/runs", label: "Runs", icon: HiOutlineQueueList, end: false },
  { to: "/services", label: "Services", icon: HiOutlineServer, end: false },
] as const;

export function Shell({ state }: { state: CockpitState }) {
  const presence = deriveJarvisPresence(state);
  return (
    <div className="flex h-[100dvh] w-[100vw] overflow-hidden bg-[#090d14]">
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="sidebar__wordmark" title="Jarvis" aria-label="Jarvis" onPointerMove={(event) => {
          const bounds = event.currentTarget.getBoundingClientRect();
          event.currentTarget.style.setProperty("--shine-x", `${((event.clientX - bounds.left) / bounds.width) * 100}%`);
        }} onPointerLeave={(event) => event.currentTarget.style.removeProperty("--shine-x")}>
          <svg className="sidebar__wordmark-neural" viewBox="0 0 200 76" preserveAspectRatio="none" aria-hidden="true">
            <path d="M0 16H34L48 30H74" />
            <path d="M0 60H28L43 45H70" />
            <path d="M200 14H165L151 28H128" />
            <path d="M200 62H171L154 45H130" />
            <path d="M20 38H57M143 38H180" />
            <g><circle cx="34" cy="16" r="2" /><circle cx="48" cy="30" r="1.6" /><circle cx="28" cy="60" r="2" /><circle cx="43" cy="45" r="1.6" /><circle cx="165" cy="14" r="2" /><circle cx="151" cy="28" r="1.6" /><circle cx="171" cy="62" r="2" /><circle cx="154" cy="45" r="1.6" /></g>
          </svg>
          <span className="sidebar__wordmark-text" data-text="Jarvis">Jarvis</span>
        </div>
        <nav className="sidebar__nav flex flex-col gap-2">
          {NAV.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `sidebar__link ${isActive ? "sidebar__link--active" : ""}`}>
              <item.icon className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar__harness" title="AI_Con local development harness">
          <span className="sidebar__harness-kicker">Harness</span>
          <span className="sidebar__harness-name">Local · 5679</span>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="mission-header">
          <div className="min-w-0">
            <p className="principal-signature">Sahil Verma</p>
            <h1 className="truncate text-[clamp(1rem,2.1vh,1.35rem)] font-medium tracking-[0.04em]">Mission Control</h1>
          </div>
          <div className="flex shrink-0 items-center gap-3 sm:gap-5">
            <div className="hidden items-center gap-2 text-xs text-[#7f8ba0] sm:flex" aria-label={`System health: ${presence.label}`}>
              {presence.label}
            </div>
            <ModeSwitch current={state.mode} />
          </div>
        </header>
        <main className="mission-scroll min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-7 sm:py-7">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
