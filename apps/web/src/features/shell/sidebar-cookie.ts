/** Holds "closed" while the sidebar is hidden. A cookie, so the server renders the right layout. */
export const SIDEBAR_COOKIE = "sidebar";

export function rememberSidebar(open: boolean): void {
  const maxAge = open ? 0 : 365 * 24 * 3600;
  document.cookie = `${SIDEBAR_COOKIE}=closed; path=/; max-age=${maxAge}; samesite=lax`;
}
