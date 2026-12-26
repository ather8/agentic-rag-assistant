import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { createLockout } from "./lockout";

// HTTP Basic auth with two shared passwords: APP_PASSWORD can do everything, the optional
// DEMO_PASSWORD can read and ask questions only. The backend's API key is added here on the
// server, so the browser never sees it. This is not user accounts.
// No matcher on purpose: every request is checked.

let lockout: ReturnType<typeof createLockout> | undefined;

const digest = (value: string) => createHash("sha256").update(value).digest();

function passwordMatches(header: string | null, expected: string) {
  const [scheme, encoded] = (header ?? "").split(" ");
  if (scheme?.toLowerCase() !== "basic" || !encoded) return false;
  const decoded = Buffer.from(encoded, "base64").toString("utf-8");
  const colon = decoded.indexOf(":");
  if (colon === -1) return false; // the user name is ignored
  return timingSafeEqual(digest(decoded.slice(colon + 1)), digest(expected));
}

// Browsers resend Basic credentials by themselves, so another website could make the
// browser post here. Refuse writes that did not come from this site.
function crossSite(request: NextRequest) {
  if (request.method === "GET" || request.method === "HEAD") return false;
  const site = request.headers.get("sec-fetch-site");
  if (site) return site !== "same-origin" && site !== "none";
  const origin = request.headers.get("origin");
  if (!origin) return false; // not a browser
  return URL.parse(origin)?.host !== request.headers.get("host");
}

// Everything not listed here is refused to the demo password
function demoMay(request: NextRequest) {
  if (request.method === "GET" || request.method === "HEAD") return true;
  return request.method === "POST" && request.nextUrl.pathname === "/api/agent/ask";
}

const signInRequired = () =>
  new NextResponse("Sign in required.", {
    status: 401,
    headers: { "WWW-Authenticate": 'Basic realm="Agentic RAG", charset="UTF-8"' },
  });

const locked = (wait: number) =>
  new NextResponse("Too many wrong passwords. Try again later.", {
    status: 429,
    headers: { "Retry-After": String(wait) },
  });

export async function proxy(request: NextRequest) {
  const password = process.env.APP_PASSWORD;
  const demoPassword = process.env.DEMO_PASSWORD;
  const apiKey = process.env.API_KEY;
  // A missing or muddled setting must never leave the site open
  if (!password || !apiKey || demoPassword === password) {
    return new NextResponse(
      "APP_PASSWORD and API_KEY must be set, and DEMO_PASSWORD must differ from APP_PASSWORD.",
      { status: 503 },
    );
  }
  // The browser's first visit sends nothing, which is not a guess
  const authorization = request.headers.get("authorization");
  if (!authorization) return signInRequired();

  const isAdmin = passwordMatches(authorization, password);
  const isDemo = !!demoPassword && passwordMatches(authorization, demoPassword);
  lockout ??= createLockout({
    backend: process.env.BACKEND_URL ?? "http://127.0.0.1:8000",
    apiKey,
  });
  try {
    // Even the right password waits, or guessing could simply carry on
    const wait = await lockout.retryAfter();
    if (wait) return locked(wait);
    if (!isAdmin && !isDemo) {
      const after = await lockout.recordFailure();
      return after ? locked(after) : signInRequired();
    }
  } catch {
    return new NextResponse("Sign-in is unavailable. Try again shortly.", { status: 503 });
  }
  if (crossSite(request)) {
    return new NextResponse("Cross-site request refused.", { status: 403 });
  }
  if (!isAdmin && !demoMay(request)) {
    return NextResponse.json({ detail: "The demo password is read-only." }, { status: 403 });
  }
  if (request.nextUrl.pathname === "/api/role") {
    return NextResponse.json({ readOnly: !isAdmin });
  }

  const headers = new Headers(request.headers);
  headers.delete("authorization"); // the backend has no use for the password
  headers.delete("x-api-key");
  if (request.nextUrl.pathname.startsWith("/api/")) headers.set("x-api-key", apiKey);
  return NextResponse.next({ request: { headers } });
}
