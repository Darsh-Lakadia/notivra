import { type NextRequest, NextResponse } from "next/server";

// Pages that need a session.
const SIGNED_IN = /^\/(home|invitations)$|^\/w(\/|$)/;

/**
 * Runs before every page.
 *
 * Visitors without a session go to the login page before anything is rendered. This only saves a
 * round trip: the API decides who may see what.
 *
 * Every page gets a Content-Security-Policy with a new nonce. Next.js puts the nonce on its own
 * scripts, and the layout passes it to the theme script. No other script may run.
 */
export function proxy(request: NextRequest) {
  if (SIGNED_IN.test(request.nextUrl.pathname) && !request.cookies.has("sid")) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = new URLSearchParams({
      next: request.nextUrl.pathname + request.nextUrl.search,
    }).toString();
    return NextResponse.redirect(url);
  }
  const nonce = btoa(crypto.randomUUID());
  const policy = contentSecurityPolicy(nonce);
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

const isDevelopment = process.env.NODE_ENV === "development";

export function contentSecurityPolicy(nonce: string): string {
  // Files are downloaded from, and uploaded to, the storage's own address.
  const storage = process.env.STORAGE_PUBLIC_URL
    ? new URL(process.env.STORAGE_PUBLIC_URL).origin
    : "";
  const directives = {
    "default-src": ["'self'"],
    // The development server evaluates code for fast refresh.
    "script-src": [
      "'self'",
      `'nonce-${nonce}'`,
      "'strict-dynamic'",
      isDevelopment ? "'unsafe-eval'" : "",
    ],
    // Components position themselves with inline styles.
    "style-src": ["'self'", "'unsafe-inline'"],
    // Pages can show pictures and videos from any https address.
    "img-src": ["'self'", "data:", "blob:", "https:", storage],
    "media-src": ["'self'", "blob:", "https:", storage],
    "font-src": ["'self'", "data:"],
    "connect-src": ["'self'", storage, isDevelopment ? "ws:" : ""],
    "frame-src": ["'none'"],
    "worker-src": ["'self'", "blob:"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  const parts = Object.entries(directives).map(([name, values]) =>
    [name, ...values.filter(Boolean)].join(" "),
  );
  return [...parts, ...(isDevelopment ? [] : ["upgrade-insecure-requests"])].join("; ");
}

export const config = {
  matcher: [
    {
      // Pages only: the API, the realtime connection and static files need no policy from here.
      source: "/((?!api/|ws/|_next/static|_next/image|favicon.ico|icon.svg).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
