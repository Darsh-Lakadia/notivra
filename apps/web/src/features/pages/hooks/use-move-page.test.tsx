import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { expect, test, vi } from "vitest";

import { getWorkspaceQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { PageNode, WorkspaceResponse } from "@/lib/api/generated/types.gen";
import { getQueryClient } from "@/lib/query-client";

import { server } from "../../../../tests/msw-server";
import { levelKey, levelOptions } from "../queries";

import { useMovePage } from "./use-move-page";

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceId: "w1" }) }));

const page = (id: string, has_children = false): PageNode => ({
  id,
  parent_id: null,
  kind: "page",
  has_children,
  title: id,
  icon: null,
  icon_file_id: null,
  access: "full_access",
});

const WORKSPACE: WorkspaceResponse = {
  id: "w1",
  name: "Engines",
  icon: null,
  is_personal: false,
  member_default_access: "full_access",
  members_can_invite: false,
  role: "member",
  deleted_at: null,
};

function setUp() {
  const client = getQueryClient();
  client.clear();
  client.setQueryData(getWorkspaceQueryKey({ path: { workspace_id: "w1" } }), WORKSPACE);
  client.setQueryData(levelKey("w1", null), [page("a"), page("b"), page("c")]);
  client.setQueryData(levelKey("w1", "a"), []);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result } = renderHook(() => useMovePage(), { wrapper });
  const level = (parentId: string | null) =>
    client.getQueryData<PageNode[]>(levelKey("w1", parentId));
  return { client, wrapper, move: result, level };
}

test("a page moves before the server has answered", async () => {
  let answer = () => {};
  const answered = new Promise<void>((resolve) => (answer = resolve));
  const bodies: unknown[] = [];
  server.use(
    http.post("*/pages/c/move", async ({ request }) => {
      bodies.push(await request.json());
      await answered;
      return HttpResponse.json({ ...page("c"), parent_id: "a" });
    }),
  );
  const { move, level } = setUp();

  act(() => move.current.mutate({ page: page("c"), place: { parentId: "a", afterId: undefined } }));

  await waitFor(() => expect(level("a")?.map(({ id }) => id)).toEqual(["c"]));
  expect(level(null)).toEqual([page("a", true), page("b")]);
  expect(move.current.isPending).toBe(true);
  answer();
  await waitFor(() => expect(move.current.isSuccess).toBe(true));
  // Without after_id, the server puts the page at the end.
  expect(bodies).toEqual([{ parent_id: "a" }]);
});

test("a page goes back when the server refuses the move", async () => {
  server.use(
    http.post("*/pages/c/move", () =>
      HttpResponse.json(
        { type: "about:blank", title: "Forbidden", status: 403, code: "permission_denied" },
        { status: 403 },
      ),
    ),
  );
  const { move, level } = setUp();

  act(() => move.current.mutate({ page: page("c"), place: { parentId: null, afterId: null } }));

  await waitFor(() => expect(move.current.isError).toBe(true));
  expect(level(null)?.map(({ id }) => id)).toEqual(["a", "b", "c"]);
});

test("a list that was on its way during the move is loaded again", async () => {
  let moved = false;
  let answerList = () => {};
  const listAnswered = new Promise<void>((resolve) => (answerList = resolve));
  server.use(
    http.get("*/workspaces/w1/pages", async ({ request }) => {
      if (!new URL(request.url).searchParams.has("parent_id")) {
        return HttpResponse.json({ data: [page("a", true), page("b")] });
      }
      const data = moved ? [{ ...page("c"), parent_id: "a" }] : [];
      if (!moved) await listAnswered;
      return HttpResponse.json({ data });
    }),
    http.get("*/workspaces/w1/favorites", () => HttpResponse.json({ data: [] })),
    http.post("*/pages/c/move", () => {
      moved = true;
      return HttpResponse.json({ ...page("c"), parent_id: "a" });
    }),
  );
  const { client, wrapper } = setUp();
  client.removeQueries({ queryKey: levelKey("w1", "a") });
  const { result } = renderHook(
    () => ({ move: useMovePage(), level: useQuery(levelOptions("w1", "a")) }),
    { wrapper },
  );

  act(() =>
    result.current.move.mutate({ page: page("c"), place: { parentId: "a", afterId: null } }),
  );
  // Dropping a page on a closed one opens it, which asks for its list before the move is saved.
  act(() => void client.refetchQueries({ queryKey: levelKey("w1", "a") }));
  await waitFor(() => expect(moved).toBe(true));
  answerList();

  await waitFor(() => expect(result.current.level.data?.map(({ id }) => id)).toEqual(["c"]));
});
