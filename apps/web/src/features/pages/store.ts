"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

interface ExpandedState {
  ids: string[];
  expand: (ids: string[]) => void;
  collapse: (id: string) => void;
}

/** Which pages are open in the sidebar. Each browser remembers its own. */
export const useExpanded = create<ExpandedState>()(
  persist(
    (set) => ({
      ids: [],
      expand: (ids) =>
        set((state) =>
          ids.every((id) => state.ids.includes(id))
            ? state
            : { ids: [...new Set([...state.ids, ...ids])] },
        ),
      collapse: (id) => set((state) => ({ ids: state.ids.filter((other) => other !== id) })),
    }),
    {
      name: "expanded-pages",
      partialize: ({ ids }) => ({ ids }),
      // The server does not know them. The tree reads them after the first render.
      skipHydration: true,
    },
  ),
);
