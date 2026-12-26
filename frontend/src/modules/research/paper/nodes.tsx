"use client";

import { mergeAttributes, Node, NodeViewWrapper, ReactNodeViewRenderer, type NodeViewProps } from "@tiptap/react";
import katex from "katex";
import "katex/dist/katex.min.css";
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Sigma, X } from "@/kit/icons";
import { BASE, useRun, type Project } from "../api";
import { show } from "../format";
import { PrintTable } from "../study/AnswerView";

/** What the pieces of a paper need to know: the project, how its exhibits are numbered and its library. */
export type Desk = { project: Project; labels: Map<string, string>; refs: Map<string, string>; openRun: (id: string) => void };
export const PaperDesk = createContext<Desk | null>(null);
export const partKey = (run: string, part: string) => `${run}|${part}`;

const attr = (name: string, start: unknown = null) => ({ default: start, parseHTML: (e: HTMLElement) => { const v = e.getAttribute(`data-${name}`); return v === null ? start : typeof start === "object" && start !== null ? JSON.parse(v) as unknown : typeof start === "boolean" ? v === "true" : v; }, renderHTML: (a: Record<string, unknown>) => (a[name] === null || a[name] === undefined ? {} : { [`data-${name}`]: typeof a[name] === "object" ? JSON.stringify(a[name]) : String(a[name]) }) });

const atom = (name: string, inline: boolean, attrs: Record<string, unknown>, view: (p: NodeViewProps) => React.ReactNode) => Node.create({
  name, group: inline ? "inline" : "block", inline, atom: true, selectable: true, draggable: !inline,
  addAttributes: () => Object.fromEntries(Object.entries(attrs).map(([k, v]) => [k, attr(k, v)])),
  parseHTML: () => [{ tag: `${inline ? "span" : "div"}[data-node="${name}"]` }],
  renderHTML: ({ HTMLAttributes }) => [inline ? "span" : "div", mergeAttributes(HTMLAttributes, { "data-node": name })],
  addNodeView: () => ReactNodeViewRenderer(view as never),
});

function ExhibitView({ node, updateAttributes, deleteNode, selected }: NodeViewProps) {
  const a = node.attrs as { run: string; part: string; caption: string; stars: boolean; under: "se" | "t" }, desk = useContext(PaperDesk), run = useRun(a.run), [kind, id] = a.part.split(":");
  const table = kind === "table" ? run.data?.answer.tables.find((t) => t.id === id) : undefined, chart = kind === "chart" ? run.data?.answer.charts.find((c) => c.id === id) : undefined, got = table ?? chart;
  return (
    <NodeViewWrapper className="rs-ex" data-on={selected || undefined}>
      <div className="rs-ex-h" contentEditable={false}><b>{desk?.labels.get(partKey(a.run, a.part)) ?? (kind === "table" ? "Table" : "Chart")}.</b>
        <input aria-label="Caption" value={a.caption || got?.title || ""} onChange={(e) => updateAttributes({ caption: e.target.value })} />
        {run.data?.stale ? <span className="rs-warn">Old data</span> : null}
        <button type="button" className="btn sm ghost" onClick={() => desk?.openRun(a.run)}>Open</button><button type="button" className="btn icon sm ghost" aria-label="Take out" onClick={deleteNode}><X size={13} /></button></div>
      {/* oxlint-disable-next-line next/no-img-element -- drawn by our own server, at the size it is shown */}
      <div contentEditable={false}>{table ? <PrintTable table={table} star={a.stars !== false} under={a.under ?? "se"} /> : chart ? <img alt={chart.title} src={`${BASE}/runs/${a.run}/chart/${id}?v=${run.data?.created ?? 0}${run.data?.stale ? "s" : ""}`} loading="lazy" /> : <p className="rs-faint">{run.isLoading ? "Loading" : "This result is no longer in the project"}</p>}</div>
    </NodeViewWrapper>
  );
}

