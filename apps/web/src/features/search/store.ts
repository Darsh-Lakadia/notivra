import { create } from "zustand";

interface SearchDialogState {
  isOpen: boolean;
  open: () => void;
  close: () => void;
}

/** The search box that opens over any page, with Ctrl+K or from the sidebar. */
export const useSearchDialog = create<SearchDialogState>((set) => ({
  isOpen: false,
  open: () => set({ isOpen: true }),
  close: () => set({ isOpen: false }),
}));
