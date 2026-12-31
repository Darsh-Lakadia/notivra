"use client";

import { type NodeViewProps, NodeViewWrapper } from "@tiptap/react";

import { DatabaseView } from "@/features/databases";

/** A database shown inside the page. Its rows stay in the database, not in this page. */
export function DatabaseBlockView({ node, editor }: NodeViewProps) {
  return (
    <NodeViewWrapper className="database-block my-3" data-drag-handle={false}>
      <DatabaseView databaseId={node.attrs.id as string} editable={editor.isEditable} inline />
    </NodeViewWrapper>
  );
}
