import type { NextConfig } from "next";

// In production set API_PROXY_TARGET to the backend origin, for example
// https://api.claimshield.example. Local development defaults to localhost.
const apiTarget = process.env.API_PROXY_TARGET || "http://localhost:8000";

const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiTarget}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
