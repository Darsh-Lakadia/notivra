"use client";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { Button } from "@/components/ui/button";

import type { DocumentConnection, DocumentState } from "../connection";
import { useRescue } from "../hooks/use-rescue";

import { useDocumentSession } from "./document-session";

/** Whether the server will never accept the changes on this device. */
export const needsRescue = ({ unsaved, problem, access }: DocumentState): boolean =>
  unsaved &&
  (problem === "no_access" ||
    problem === "rejected" ||
    access === "can_view" ||
    access === "can_comment");

const reasonOf = ({ problem }: DocumentState) => {
  if (problem === "no_access") return "The page is gone, or you no longer have access to it.";
  if (problem === "rejected") return "The server could not read them.";
  return "You can no longer edit this page.";
};

/** Above the page, when the changes cannot be saved or the page is not there any more. */
export function DocumentNotice() {
  const { connection, state } = useDocumentSession();
  if (connection && needsRescue(state)) {
    return (
      <RescueNotice
        connection={connection}
        state={state}
        onDiscarded={() => window.location.reload()}
      />
    );
  }
  if (state.problem !== "no_access") return null;
  return (
    <p role="alert" className="bg-muted px-4 py-2 text-center text-sm">
      {reasonOf(state)}
    </p>
  );
}

interface RescueNoticeProps {
  connection: DocumentConnection;
  state: DocumentState;
  /** For a page that is not open. */
  title?: string;
  onDiscarded: () => void;
}

export function RescueNotice({ connection, state, title, onDiscarded }: RescueNoticeProps) {
  const { canCopy, copy, isCopying, download } = useRescue(connection);

  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-center gap-x-3 gap-y-2 bg-destructive/10 px-4 py-2 text-sm"
    >
      <p>
        Your last changes {title && `to “${title}” `}are only on this device. {reasonOf(state)}
      </p>
      <div className="flex flex-wrap gap-2">
        {canCopy && (
          <Button size="sm" disabled={isCopying} onClick={copy}>
            Copy to a new page
          </Button>
        )}
        <Button variant="outline" size="sm" onClick={download}>
          Download
        </Button>
        <ConfirmDialog
          title="Discard your changes?"
          description="The changes on this device that were not saved are lost for good."
          action="Discard"
          onConfirm={async () => {
            await connection.discard();
            onDiscarded();
          }}
        >
          <Button variant="ghost" size="sm">
            Discard
          </Button>
        </ConfirmDialog>
      </div>
    </div>
  );
}
