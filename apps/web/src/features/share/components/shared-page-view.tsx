"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { PublicDocument, sharedFileUrl, sharedPageHref } from "@/features/editor";
import { COVER_PRESETS, PageIcon, titleOf } from "@/features/pages";
import {
  openSharedPageOptions,
  openSharedSubpageOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { getProblem } from "@/lib/api/problem";
import { env } from "@/lib/env";
import { cn } from "@/lib/utils";

interface SharedPageViewProps {
  token: string;
  /** A page below the shared one. */
  pageId?: string;
}

function useSharedPage(token: string, pageId: string | undefined) {
  // Only one of the two runs.
  const top = useQuery({
    ...openSharedPageOptions({ path: { token } }),
    retry: false,
    enabled: !pageId,
  });
  const below = useQuery({
    ...openSharedSubpageOptions({ path: { token, page_id: pageId ?? "" } }),
    retry: false,
    enabled: Boolean(pageId),
  });
  return pageId ? below : top;
}

/** A page as anyone with its link sees it, without an account. */
export function SharedPageView({ token, pageId }: SharedPageViewProps) {
  const shared = useSharedPage(token, pageId);

  useEffect(() => {
    if (shared.data) document.title = `${titleOf(shared.data.page)} · ${env.NEXT_PUBLIC_APP_NAME}`;
  }, [shared.data]);

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-10 flex h-11 items-center gap-1 bg-background/90 px-3 backdrop-blur">
        <nav aria-label="Breadcrumbs" className="flex min-w-0 items-center text-sm">
          {shared.data &&
            [...shared.data.breadcrumbs, shared.data.page].map((item, index, all) => (
              <span key={item.id} className="flex min-w-0 items-center">
                {index < all.length - 1 ? (
                  <Link
                    href={sharedPageHref(token, index === 0 ? undefined : item.id)}
                    className="flex h-7 min-w-0 items-center gap-1 rounded-md px-1.5 hover:bg-accent"
                  >
                    <PageIcon icon={item.icon} fileId={null} kind={item.kind} className="text-sm" />
                    <span className="max-w-40 truncate">{titleOf(item)}</span>
                  </Link>
                ) : (
                  <span className="flex h-7 min-w-0 items-center gap-1 px-1.5" aria-current="page">
                    <PageIcon icon={item.icon} fileId={null} kind={item.kind} className="text-sm" />
                    <span className="max-w-60 truncate">{titleOf(item)}</span>
                  </span>
                )}
                {index < all.length - 1 && (
                  <ChevronRight aria-hidden className="size-3.5 text-muted-foreground/60" />
                )}
              </span>
            ))}
        </nav>
        <Button asChild size="sm" variant="ghost" className="ml-auto h-7 font-normal">
          <Link href="/register">Try {env.NEXT_PUBLIC_APP_NAME}</Link>
        </Button>
      </header>
      <main className="flex-1">
        {shared.isPending && (
          <div className="mx-auto max-w-3xl px-6 pt-[12vh] sm:px-12">
            <Skeleton className="mb-6 h-10 w-2/3" />
            <Skeleton className="mb-3 h-4 w-full" />
            <Skeleton className="h-4 w-5/6" />
          </div>
        )}
        {shared.isError && (
          <div className="mx-auto flex max-w-md flex-col items-center gap-3 px-6 pt-[20vh] text-center">
            <h1 className="text-xl font-semibold">This page is not available</h1>
            <p className="text-sm text-muted-foreground">
              {getProblem(shared.error)?.status === 429
                ? "Too many pages were opened from here. Try again in a minute."
                : "The link may have expired or been stopped, or the page is no longer shared. Ask whoever sent it for a new link."}
            </p>
          </div>
        )}
        {shared.data && (
          <article>
            {shared.data.page.cover && (
              <div
                className="h-[30vh] max-h-72 min-h-36 w-full overflow-hidden bg-muted"
                style={
                  shared.data.page.cover.preset
                    ? { background: COVER_PRESETS[shared.data.page.cover.preset] }
                    : undefined
                }
              >
                {shared.data.page.cover.file_id && (
                  // The address leads to the storage, which next/image cannot load.
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={sharedFileUrl(token, shared.data.page.cover.file_id)}
                    alt=""
                    className="size-full object-cover"
                    style={{ objectPosition: `center ${shared.data.page.cover.position}%` }}
                  />
                )}
              </div>
            )}
            <div
              className={cn(
                "mx-auto px-6 pb-32 sm:px-12",
                shared.data.page.full_width ? "max-w-none sm:px-24" : "max-w-3xl",
                shared.data.page.cover ? "pt-8" : "pt-[10vh]",
              )}
            >
              {shared.data.page.icon && (
                <div className="mb-3 text-6xl leading-none" aria-hidden>
                  {shared.data.page.icon}
                </div>
              )}
              <h1 className="mb-4 text-4xl leading-tight font-bold wrap-break-word">
                {titleOf(shared.data.page)}
              </h1>
              {shared.data.content && (
                <PublicDocument
                  key={shared.data.page.id}
                  content={shared.data.content}
                  token={token}
                  linked={shared.data.linked_pages}
                />
              )}
              {shared.data.children.length > 0 && (
                <section aria-label="Pages inside" className="mt-10 border-t pt-4">
                  <ul className="flex flex-col">
                    {shared.data.children.map((child) => (
                      <li key={child.id}>
                        <Link
                          href={sharedPageHref(token, child.id)}
                          className="-mx-1.5 flex h-8 items-center gap-2 rounded-md px-1.5 hover:bg-accent"
                        >
                          <PageIcon icon={child.icon} fileId={null} kind={child.kind} />
                          <span className="truncate underline decoration-foreground/20 underline-offset-4">
                            {titleOf(child)}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
          </article>
        )}
      </main>
    </div>
  );
}
