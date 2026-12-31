"use client";

import { useState } from "react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { toastError } from "@/lib/toast-error";

import { useValueConflict } from "../conflicts";

/** Asks whose change to keep, when two people changed the same value at the same time. */
export function ValueConflictDialog() {
  const { conflict, close } = useValueConflict();
  const [isSaving, setIsSaving] = useState(false);

  return (
    <AlertDialog open={conflict !== null} onOpenChange={(open) => !open && close()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Somebody else changed this value</AlertDialogTitle>
          <AlertDialogDescription>
            It was changed while you were editing it, and it shows their change now. You can keep
            it, or replace it with yours.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Keep their change</AlertDialogCancel>
          <Button
            disabled={isSaving}
            onClick={() => {
              if (!conflict) return;
              setIsSaving(true);
              conflict
                .useMine()
                .then(close, toastError)
                .finally(() => setIsSaving(false));
            }}
          >
            Use mine
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
