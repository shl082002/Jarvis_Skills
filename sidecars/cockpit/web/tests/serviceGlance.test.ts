import assert from "node:assert/strict";
import test from "node:test";
import { buildServiceGlance } from "../src/lib/serviceGlance.ts";
import type { ServiceItem } from "../src/types.ts";

const service = (name: string, status: string, extra: Partial<ServiceItem> = {}): ServiceItem => ({ name, status, detail: "", ...extra });

test("service glance ranks status then cockpit priority connects and lexical without mutation", () => {
  const source = [service("z-down", "down"), service("z-up", "up"), service("beta", "listening"), service("alpha", "mystery"), service("ai-con-cockpit-api", "unknown"), service("ai-con-cockpit-ui", "unknown"), service("blocked", "blocked")];
  const names = source.map(({ name }) => name);
  const glance = buildServiceGlance(source);
  assert.deepEqual(glance.items.map(({ name }) => name), ["blocked", "ai-con-cockpit-ui", "ai-con-cockpit-api", "alpha"]);
  assert.deepEqual(source.map(({ name }) => name), names);
  assert.equal(glance.omitted, 3);
});

test("within equal rank a declared connection precedes lexical peers", () => {
  const glance = buildServiceGlance([service("alpha", "up"), service("zeta", "up", { connects: "alpha" })]);
  assert.deepEqual(glance.items.map(({ name }) => name), ["zeta", "alpha"]);
});

test("edges require exact selected target and flow only for exact up endpoints", () => {
  const glance = buildServiceGlance([service("source", "up", { connects: "target" }), service("target", "up"), service("static", "down", { connects: "target" }), service("case", "up", { connects: "Target" })]);
  assert.deepEqual(glance.edges.find((edge) => edge.source === "source"), { source: "source", target: "target", destination: "target", flowing: true });
  assert.equal(glance.edges.find((edge) => edge.source === "static")?.flowing, false);
  assert.equal(glance.edges.find((edge) => edge.source === "case")?.target, null);
});

test("omitted connection target stays textual", () => {
  const glance = buildServiceGlance([service("blocked", "blocked", { connects: "sleeping" }), service("one", "unknown"), service("two", "up"), service("three", "up"), service("sleeping", "down")]);
  assert.deepEqual(glance.edges[0], { source: "blocked", target: null, destination: "sleeping", flowing: false });
  assert.equal(glance.omitted, 1);
});

test("empty and unavailable states are explicit", () => {
  assert.equal(buildServiceGlance(undefined).emptyReason, "unavailable");
  assert.equal(buildServiceGlance([]).emptyReason, "none");
});
