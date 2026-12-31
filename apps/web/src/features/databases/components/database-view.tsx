"use client";

import "../databases.css";

import { useQuery } from "@tanstack/react-query";
import {
  Calendar,
  ChevronDown,
  Copy,
  GalleryVerticalEnd,
  Kanban,
  List,
  type LucideIcon,
  Pencil,
  Plus,
  Table2,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { PageIcon, pageHref, titleOf } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import { getPageOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { getProblem } from "@/lib/api/problem";
import { cn } from "@/lib/utils";

import { useRowActions, useSchemaActions } from "../hooks/use-database-actions";
import { useDatabase } from "../queries";
import { useActiveView } from "../store";
import { GROUPABLE } from "../utils/properties";
import { VIEW_LABELS, type View, type ViewType } from "../utils/views";

import { ViewBody } from "./view-body";
import { ViewToolbar } from "./view-toolbar";

const VIEW_ICONS: Record<ViewType, LucideIcon> = {
  table: Table2,
  board: Kanban,
  list: List,
  gallery: GalleryVerticalEnd,
  calendar: Calendar,
};

interface DatabaseViewProps {
  databaseId: string;
  editable: boolean;
  /** Inside a page: the database's title links to its own page. */
  inline?: boolean;
}

/** A database with its views, as a page or as a block on another page. */
export function DatabaseView({ databaseId, editable, inline = false }: DatabaseViewProps) {
  const database = useDatabase(databaseId);
  const [search, setSearch] = useState("");
  const chosen = useActiveView((state) => state.views[databaseId]);
  const choose = useActiveView((state) => state.choose);
  useEffect(() => void useActiveView.persist.rehydrate(), []);
  const { addRow } = useRowActions(databaseId);

  if (database.isPending) {
    return (
      <div className="flex flex-col gap-2 py-2">
        <Skeleton className="h-7 w-48" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (database.isError) {
    const gone = getProblem(database.error)?.status === 404;
    return (
      <p className="rounded-md border px-3 py-4 text-sm text-muted-foreground">
        {gone
          ? "This database does not exist, or you cannot open it."
          : "The database could not be loaded."}
      </p>
    );
  }

  const { properties, views } = database.data;
  const view = views.find((item) => item.id === chosen) ?? views[0]!;

  return (
    <section aria-label="Database" className="flex flex-col">
      {inline && <InlineTitle databaseId={databaseId} />}
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 pb-1">
        <ViewTabs
          databaseId={databaseId}
          views={views}
          active={view}
          editable={editable}
          onChoose={(id) => choose(databaseId, id)}
        />
        <ViewToolbar
          databaseId={databaseId}
          view={view}
          properties={properties}
          editable={editable}
          search={search}
          onSearch={setSearch}
          onNew={() => addRow.mutate({})}
        />
      </div>
      <ViewBody
        databaseId={databaseId}
        view={view}
        properties={properties}
        editable={editable}
        search={search}
        inline={inline}
      />
    </section>
  );
}

function InlineTitle({ databaseId }: { databaseId: string }) {
  const { id: workspaceId } = useWorkspace();
  const page = useQuery(getPageOptions({ path: { page_id: databaseId } })).data;
  return (
    <Link
      href={pageHref(workspaceId, databaseId)}
      className="mb-1 flex w-fit items-center gap-1.5 rounded-sm text-lg font-semibold outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
    >
      <PageIcon icon={page?.icon ?? null} fileId={page?.icon_file_id} kind="database" />
      {page ? titleOf(page) : "Database"}
    </Link>
  );
}

function ViewTabs({
  databaseId,
  views,
  active,
  editable,
  onChoose,
}: {
  databaseId: string;
  views: View[];
  active: View;
  editable: boolean;
  onChoose: (id: string) => void;
}) {
  const { addView } = useSchemaActions(databaseId);
  const database = useDatabase(databaseId);
  const groupable = database.data?.properties.find((item) => GROUPABLE.includes(item.type));
  const add = (type: ViewType) =>
    addView.mutate(
      {
        name: VIEW_LABELS[type],
        type,
        config: type === "board" && groupable ? { group_by: groupable.id } : {},
      },
      { onSuccess: (view) => onChoose(view.id) },
    );

  return (
    <div
      role="tablist"
      aria-label="Views"
      className="flex min-w-0 items-center gap-0.5 overflow-x-auto"
    >
      {views.map((view) => {
        const Icon = VIEW_ICONS[view.type];
        const selected = view.id === active.id;
        const tab = (
          <button
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChoose(view.id)}
            className={cn(
              "flex h-7 shrink-0 items-center gap-1.5 rounded-md px-2 text-sm whitespace-nowrap outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
              selected ? "font-medium text-foreground" : "text-muted-foreground",
            )}
          >
            <Icon className="size-4" />
            {view.name}
            {selected && editable && <ChevronDown className="size-3 text-muted-foreground" />}
          </button>
        );
        return selected && editable ? (
          <ViewMenu key={view.id} databaseId={databaseId} view={view} canDelete={views.length > 1}>
            {tab}
          </ViewMenu>
        ) : (
          <span key={view.id}>{tab}</span>
        );
      })}
      {editable && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              aria-label="Add a view"
              title="Add a view"
              className="grid size-7 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-accent"
            >
              <Plus className="size-4" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            {(Object.keys(VIEW_LABELS) as ViewType[]).map((type) => {
              const Icon = VIEW_ICONS[type];
              return (
                <DropdownMenuItem key={type} onSelect={() => add(type)}>
                  <Icon />
                  {VIEW_LABELS[type]}
                </DropdownMenuItem>
              );
            })}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  );
}

function ViewMenu({
  databaseId,
  view,
  canDelete,
  children,
}: {
  databaseId: string;
  view: View;
  canDelete: boolean;
  children: React.ReactElement;
}) {
  const { changeView, addView, removeView } = useSchemaActions(databaseId);
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(view.name);

  if (renaming) {
    const save = () => {
      setRenaming(false);
      if (name.trim() && name !== view.name) changeView.mutate({ id: view.id, name: name.trim() });
    };
    return (
      <input
        autoFocus
        aria-label="View name"
        maxLength={100}
        value={name}
        onChange={(event) => setName(event.target.value)}
        onBlur={save}
        onKeyDown={(event) => {
          if (event.key === "Enter") save();
          if (event.key === "Escape") setRenaming(false);
        }}
        className="h-7 w-32 rounded-md border bg-transparent px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
      />
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>{children}</DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-52">
        <DropdownMenuItem
          onSelect={() => {
            setName(view.name);
            setRenaming(true);
          }}
        >
          <Pencil />
          Rename
        </DropdownMenuItem>
        <DropdownMenuSub>
          <DropdownMenuSubTrigger>
            {(() => {
              const Icon = VIEW_ICONS[view.type];
              return <Icon />;
            })()}
            Layout
          </DropdownMenuSubTrigger>
          <DropdownMenuSubContent>
            {(Object.keys(VIEW_LABELS) as ViewType[]).map((type) => {
              const Icon = VIEW_ICONS[type];
              return (
                <DropdownMenuItem
                  key={type}
                  onSelect={() => changeView.mutate({ id: view.id, type })}
                >
                  <Icon />
                  {VIEW_LABELS[type]}
                </DropdownMenuItem>
              );
            })}
          </DropdownMenuSubContent>
        </DropdownMenuSub>
        <DropdownMenuItem
          onSelect={() =>
            addView.mutate({
              name: `${view.name} copy`.slice(0, 100),
              type: view.type,
              config: view.config,
              after_id: view.id,
            })
          }
        >
          <Copy />
          Duplicate
        </DropdownMenuItem>
        {canDelete && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" onSelect={() => removeView.mutate(view.id)}>
              <Trash2 />
              Delete view
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
