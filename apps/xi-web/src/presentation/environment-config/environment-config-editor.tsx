import { useState } from 'react'
import {
  Button,
  CodeEditor,
  Disclosure,
  Notice,
  PreformattedText,
  Row,
  Stack,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  type CodeDiagnostic,
} from 'coding-agent-ui'
import type { ConfigScope } from '@/application/environment-config'
import { ConfigSettings } from './config-settings'
import { researchLabel } from './config-fields'
import { environmentConfigTemplate } from './config-template'
import { EffectiveConfig } from './effective-config'
import type { useConfigEditor } from './use-config-editor'

type View = 'settings' | 'toml' | 'effective'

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

export function EnvironmentConfigEditor({
  scope,
  repositories,
  text,
  onChange,
  inheritedText,
  editor,
  disabled,
}: {
  scope: ConfigScope
  repositories: readonly string[]
  text: string
  onChange: (text: string) => void
  inheritedText?: string
  editor: ReturnType<typeof useConfigEditor>
  disabled: boolean
}) {
  const [tab, setTab] = useState<View>('settings')
  const [tomlOpened, setTomlOpened] = useState(false)
  const resolution = editor.preview?.resolution
  const example = environmentConfigTemplate(repositories)
  const readOnly = disabled || editor.editing
  const error = editor.error
  return (
    <Stack>
      <Tabs
        value={tab}
        onValueChange={(value) => {
          setTab(value as View)
          if (value === 'toml') setTomlOpened(true)
        }}
      >
        <TabsList aria-label="Configuration views" variant="line">
          <TabsTrigger value="settings">Settings</TabsTrigger>
          <TabsTrigger value="toml">TOML</TabsTrigger>
          <TabsTrigger value="effective">Effective Config</TabsTrigger>
        </TabsList>
        <TabsContent value="settings">
          {resolution ? (
            <ConfigSettings
              scope={scope}
              resolution={resolution}
              disabled={readOnly || !editor.valid}
              apply={editor.apply}
            />
          ) : (
            <Notice tone="muted">
              {error ? 'Correct the configuration in the TOML tab.' : 'Loading configuration…'}
            </Notice>
          )}
        </TabsContent>
        <TabsContent value="toml" keepMounted={tomlOpened}>
          <Stack>
            {inheritedText !== undefined && (
              <Disclosure summary="Environment at session creation">
                <CodeEditor
                  label="Environment at session creation"
                  value={inheritedText}
                  language="toml"
                  readOnly
                  size="compact"
                />
              </Disclosure>
            )}
            <CodeEditor
              label={
                scope === 'session'
                  ? 'Session overrides (TOML)'
                  : 'Environment configuration (TOML)'
              }
              language="toml"
              value={text}
              onChange={onChange}
              readOnly={readOnly}
              diagnostics={diagnostics(text, error)}
            />
            {resolution && (
              <>
                <Notice tone="muted">
                  VM HTTPS hosts:{' '}
                  {resolution.network.effective_hosts.join(', ') || 'None (offline)'}
                </Notice>
                <Notice tone="muted">
                  Web research: {researchLabel(resolution.web_research.effective)}
                </Notice>
              </>
            )}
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
          </Stack>
        </TabsContent>
        <TabsContent value="effective">
          {resolution ? (
            <EffectiveConfig
              scope={scope}
              resolution={resolution}
              saved={editor.saved?.resolution}
            />
          ) : (
            <Notice tone="muted">
              A valid configuration is needed to show effective settings.
            </Notice>
          )}
        </TabsContent>
      </Tabs>
      {error && (
        <Row wrap>
          <Notice tone="error">{error}</Notice>
          <Button type="button" variant="outline" size="sm" onClick={editor.retry}>
            Retry preview
          </Button>
        </Row>
      )}
      {editor.editing ? (
        <Notice tone="muted">Applying configuration change…</Notice>
      ) : editor.pending ? (
        <Notice tone="muted">Validating configuration…</Notice>
      ) : editor.valid ? (
        <Notice tone="muted">Configuration is valid.</Notice>
      ) : null}
    </Stack>
  )
}
