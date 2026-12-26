// A signed session cookie: "role.expiry.signature". No server-side store, so it works on
// any instance. Changing APP_PASSWORD or API_KEY ends every session.

import { createHmac, timingSafeEqual } from "node:crypto";

export type Role = "admin" | "demo";

export const SESSION_COOKIE = "ks_session";
export const SESSION_SECONDS = 8 * 60 * 60;

const sign = (value: string, secret: string) =>
  createHmac("sha256", secret).update(value).digest("base64url");

export function createSession(role: Role, secret: string, now = Date.now()) {
  const value = `${role}.${Math.floor(now / 1000) + SESSION_SECONDS}`;
  return `${value}.${sign(value, secret)}`;
}

export function readSession(token: string | undefined, secret: string, now = Date.now()): Role | null {
  const [role, expires, signature, extra] = (token ?? "").split(".");
  if ((role !== "admin" && role !== "demo") || !signature || extra !== undefined) return null;
  const expected = Buffer.from(sign(`${role}.${expires}`, secret));
  const given = Buffer.from(signature);
  if (given.length !== expected.length || !timingSafeEqual(given, expected)) return null;
  return Number(expires) * 1000 > now ? role : null;
}
