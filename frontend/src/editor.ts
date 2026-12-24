const INDENT = '    ';

export interface EditorSelection {
  value: string;
  start: number;
  end: number;
}

/** Insert an indent at the caret, or indent every line touched by a selection. */
export function indentSelection(value: string, start: number, end: number): EditorSelection {
  if (start === end) {
    return {
      value: value.slice(0, start) + INDENT + value.slice(end),
      start: start + INDENT.length,
      end: start + INDENT.length,
    };
  }
  const lineStart = value.lastIndexOf('\n', start - 1) + 1;
  const lines = value.slice(lineStart, end).split('\n');
  const indented = lines.map((line) => INDENT + line).join('\n');
  return {
    value: value.slice(0, lineStart) + indented + value.slice(end),
    start: start + INDENT.length,
    end: end + INDENT.length * lines.length,
  };
}
