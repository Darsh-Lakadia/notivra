import { type NextRequest, NextResponse } from "next/server";

/**
 * Sends visitors without a session to the login page before anything is rendered. This only saves
 * a round trip: the API decides who may see what.
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has("sid")) return NextResponse.next();
  const url = request.nextUrl.clone();
  url.pathname = "/login";
  url.search = new URLSearchParams({
    next: request.nextUrl.pathname + request.nextUrl.search,
  }).toString();
  return NextResponse.redirect(url);
}

export const config = { matcher: ["/home", "/invitations", "/w/:path*"] };
