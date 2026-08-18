import assert from "node:assert/strict";
import test from "node:test";
import { buildActiveProductRoutes } from "../src/lib/productTopology.ts";
import { deriveStateFreshness, toProductFlow } from "../src/lib/systemCognition.ts";
import type { ServiceItem } from "../src/types.ts";

const service = (name: string): ServiceItem => ({ name, status: "up", detail: "", port: 4000, role: "web", environment: "local" });

test("freshness includes twelve-second boundary and marks older state stale", () => {
  const now = Date.parse("2026-08-18T12:00:12.000Z");
  assert.deepEqual(deriveStateFreshness("2026-08-18T12:00:00.000Z", now), { state: "fresh", ageMs: 12000 });
  assert.deepEqual(deriveStateFreshness("2026-08-18T11:59:59.999Z", now), { state: "stale", ageMs: 12001 });
});

test("freshness rejects invalid input and clamps future timestamps fresh", () => {
  assert.deepEqual(deriveStateFreshness("not-a-date", 100), { state: "unavailable", ageMs: null });
  assert.deepEqual(deriveStateFreshness("", 100), { state: "unavailable", ageMs: null });
  assert.deepEqual(deriveStateFreshness("2026-08-18T12:00:13.000Z", Date.parse("2026-08-18T12:00:12.000Z")), { state: "fresh", ageMs: 0 });
});

test("product flow has three initialized nodes and two valid endpoint edges", () => {
  const route = buildActiveProductRoutes([service("concierge-website"), service("concierge-proxy")])[0];
  const flow = toProductFlow(route, true);
  assert.equal(flow.nodes.length, 3);
  assert.equal(flow.edges.length, 2);
  const ids = new Set(flow.nodes.map(({ id }) => id));
  assert.equal(flow.nodes.every((node) => node.initialWidth === 180 && node.initialHeight === 92), true);
  assert.equal(flow.edges.every((edge) => ids.has(edge.source) && ids.has(edge.target)), true);
  assert.deepEqual(flow.edges.map(({ id, source, target }) => ({ id, source, target })), route.edges.map(({ id, source, target }) => ({ id, source, target })));
});

test("stale flow keeps edge truth but stops active animation", () => {
  const route = buildActiveProductRoutes([service("corporate-frontend"), service("corporate-backend")])[0];
  assert.deepEqual(toProductFlow(route, true).edges.map(({ animated }) => animated), [true, false]);
  const stale = toProductFlow(route, false).edges;
  assert.deepEqual(stale.map(({ animated }) => animated), [false, false]);
  assert.deepEqual(stale.map(({ className }) => className), ["graph-edge graph-edge--active", "graph-edge graph-edge--configured"]);
});
