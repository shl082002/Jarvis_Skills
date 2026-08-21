import assert from "node:assert/strict";
import test from "node:test";
import { normalizeServiceEnvironment } from "../src/lib/serviceEnvironment.ts";

test("normalizes the local-test registry value to the test presentation", () => {
  assert.equal(normalizeServiceEnvironment("local-test"), "test");
  assert.equal(normalizeServiceEnvironment(" LOCAL-TEST "), "test");
});

test("preserves actual local and live environments", () => {
  assert.equal(normalizeServiceEnvironment("local"), "local");
  assert.equal(normalizeServiceEnvironment("live"), "live");
  assert.equal(normalizeServiceEnvironment(undefined, "local"), "local");
});
