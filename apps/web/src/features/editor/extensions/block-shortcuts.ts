import { type Editor, Extension } from "@tiptap/core";

import { deleteBlock, duplicateBlock, findBlock, moveBlock } from "../utils/blocks";

/** The keyboard way to everything that the handle next to a block can do. */
export const BlockShortcuts = Extension.create({
  name: "blockShortcuts",

  addKeyboardShortcuts() {
    const onBlock = (act: (editor: Editor, position: number) => void) => () => {
      const block = findBlock(this.editor.state.selection.$from);
      if (!block) return false;
      act(this.editor, block.position);
      return true;
    };
    return {
      "Mod-Shift-ArrowUp": onBlock((editor, position) => moveBlock(editor, position, "up")),
      "Mod-Shift-ArrowDown": onBlock((editor, position) => moveBlock(editor, position, "down")),
      "Mod-d": onBlock(duplicateBlock),
      "Mod-Shift-Backspace": onBlock(deleteBlock),
      "Mod-Enter": () => {
        if (!this.editor.isActive("taskItem")) return false;
        const { checked } = this.editor.getAttributes("taskItem");
        return this.editor.commands.updateAttributes("taskItem", { checked: !checked });
      },
    };
  },
});
