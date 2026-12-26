import assert from "node:assert/strict";
import { test } from "node:test";
import { CACHE_MS, createLockout } from "../src/lockout.ts";

function setup(replies) {
  const calls = [];
  let time = 0;
  const lockout = createLockout({
    backend: "http://backend",
    apiKey: "key",
    now: () => time,
    fetch: async (url, init) => {
      calls.push(`${init.method} ${url}`);
      const reply = replies.shift();
      return reply === undefined
        ? new Response("", { status: 500 })
        : Response.json({ retry_after: reply });
    },
  });
  return { lockout, calls, wait: (ms) => (time += ms) };
}

test("remembers a lockout and a recent all-clear", async () => {
  const { lockout, calls, wait } = setup([0, 300]);
  assert.equal(await lockout.retryAfter(), 0);
  assert.equal(await lockout.retryAfter(), 0);
  assert.equal(calls.length, 1);
  wait(CACHE_MS);
  assert.equal(await lockout.retryAfter(), 300);
  assert.equal(await lockout.retryAfter(), 300);
  assert.deepEqual(calls, ["GET http://backend/auth/lockout", "GET http://backend/auth/lockout"]);
});

test("fails closed when the backend cannot be asked", async () => {
  const { lockout } = setup([]);
  await assert.rejects(lockout.retryAfter());
});
