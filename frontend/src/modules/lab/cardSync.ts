"use client";

import { useEffect } from "react";
import { API_BASE_URL } from "@/lib/apiBase";
import { useNotes } from "@/charts/annotations";
import { useCardPrefs, usePins } from "./cardPrefs";
import { useLens } from "./OutputCard";
import { useExplore } from "./outputs/explore";

/**
 * Keeps charts, layouts and boards the same on every device. Each part is saved a moment after it changes, and the newest copy wins.
 * The browser's own copy is what the page draws from, so nothing waits for the server and nothing breaks without it.
 */
type Part = { get: () => unknown; set: (v: never) => void; subscribe: (f: () => void) => () => void; empty: (v: never) => boolean };
const none = (v: object) => Object.values(v).every((x) => (Array.isArray(x) ? !x.length : !Object.keys(x ?? {}).length));
const PARTS: Record<string, Part> = {
  configs: { get: () => useExplore.getState().configs, set: (configs: never) => useExplore.setState({ configs }), subscribe: useExplore.subscribe, empty: (v: object) => !Object.keys(v).length },
  templates: { get: () => useExplore.getState().templates, set: (templates: never) => useExplore.setState({ templates }), subscribe: useExplore.subscribe, empty: (v: object) => !Object.keys(v).length },
  lens: { get: () => useLens.getState().lens, set: (lens: never) => useLens.setState({ lens }), subscribe: useLens.subscribe, empty: (v: object) => !Object.keys(v).length },
  prefs: { get: () => { const { prefs, added, layouts } = useCardPrefs.getState(); return { prefs, added, layouts }; }, set: (v: never) => useCardPrefs.setState(v), subscribe: useCardPrefs.subscribe, empty: none },
  notes: { get: () => useNotes.getState().notes, set: (notes: never) => useNotes.setState({ notes }), subscribe: useNotes.subscribe, empty: none },
  pins: { get: () => usePins.getState().pins, set: (pins: never) => usePins.setState({ pins }), subscribe: usePins.subscribe, empty: (v: unknown[]) => !v.length },
};
/** A lab with settings of its own on cards adds them here. */
export const syncPart = (name: string, part: Part) => { PARTS[name] = part; };

const URL_ = `${API_BASE_URL}/studio-v3/cards`, STAMPS = "cards-synced";
const stamps = (): Record<string, number> => { try { return JSON.parse(localStorage.getItem(STAMPS) ?? "{}") as Record<string, number>; } catch { return {}; } };
const stamp = (s: Record<string, number>) => { try { localStorage.setItem(STAMPS, JSON.stringify({ ...stamps(), ...s })); } catch { /* storage blocked */ } };

export function useCardSync() {
  useEffect(() => {
    const seen: Record<string, string> = {}, changed = new Set<string>();
    let timer: ReturnType<typeof setTimeout> | undefined, gone = false;
    const send = async () => {
      const names = [...changed], body = Object.fromEntries(names.map((n) => [n, PARTS[n].get()]));
      if (!names.length) return;
      changed.clear();
      try {
        const res = await fetch(URL_, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), keepalive: JSON.stringify(body).length < 60_000 });
        if (res.ok) stamp((await res.json()) as Record<string, number>);
      } catch { names.forEach((n) => changed.add(n)); }
    };
    const later = () => { clearTimeout(timer); timer = setTimeout(() => void send(), 1200); };
    let asked = 0;
    const pull = async () => {
      asked = Date.now();
      try {
        const res = await fetch(URL_);
        if (!res.ok || gone) return;
        const kept = (await res.json()) as Record<string, { value: unknown; at: number }>, mine = stamps();
        for (const [name, part] of Object.entries(PARTS)) {
          const there = kept[name];
          if (there && there.at > (mine[name] ?? 0) && !changed.has(name)) { seen[name] = JSON.stringify(there.value); part.set(there.value as never); stamp({ [name]: there.at }); }
          else if (!there && !part.empty(part.get() as never)) { changed.add(name); later(); }
        }
      } catch { /* the page works from its own copy */ }
    };
    for (const [name, part] of Object.entries(PARTS)) seen[name] = JSON.stringify(part.get());
    const offs = Object.entries(PARTS).map(([name, part]) => part.subscribe(() => { const now = JSON.stringify(part.get()); if (now === seen[name]) return; seen[name] = now; changed.add(name); later(); }));
    const back = () => { if (document.visibilityState === "visible") { if (Date.now() - asked > 60_000) void pull(); } else if (changed.size) { clearTimeout(timer); void send(); } };
    void pull();
    document.addEventListener("visibilitychange", back);
    return () => { gone = true; clearTimeout(timer); if (changed.size) void send(); offs.forEach((off) => off()); document.removeEventListener("visibilitychange", back); };
  }, []);
}
