import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { server } from "../../../../tests/msw-server";

import { SystemStatus } from "./system-status";

function renderStatus() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SystemStatus />
    </QueryClientProvider>,
  );
}

const ready = http.get("/api/readyz", () =>
  HttpResponse.json({ status: "ok", checks: { database: "ok", valkey: "ok" } }),
);
const notReady = http.get("/api/readyz", () =>
  HttpResponse.json(
    { status: "failed", checks: { database: "failed", valkey: "ok" } },
    { status: 503 },
  ),
);

describe("SystemStatus", () => {
  it("reports a working system", async () => {
    server.use(ready);
    renderStatus();

    expect(await screen.findByText("All systems are working.")).toBeVisible();
  });

  it("recovers when checked again after a failure", async () => {
    server.use(notReady);
    renderStatus();
    expect(await screen.findByText(/unavailable/)).toBeVisible();

    server.use(ready);
    await userEvent.click(screen.getByRole("button", { name: "Check again" }));

    expect(await screen.findByText("All systems are working.")).toBeVisible();
  });
});
