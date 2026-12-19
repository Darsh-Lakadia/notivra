// @vitest-environment node
import { dehydrate, QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { expect, it, vi } from "vitest";

import { server } from "../../../tests/msw-server";

import { getReadinessOptions } from "./generated/@tanstack/react-query.gen";

it("calls the internal API from the server without exposing its address to the page", async () => {
  vi.stubEnv("API_INTERNAL_URL", "http://internal-api:8000");
  server.use(
    http.get("http://internal-api:8000/api/readyz", () =>
      HttpResponse.json({ status: "ok", checks: {} }),
    ),
  );
  const queryClient = new QueryClient();

  await queryClient.prefetchQuery(getReadinessOptions());

  const state = dehydrate(queryClient);
  expect(state.queries[0]?.state.data).toEqual({ status: "ok", checks: {} });
  expect(JSON.stringify(state)).not.toContain("internal-api");
});
