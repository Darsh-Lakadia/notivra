"use client";

import "../databases.css";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getRowOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

import { useDatabase } from "../queries";
import { iconOf } from "../utils/properties";

import { Cell } from "./cell";
import { PropertyDialog } from "./property-dialog";

interface RowPropertiesProps {
  rowId: string;
  databaseId: string;
  editable: boolean;
}

/** On a row's page, between the title and the content: every value of the row. */
export function RowProperties({ rowId, databaseId, editable }: RowPropertiesProps) {
  const database = useDatabase(databaseId);
  const row = useQuery(getRowOptions({ path: { row_id: rowId } }));
  const [adding, setAdding] = useState(false);

  if (database.isPending || row.isPending) {
    return (
      <div className="my-4 flex flex-col gap-2">
        <Skeleton className="h-6 w-2/3" />
        <Skeleton className="h-6 w-1/2" />
      </div>
    );
  }
  if (!database.data || !row.data) return null;
  const properties = database.data.properties.filter((item) => item.type !== "title");

  return (
    <div className="my-4 flex flex-col border-b pb-3">
      <dl className="grid grid-cols-[minmax(7rem,10rem)_1fr] gap-x-2">
        {properties.map((property) => {
          const Icon = iconOf(property.type);
          return (
            <div key={property.id} className="contents">
              <dt className="flex h-8 min-w-0 items-center gap-1.5 text-sm text-muted-foreground">
                <Icon className="size-4 shrink-0" />
                <span className="truncate">{property.name}</span>
              </dt>
              <dd className="min-w-0">
                <Cell
                  databaseId={databaseId}
                  property={property}
                  row={row.data}
                  editable={editable}
                  wrap
                  placeholder={editable ? "Empty" : undefined}
                  className="min-h-8 rounded-sm px-1.5 py-1 hover:bg-accent/50"
                />
              </dd>
            </div>
          );
        })}
      </dl>
      {editable && (
        <Button
          variant="ghost"
          size="sm"
          className="mt-1 w-fit text-muted-foreground"
          onClick={() => setAdding(true)}
        >
          <Plus />
          Add a property
        </Button>
      )}
      <PropertyDialog
        databaseId={databaseId}
        properties={database.data.properties}
        open={adding}
        onOpenChange={setAdding}
      />
    </div>
  );
}
