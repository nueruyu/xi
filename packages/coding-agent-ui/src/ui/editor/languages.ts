import { StreamLanguage } from '@codemirror/language'
import { toml } from '@codemirror/legacy-modes/mode/toml'
import type { Extension } from '@codemirror/state'

const languages = {
  text: [],
  toml: StreamLanguage.define(toml),
} satisfies Record<string, Extension>

export type CodeEditorLanguage = keyof typeof languages

export function editorLanguage(language: CodeEditorLanguage): Extension {
  return languages[language]
}
