import type { ChainedCommands, Editor } from "@tiptap/core";
import type { Node, ResolvedPos } from "@tiptap/pm/model";
import { NodeSelection, TextSelection } from "@tiptap/pm/state";

// Blocks that people think of as one thing, although they consist of several nodes.
const LIST_ITEMS = ["listItem", "taskItem"];
const LISTS = ["bulletList", "orderedList", "taskList"];

export interface Block {
  node: Node;
  /** Right before the node. */
  position: number;
}

/** The block that the cursor is in: the nearest item of a list, or a block of the page. */
export function findBlock($position: ResolvedPos): Block | null {
  for (let depth = $position.depth; depth > 0; depth--) {
    const node = $position.node(depth);
    if (depth === 1 || LIST_ITEMS.includes(node.type.name)) {
      return { node, position: $position.before(depth) };
    }
  }
  const node = $position.nodeAfter;
  return node ? { node, position: $position.pos } : null;
}

export function deleteBlock(editor: Editor, position: number): void {
  const { state, view } = editor;
  const node = state.doc.nodeAt(position);
  if (!node) return;
  const $position = state.doc.resolve(position);
  // The last item takes its list along, because a list cannot be empty.
  const isOnlyItem =
    $position.parent.childCount === 1 && LISTS.includes($position.parent.type.name);
  const from = isOnlyItem ? $position.before() : position;
  const to = isOnlyItem ? $position.after() : position + node.nodeSize;
  view.dispatch(state.tr.deleteRange(from, to).scrollIntoView());
  editor.commands.focus();
}

export function duplicateBlock(editor: Editor, position: number): void {
  const { state, view } = editor;
  const node = state.doc.nodeAt(position);
  if (!node) return;
  const end = position + node.nodeSize;
  const transaction = state.tr.insert(end, node);
  // Keep the cursor at the same place in the copy.
  const offset = Math.min(state.selection.from - position, node.nodeSize - 1);
  const selection = node.isAtom
    ? NodeSelection.create(transaction.doc, end)
    : TextSelection.near(transaction.doc.resolve(end + Math.max(offset, 1)));
  view.dispatch(transaction.setSelection(selection).scrollIntoView());
  editor.commands.focus();
}

/** Swap a block with the one above or below it. */
export function moveBlock(editor: Editor, position: number, direction: "up" | "down"): void {
  const { state, view } = editor;
  const $position = state.doc.resolve(position);
  const node = state.doc.nodeAt(position);
  const index = $position.index();
  const otherIndex = direction === "up" ? index - 1 : index + 1;
  if (!node || otherIndex < 0 || otherIndex >= $position.parent.childCount) return;
  const other = $position.parent.child(otherIndex);

  const target = direction === "up" ? position - other.nodeSize : position + other.nodeSize;
  const offset = state.selection.from - position;
  const transaction = state.tr.delete(position, position + node.nodeSize).insert(target, node);
  const selection = node.isAtom
    ? NodeSelection.create(transaction.doc, target)
    : TextSelection.near(transaction.doc.resolve(target + Math.max(offset, 1)));
  view.dispatch(transaction.setSelection(selection).scrollIntoView());
}

/** Select a block's content, so that commands for the selection apply to all of it. */
export function selectBlock(chain: ChainedCommands, { node, position }: Block): ChainedCommands {
  if (node.isAtom) return chain.setNodeSelection(position);
  return chain.setTextSelection({ from: position + 1, to: position + node.nodeSize - 1 });
}

export function startWriting(editor: Editor): void {
  editor.commands.focus("start");
  // The command waits for the next frame. What is typed until then would go somewhere else.
  editor.view.focus();
}
