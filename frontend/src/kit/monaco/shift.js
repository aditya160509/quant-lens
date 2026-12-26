/** Indents lines or takes the indent back, as monaco's own command of this name does, which the loaded editor does not give out. */
export class ShiftCommand {
  constructor(range, options) { this.range = range; this.options = options; }
  getEditOperations(model, builder) {
    const { isUnshift, tabSize = 4, insertSpaces = true, indentSize = tabSize } = this.options, { startLineNumber: a, endLineNumber: b, endColumn } = this.range;
    for (let line = a; line <= (b > a && endColumn === 1 ? b - 1 : b); line++) {
      const text = model.getLineContent(line);
      if (isUnshift) { const n = /^\t/.test(text) ? 1 : Math.min(indentSize, /^ */.exec(text)[0].length); if (n) builder.addEditOperation({ startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: n + 1 }, ""); }
      else if (text) builder.addEditOperation({ startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: 1 }, insertSpaces ? " ".repeat(indentSize) : "\t");
    }
    this.id = builder.trackSelection(this.range);
  }
  computeCursorState(_, helper) { return helper.getTrackedSelection(this.id); }
}
