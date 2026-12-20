import type { CollisionDetection, DragMoveEvent } from "@dnd-kit/core";

import type { Zone } from "./tree";

/** Finds the line under the pointer, and which part of it. The edges mean "between two lines". */
export const rowUnderPointer: CollisionDetection = ({
  droppableContainers,
  pointerCoordinates,
}) => {
  if (!pointerCoordinates) return [];
  const { x, y } = pointerCoordinates;
  for (const { id, node } of droppableContainers) {
    // Measured now, because the list may have scrolled since the drag began.
    const rect = node.current?.getBoundingClientRect();
    if (!rect || x < rect.left || x > rect.right || y < rect.top || y >= rect.bottom) continue;
    return [{ id, data: { part: (y - rect.top) / rect.height } }];
  }
  return [];
};

/** The line and the part of it that a drag is over. Null outside the list. */
export function getDropTarget(
  { collisions }: Pick<DragMoveEvent, "collisions">,
  edge: number,
): { overId: string; zone: Zone } | null {
  const [collision] = collisions ?? [];
  if (!collision) return null;
  const part = collision.data?.part as number;
  const zone = part < edge ? "before" : part >= 1 - edge ? "after" : "inside";
  return { overId: String(collision.id), zone };
}
