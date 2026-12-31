import { Extension, Mark, mergeAttributes } from "@tiptap/core";
import type { Node as ProseMirrorNode } from "@tiptap/pm/model";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet, type EditorView } from "@tiptap/pm/view";

/** Text that a comment thread is about. The thread keeps its place while people write.
 *  Only open threads are highlighted: see `CommentHighlights`. */
export const CommentMark = Mark.create({
  name: "comment",
  // Typing at its edges does not extend it.
  inclusive: false,
  addAttributes: () => ({
    threadId: {
      default: null,
      parseHTML: (element: HTMLElement) => element.dataset.comment ?? null,
      renderHTML: ({ threadId }: Record<string, unknown>) =>
        threadId ? { "data-comment": threadId as string } : {},
    },
  }),
  parseHTML: () => [{ tag: "span[data-comment]" }],
  renderHTML: ({ HTMLAttributes }) => ["span", mergeAttributes(HTMLAttributes), 0],
});

const highlightsKey = new PluginKey<DecorationSet>("commentHighlights");

interface HighlightsOptions {
  /** The threads to highlight, and the one to highlight more. */
  read: () => { open: ReadonlySet<string>; active: string | null };
}

/** Highlights the text of open threads. Call `refreshHighlights` when they change. */
export const CommentHighlights = Extension.create<HighlightsOptions>({
  name: "commentHighlights",
  addOptions: () => ({ read: () => ({ open: new Set(), active: null }) }),
  addProseMirrorPlugins() {
    const { read } = this.options;
    const decorate = (doc: ProseMirrorNode) => {
      const { open, active } = read();
      const decorations: Decoration[] = [];
      if (open.size === 0) return DecorationSet.empty;
      doc.descendants((node, position) => {
        if (!node.isText) return true;
        const mark = node.marks.find(({ type }) => type.name === "comment");
        const threadId = mark?.attrs.threadId as string | undefined;
        if (threadId && open.has(threadId)) {
          decorations.push(
            Decoration.inline(position, position + node.nodeSize, {
              class: threadId === active ? "comment-highlight is-active" : "comment-highlight",
            }),
          );
        }
        return false;
      });
      return DecorationSet.create(doc, decorations);
    };
    return [
      new Plugin({
        key: highlightsKey,
        state: {
          init: (_, { doc }) => decorate(doc),
          apply: (transaction, current, _, { doc }) =>
            transaction.getMeta(highlightsKey) || transaction.docChanged ? decorate(doc) : current,
        },
        props: { decorations: (state) => highlightsKey.getState(state) },
      }),
    ];
  },
});

export function refreshHighlights(view: EditorView): void {
  view.dispatch(view.state.tr.setMeta(highlightsKey, true).setMeta("addToHistory", false));
}
