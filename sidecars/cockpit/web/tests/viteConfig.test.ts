import assert from "node:assert/strict";
import test from "node:test";

test("source dev proxy carries HTTP and WebSocket traffic to the selected backend", async () => {
  process.env.COCKPIT_PORT = "5680";
  process.env.COCKPIT_WEB_PORT = "5679";
  const { default: config } = await import(`../vite.config.ts?test=${Date.now()}`);
  const resolved = typeof config === "function" ? config({ command: "serve", mode: "test" }) : config;
  const proxy = resolved.server?.proxy?.["/api"];
  assert.equal(resolved.server?.host, "127.0.0.1");
  assert.equal(resolved.server?.port, 5679);
  assert.equal(typeof proxy, "object");
  if (typeof proxy !== "object") throw new Error("proxy config missing");
  assert.equal(proxy.target, "http://127.0.0.1:5680");
  assert.equal(proxy.ws, true);
});
