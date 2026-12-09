import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  distDir: process.env.NEEV_DEMO_DIST_DIR ?? ".next",
  // The Docker image runs the standalone server (infra/deploy).
  output: "standalone",
  /* config options here */
  cacheComponents: true,
  // No dev badge: it covers the page in design screenshots.
  devIndicators: false,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
