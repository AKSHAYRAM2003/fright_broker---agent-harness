import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The browser only talks to this site; the Python service stays on this machine.
  rewrites: async () => [
    { source: "/api/:path*", destination: `${process.env.HARNESS_API ?? "http://127.0.0.1:8010"}/api/:path*` },
  ],
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "happyrobot.b-cdn.net",
      },
    ],
  },
};

export default nextConfig;
