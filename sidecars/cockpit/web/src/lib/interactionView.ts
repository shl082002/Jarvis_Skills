import type { NeedsYouRequest } from "../types";

export function interactionControls(item: NeedsYouRequest, busy = false) {
  const waiting = item.state === "pending";
  return {
    disabled: busy || !waiting,
    status: item.state === "queued" ? "Queued for Jarvis" : item.state === "sent" ? "Sent · awaiting confirmation" :
      item.state === "uncertain" ? "Connection uncertain · answer preserved" : item.state === "expired" ? "Request expired" :
      item.state === "resolved" ? "Confirmed by provider" : item.kind === "approval" ? "Decision required" : "Your answer is required",
    primary: item.kind === "approval" ? "Approve once" : "Continue",
  };
}
