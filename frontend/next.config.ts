import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    proxyTimeout: 90_000, // the model can be slow; the default is 30 s
    // src/proxy.ts buffers request bodies and silently cuts them at 10 MB by default.
    // A 10 MB file plus its multipart wrapping is slightly larger than that.
    proxyClientMaxBodySize: "11mb",
  },
  async rewrites() {
    // Only what the page needs is exposed.
    // src/proxy.ts asks for a password and adds the API key.
    // Rewrites ignore the HTTP method, so GET /api/documents (the list) is reachable too.
    return [
      { source: "/api/agent/ask", destination: `${backend}/agent/ask` },
      { source: "/api/documents", destination: `${backend}/documents` },
      { source: "/api/documents/:documentId", destination: `${backend}/documents/:documentId` },
      { source: "/api/sources/:chunkId", destination: `${backend}/sources/:chunkId` },
      { source: "/api/history", destination: `${backend}/history` },
      { source: "/api/history/export", destination: `${backend}/history/export` },
      { source: "/api/history/:historyId", destination: `${backend}/history/:historyId` },
    ];
  },
};

export default nextConfig;
