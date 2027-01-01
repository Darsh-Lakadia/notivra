import path from "node:path";

import type { NextConfig } from "next";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  // Pages opened from here cannot reach back into the app through window.opener.
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
];

const proxy = (source: string, server: string | undefined) =>
  server ? [{ source, destination: server + source }] : [];

const config: NextConfig = {
  // The default place covers the bottom of the sidebar.
  devIndicators: { position: "bottom-right" },
  output: "standalone",
  outputFileTracingRoot: path.join(import.meta.dirname, "../.."),
  poweredByHeader: false,
  // Would add a file to the repository each time the development server starts.
  agentRules: false,
  typedRoutes: true,
  // sharp is left out on purpose; see pnpm-workspace.yaml.
  images: { unoptimized: true },
  headers: async () => [{ source: "/:path*", headers: securityHeaders }],
  // In production Caddy serves the web app and the API from one origin. This does the same for
  // `next dev`, so cookies behave identically.
  rewrites: async () =>
    process.env.NODE_ENV === "development"
      ? [
          ...proxy("/api/:path*", process.env.API_INTERNAL_URL),
          ...proxy("/ws/:path*", process.env.REALTIME_INTERNAL_URL),
        ]
      : [],
};

export default config;
