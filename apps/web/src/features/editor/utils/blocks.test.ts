import { Editor } from "@tiptap/core";
import { afterEach, describe, expect, it } from "vitest";

import { schemaExtensions } from "../extensions";

import { TEXT_BLOCKS } from "./block-types";
import { deleteBlock, duplicateBlock, findBlock, moveBlock } from "./blocks";

const editors: Editor[] = [];
const create = (content: string) => {
  const editor = new Editor({ extensions: schemaExtensions, content });
  editors.push(editor);
  return editor;
};

// An editor left open checks the page after a timeout, when the page may be gone.
afterEach(() => editors.splice(0).forEach((editor) => editor.destroy()));

/** The text of each block, with the cursor as "|". */
function read(editor: Editor): string[] {
  const { from } = editor.state.selection;
  const blocks: string[] = [];
  editor.state.doc.descendants((node, position) => {
    if (!node.isTextblock) return;
    const offset = from - position - 1;
    const text = node.textContent;
    const hasCursor = offset >= 0 && offset <= node.content.size;
    blocks.push(hasCursor ? `${text.slice(0, offset)}|${text.slice(offset)}` : text);
  });
  return blocks;
}

function placeCursor(editor: Editor, text: string, offset = 0): number {
  editor.state.doc.descendants((node, position) => {
    if (node.isTextblock && node.textContent === text) {
      editor.commands.setTextSelection(position + 1 + offset);
    }
  });
  return findBlock(editor.state.selection.$from)!.position;
}

describe("blocks", () => {
  it("move up and down with the cursor in them", () => {
    const editor = create("<p>one</p><p>two</p><p>three</p>");
    moveBlock(editor, placeCursor(editor, "two", 1), "down");
    expect(read(editor)).toEqual(["one", "three", "t|wo"]);
    moveBlock(editor, placeCursor(editor, "two", 1), "up");
    moveBlock(editor, placeCursor(editor, "two", 1), "up");
    expect(read(editor)).toEqual(["t|wo", "one", "three"]);
    // There is nothing above.
    moveBlock(editor, placeCursor(editor, "two", 1), "up");
    expect(read(editor)).toEqual(["t|wo", "one", "three"]);
  });

  it("move as a whole, with everything inside", () => {
    const editor = create("<ul><li><p>a</p><ul><li><p>a1</p></li></ul></li><li><p>b</p></li></ul>");
    moveBlock(editor, placeCursor(editor, "b"), "up");
    expect(read(editor)).toEqual(["|b", "a", "a1"]);
    expect(findBlock(editor.state.selection.$from)?.node.type.name).toBe("listItem");
  });

  it("can be duplicated", () => {
    const editor = create("<p>one</p><p>two</p>");
    duplicateBlock(editor, placeCursor(editor, "one", 2));
    expect(read(editor)).toEqual(["one", "on|e", "two"]);
  });

  it("can be deleted, also the last one", () => {
    const editor = create("<ul><li><p>a</p></li></ul><p>b</p>");
    deleteBlock(editor, placeCursor(editor, "a"));
    expect(editor.getHTML()).toBe("<p>b</p>");
    deleteBlock(editor, placeCursor(editor, "b"));
    expect(editor.getHTML()).toBe("<p></p>");
  });

  it.each(
    TEXT_BLOCKS.flatMap((from) =>
      TEXT_BLOCKS.map((to) => [from.label, to.label, from, to] as const),
    ),
  )("keep their text when they change from %s to %s", (_from, _to, from, to) => {
    const editor = create("<p>before</p><p>text</p><p>after</p>");
    placeCursor(editor, "text", 2);
    from.apply(editor.chain()).run();
    expect(from.isActive((name, attributes) => editor.isActive(name, attributes))).toBe(true);
    expect(read(editor).filter(Boolean)).toEqual(["before", "te|xt", "after"]);
    to.apply(editor.chain()).run();
    expect(read(editor).join(" ").replace(/ +/g, " ")).toContain("before te|xt");
    expect(to.isActive((name, attributes) => editor.isActive(name, attributes))).toBe(true);
  });

  it("stay in their box when they change", () => {
    const editor = create("<aside><p>one</p><p>two</p></aside>");
    placeCursor(editor, "two");
    TEXT_BLOCKS.find(({ id }) => id === "heading2")!
      .apply(editor.chain())
      .run();
    expect(editor.getHTML()).toBe('<aside data-icon="💡"><p>one</p><h2>two</h2></aside>');
  });
});
