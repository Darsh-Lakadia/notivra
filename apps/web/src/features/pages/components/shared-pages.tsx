"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";

import { useWorkspace } from "@/features/workspaces";

import { sharedOptions } from "../queries";

import { PageRow, ROW_HEIGHT } from "./page-row";
import { SidebarHeading } from "./sidebar-heading";

/** Pages shared with the user deeper in the workspace, which the tree cannot reach. */
export function SharedPages({ onNavigate }: { onNavigate?: (() => void) | undefined }) {
  const { id: workspaceId } = useWorkspace();
  const { pageId } = useParams<{ pageId?: string }>();
  const { data: pages = [] } = useQuery(sharedOptions(workspaceId));
  const [menuId, setMenuId] = useState<string | null>(null);

  if (pages.length === 0) return null;
  return (
    <section aria-label="Shared with you" className="pb-4">
      <SidebarHeading>Shared with you</SidebarHeading>
      <ul>
        {pages.map((page) => (
          <li key={page.id}>
            <PageRow
              className="relative"
              style={{ height: ROW_HEIGHT }}
              page={page}
              isCurrent={page.id === pageId}
              draggable={false}
              dropZone={null}
              menuOpen={menuId === page.id}
              onMenuOpenChange={(open) => setMenuId(open ? page.id : null)}
              onNavigate={onNavigate}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}
