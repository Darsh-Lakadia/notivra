"use client";

import { ArrowDown, ArrowUp, EyeOff, Filter, Pencil, Trash2 } from "lucide-react";
import { type ReactNode, useState } from "react";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import { useSchemaActions } from "../hooks/use-database-actions";
import type { Property } from "../utils/properties";
import type { View } from "../utils/views";
import { addCondition, hideProperty, setSort } from "../utils/views";

import { PropertyDialog } from "./property-dialog";

interface PropertyMenuProps {
  databaseId: string;
  properties: Property[];
  property: Property;
  view: View;
  editable: boolean;
  children: ReactNode;
}

/** What a column header offers: sorting and filtering by it, and changing it. */
export function PropertyMenu({
  databaseId,
  properties,
  property,
  view,
  editable,
  children,
}: PropertyMenuProps) {
  const { changeView, removeProperty } = useSchemaActions(databaseId);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const configure = (config: View["config"]) => changeView.mutate({ id: view.id, config });

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>{children}</DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-56">
          {editable && (
            <DropdownMenuItem onSelect={() => setEditing(true)}>
              <Pencil />
              Edit property
            </DropdownMenuItem>
          )}
          <DropdownMenuItem
            onSelect={() => configure(setSort(view.config, property.id, "ascending"))}
          >
            <ArrowUp />
            Sort ascending
          </DropdownMenuItem>
          <DropdownMenuItem
            onSelect={() => configure(setSort(view.config, property.id, "descending"))}
          >
            <ArrowDown />
            Sort descending
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => configure(addCondition(view.config, property))}>
            <Filter />
            Filter
          </DropdownMenuItem>
          {property.type !== "title" && (
            <DropdownMenuItem
              onSelect={() => configure(hideProperty(view.config, properties, property.id))}
            >
              <EyeOff />
              Hide in view
            </DropdownMenuItem>
          )}
          {editable && property.type !== "title" && (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(true)}>
                <Trash2 />
                Delete property
              </DropdownMenuItem>
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <PropertyDialog
        databaseId={databaseId}
        properties={properties}
        property={property}
        open={editing}
        onOpenChange={setEditing}
      />
      {deleting && (
        <ConfirmDialog
          title={`Delete “${property.name}”?`}
          description="Its values in every row are deleted too."
          action="Delete property"
          onConfirm={() => removeProperty.mutate(property.id)}
          onClose={() => setDeleting(false)}
        />
      )}
    </>
  );
}
