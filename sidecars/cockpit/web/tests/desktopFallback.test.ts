import assert from "node:assert/strict";
import test from "node:test";
import { desktopFallbackNotice, isHonestDesktopFallback } from "../src/lib/desktopFallback.ts";
import type { DesktopHandoff } from "../src/types.ts";

const handoff: DesktopHandoff = {
  mode: "new-desktop-task-fallback", same_thread_attachment: "unproven", seamless_takeover: false,
  project: { id: "ai-con", name: "AI_Con", working_root: "/worktree", repository_root: "/worktree/repo" },
  identity: { mission_id: "M-1", project_id: "ai-con", provider_thread_id: "t-1", current_turn_id: "u-1" },
  status: "interrupted", report: { status: "available", truth: "structured receipt available", receipt_id: "r-1" },
  continuation_prompt: "Continue as a NEW task", desktop: { requested: true, opened: true, error: "" },
};

test("accepts only the locked honest fallback contract", () => {
  assert.equal(isHonestDesktopFallback(handoff), true);
  assert.equal(isHonestDesktopFallback({ ...handoff, seamless_takeover: true } as unknown as DesktopHandoff), false);
});

test("copy distinguishes an opened folder from a recoverable prepared fallback", () => {
  assert.match(desktopFallbackNotice(handoff), /new task/);
  assert.match(desktopFallbackNotice({ ...handoff, desktop: { requested: true, opened: false, error: "missing" } }), /prepared/);
});
