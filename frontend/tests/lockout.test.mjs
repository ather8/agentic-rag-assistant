import assert from "node:assert/strict";
import { test } from "node:test";
import { createLockout, LOCKOUT_MS, MAX_FAILURES, WINDOW_MS } from "../src/lockout.ts";

test("locks after ten wrong passwords, then recovers", () => {
  let time = 0;
  const lockout = createLockout(() => time);
  for (let i = 1; i < MAX_FAILURES; i++) lockout.recordFailure();
  assert.equal(lockout.retryAfter(), 0);
  lockout.recordFailure();
  assert.equal(lockout.retryAfter(), LOCKOUT_MS / 1000);
  time += LOCKOUT_MS;
  assert.equal(lockout.retryAfter(), 0);
});

test("old failures are forgotten", () => {
  let time = 0;
  const lockout = createLockout(() => time);
  for (let i = 1; i < MAX_FAILURES; i++) lockout.recordFailure();
  time += WINDOW_MS;
  lockout.recordFailure();
  assert.equal(lockout.retryAfter(), 0);
});
