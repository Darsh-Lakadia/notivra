import { environmentManager, QueryClient } from "@tanstack/react-query";

function createQueryClient(): QueryClient {
  return new QueryClient({
    // Above zero, so the browser does not immediately refetch what the server just rendered.
    defaultOptions: { queries: { staleTime: 30_000 } },
  });
}

let browserClient: QueryClient | undefined;

/** One client per browser tab, and a new one per call on the server so users never share data. */
export function getQueryClient(): QueryClient {
  if (environmentManager.isServer()) return createQueryClient();
  return (browserClient ??= createQueryClient());
}
