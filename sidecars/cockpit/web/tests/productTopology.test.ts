import assert from "node:assert/strict";
import test from "node:test";
import { buildActiveProductRoutes } from "../src/lib/productTopology.ts";
import type { ServiceItem } from "../src/types.ts";
const service = (name: string, status = "up", extra: Partial<ServiceItem> = {}): ServiceItem => ({ name, status, detail: `${name} detail`, port: 4000, role: "web", environment: "local", ...extra });

test("a route appears when either exact product core is up", () => {
  assert.deepEqual(buildActiveProductRoutes([service("concierge-website")]).map(({ id }) => id), ["b2c"]);
  assert.deepEqual(buildActiveProductRoutes([service("concierge-proxy")]).map(({ id }) => id), ["b2c"]);
  assert.deepEqual(buildActiveProductRoutes([service("corporate-backend")]).map(({ id }) => id), ["corporate"]);
  assert.equal(buildActiveProductRoutes([service("concierge-website", "down"), service("concierge-proxy", "blocked")]).length, 0);
});
test("both routes are deterministic concierge then corporate and unrelated services excluded", () => {
  const source = [service("admin"), service("corporate-backend"), service("concierge-proxy"), service("corporate-frontend"), service("concierge-website"), service("ai-con-cockpit-ui")]; const names = source.map(({ name }) => name);
  const routes = buildActiveProductRoutes(source);
  assert.deepEqual(routes.map(({ id }) => id), ["b2c", "corporate"]);
  assert.deepEqual(routes.map(({ title }) => title), ["B2C · Local", "Corporate · Local"]);
  assert.equal(routes.flatMap(({ nodes }) => nodes).some(({ id }) => id === "admin" || id.includes("cockpit")), false);
  assert.deepEqual(source.map(({ name }) => name), names);
});
test("real nodes preserve exact status port role and configured test edge stays static", () => {
  const route = buildActiveProductRoutes([service("corporate-frontend", "up", { port: 5173, role: "frontend" }), service("corporate-backend", "up", { port: 9000, role: "api" })])[0];
  assert.deepEqual(route.nodes.slice(0, 2).map(({ status, role, endpoint, synthetic }) => ({ status, role, endpoint, synthetic })), [{ status: "up", role: "frontend", endpoint: "127.0.0.1:5173", synthetic: false }, { status: "up", role: "api", endpoint: "127.0.0.1:9000", synthetic: false }]);
  assert.deepEqual(route.edges.map(({ state }) => state), ["active", "configured"]);
});
test("only adjacent observed up cores produce an active edge", () => {
  const partial = buildActiveProductRoutes([service("concierge-website")])[0];
  assert.deepEqual(partial.nodes.map(({ status }) => status), ["up", "unobserved", "configured"]);
  assert.deepEqual(partial.edges.map(({ state }) => state), ["idle", "configured"]);
  const full = buildActiveProductRoutes([service("concierge-website"), service("concierge-proxy")])[0];
  assert.deepEqual(full.edges.map(({ state }) => state), ["active", "configured"]);
});

test("blocked observed core remains truthful without exposing unrelated routes", () => {
  const route = buildActiveProductRoutes([service("corporate-frontend"), service("corporate-backend", "blocked"), service("admin")])[0];
  assert.deepEqual(route.edges.map(({ state }) => state), ["blocked", "blocked"]);
  assert.equal(route.nodes.some(({ id }) => id === "admin"), false);
});

test("B2C test services use local test-plane upstream metadata", () => {
  const route = buildActiveProductRoutes([service("concierge-website"), service("concierge-proxy", "up", { upstream: "Hotel APIs", upstream_env: "test", upstream_url: "http://test.example" })])[0];
  assert.deepEqual(route.edges.map(({ state }) => state), ["active", "configured"]);
  const shared = route.nodes.at(-1)!;
  assert.deepEqual({ label: shared.label, role: shared.role, endpoint: shared.endpoint, status: shared.status, environment: shared.environment, detail: shared.detail, synthetic: shared.synthetic }, { label: "Configured Test Services", role: "local test plane", endpoint: "Hotel APIs · not observed", status: "configured", environment: "test", detail: "http://test.example", synthetic: true });
});

test("presents a configured local-test upstream as test", () => {
  const route = buildActiveProductRoutes([
    service("concierge-proxy", "up", { upstream: "Hotel APIs", upstream_env: "local-test", upstream_url: "http://test.example" }),
  ])[0];
  assert.equal(route.nodes.at(-1)?.environment, "test");
});

test("B2C uses the observed local shared service on its registered 8080 route", () => {
  const route = buildActiveProductRoutes([
    service("concierge-website"),
    service("concierge-proxy", "up", { port: 8000, role: "api", upstream: "Shared Microservices", upstream_env: "local-test", upstream_url: "http://127.0.0.1:8080" }),
    service("shared-service", "up", { port: 8080, role: "shared-api", environment: "test" }),
  ])[0];
  const shared = route.nodes.at(-1)!;
  assert.deepEqual({ label: shared.label, status: shared.status, environment: shared.environment, role: shared.role, endpoint: shared.endpoint, synthetic: shared.synthetic }, { label: "Local Shared Services", status: "up", environment: "local", role: "shared-api", endpoint: "127.0.0.1:8080", synthetic: false });
  assert.deepEqual(route.edges.map(({ state }) => state), ["active", "active"]);
});

test("a live local shared service does not replace Corporate configured test services", () => {
  const route = buildActiveProductRoutes([
    service("corporate-backend", "up", { upstream_env: "test", upstream_url: "https://testservices.example" }),
    service("shared-service", "up", { port: 8080, role: "shared-api" }),
  ])[0];
  assert.equal(route.nodes.at(-1)!.label, "Configured Test Services");
  assert.equal(route.nodes.at(-1)!.status, "configured");
  assert.equal(route.edges.at(-1)!.state, "configured");
});
