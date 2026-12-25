import type { NextConfig } from "next";
const config: NextConfig = {
  outputFileTracingRoot: process.cwd(),
  devIndicators: false,
  poweredByHeader: false,
  experimental: { cpus: 2 },
  async rewrites() {
    if (process.env.TWIGGY_SINGLE_SERVICE !== "1") return [];
    return ["/health", "/ready", "/mcp"].map((path) => ({
      source: path,
      destination: "http://127.0.0.1:8000" + path,
    }));
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          {
            key: "Content-Security-Policy",
            value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
          },
          { key: "Referrer-Policy", value: "same-origin" },
        ],
      },
    ];
  },
};
export default config;
