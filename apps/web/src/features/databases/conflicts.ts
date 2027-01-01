import { create } from "zustand";

interface Conflict {
  /** Changes the value again, over what the other person did. */
  useMine: () => Promise<void>;
}

interface ConflictState {
  conflict: Conflict | null;
  ask: (conflict: Conflict) => void;
  close: () => void;
}

/** A value that somebody else changed while the user was changing it (412 on If-Match). */
export const useValueConflict = create<ConflictState>((set) => ({
  conflict: null,
  ask: (conflict) => set({ conflict }),
  close: () => set({ conflict: null }),
}));
