import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import test from "node:test";
import { FLEET_PORTRAITS, getFleetPortrait, normalizeFleetAgentId } from "../src/lib/fleetPortraits.ts";

const expected = {
  "dum-e": "/assets/jarvis/fleet/dum-e.png",
  edith: "/assets/jarvis/fleet/edith.png",
  friday: "/assets/jarvis/fleet/friday.png",
  happy: "/assets/jarvis/fleet/happy.png",
  jarvis: "/assets/jarvis/fleet/jarvis.png",
  jocasta: "/assets/jarvis/fleet/jocasta.png",
  pepper: "/assets/jarvis/fleet/pepper.png",
  u: "/assets/jarvis/fleet/u.png",
};

test("portrait registry contains exactly the eight approved fleet identities", () => {
  assert.deepEqual(FLEET_PORTRAITS, expected);
});

test("portrait lookup trims and lowercases agent identity", () => {
  assert.equal(normalizeFleetAgentId("  FRIDAY "), "friday");
  assert.equal(getFleetPortrait("  JoCaStA "), expected.jocasta);
});

test("portrait selection is status independent", () => {
  for (const status of [undefined, "ready", "running", "waiting_for_user", "failed", "unknown"]) assert.equal(getFleetPortrait("friday", status), expected.friday);
});

test("blank and unknown identities do not resolve to canonical image portraits", () => {
  assert.equal(getFleetPortrait(""), null);
  assert.equal(getFleetPortrait("thor"), null);
  assert.equal(getFleetPortrait(" U "), expected.u);
});

test("all registered public portrait files exist", () => {
  for (const path of Object.values(FLEET_PORTRAITS)) assert.equal(existsSync(resolve(process.cwd(), `public${path}`)), true, path);
});

test("RoleSigil retains the generic vector fallback", () => {
  const source = readFileSync(resolve(process.cwd(), "src/components/RoleSigil.tsx"), "utf8");
  assert.match(source, /VECTOR_PORTRAITS\[normalized\]\s*\?\?/);
});
