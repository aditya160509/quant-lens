"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

export type Region = "left" | "right" | "bottom";

export const ALL_REGIONS: Region[] = ["left", "right", "bottom"];

type LayoutStore = {
  /** Regions the current page has; toggles and shortcuts for the others do nothing and are not shown. */
  regions: Region[];
  open: Record<Region, boolean>;
  /** Set when a toggle came from a button or shortcut, so panels animate instead of snapping. */
  animate: boolean;
  toggle: (r: Region) => void;
  set: (r: Region, open: boolean, animate?: boolean) => void;
  /** Closes a region while one page needs the room; the returned call puts it back. A reload in between still remembers it as it was. */
  borrow: (r: Region) => () => void;
  borrowed: Partial<Record<Region, boolean>>;
};

/** Which workspace regions are open. Shared by the top-bar toggles, the shortcuts and each module's panels. */
export const useLayout = create<LayoutStore>()(
  persist(
    (set, get) => ({
      borrowed: {},
      borrow: (r) => {
        const was = get().open[r];
        set((s) => ({ borrowed: { ...s.borrowed, [r]: was } }));
        get().set(r, false, true);
        return () => { set((s) => ({ borrowed: { ...s.borrowed, [r]: undefined } })); get().set(r, was, true); };
      },
      regions: ALL_REGIONS,
      open: { left: true, right: true, bottom: false },
      animate: false,
      toggle: (r) => set((s) => ({ open: { ...s.open, [r]: !s.open[r] }, animate: true })),
      set: (r, open, animate = false) => set((s) => (s.open[r] === open ? s : { open: { ...s.open, [r]: open }, animate })),
    }),
    { name: "ws-layout", storage: createJSONStorage(() => localStorage), partialize: (s) => ({ open: { ...s.open, ...Object.fromEntries(Object.entries(s.borrowed).filter(([, v]) => v !== undefined)) } }), version: 3, migrate: (p) => { const o = p as { open: LayoutStore["open"] }; return { ...o, open: { ...o.open, left: true } }; } },
  ),
);

export const SHORTCUTS: Record<Region, { key: string; label: string }> = {
  left: { key: "b", label: "⌘B" },
  bottom: { key: "j", label: "⌘J" },
  right: { key: "i", label: "⌘I" },
};
