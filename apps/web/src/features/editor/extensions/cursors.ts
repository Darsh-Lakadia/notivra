import { Extension } from "@tiptap/core";
import { yCursorPlugin } from "@tiptap/y-tiptap";
import type { Awareness } from "y-protocols/awareness";

type State = { user?: { id?: unknown } } | null | undefined;

const personOf = (state: State) => state?.user?.id;

/** Where the others are writing, with their names, in the colors of their avatars. The user's
 *  own other windows are left out, as their avatar is. */
export const CollaborationCursors = Extension.create<{ awareness: Awareness | null }>({
  name: "collaborationCursors",
  addOptions: () => ({ awareness: null }),
  addProseMirrorPlugins() {
    const { awareness } = this.options;
    if (!awareness) return [];
    return [
      yCursorPlugin(awareness, {
        awarenessStateFilter: (ownClient, client, state) =>
          ownClient !== client &&
          personOf(state as State) !== personOf(awareness.getLocalState() as State),
      }),
    ];
  },
});
