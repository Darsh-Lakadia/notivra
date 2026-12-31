"use client";

import { create } from "zustand";

export type SettingsSection =
  "account" | "preferences" | "devices" | "general" | "members" | "storage" | "deleted";

interface SettingsState {
  /** Null while the dialog is closed. */
  section: SettingsSection | null;
  open: (section: SettingsSection) => void;
  close: () => void;
}

/** The dialog opens from several places, such as the sidebar and the home page. */
export const useSettings = create<SettingsState>((set) => ({
  section: null,
  open: (section) => set({ section }),
  close: () => set({ section: null }),
}));
