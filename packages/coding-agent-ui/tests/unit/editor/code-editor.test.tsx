// @vitest-environment jsdom

import { EditorView } from '@codemirror/view'
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CodeEditor } from '../../../src/index.js'

afterEach(cleanup)

it('emits user edits but not external changes and supports read-only mode', () => {
  const onChange = vi.fn()
  const props = { label: 'Configuration', language: 'toml' as const, onChange }
  const { rerender } = render(<CodeEditor {...props} value="a = true" />)
  const host = screen.getByRole('textbox', { name: 'Configuration' })
  const editor = EditorView.findFromDOM(host)
  if (!editor) throw new Error('Missing editor')
  act(() => editor.dispatch({ changes: { from: 0, to: 8, insert: 'a = false' } }))
  expect(onChange).toHaveBeenCalledWith('a = false')
  rerender(<CodeEditor {...props} value="b = true" readOnly />)
  expect(editor.state.doc.toString()).toBe('b = true')
  expect(editor.state.readOnly).toBe(true)
  expect(onChange).toHaveBeenCalledTimes(1)
})
