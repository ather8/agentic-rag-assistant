import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    proxyTimeout: 90_000, // the model can be slow; the default is 30 s
  },
  async rewrites() {
    // Only what the page needs is exposed. Delete and upload stay unreachable from here.
    return [{ source: "/api/agent/ask", destination: `${backend}/agent/ask` }];
  },
};

export default nextConfig;
