import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",          // static export for Railway (served by FastAPI)
  trailingSlash: true,       // required for static export with nested routes
  rewrites: undefined,       // no rewrites needed in static export mode

  // In dev, Next.js rewrites /api/* to the FastAPI backend
  // This is handled via a custom dev server proxy (see package.json dev script)
};

export default nextConfig;
