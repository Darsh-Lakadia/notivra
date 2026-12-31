import { Extension } from "@tiptap/core";
import { yCursorPlugin } from "@tiptap/y-tiptap";
import type { Awareness } from "y-protocols/awareness";

/** Where the others are writing, with their names, in the colors of their avatars. */
export const CollaborationCursors = Extension.create<{ awareness: Awareness | null }>({
  name: "collaborationCursors",
  addOptions: () => ({ awareness: null }),
  addProseMirrorPlugins() {
    const { awareness } = this.options;
    return awareness ? [yCursorPlugin(awareness)] : [];
  },
});
