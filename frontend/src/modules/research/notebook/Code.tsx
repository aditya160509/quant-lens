"use client";

import { autocompletion, closeBrackets } from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { python } from "@codemirror/lang-python";
import { sql } from "@codemirror/lang-sql";
import { HighlightStyle, indentUnit, syntaxHighlighting } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import { EditorView, keymap, placeholder } from "@codemirror/view";
import { tags as t } from "@lezer/highlight";
import { useEffect, useRef } from "react";

const TONES = HighlightStyle.define([{ tag: [t.keyword, t.operatorKeyword, t.controlKeyword], color: "var(--s4)" }, { tag: [t.string, t.special(t.string)], color: "var(--s3)" }, { tag: [t.number, t.bool, t.null], color: "var(--s2)" }, { tag: t.comment, color: "var(--text-4)", fontStyle: "italic" }, { tag: [t.function(t.variableName), t.function(t.propertyName)], color: "var(--s1)" }]);
const LOOK = EditorView.theme({ "&": { fontSize: "13px", background: "none" }, "&.cm-focused": { outline: "none" }, ".cm-content": { fontFamily: "var(--code)", lineHeight: "1.6", padding: "10px 0", caretColor: "var(--text)" }, ".cm-line": { padding: "0 14px" }, ".cm-selectionBackground, &.cm-focused .cm-selectionBackground": { background: "var(--accent-soft) !important" }, ".cm-cursor": { borderLeftColor: "var(--text)" }, ".cm-placeholder": { color: "var(--text-4)" }, ".cm-tooltip": { border: "0", borderRadius: "8px", overflow: "hidden", background: "var(--raise)", color: "var(--text)", boxShadow: "var(--shadow)" }, ".cm-tooltip-autocomplete ul li[aria-selected]": { background: "var(--fill-3)", color: "var(--text)" } });

/** One cell's text. The names offered while typing are the notebook's own: columns, tables and what other cells make. */
export function Code({ value, kind, words, onChange, onRun, focus, label }: { value: string; kind: "py" | "sql" | "do"; words: string[]; onChange: (v: string) => void; onRun: (next: boolean) => void; focus?: boolean; label: string }) {
  const box = useRef<HTMLDivElement>(null), view = useRef<EditorView | null>(null), live = useRef({ words, onChange, onRun });
  useEffect(() => { live.current = { words, onChange, onRun }; });
  useEffect(() => {
    const v = new EditorView({ parent: box.current!, state: EditorState.create({ doc: value, extensions: [
      keymap.of([{ key: "Shift-Enter", run: () => { live.current.onRun(true); return true; } }, { key: "Mod-Enter", run: () => { live.current.onRun(false); return true; } }, ...defaultKeymap, ...historyKeymap, indentWithTab]),
      history(), closeBrackets(), indentUnit.of("    "), kind === "py" ? python() : kind === "sql" ? sql() : [], syntaxHighlighting(TONES), LOOK, EditorView.lineWrapping, placeholder(kind === "do" ? "Paste a .do file or SPSS syntax" : kind === "py" ? "df.describe()" : "select gender, avg(age) from df group by gender"), EditorView.contentAttributes.of({ "aria-label": label }),
      autocompletion({ override: [(c) => { const w = c.matchBefore(/[\w.]+/); if (!w || (w.from === w.to && !c.explicit)) return null; const at = w.text.lastIndexOf(".") + 1; return { from: w.from + at, options: live.current.words.map((x) => ({ label: x })), validFor: /^\w*$/ }; }] }),
      EditorView.updateListener.of((u) => { if (u.docChanged) live.current.onChange(u.state.doc.toString()); }),
    ] }) });
    view.current = v; if (focus) v.focus();
    return () => v.destroy();
  }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const v = view.current; if (v && v.state.doc.toString() !== value) v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: value } }); }, [value]);
  return <div ref={box} className="rs-cm" />;
}
