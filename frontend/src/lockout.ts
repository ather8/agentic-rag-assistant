// Wrong passwords are counted by the backend, in the database, so every server instance
// shares one count. One counter for everyone: the only address the proxy sees is a header
// the caller can make up.

export const CACHE_MS = 5_000;

type Options = { backend: string; apiKey: string; fetch?: typeof fetch; now?: () => number };

export function createLockout({ backend, apiKey, fetch: send = fetch, now = Date.now }: Options) {
  let lockedUntil = 0;
  let openUntil = 0;

  const secondsLeft = () => Math.max(0, Math.ceil((lockedUntil - now()) / 1000));

  async function call(method: "GET" | "POST", path: string) {
    const response = await send(`${backend}${path}`, {
      method,
      headers: { "x-api-key": apiKey },
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });
    // Fail closed: without the count, nobody gets in
    if (!response.ok) throw new Error(`Lockout check failed (${response.status}).`);
    const { retry_after: wait } = (await response.json()) as { retry_after: number };
    if (wait > 0) {
      lockedUntil = now() + wait * 1000;
      openUntil = 0;
    }
    return wait;
  }

  return {
    /** Seconds left on the lockout, or 0. "Not locked" is remembered for a few seconds. */
    async retryAfter() {
      if (secondsLeft()) return secondsLeft();
      if (now() < openUntil) return 0;
      const wait = await call("GET", "/auth/lockout");
      if (wait === 0) openUntil = now() + CACHE_MS;
      return wait;
    },
    recordFailure: () => call("POST", "/auth/failures"),
  };
}
