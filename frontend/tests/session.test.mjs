import assert from "node:assert/strict";
import { test } from "node:test";
import { createSession, readSession, SESSION_SECONDS } from "../src/session.ts";

test("accepts its own sessions until they expire", () => {
  const token = createSession("demo", "secret", 0);
  assert.equal(readSession(token, "secret", 0), "demo");
  assert.equal(readSession(token, "secret", SESSION_SECONDS * 1000), null);
});

test("refuses edited, foreign and missing tokens", () => {
  const token = createSession("demo", "secret", 0);
  assert.equal(readSession(token.replace("demo", "admin"), "secret", 0), null);
  assert.equal(readSession(token, "another secret", 0), null);
  assert.equal(readSession(undefined, "secret", 0), null);
});
