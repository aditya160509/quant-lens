"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import toast from "react-hot-toast";
import { MenuItem, PopMenu } from "@/workspace/ui";
import { kept, type Kept } from "./api";
import { desk, useDesk, visit } from "./desk";
import { usePref } from "./prefs";

type State = Record<string, unknown> & { charts?: { symbol: string; timeframe: string }[] };
/** Named arrangements of charts, studies and drawings, kept on the server and saved as they change when asked to. */
export function Layouts() {
  const open = useDesk((s) => s.open === "layouts"), at = useDesk((s) => s.at), ws = useDesk((s) => s.ws), cur = useDesk((s) => s.layout), turn = useDesk((s) => s.turn), qc = useQueryClient(), [auto, setAuto] = usePref("layout-auto", true), list = useQuery({ queryKey: ["charts", "layouts"], enabled: open, queryFn: () => kept.list<State>("layout", false) as Promise<(Kept<State> & { about?: { symbol?: string } })[]> }), wait = useRef<ReturnType<typeof setTimeout>>(undefined), quiet = useRef(0);
  const again = () => qc.invalidateQueries({ queryKey: ["charts", "layouts"] }), close = useCallback(() => desk().show(null), []);
  const doc = () => { const s = ws!.getState() as unknown as State; return { ...s, title: "", symbol: s.charts?.map((c) => `${c.symbol.replace(/^atlas:/, "")} ${c.timeframe}`).slice(0, 4).join(", ") }; };
  const keep = async (name: string, id?: string) => { const l = id ? await kept.save("layout", id, name, doc()) : await kept.make("layout", name, doc()); useDesk.setState({ layout: { id: l.id, name: l.name }, changed: false }); try { localStorage.setItem("atlas:layout", JSON.stringify({ id: l.id, name: l.name })); } catch { /* blocked */ } void again(); };
  const load = async (id: string) => { const l = await kept.one<State>(id); quiet.current = Date.now(); ws!.applyState(l.doc as never); useDesk.setState({ layout: { id: l.id, name: l.name }, changed: false }); try { localStorage.setItem("atlas:layout", JSON.stringify({ id: l.id, name: l.name })); } catch { /* blocked */ } };
  useEffect(() => { const q = new URLSearchParams(location.search), id = q.get("layout"), script = q.get("script"); if (ws && q.has("pine")) { if (q.get("symbol")) visit(q.get("symbol")!); useDesk.setState({ dock: "editor" }); history.replaceState(null, "", location.pathname); } if (ws && script) void kept.one<{ source: string; lang?: "python" }>(script).then((k) => { useDesk.setState({ dock: "editor", seed: { source: k.doc.source, name: k.name, kept: k.id, lang: k.doc.lang } }); history.replaceState(null, "", location.pathname); }, () => undefined); if (ws && id) void load(id).then(() => history.replaceState(null, "", location.pathname), () => undefined); }, [ws]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { try { const v = JSON.parse(localStorage.getItem("atlas:layout") ?? "null") as { id: string; name: string } | null; if (v?.id) useDesk.setState({ layout: v }); } catch { /* none kept */ } }, []);
  useEffect(() => { if (!ws || !cur || Date.now() - quiet.current < 3000) return; useDesk.setState({ changed: true }); if (!auto) return; clearTimeout(wait.current); wait.current = setTimeout(() => void kept.save("layout", cur.id, cur.name, doc()).then(() => useDesk.setState({ changed: false }), () => undefined), 2500); return () => clearTimeout(wait.current); }, [turn]); // eslint-disable-line react-hooks/exhaustive-deps
  const ask = (was = "") => window.prompt("Name of the layout", was)?.trim();
  return <PopMenu at={open ? at : null} onClose={close} width={270}>
    {cur ? <MenuItem onClick={() => void keep(cur.name, cur.id)} hint={auto ? "Saved as it changes" : undefined}>Save {cur.name}</MenuItem> : null}<MenuItem onClick={() => { const n = ask(); if (n) void keep(n); }}>Save as new</MenuItem>{cur ? <MenuItem onClick={() => { const n = ask(cur.name); if (n) void keep(n, cur.id); }}>Rename</MenuItem> : null}{cur ? <MenuItem onClick={() => void keep(cur.name, cur.id).then(() => navigator.clipboard.writeText(`${location.origin}${location.pathname}?layout=${cur.id}`)).then(() => toast.success("Link copied"))}>Copy a link</MenuItem> : null}<MenuItem onClick={() => setAuto((v) => !v)} hint={auto ? "On" : "Off"}>Save by itself</MenuItem>
    <MenuItem onClick={() => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(doc())], { type: "application/json" })); a.download = `${cur?.name ?? "layout"}.json`; a.click(); }}>Download</MenuItem><MenuItem onClick={() => { const i = document.createElement("input"); i.type = "file"; i.accept = ".json"; i.onchange = () => void i.files?.[0]?.text().then((t) => { ws!.applyState(JSON.parse(t) as never); useDesk.setState({ layout: null }); }); i.click(); }}>Open a file</MenuItem>
    {list.data?.length ? <><hr />{list.data.map((l) => <div key={l.id} className="cht-saved"><button type="button" role="menuitem" onClick={() => void load(l.id)}><b>{l.name}</b><span>{l.about?.symbol}</span></button><button type="button" className="icon-btn" aria-label="Delete" onClick={(e) => { e.stopPropagation(); void kept.drop(l.id).then(again); if (cur?.id === l.id) { useDesk.setState({ layout: null }); try { localStorage.removeItem("atlas:layout"); } catch { /* blocked */ } } }}>×</button></div>)}</> : null}
  </PopMenu>;
}
