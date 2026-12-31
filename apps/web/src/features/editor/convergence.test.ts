import { Editor } from "@tiptap/core";
import { Selection } from "@tiptap/pm/state";
import { yXmlFragmentToProseMirrorRootNode } from "@tiptap/y-tiptap";
import { describe, expect, it } from "vitest";
import * as Y from "yjs";

import { editingExtensions, schemaExtensions } from "./extensions";
import { TEXT_BLOCKS } from "./utils/block-types";
import { deleteBlock, duplicateBlock, findBlock, moveBlock } from "./utils/blocks";

/** A small random number generator (mulberry32), so that a failure can be repeated. */
function createRandom(seed: number) {
  let state = seed;
  return (limit: number) => {
    state = (state + 0x6d2b79f5) | 0;
    let value = Math.imul(state ^ (state >>> 15), 1 | state);
    value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
    return ((value ^ (value >>> 14)) >>> 0) % limit;
  };
}

type Random = ReturnType<typeof createRandom>;

const ACTIONS: ((editor: Editor, random: Random) => void)[] = [
  (editor, random) => editor.commands.insertContent(`word${random(9)} `),
  (editor) => editor.commands.splitBlock(),
  (editor) => editor.commands.enter(),
  (editor) => editor.commands.toggleBold(),
  (editor) => editor.commands.undo(),
  (editor) => editor.commands.redo(),
  (editor) => editor.commands.sinkListItem("listItem"),
  (editor, random) => {
    const from = editor.state.selection.from;
    editor.commands.deleteRange({
      from,
      to: Math.min(from + random(12), editor.state.doc.content.size),
    });
  },
  (editor, random) => TEXT_BLOCKS[random(TEXT_BLOCKS.length)]!.apply(editor.chain()).run(),
  (editor) => onBlock(editor, (position) => duplicateBlock(editor, position)),
  (editor) => onBlock(editor, (position) => deleteBlock(editor, position)),
  (editor, random) =>
    onBlock(editor, (position) => moveBlock(editor, position, random(2) ? "up" : "down")),
];

function onBlock(editor: Editor, act: (position: number) => void) {
  const block = findBlock(editor.state.selection.$from);
  if (block) act(block.position);
}

function createEditor(doc: Y.Doc): Editor {
  return new Editor({
    element: document.createElement("div"),
    extensions: [...schemaExtensions, ...editingExtensions(doc)],
  });
}

function exchange(a: Y.Doc, b: Y.Doc): void {
  Y.applyUpdate(b, Y.encodeStateAsUpdate(a, Y.encodeStateVector(b)), "remote");
  Y.applyUpdate(a, Y.encodeStateAsUpdate(b, Y.encodeStateVector(a)), "remote");
}

describe("two people who edit the same page", () => {
  it.each(Array.from({ length: 25 }, (_, seed) => seed))("see the same (seed %i)", async (seed) => {
    const random = createRandom(seed);
    const docs = [new Y.Doc(), new Y.Doc()] as const;
    // Normally random. The order of simultaneous changes depends on them.
    docs[0].clientID = 1000 + seed;
    docs[1].clientID = 5000 - seed;
    const editors = docs.map(createEditor);
    // The connection between the editor and the document starts after this.
    await new Promise((resolve) => setTimeout(resolve, 0));

    for (let step = 0; step < 80; step++) {
      const editor = editors[random(2)]!;
      if (random(3) === 0) {
        const { doc, tr } = editor.state;
        const $position = doc.resolve(random(doc.content.size + 1));
        editor.view.dispatch(tr.setSelection(Selection.near($position)));
      }
      ACTIONS[random(ACTIONS.length)]!(editor, random);
      if (random(4) === 0) exchange(...docs);
    }
    exchange(...docs);

    expect(editors[0]!.getJSON()).toEqual(editors[1]!.getJSON());
    for (const [index, editor] of editors.entries()) {
      const stored = yXmlFragmentToProseMirrorRootNode(
        docs[index]!.getXmlFragment("default"),
        editor.schema,
      );
      if (stored.childCount > 0) expect(stored.toJSON()).toEqual(editor.state.doc.toJSON());

      // Without a change by a person there is nothing to save. Otherwise saving would never end.
      let updates = 0;
      docs[index]!.on("update", () => updates++);
      editor.view.updateState(editor.state);
      expect(updates).toBe(0);
      editor.destroy();
    }
  });
});
