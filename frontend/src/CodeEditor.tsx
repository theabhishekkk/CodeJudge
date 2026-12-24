import { lazy, Suspense } from 'react';

export interface CodeEditorProps {
  value: string;
  language: string;
  label: string;
  readOnly?: boolean;
  onChange?: (value: string) => void;
  onSubmit?: () => void;
}

// The editor is the largest dependency, so only pages that show code download it.
const CodeMirrorEditor = lazy(() => import('./CodeMirrorEditor'));

export function CodeEditor(props: CodeEditorProps) {
  return (
    <Suspense fallback={<pre className="code-fallback">{props.value}</pre>}>
      <CodeMirrorEditor {...props} />
    </Suspense>
  );
}
