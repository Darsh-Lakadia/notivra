import { environmentManager, MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { getProblem } from "@/lib/api/problem";

/** The session ended, for example because it was revoked on another device. */
function goToLogin(error: unknown): void {
  if (environmentManager.isServer() || getProblem(error)?.code !== "unauthenticated") return;
  const next = window.location.pathname + window.location.search;
  window.location.replace(`/login?${new URLSearchParams({ next }).toString()}`);
}

function shouldRetry(failures: number, error: unknown): boolean {
  const status = getProblem(error)?.status ?? 500;
  return status >= 500 && failures < 2;
}

function createQueryClient(): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({ onError: goToLogin }),
    mutationCache: new MutationCache({ onError: goToLogin }),
    // Above zero, so the browser does not immediately refetch what the server just rendered.
    defaultOptions: { queries: { staleTime: 30_000, retry: shouldRetry } },
  });
}

let browserClient: QueryClient | undefined;

/** One client per browser tab, and a new one per call on the server so users never share data. */
export function getQueryClient(): QueryClient {
  if (environmentManager.isServer()) return createQueryClient();
  return (browserClient ??= createQueryClient());
}
