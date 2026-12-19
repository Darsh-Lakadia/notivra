import type { Route } from "next";

const HOME: Route = "/home";

/** Where to go after login. Only paths on this site, so a link cannot send people elsewhere. */
export function safeNext(next: string | string[] | undefined): Route {
  if (typeof next !== "string" || !next.startsWith("/")) return HOME;
  // Resolved as a browser would, which also catches "//evil.example" and "/\evil.example".
  const base = "http://this-site.invalid";
  const url = URL.parse(next, base);
  return url?.origin === base ? ((url.pathname + url.search + url.hash) as Route) : HOME;
}
