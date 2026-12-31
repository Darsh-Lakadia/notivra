"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import type { PageResponse } from "@/lib/api/generated/types.gen";

import { levelOptions } from "../queries";
import { pageHref, titleOf } from "../utils/page";

import { PageIcon } from "./page-icon";

interface PagesInsideProps {
  page: PageResponse;
  /** Pages that the content links to already. */
  except: string[];
}

export function PagesInside({ page, except }: PagesInsideProps) {
  const { data: pages } = useQuery({
    ...levelOptions(page.workspace_id, page.id),
    enabled: !page.deleted_at,
  });
  const others = pages?.filter(({ id }) => !except.includes(id)) ?? [];
  if (others.length === 0) return null;

  return (
    <ul aria-label="Pages inside" className="mt-4">
      {others.map((child) => (
        <li key={child.id}>
          <Link
            href={pageHref(page.workspace_id, child.id)}
            className="-mx-1.5 flex items-center gap-2 rounded-md px-1.5 py-1 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
          >
            <PageIcon
              icon={child.icon}
              fileId={child.icon_file_id}
              kind={child.kind}
              className="text-lg"
            />
            <span className="truncate font-medium underline decoration-foreground/20 underline-offset-4">
              {titleOf(child)}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
