import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    proxyTimeout: 90_000, // the model can be slow; the default is 30 s
  },
  async rewrites() {
    // Only what the page needs is exposed; deleting documents stays unreachable from here.
    // There is no authentication yet, so run this on your own machine only.
    // Rewrites ignore the HTTP method, so GET /api/documents (the list) is reachable too.
    return [
      { source: "/api/agent/ask", destination: `${backend}/agent/ask` },
      { source: "/api/documents", destination: `${backend}/documents` },
    ];
  },
};

export default nextConfig;
