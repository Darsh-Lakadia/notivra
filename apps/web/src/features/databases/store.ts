"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";

interface ActiveViewState {
  /** Database ID → the view that was open last. */
  views: Record<string, string>;
  choose: (databaseId: string, viewId: string) => void;
}

/** Each browser opens a database in the view it showed last. */
export const useActiveView = create<ActiveViewState>()(
  persist(
    (set) => ({
      views: {},
      choose: (databaseId, viewId) =>
        set((state) => ({ views: { ...state.views, [databaseId]: viewId } })),
    }),
    { name: "database-views", partialize: ({ views }) => ({ views }), skipHydration: true },
  ),
);
