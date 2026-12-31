import { Extension } from "@tiptap/core";
import { Plugin } from "@tiptap/pm/state";

import { insertFiles } from "../utils/insert-files";

interface FileDropOptions {
  pageId: string;
}

/** Files that are pasted or dropped are uploaded, and appear where they went. */
export const FileDrop = Extension.create<FileDropOptions>({
  name: "fileDrop",

  addOptions: () => ({ pageId: "" }),

  addProseMirrorPlugins() {
    const { editor, options } = this;
    return [
      new Plugin({
        props: {
          handlePaste(_, event) {
            const data = event.clipboardData;
            // Office programs also put a picture of the copied text there.
            if (!data?.files.length || data.types.includes("text/plain")) return false;
            insertFiles(editor, options.pageId, [...data.files]);
            return true;
          },
          handleDrop(view, event) {
            const files = [...(event.dataTransfer?.files ?? [])];
            if (files.length === 0) return false;
            event.preventDefault();
            const place = view.posAtCoords({ left: event.clientX, top: event.clientY });
            if (place) editor.commands.setTextSelection(place.pos);
            insertFiles(editor, options.pageId, files);
            return true;
          },
        },
      }),
    ];
  },
});
