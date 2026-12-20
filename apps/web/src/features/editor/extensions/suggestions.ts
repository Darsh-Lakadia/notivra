import { Extension, type Editor, type Range } from "@tiptap/core";
import { PluginKey } from "@tiptap/pm/state";
import { Suggestion } from "@tiptap/suggestion";
import type { ReactNode, RefObject } from "react";
import { create, type StoreApi, type UseBoundStore } from "zustand";

const MAX_WORDS = 3;

/** One entry in the menu that opens while someone types "/" or "@". */
export interface SuggestionItem {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon: ReactNode;
  /** The typed text, such as "/head", is removed first. */
  run: (editor: Editor) => void;
}

interface SuggestionState {
  items: SuggestionItem[];
  selected: number;
  /** Where the typed text is. */
  anchor: RefObject<{ getBoundingClientRect: () => DOMRect }>;
  choose: (item: SuggestionItem) => void;
}

export type SuggestionStore = UseBoundStore<StoreApi<SuggestionState>>;

const anchorAt = (getRect: (() => DOMRect | null) | null | undefined) => ({
  current: { getBoundingClientRect: () => getRect?.() ?? new DOMRect() },
});

const CLOSED: SuggestionState = {
  items: [],
  selected: 0,
  anchor: anchorAt(null),
  choose: () => {},
};

export const createSuggestionStore = (): SuggestionStore => create<SuggestionState>(() => CLOSED);

interface SuggestionsOptions {
  /** What opens the menu, and where its entries come from. */
  sources: {
    char: string;
    find: (query: string) => SuggestionItem[] | Promise<SuggestionItem[]>;
  }[];
  store: SuggestionStore;
}

/** Connects the typing to the menu, which React draws (see suggestion-menu.tsx). */
export const Suggestions = Extension.create<SuggestionsOptions>({
  name: "suggestions",

  addOptions: () => ({ sources: [], store: createSuggestionStore() }),

  addProseMirrorPlugins() {
    const { store } = this.options;
    return this.options.sources.map(({ char, find }) =>
      Suggestion<SuggestionItem, SuggestionItem>({
        editor: this.editor,
        pluginKey: new PluginKey(`suggestions${char}`),
        char,
        // "/" inside a word or an address is just a character.
        allowedPrefixes: [" ", "(", "\u00a0"],
        // For "/new page" and full names. Longer texts are not a search any more.
        allowSpaces: true,
        items: ({ query }) =>
          query.startsWith(" ") || query.split(" ").length > MAX_WORDS ? [] : find(query),
        shouldShow: ({ editor }) =>
          editor.isEditable && !editor.isActive("codeBlock") && !editor.isActive("code"),
        command: ({ editor, range, props }) => runItem(editor, range, props),
        render: () => {
          const show = (props: {
            items: SuggestionItem[];
            clientRect?: (() => DOMRect | null) | null;
            command: (item: SuggestionItem) => void;
          }) =>
            store.setState({
              items: props.items,
              selected: 0,
              anchor: anchorAt(props.clientRect),
              choose: props.command,
            });
          return {
            onStart: show,
            onUpdate: show,
            onExit: () => store.setState(CLOSED),
            onKeyDown: ({ event }) => handleKey(store, event.key),
          };
        },
      }),
    );
  },
});

function runItem(editor: Editor, range: Range, item: SuggestionItem): void {
  editor.chain().focus().deleteRange(range).run();
  item.run(editor);
}

function handleKey(store: SuggestionStore, key: string): boolean {
  const { items, selected, choose } = store.getState();
  if (items.length === 0) return false;
  switch (key) {
    case "ArrowDown":
      store.setState({ selected: (selected + 1) % items.length });
      return true;
    case "ArrowUp":
      store.setState({ selected: (selected - 1 + items.length) % items.length });
      return true;
    case "Enter":
    case "Tab":
      choose(items[selected]!);
      return true;
    default:
      return false;
  }
}
