import { useEffect, useRef } from 'react';
import { indentWithTab } from '@codemirror/commands';
import { cpp } from '@codemirror/lang-cpp';
import { go } from '@codemirror/lang-go';
import { java } from '@codemirror/lang-java';
import { javascript } from '@codemirror/lang-javascript';
import { python } from '@codemirror/lang-python';
import { rust } from '@codemirror/lang-rust';
import { HighlightStyle, indentUnit, syntaxHighlighting, type LanguageSupport } from '@codemirror/language';
import { Compartment, EditorState, Prec } from '@codemirror/state';
import { EditorView, keymap } from '@codemirror/view';
import { tags } from '@lezer/highlight';
import { basicSetup } from 'codemirror';
import type { CodeEditorProps } from './CodeEditor';
import type { LanguageId } from './languages';

const LANGUAGE_SUPPORT: Record<LanguageId, () => LanguageSupport> = {
  python3: python,
  cpp17: cpp,
  javascript,
  java,
  go,
  rust,
};

// Colours are CSS variables, so the editor follows the page theme.
const highlighting = HighlightStyle.define([
  { tag: [tags.keyword, tags.modifier, tags.operatorKeyword], color: 'var(--syntax-keyword)' },
  { tag: [tags.string, tags.character, tags.special(tags.string)], color: 'var(--syntax-string)' },
  { tag: [tags.number, tags.bool, tags.null], color: 'var(--syntax-number)' },
  { tag: [tags.comment, tags.meta], color: 'var(--syntax-comment)', fontStyle: 'italic' },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName), tags.macroName], color: 'var(--syntax-function)' },
  { tag: [tags.typeName, tags.className, tags.namespace], color: 'var(--syntax-type)' },
]);

function languageExtension(id: string) {
  return id in LANGUAGE_SUPPORT ? LANGUAGE_SUPPORT[id as LanguageId]() : [];
}

export default function CodeMirrorEditor({ value, language, label, readOnly = false, onChange, onSubmit }: CodeEditorProps) {
  const container = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const languageSlot = useRef(new Compartment());
  // The editor outlives renders, so its listeners read the latest callbacks from here.
  const callbacks = useRef({ onChange, onSubmit });
  callbacks.current = { onChange, onSubmit };

  useEffect(() => {
    const editor = new EditorView({
      parent: container.current!,
      state: EditorState.create({
        doc: value,
        extensions: [
          Prec.highest(keymap.of([{
            key: 'Mod-Enter',
            run: () => {
              callbacks.current.onSubmit?.();
              return true;
            },
          }])),
          basicSetup,
          keymap.of([indentWithTab]),
          indentUnit.of('    '),
          languageSlot.current.of(languageExtension(language)),
          syntaxHighlighting(highlighting),
          EditorState.readOnly.of(readOnly),
          EditorView.contentAttributes.of({ 'aria-label': label }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) callbacks.current.onChange?.(update.state.doc.toString());
          }),
        ],
      }),
    });
    view.current = editor;
    return () => {
      view.current = null;
      editor.destroy();
    };
    // Later changes to the value and language are applied by the effects below.
  }, [readOnly, label]);

  useEffect(() => {
    const editor = view.current;
    if (editor && editor.state.doc.toString() !== value) {
      editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: value } });
    }
  }, [value]);

  useEffect(() => {
    view.current?.dispatch({ effects: languageSlot.current.reconfigure(languageExtension(language)) });
  }, [language]);

  return <div className={`code-mirror ${readOnly ? 'code-mirror-readonly' : ''}`} ref={container} />;
}
