import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { createLockout } from "./lockout";

// One password for the whole site (HTTP Basic auth), then the backend's API key is
// added here on the server, so the browser never sees it. This is not user accounts.
// No matcher on purpose: every request is checked.

const lockout = createLockout();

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

export function proxy(request: NextRequest) {
  const password = process.env.APP_PASSWORD;
  const apiKey = process.env.API_KEY;
  // A missing setting must never leave the site open
  if (!password || !apiKey) {
    return new NextResponse("APP_PASSWORD and API_KEY must be set.", { status: 503 });
  }
  // Even the right password waits, or guessing could simply carry on
  const wait = lockout.retryAfter();
  if (wait) {
    return new NextResponse("Too many wrong passwords. Try again later.", {
      status: 429,
      headers: { "Retry-After": String(wait) },
    });
  }
  const authorization = request.headers.get("authorization");
  if (!passwordMatches(authorization, password)) {
    // The browser's first visit sends nothing, which is not a guess
    if (authorization) lockout.recordFailure();
    return new NextResponse("Sign in required.", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="Agentic RAG", charset="UTF-8"' },
    });
  }
  if (crossSite(request)) {
    return new NextResponse("Cross-site request refused.", { status: 403 });
  }

  const headers = new Headers(request.headers);
  headers.delete("authorization"); // the backend has no use for the password
  headers.delete("x-api-key");
  if (request.nextUrl.pathname.startsWith("/api/")) headers.set("x-api-key", apiKey);
  return NextResponse.next({ request: { headers } });
}
