import type { DesktopHandoff } from "../types";

export function desktopFallbackNotice(handoff: DesktopHandoff): string {
  if (handoff.desktop.opened) return "Opened the exact project in Codex Desktop. Paste the continuation prompt into a new task.";
  if (handoff.desktop.requested && handoff.desktop.error) return "Desktop could not be opened. The exact handoff is prepared below.";
  return "The exact handoff is prepared below for a new Codex Desktop task.";
}

export function isHonestDesktopFallback(handoff: DesktopHandoff): boolean {
  return handoff.mode === "new-desktop-task-fallback"
    && handoff.same_thread_attachment === "unproven"
    && handoff.seamless_takeover === false;
}