function NumberView({ node, selected }: NodeViewProps) {
  const a = node.attrs as { run: string; fact: string; as: string | null }, run = useRun(a.run), f = run.data?.answer.facts[a.fact], desk = useContext(PaperDesk);
  return <NodeViewWrapper as="span" className="rs-num" data-on={selected || undefined} data-old={run.data?.stale || undefined} title={f ? `${f.label}, from ${run.data?.title || run.data?.name}` : "Lost its result"} onDoubleClick={() => desk?.openRun(a.run)}>{f ? show(f.value, a.as ?? f.as) : "?"}</NodeViewWrapper>;
}

function CiteView({ node, selected }: NodeViewProps) {
  const ids = (node.attrs.ids as string[]) ?? [], desk = useContext(PaperDesk);
  return <NodeViewWrapper as="span" className="rs-cite" data-on={selected || undefined} data-old={ids.some((i) => !desk?.refs.has(i)) || undefined}>({ids.map((i) => desk?.refs.get(i) ?? `${i}?`).join("; ")}{node.attrs.page ? `, p. ${node.attrs.page as string}` : ""})</NodeViewWrapper>;
}

function RefView({ node, selected }: NodeViewProps) {
  const desk = useContext(PaperDesk);
  return <NodeViewWrapper as="span" className="rs-num" data-on={selected || undefined}>{desk?.labels.get(partKey(node.attrs.run as string, node.attrs.part as string)) ?? "Table ?"}</NodeViewWrapper>;
}

function MathView({ node, updateAttributes, selected, deleteNode }: NodeViewProps) {
  const block = node.type.name === "mathBlock", tex = (node.attrs.tex as string) ?? "", [edit, setEdit] = useState(!tex);
  const html = useMemo(() => katex.renderToString(tex || "\\ldots", { throwOnError: false, displayMode: block, errorColor: "var(--down)" }), [tex, block]);
  const box = useRef<HTMLTextAreaElement>(null);
  // The editor takes the focus back after it puts a node in, so the box asks for it a moment later.
  useEffect(() => { if (edit) { const t = setTimeout(() => box.current?.focus(), 30); return () => clearTimeout(t); } }, [edit]);
  const done = () => { if (tex.trim()) setEdit(false); else deleteNode(); };
  return <NodeViewWrapper as={block ? "div" : "span"} className={block ? "rs-math block" : "rs-math"} data-on={selected || undefined}>
    <span dangerouslySetInnerHTML={{ __html: html }} onClick={() => setEdit(true)} />
    {edit ? <span className="rs-math-e" contentEditable={false}><Sigma size={13} /><textarea ref={box} rows={block ? 3 : 1} aria-label="Equation in LaTeX" value={tex} placeholder="y_{it} = \alpha + \beta x_{it} + \varepsilon_{it}" onChange={(e) => updateAttributes({ tex: e.target.value })} onBlur={done} onKeyDown={(e) => { if (e.key === "Escape" || (e.key === "Enter" && !e.shiftKey)) { e.preventDefault(); done(); } }} /></span> : null}
  </NodeViewWrapper>;
}

export const NODES = [
  atom("exhibit", false, { run: "", part: "", caption: "", note: "", stars: true, under: "se", hide: [], width: null }, (p) => <ExhibitView {...p} />),
  atom("number", true, { run: "", fact: "", as: null }, (p) => <NumberView {...p} />),
  atom("cite", true, { ids: [], page: "" }, (p) => <CiteView {...p} />),
  atom("ref", true, { run: "", part: "" }, (p) => <RefView {...p} />),
  atom("math", true, { tex: "" }, (p) => <MathView {...p} />),
  atom("mathBlock", false, { tex: "" }, (p) => <MathView {...p} />),
  atom("pageBreak", false, {}, ({ selected }) => <NodeViewWrapper className="rs-break" data-on={selected || undefined}><span>New page</span></NodeViewWrapper>),
];
