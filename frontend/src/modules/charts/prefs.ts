"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { kept } from "./api";

/** A choice of the reader's, painted from this browser at once and kept on the server so it follows them. */
export function usePref<T>(name: string, start: T): [T, (v: T | ((was: T) => T)) => void] {
  const key = `chart-${name}`, read = (): T => { try { const v = localStorage.getItem(`atlas:${key}`); return v === null ? start : (JSON.parse(v) as T); } catch { return start; } };
  const [value, setValue] = useState<T>(read), touched = useRef(false), wait = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => { let on = true; void kept.one<{ value: T }>(key).then((r) => { if (on && !touched.current && r.doc.value !== undefined && typeof r.doc.value === typeof start) { setValue(r.doc.value); try { localStorage.setItem(`atlas:${key}`, JSON.stringify(r.doc.value)); } catch { /* blocked */ } } }, () => undefined); return () => { on = false; }; }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = useCallback((v: T | ((was: T) => T)) => { touched.current = true; setValue((was) => { const next = typeof v === "function" ? (v as (w: T) => T)(was) : v; try { localStorage.setItem(`atlas:${key}`, JSON.stringify(next)); } catch { /* blocked */ } clearTimeout(wait.current); wait.current = setTimeout(() => void kept.save("template", key, key, { value: next }).catch(() => undefined), 700); return next; }); }, [key]);
  return [value, set];
}
