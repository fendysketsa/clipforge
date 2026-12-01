import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  distDir: process.env.CLIPFORGE_BUILD_DIR || ".next",
  output: process.env.CLIPFORGE_STANDALONE === "1" ? "standalone" : undefined,
};

export default nextConfig;
