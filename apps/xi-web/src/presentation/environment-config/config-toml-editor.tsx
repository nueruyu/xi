import {
  Button,
  CodeEditor,
  Disclosure,
  PreformattedText,
  Row,
  Stack,
  type CodeDiagnostic,
} from 'coding-agent-ui'
import { environmentConfigTemplate } from './config-template'

function diagnostics(text: string, error?: string): CodeDiagnostic[] {
  if (!error) return []
  const location = error.match(/line\s+(\d+)[,\s]+col(?:umn)?\s+(\d+)/i)
  if (!location) return []
  const lines = text.split('\n')
  const line = Number(location[1]) - 1
  if (line < 0 || line >= lines.length) return []
  const column = Math.min(Math.max(0, Number(location[2]) - 1), lines[line].length)
  const from = lines.slice(0, line).reduce((offset, value) => offset + value.length + 1, 0) + column
  return [{ from, to: Math.min(text.length, from + 1), severity: 'error', message: error }]
}

export function ConfigTomlEditor({
  label,
  text,
  repositories,
  readOnly,
  error,
  onChange,
}: {
  label: string
  text: string
  repositories: readonly string[]
  readOnly: boolean
  error?: string
  onChange?: (text: string) => void
}) {
  const example = environmentConfigTemplate(repositories)
  return (
    <Stack>
      <CodeEditor
        label={label}
        language="toml"
        value={text}
        onChange={onChange}
        readOnly={readOnly || !onChange}
        diagnostics={diagnostics(text, error)}
      />
      {onChange && (
        <Row wrap>
          {!text.trim() && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={readOnly || !example.canInsert}
              onClick={() => onChange(example.text)}
            >
              Insert template
            </Button>
          )}
          <Disclosure summary="View TOML template">
            <PreformattedText>{example.text}</PreformattedText>
          </Disclosure>
        </Row>
      )}
    </Stack>
  )
}
