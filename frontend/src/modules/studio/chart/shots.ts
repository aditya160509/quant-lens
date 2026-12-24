import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

/** Chart pictures put in a strategy's tearsheet. Kept in this browser, the last four per strategy. */
export type Shot = { id: string; strategy: string; title: string; src: string };
type Store = { shots: Shot[]; add: (s: Omit<Shot, "id">) => void; drop: (id: string) => void };
export const useShots = create<Store>()(persist((set) => ({
  shots: [],
  add: (s) => set((c) => { const mine = c.shots.filter((x) => x.strategy === s.strategy).slice(-3); return { shots: [...c.shots.filter((x) => x.strategy !== s.strategy).slice(-8), ...mine, { ...s, id: crypto.randomUUID() }] }; }),
  drop: (id) => set((c) => ({ shots: c.shots.filter((x) => x.id !== id) })),
}), { name: "studio:shots", storage: createJSONStorage(() => localStorage) }));
