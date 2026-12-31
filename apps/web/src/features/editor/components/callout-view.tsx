"use client";

import { NodeViewContent, type NodeViewProps, NodeViewWrapper } from "@tiptap/react";

import { EmojiPicker } from "@/components/shared/emoji-picker";

export function CalloutView({ node, editor, updateAttributes }: NodeViewProps) {
  const icon = node.attrs.icon as string;
  const iconStyle = "grid size-7 shrink-0 place-items-center rounded-md text-xl leading-none";

  return (
    <NodeViewWrapper as="aside" className="callout">
      <div contentEditable={false} className="select-none">
        {editor.isEditable ? (
          <EmojiPicker onSelect={(emoji) => updateAttributes({ icon: emoji })}>
            <button
              type="button"
              aria-label="Change icon"
              className={`${iconStyle} outline-none hover:bg-foreground/5 focus-visible:ring-2 focus-visible:ring-ring`}
            >
              {icon}
            </button>
          </EmojiPicker>
        ) : (
          <span className={iconStyle}>{icon}</span>
        )}
      </div>
      <NodeViewContent className="min-w-0 flex-1" />
    </NodeViewWrapper>
  );
}
