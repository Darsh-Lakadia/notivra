import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";

import {
  getCurrentUserQueryKey,
  getWorkspaceQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { WorkspaceResponse } from "@/lib/api/generated/types.gen";
import { getQueryClient } from "@/lib/query-client";

import { server } from "../../../../tests/msw-server";

import { MemberSettings } from "./member-settings";

vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceId: "w1" }),
  useRouter: () => ({ push: vi.fn() }),
}));

const person = (id: string, name: string) => ({
  id,
  display_name: name,
  email: `${name.toLowerCase()}@example.com`,
});
const ADA = person("00000000-0000-4000-8000-000000000001", "Ada");
const BOB = person("00000000-0000-4000-8000-000000000002", "Bob");

/** Ada looks at the members. Bob owns the workspace unless she does. */
function renderMembers(changes: Partial<WorkspaceResponse>) {
  const workspace: WorkspaceResponse = {
    id: "w1",
    name: "Engines",
    icon: null,
    is_personal: false,
    member_default_access: "full_access",
    members_can_invite: false,
    role: "member",
    deleted_at: null,
    ...changes,
  };
  const joined_at = "2026-01-01T00:00:00Z";
  server.use(
    http.get("*/workspaces/w1", () => HttpResponse.json(workspace)),
    http.get("*/workspaces/w1/members", () =>
      HttpResponse.json({
        data: [
          { user: ADA, role: workspace.role, joined_at },
          { user: BOB, role: workspace.role === "owner" ? "member" : "owner", joined_at },
        ],
        next_cursor: null,
      }),
    ),
    http.get("*/workspaces/w1/invitations", () =>
      HttpResponse.json({ data: [], next_cursor: null }),
    ),
  );
  const client = getQueryClient();
  client.clear();
  client.setQueryData(getCurrentUserQueryKey(), { ...ADA, locale: null, timezone: null });
  client.setQueryData(getWorkspaceQueryKey({ path: { workspace_id: "w1" } }), workspace);
  render(
    <QueryClientProvider client={client}>
      <MemberSettings />
    </QueryClientProvider>,
  );
}

test("members see everyone but cannot change anything", async () => {
  renderMembers({ role: "member" });

  expect(await screen.findByText("bob@example.com")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Role of/ })).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Invite by email")).not.toBeInTheDocument();
});

test("members can invite when the workspace allows it", async () => {
  renderMembers({ role: "member", members_can_invite: true });

  expect(await screen.findByLabelText("Invite by email")).toBeInTheDocument();
});

test("admins cannot change the owner", async () => {
  renderMembers({ role: "admin" });

  expect(await screen.findByText("bob@example.com")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Role of/ })).not.toBeInTheDocument();
});

test("the owner is asked before handing over the workspace", async () => {
  const update = vi.fn();
  renderMembers({ role: "owner" });
  server.use(
    http.patch(`*/workspaces/w1/members/${BOB.id}`, async ({ request }) => {
      update(await request.json());
      return HttpResponse.json({ user: BOB, role: "owner", joined_at: "2026-01-01T00:00:00Z" });
    }),
  );

  await userEvent.click(await screen.findByRole("button", { name: "Role of Bob: Member" }));
  await userEvent.click(await screen.findByRole("menuitem", { name: "Make owner" }));
  expect(update).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Make owner" }));

  await vi.waitFor(() => expect(update).toHaveBeenCalledWith({ role: "owner" }));
});

test("a personal workspace has no members to manage", () => {
  renderMembers({ is_personal: true, role: "owner" });

  expect(screen.getByRole("button", { name: "Create a workspace" })).toBeInTheDocument();
  expect(screen.queryByLabelText("Invite by email")).not.toBeInTheDocument();
});
