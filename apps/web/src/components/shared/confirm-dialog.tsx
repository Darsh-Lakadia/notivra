"use client";

import type { ReactNode } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";

interface ConfirmDialogProps {
  /** The button that opens the dialog. Left out when `onClose` is used. */
  children?: ReactNode;
  title: string;
  description: string;
  /** Names what happens, such as "Remove member". */
  action: string;
  destructive?: boolean;
  onConfirm: () => void;
  /** For a dialog that is rendered only while it is open. */
  onClose?: () => void;
}

/** Asks before something that is hard to undo. */
export function ConfirmDialog({
  children,
  title,
  description,
  action,
  destructive = true,
  onConfirm,
  onClose,
}: ConfirmDialogProps) {
  return (
    <AlertDialog {...(onClose && { open: true, onOpenChange: (open) => !open && onClose() })}>
      {children && <AlertDialogTrigger asChild>{children}</AlertDialogTrigger>}
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{title}</AlertDialogTitle>
          <AlertDialogDescription>{description}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction variant={destructive ? "destructive" : "default"} onClick={onConfirm}>
            {action}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
