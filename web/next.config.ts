import type { NextConfig } from "next";

// STATIC_EXPORT=1 builds plain files for GitHub Pages (the dashboard is client-only, so nothing is lost).
// Static export does not support Cache Components / Partial Prefetching yet, so they are off for that build.
const isStatic = process.env.STATIC_EXPORT === "1";
const basePath = process.env.PAGES_BASE_PATH ?? "/Options-Insight-App";

const nextConfig: NextConfig = {
  ...(isStatic
    ? { output: "export" as const, basePath, trailingSlash: true, images: { unoptimized: true } }
    : { cacheComponents: true, partialPrefetching: true }),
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
