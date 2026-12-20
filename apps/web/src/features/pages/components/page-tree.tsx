"use client";

import { DndContext, type DragMoveEvent, DragOverlay } from "@dnd-kit/core";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useParams, useRouter } from "next/navigation";
import {
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { useWorkspace } from "@/features/workspaces";
import { getPageOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { PageNode } from "@/lib/api/generated/types.gen";

import { useCreatePage } from "../hooks/use-create-page";
import { useDragSensors } from "../hooks/use-drag-sensors";
import { useMovePage } from "../hooks/use-move-page";
import { levelKey, levelOptions } from "../queries";
import { useExpanded } from "../store";
import { getDropTarget, rowUnderPointer } from "../utils/drop-zone";
import { canEdit, pageHref, titleOf } from "../utils/page";
import {
  type Direction,
  type Place,
  placeForDrop,
  placeForKey,
  toRows,
  type TreeRow,
  type Zone,
} from "../utils/tree";

import { DraggedPage, PageRow, ROW_HEIGHT } from "./page-row";

/** The part of a line, at the top and the bottom, that means "between two lines". */
const EDGE = 0.25;
const EXPAND_DELAY = 600;

const ARROWS: Record<string, Direction> = {
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
};

interface PageTreeProps {
  /** The element that scrolls, which also contains other things. */
  scrollRef: RefObject<HTMLElement | null>;
  onNavigate?: (() => void) | undefined;
}

/** All pages of the workspace. Only the lines on the screen are in the document. */
export function PageTree({ scrollRef, onNavigate }: PageTreeProps) {
  const { id: workspaceId } = useWorkspace();
  const { pageId } = useParams<{ pageId?: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { createPage } = useCreatePage();
  const move = useMovePage();
  const sensors = useDragSensors();
  const { ids: expandedIds, expand, collapse } = useExpanded();
  const treeRef = useRef<HTMLDivElement>(null);

  const [activeId, setActiveId] = useState<string | null>(null);
  const [menuId, setMenuId] = useState<string | null>(null);
  const [dragged, setDragged] = useState<PageNode | null>(null);
  const [target, setTarget] = useState<{ overId: string; zone: Zone; place: Place } | null>(null);
  const [announcement, setAnnouncement] = useState("");

  const rows = toRows(
    (parentId) => queryClient.getQueryData<PageNode[]>(levelKey(workspaceId, parentId)),
    useMemo(() => new Set(expandedIds), [expandedIds]),
  );
  // Loads what the lines above need, and renders again when any of it changes.
  useQueries({
    queries: [null, ...rows.filter((row) => row.expanded).map((row) => row.page.id)].map(
      (parentId) => levelOptions(workspaceId, parentId),
    ),
  });

  useEffect(() => void useExpanded.persist.rehydrate(), []);
  useRevealPage(pageId);

  const offset = useOffsetTop(treeRef);
  // eslint-disable-next-line react-hooks/incompatible-library -- nothing here is memoized
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => ROW_HEIGHT,
    getItemKey: (index) => rows[index]!.page.id,
    scrollMargin: offset,
    overscan: 10,
    // For the server, which cannot measure.
    initialRect: { width: 240, height: 900 },
  });

  const activeIndex = Math.max(
    rows.findIndex((row) => row.page.id === (activeId ?? pageId)),
    0,
  );
  const active = rows[activeIndex];

  const activate = (index: number) => {
    const row = rows[Math.min(Math.max(index, 0), rows.length - 1)];
    if (!row) return;
    setActiveId(row.page.id);
    virtualizer.scrollToIndex(rows.indexOf(row));
  };

  const moveTo = (page: PageNode, place: Place) => {
    move.mutate({ page, place });
    if (place.parentId) expand([place.parentId]);
    const parent = rows.find((row) => row.page.id === place.parentId)?.page;
    setAnnouncement(`${titleOf(page)} moved ${parent ? `into ${titleOf(parent)}` : "in the list"}`);
  };

  const onArrow = (direction: Direction, { page, expanded }: TreeRow) => {
    switch (direction) {
      case "up":
        return activate(activeIndex - 1);
      case "down":
        return activate(activeIndex + 1);
      case "right":
        if (expanded) return activate(activeIndex + 1);
        if (page.has_children) expand([page.id]);
        return;
      case "left":
        if (expanded) return collapse(page.id);
        if (page.parent_id) activate(rows.findIndex((row) => row.page.id === page.parent_id));
        return;
    }
  };

  const onKeyDown = (event: KeyboardEvent) => {
    // Keys in a menu or on a button of a line are not for the tree.
    if (event.target !== event.currentTarget || !active) return;
    const { page } = active;
    const direction = ARROWS[event.key];
    if (direction && event.altKey && event.shiftKey) {
      const place = canEdit(page.access) ? placeForKey(rows, page.id, direction) : null;
      setActiveId(page.id);
      if (place) moveTo(page, place);
    } else if (event.altKey || event.ctrlKey || event.metaKey) {
      return;
    } else if (direction) {
      onArrow(direction, active);
    } else if (event.key === "Home") {
      activate(0);
    } else if (event.key === "End") {
      activate(rows.length - 1);
    } else if (event.key === "Enter") {
      onNavigate?.();
      router.push(pageHref(workspaceId, page.id));
    } else {
      return;
    }
    event.preventDefault();
  };

  const onDragMove = (event: DragMoveEvent) => {
    const over = getDropTarget(event, EDGE);
    const place = over && placeForDrop(rows, String(event.active.id), over.overId, over.zone);
    setTarget(place ? { ...over, place } : null);
  };

  const endDrag = () => {
    setDragged(null);
    setTarget(null);
  };

  // Holding a page over a closed one opens it.
  const hoveredId = target?.zone === "inside" ? target.overId : null;
  useEffect(() => {
    if (!hoveredId) return;
    const timer = window.setTimeout(() => expand([hoveredId]), EXPAND_DELAY);
    return () => window.clearTimeout(timer);
  }, [hoveredId, expand]);

  return (
    <DndContext
      // Keeps the IDs that dnd-kit generates the same on the server and in the browser.
      id="page-tree"
      sensors={sensors}
      collisionDetection={rowUnderPointer}
      onDragStart={({ active: { id } }) =>
        setDragged(rows.find((row) => row.page.id === id)?.page ?? null)
      }
      onDragMove={onDragMove}
      onDragCancel={endDrag}
      onDragEnd={() => {
        if (dragged && target) moveTo(dragged, target.place);
        endDrag();
      }}
    >
      <div
        ref={treeRef}
        role="tree"
        aria-label="Pages"
        tabIndex={0}
        aria-activedescendant={active && rowId(active.page.id)}
        aria-describedby="page-tree-help"
        className="group/tree relative outline-none"
        style={{ height: virtualizer.getTotalSize() }}
        onKeyDown={onKeyDown}
        onContextMenu={(event) => {
          // The menu key of the keyboard. Clicks land on a line.
          if (event.target !== event.currentTarget || !active) return;
          event.preventDefault();
          setMenuId(active.page.id);
        }}
      >
        {virtualizer.getVirtualItems().map(({ index, key, start }) => {
          const { page, depth, expanded, position, siblings } = rows[index]!;
          return (
            <PageRow
              key={key}
              id={rowId(page.id)}
              role="treeitem"
              aria-label={titleOf(page)}
              aria-level={depth + 1}
              aria-posinset={position}
              aria-setsize={siblings}
              aria-selected={page.id === pageId}
              aria-expanded={page.has_children ? expanded : undefined}
              data-active={index === activeIndex || undefined}
              className="absolute inset-x-0 group-focus-visible/tree:data-active:ring-2 group-focus-visible/tree:data-active:ring-sidebar-ring group-focus-visible/tree:data-active:ring-inset"
              // Not a transform, because dnd-kit measures lines without it.
              style={{ height: ROW_HEIGHT, top: start - offset }}
              page={page}
              depth={depth}
              expanded={expanded}
              isCurrent={page.id === pageId}
              draggable={canEdit(page.access)}
              dropZone={target?.overId === page.id ? target.zone : null}
              menuOpen={menuId === page.id}
              onMenuOpenChange={(open) => setMenuId(open ? page.id : null)}
              onNavigate={() => {
                setActiveId(page.id);
                onNavigate?.();
              }}
              onToggle={() => (expanded ? collapse(page.id) : expand([page.id]))}
              onPrepareToggle={() => {
                if (!expanded) void queryClient.prefetchQuery(levelOptions(workspaceId, page.id));
              }}
              onAddPage={() => {
                onNavigate?.();
                createPage(page.id);
              }}
            />
          );
        })}
      </div>
      <p id="page-tree-help" hidden>
        Use the arrow keys to look around, Enter to open a page, and Alt, Shift and an arrow key to
        move it.
      </p>
      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>
      <DragOverlay dropAnimation={null}>{dragged && <DraggedPage page={dragged} />}</DragOverlay>
    </DndContext>
  );
}

/** How far down an element starts. What can change that is the element right before it. */
function useOffsetTop(ref: RefObject<HTMLElement | null>): number {
  const [offset, setOffset] = useState(0);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element?.previousElementSibling) return;
    const observer = new ResizeObserver(() => setOffset(element.offsetTop));
    observer.observe(element.previousElementSibling);
    return () => observer.disconnect();
  }, [ref]);

  return offset;
}

const rowId = (pageId: string) => `page-${pageId}`;

/** Expands everything above the open page, so that it is visible in the tree. */
function useRevealPage(pageId: string | undefined) {
  const queryClient = useQueryClient();
  const expand = useExpanded((state) => state.expand);

  useEffect(() => {
    if (!pageId) return;
    // The route of the page has loaded it.
    const { queryKey } = getPageOptions({ path: { page_id: pageId } });
    const page = queryClient.getQueryData(queryKey);
    if (page) expand(page.breadcrumbs.map(({ id }) => id));
  }, [pageId, queryClient, expand]);
}
