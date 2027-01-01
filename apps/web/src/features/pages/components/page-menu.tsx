"use client";

import {
  Archive,
  Copy,
  CornerUpRight,
  Ellipsis,
  FileDown,
  FileUp,
  Link,
  Lock,
  MoveHorizontal,
  Star,
  StarOff,
  Trash2,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { AccessLevel } from "@/lib/api/generated/types.gen";

import { usePageActions } from "../hooks/use-page-actions";
import { useUpdatePage } from "../hooks/use-update-page";
import { canEdit, titleOf } from "../utils/page";

import { ExportDialog } from "./export-dialog";
import { ImportDialog } from "./import-dialog";
import { MoveDialog } from "./move-dialog";

interface MenuPage {
  id: string;
  title: string;
  parent_id: string | null;
  access: AccessLevel;
  /** Databases cannot take imported files. */
  kind?: string;
  /** Only known on the page itself, which then also offers these settings. */
  full_width?: boolean;
  is_locked?: boolean;
}

interface PageMenuProps {
  page: MenuPage;
  className?: string;
  tabIndex?: number;
  /** For a menu that also opens in other ways, such as a right click. */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

export function PageMenu({ page, className, tabIndex, ...openState }: PageMenuProps) {
  const [dialog, setDialog] = useState<"move" | "export" | "import" | null>(null);
  const close = () => setDialog(null);

  return (
    <>
      <DropdownMenu {...openState}>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className={className}
            tabIndex={tabIndex}
            aria-label={`Actions for ${titleOf(page)}`}
          >
            <Ellipsis />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-56">
          <PageMenuItems page={page} onOpen={setDialog} />
        </DropdownMenuContent>
      </DropdownMenu>
      {dialog === "move" && <MoveDialog page={page} onClose={close} />}
      {dialog === "export" && <ExportDialog page={page} onClose={close} />}
      {dialog === "import" && <ImportDialog page={page} onClose={close} />}
    </>
  );
}

interface PageMenuItemsProps {
  page: MenuPage;
  onOpen: (dialog: "move" | "export" | "import") => void;
}

function PageMenuItems({ page, onOpen }: PageMenuItemsProps) {
  const actions = usePageActions(page.id);
  const { mutate } = useUpdatePage(page.id);
  const set = (body: { full_width?: boolean; is_locked?: boolean }) =>
    mutate({ path: { page_id: page.id }, body });
  const hasSettings = page.full_width !== undefined && canEdit(page.access);

  return (
    <>
      {hasSettings && (
        <>
          <DropdownMenuCheckboxItem
            checked={page.full_width}
            onCheckedChange={(full_width) => set({ full_width })}
          >
            <MoveHorizontal />
            Full width
          </DropdownMenuCheckboxItem>
          <DropdownMenuCheckboxItem
            checked={page.is_locked}
            onCheckedChange={(is_locked) => set({ is_locked })}
          >
            <Lock />
            Lock page
          </DropdownMenuCheckboxItem>
          <DropdownMenuSeparator />
        </>
      )}
      <DropdownMenuItem onSelect={actions.toggleFavorite}>
        {actions.isFavorite ? <StarOff /> : <Star />}
        {actions.isFavorite ? "Remove from favorites" : "Add to favorites"}
      </DropdownMenuItem>
      <DropdownMenuItem onSelect={actions.copyLink}>
        <Link />
        Copy link
      </DropdownMenuItem>
      <DropdownMenuItem onSelect={actions.duplicate}>
        <Copy />
        Duplicate
      </DropdownMenuItem>
      <DropdownMenuItem onSelect={() => onOpen("export")}>
        <FileDown />
        Export…
      </DropdownMenuItem>
      {canEdit(page.access) && (
        <>
          <DropdownMenuSeparator />
          {page.kind !== "database" && (
            <DropdownMenuItem onSelect={() => onOpen("import")}>
              <FileUp />
              Import…
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onSelect={() => onOpen("move")}>
            <CornerUpRight />
            Move to…
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={actions.archive}>
            <Archive />
            Archive
          </DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onSelect={actions.trash}>
            <Trash2 />
            Move to trash
          </DropdownMenuItem>
        </>
      )}
    </>
  );
}
