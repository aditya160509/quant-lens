// The editor is loaded at run time, so the key packages (monaco-vim, monaco-emacs, both MIT) are given that one and not a second copy of it.
const m = globalThis.monaco ?? {};
export const { KeyCode, KeyMod, Position, Range, Selection, SelectionDirection, Emitter, editor, languages, Uri } = m;
