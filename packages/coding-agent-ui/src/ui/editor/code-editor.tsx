import { defaultKeymap, history, historyKeymap } from '@codemirror/commands'
import { indentOnInput } from '@codemirror/language'
import { setDiagnostics } from '@codemirror/lint'
import { Annotation, Compartment, EditorState, Transaction } from '@codemirror/state'
import {
  drawSelection,
  EditorView,
  highlightActiveLine,
  highlightActiveLineGutter,
  keymap,
  lineNumbers,
} from '@codemirror/view'
import { useEffect, useRef, useState } from 'react'
import { editorLanguage, type CodeEditorLanguage } from './languages.js'
import { editorTheme } from './theme.js'

export interface CodeDiagnostic {
  from: number
  to: number
  message: string
  severity: 'error' | 'warning' | 'info'
}

export interface CodeEditorProps {
  label: string
  language: CodeEditorLanguage
  value: string
  onChange?: (value: string) => void
  readOnly?: boolean
  diagnostics?: readonly CodeDiagnostic[]
  size?: 'default' | 'compact'
}

const externalChange = Annotation.define<boolean>()
const emptyDiagnostics: readonly CodeDiagnostic[] = []

function configuration(language: CodeEditorLanguage, label: string, readOnly: boolean) {
  return [
    editorLanguage(language),
    EditorState.readOnly.of(readOnly),
    EditorView.editable.of(!readOnly),
    EditorView.contentAttributes.of({
      'aria-label': label,
      'aria-readonly': String(readOnly),
      spellcheck: 'false',
    }),
  ]
}

export function CodeEditor({
  label,
  language,
  value,
  onChange,
  readOnly = false,
  diagnostics = emptyDiagnostics,
  size = 'default',
}: CodeEditorProps) {
  const host = useRef<HTMLDivElement>(null)
  const view = useRef<EditorView | null>(null)
  const initial = useRef({ label, language, value, readOnly })
  const notify = useRef(onChange)
  const [settings] = useState(() => new Compartment())

  useEffect(() => {
    notify.current = onChange
  }, [onChange])

  useEffect(() => {
    if (!host.current) return
    const start = initial.current
    const editor = new EditorView({
      parent: host.current,
      state: EditorState.create({
        doc: start.value,
        extensions: [
          lineNumbers(),
          highlightActiveLine(),
          highlightActiveLineGutter(),
          history(),
          drawSelection(),
          indentOnInput(),
          keymap.of([...defaultKeymap, ...historyKeymap]),
          ...editorTheme,
          settings.of(configuration(start.language, start.label, start.readOnly)),
          EditorView.updateListener.of((update) => {
            if (
              update.docChanged &&
              !update.transactions.some((transaction) => transaction.annotation(externalChange))
            )
              notify.current?.(update.state.doc.toString())
          }),
        ],
      }),
    })
    view.current = editor
    return () => {
      view.current = null
      editor.destroy()
    }
  }, [settings])

  useEffect(() => {
    view.current?.dispatch({ effects: settings.reconfigure(configuration(language, label, readOnly)) })
  }, [settings, language, label, readOnly])

  useEffect(() => {
    const editor = view.current
    if (!editor || editor.state.doc.toString() === value) return
    editor.dispatch({
      changes: { from: 0, to: editor.state.doc.length, insert: value },
      annotations: [externalChange.of(true), Transaction.addToHistory.of(false)],
    })
  }, [value])

  useEffect(() => {
    const editor = view.current
    if (!editor) return
    const length = editor.state.doc.length
    editor.dispatch(
      setDiagnostics(
        editor.state,
        diagnostics.filter(
          (item) => item.from >= 0 && item.from <= item.to && item.to <= length,
        ),
      ),
    )
  }, [diagnostics, value])

  return <div ref={host} data-slot="code-editor" data-size={size} />
}
