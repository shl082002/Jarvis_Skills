import assert from "node:assert/strict";
import test from "node:test";
import { interactionControls } from "../src/lib/interactionView.ts";
import type { NeedsYouRequest } from "../src/types.ts";

const request = (kind: "question" | "approval", state: NeedsYouRequest["state"]): NeedsYouRequest => ({
  id: "R-1", mission_id: "M-1", provider_request_id: "rpc-1", turn_id: "turn-1", item_id: "item-1",
  kind, state, created_at: "2026-08-19T00:00:00Z", updated_at: "2026-08-19T00:00:00Z",
});

test("question Continue and approval authority remain visibly disjoint", () => {
  assert.equal(interactionControls(request("question", "pending")).primary, "Continue");
  assert.equal(interactionControls(request("approval", "pending")).primary, "Approve once");
});

test("only a pending non-busy request is actionable", () => {
  assert.equal(interactionControls(request("question", "pending")).disabled, false);
  assert.equal(interactionControls(request("question", "pending"), true).disabled, true);
  assert.equal(interactionControls(request("question", "sent")).disabled, true);
  assert.match(interactionControls(request("question", "sent")).status, /awaiting confirmation/);
  assert.match(interactionControls(request("question", "uncertain")).status, /preserved/);
});
