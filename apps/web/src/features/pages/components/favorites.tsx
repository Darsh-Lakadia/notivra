"use client";

import { DndContext, DragOverlay } from "@dnd-kit/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";

import { useWorkspace } from "@/features/workspaces";
import { moveFavorite } from "@/lib/api/generated/sdk.gen";
import type { PageNode } from "@/lib/api/generated/types.gen";
import { toastError } from "@/lib/toast-error";

import { useDragSensors } from "../hooks/use-drag-sensors";
import { favoritesKey, favoritesOptions } from "../queries";
import { getDropTarget, rowUnderPointer } from "../utils/drop-zone";
import { titleOf } from "../utils/page";
import { insertPage, type Zone } from "../utils/tree";

import { DraggedPage, PageRow, ROW_HEIGHT } from "./page-row";
import { SidebarHeading } from "./sidebar-heading";

interface Move {
  page: PageNode;
  afterId: string | null;
}

/** The user's own list of pages, in their own order. */
export function Favorites({ onNavigate }: { onNavigate?: (() => void) | undefined }) {
  const { id: workspaceId } = useWorkspace();
  const { pageId } = useParams<{ pageId?: string }>();
  const { data: pages = [] } = useQuery(favoritesOptions(workspaceId));
  const move = useMoveFavorite();
  const sensors = useDragSensors();
  const [menuId, setMenuId] = useState<string | null>(null);
  const [dragged, setDragged] = useState<PageNode | null>(null);
  const [target, setTarget] = useState<{ overId: string; zone: Zone } | null>(null);

  /** The page before the given place in the list, which counts without the moved page. */
  const moveToIndex = (page: PageNode, index: number) => {
    const others = pages.filter(({ id }) => id !== page.id);
    if (index < 0 || index > others.length) return;
    move.mutate({ page, afterId: others[index - 1]?.id ?? null });
  };
  const endDrag = () => {
    setDragged(null);
    setTarget(null);
  };

  if (pages.length === 0) return null;
  return (
    <section aria-label="Favorites" className="pb-4">
      <SidebarHeading>Favorites</SidebarHeading>
      <DndContext
        id="favorites"
        sensors={sensors}
        collisionDetection={rowUnderPointer}
        onDragStart={({ active }) => setDragged(pages.find(({ id }) => id === active.id) ?? null)}
        onDragMove={(event) => setTarget(getDropTarget(event, 0.5))}
        onDragCancel={endDrag}
        onDragEnd={() => {
          if (dragged && target && target.overId !== dragged.id) {
            const others = pages.filter(({ id }) => id !== dragged.id);
            const index = others.findIndex(({ id }) => id === target.overId);
            moveToIndex(dragged, target.zone === "after" ? index + 1 : index);
          }
          endDrag();
        }}
      >
        <ul>
          {pages.map((page, index) => (
            <li
              key={page.id}
              onKeyDown={(event) => {
                if (!event.altKey || !event.shiftKey) return;
                if (event.key === "ArrowUp") moveToIndex(page, index - 1);
                else if (event.key === "ArrowDown") moveToIndex(page, index + 1);
                else return;
                event.preventDefault();
              }}
            >
              <PageRow
                className="relative"
                style={{ height: ROW_HEIGHT }}
                page={page}
                isCurrent={page.id === pageId}
                draggable
                dropZone={
                  target?.overId === page.id && target.overId !== dragged?.id ? target.zone : null
                }
                menuOpen={menuId === page.id}
                onMenuOpenChange={(open) => setMenuId(open ? page.id : null)}
                onNavigate={onNavigate}
              />
            </li>
          ))}
        </ul>
        <DragOverlay dropAnimation={null}>{dragged && <DraggedPage page={dragged} />}</DragOverlay>
      </DndContext>
      <p aria-live="polite" className="sr-only">
        {move.variables && `${titleOf(move.variables.page)} moved`}
      </p>
    </section>
  );
}

function useMoveFavorite() {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();
  const queryKey = favoritesKey(workspaceId);

  return useMutation({
    scope: { id: queryKey.join() },
    mutationFn: ({ page, afterId }: Move) =>
      moveFavorite({
        path: { page_id: page.id },
        body: { after_id: afterId },
        throwOnError: true,
      }),
    onMutate: async ({ page, afterId }) => {
      await queryClient.cancelQueries({ queryKey });
      queryClient.setQueryData<PageNode[]>(
        queryKey,
        (pages) => pages && insertPage(pages, page, afterId),
      );
    },
    onError: async (error) => {
      toastError(error);
      await queryClient.invalidateQueries({ queryKey });
    },
  });
}
