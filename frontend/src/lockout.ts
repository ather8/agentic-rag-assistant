// One shared counter for wrong passwords. Not per address: the only address the proxy sees
// is a header the caller can make up. In memory, so a restart clears it.

export const MAX_FAILURES = 10;
export const WINDOW_MS = 5 * 60 * 1000;
export const LOCKOUT_MS = 5 * 60 * 1000;

export function createLockout(now: () => number = Date.now) {
  let failures: number[] = [];
  let lockedUntil = 0;
  return {
    /** Seconds left on the lockout, or 0 if not locked. */
    retryAfter: () => Math.max(0, Math.ceil((lockedUntil - now()) / 1000)),
    recordFailure() {
      const time = now();
      failures = failures.filter((t) => time - t < WINDOW_MS);
      failures.push(time);
      if (failures.length >= MAX_FAILURES) {
        lockedUntil = time + LOCKOUT_MS;
        failures = [];
      }
    },
  };
}
