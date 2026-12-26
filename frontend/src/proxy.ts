import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { createLockout } from "./lockout";
import { createSession, readSession, SESSION_COOKIE, SESSION_SECONDS, type Role } from "./session";

// Sign-in with two shared passwords: APP_PASSWORD can do everything, the optional
// DEMO_PASSWORD can read and ask questions only. The backend's API key is added here on the
// server, so the browser never sees it. The login page gets a signed,
// HttpOnly session cookie. This is not user accounts.
// No matcher on purpose: every request is checked.

let lockout: ReturnType<typeof createLockout> | undefined;

const digest = (value: string) => createHash("sha256").update(value).digest();

const passwordMatches = (given: string, expected: string) =>
  timingSafeEqual(digest(given), digest(expected));

// The browser sends the cookie by itself, so another website could try to make it post
// here. Refuse writes that did not come from this site.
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

const refuse = (status: number, detail: string, headers?: HeadersInit) =>
  NextResponse.json({ detail }, { status, headers });

const locked = (wait: number) =>
  refuse(429, "Too many wrong passwords. Try again later.", { "Retry-After": String(wait) });

type Settings = { password: string; demoPassword?: string; apiKey: string; secret: string };

function signedIn(request: NextRequest, role: Role, secret: string) {
  const response = NextResponse.json({ readOnly: role === "demo" });
  response.cookies.set(SESSION_COOKIE, createSession(role, secret), {
    httpOnly: true,
    sameSite: "lax",
    secure: request.nextUrl.protocol === "https:",
    path: "/",
    maxAge: SESSION_SECONDS,
  });
  return response;
}

async function logIn(request: NextRequest, { password, demoPassword, apiKey, secret }: Settings) {
  const body = await request.json().catch(() => null);
  // The demo button: no password to guess, so the lockout does not apply
  if (body?.demo === true) {
    return demoPassword ? signedIn(request, "demo", secret) : refuse(403, "The demo is off.");
  }
  const given = body?.password;
  if (typeof given !== "string" || !given) return refuse(400, "Enter a password.");

  lockout ??= createLockout({
    backend: process.env.BACKEND_URL ?? "http://127.0.0.1:8000",
    apiKey,
  });
  try {
    // Even the right password waits, or guessing could simply carry on
    const wait = await lockout.retryAfter();
    if (wait) return locked(wait);
    if (passwordMatches(given, password)) return signedIn(request, "admin", secret);
    if (demoPassword && passwordMatches(given, demoPassword)) {
      return signedIn(request, "demo", secret);
    }
    const after = await lockout.recordFailure();
    return after ? locked(after) : refuse(401, "Wrong password.");
  } catch {
    return refuse(503, "Sign-in is unavailable. Try again shortly.");
  }
}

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
  if (crossSite(request)) return refuse(403, "Cross-site request refused.");

  const secret = `${apiKey}\n${password}`;
  const path = request.nextUrl.pathname;
  const headers = new Headers(request.headers);
  headers.delete("x-api-key");
  headers.delete("authorization");
  headers.delete("cookie"); // the backend has no use for the session

  // The login page and its files are public; they hold nothing private
  if (path === "/login" || path.startsWith("/_next/") || path === "/favicon.ico") {
    return NextResponse.next({ request: { headers } });
  }
  if (path === "/api/login") {
    if (request.method === "POST") {
      return logIn(request, { password, demoPassword, apiKey, secret });
    }
    return NextResponse.json({ demo: !!demoPassword });
  }
  if (path === "/api/logout" && request.method === "POST") {
    const response = NextResponse.json({});
    response.cookies.delete(SESSION_COOKIE);
    return response;
  }

  let role = readSession(request.cookies.get(SESSION_COOKIE)?.value, secret);
  if (role === "demo" && !demoPassword) role = null; // the demo was switched off
  if (!role) {
    return path.startsWith("/api/")
      ? refuse(401, "Your session has ended. Reload the page to sign in.")
      : NextResponse.redirect(new URL("/login", request.url));
  }
  if (role === "demo" && !demoMay(request)) return refuse(403, "The demo password is read-only.");
  if (path === "/api/role") return NextResponse.json({ readOnly: role === "demo" });

  if (path.startsWith("/api/")) headers.set("x-api-key", apiKey);
  return NextResponse.next({ request: { headers } });
}
