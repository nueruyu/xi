import { useState } from 'react'
import {
  Button,
  Notice,
  Row,
  Stack,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from 'coding-agent-ui'
import type { ConfigResolution, ConfigScope } from '@/application/environment-config'
import { ConfigView } from './config-view'
import { ConfigTomlEditor } from './config-toml-editor'
import type { ConfigControls } from './config-fields'
import type { useConfigEditor } from './use-config-editor'

type Layer = ConfigScope | 'effective'
type Format = 'ui' | 'toml'

function ConfigLayer({
  scope,
  text,
  label,
  description,
  repositories,
  resolution,
  controls,
  error,
  unavailable = false,
  onChange,
  readOnly = false,
}: {
  scope: ConfigScope
  text: string
  label: string
  description: string
  repositories: readonly string[]
  resolution?: ConfigResolution
  controls?: ConfigControls
  error?: string
  unavailable?: boolean
  onChange?: (text: string) => void
  readOnly?: boolean
}) {
  const [format, setFormat] = useState<Format>('ui')
  const [tomlOpened, setTomlOpened] = useState(false)
  return (
    <Stack>
      <Notice tone="muted">{description}</Notice>
      {unavailable && resolution && (
        <Notice tone="muted">Enter valid repositories to update the configuration preview.</Notice>
      )}
      <Tabs
        value={format}
        onValueChange={(value) => {
          setFormat(value as Format)
          if (value === 'toml') setTomlOpened(true)
        }}
      >
        <TabsList aria-label="Configuration format">
          <TabsTrigger value="ui">UI</TabsTrigger>
          <TabsTrigger value="toml">TOML</TabsTrigger>
        </TabsList>
        <TabsContent value="ui" keepMounted>
          {resolution ? (
            <ConfigView scope={scope} resolution={resolution} controls={controls} />
          ) : (
            <Notice tone="muted">
              {unavailable
                ? 'Enter valid repositories to edit access settings.'
                : error
                  ? 'Correct the configuration in the TOML view.'
                  : 'Loading configuration…'}
            </Notice>
          )}
        </TabsContent>
        <TabsContent value="toml" keepMounted={tomlOpened}>
          <ConfigTomlEditor
            label={label}
            text={text}
            repositories={repositories}
            readOnly={readOnly || !onChange}
            error={error}
            onChange={onChange}
          />
        </TabsContent>
      </Tabs>
    </Stack>
  )
}

export function EnvironmentConfigEditor({
  scope,
  repositories,
  text,
  onChange,
  inheritedText,
  environmentName,
  editor,
  disabled,
}: {
  scope: ConfigScope
  repositories: readonly string[]
  text: string
  onChange: (text: string) => void
  inheritedText?: string
  environmentName?: string
  editor: ReturnType<typeof useConfigEditor>
  disabled: boolean
}) {
  const [layer, setLayer] = useState<Layer>(scope)
  const resolution = editor.displayPreview?.resolution
  const saved = editor.saved?.resolution
  const error = editor.error
  const controls = { disabled: disabled || !editor.valid, apply: editor.apply }
  const changed = editor.changed
  return (
    <Stack>
      <Tabs value={layer} onValueChange={(value) => setLayer(value as Layer)}>
        <TabsList aria-label="Configuration layers" variant="line">
          {scope === 'session' && <TabsTrigger value="session">Session</TabsTrigger>}
          <TabsTrigger value="environment">Environment</TabsTrigger>
          <TabsTrigger value="effective">Effective</TabsTrigger>
        </TabsList>
        <TabsContent value={scope} keepMounted>
          <ConfigLayer
            scope={scope}
            text={text}
            label={
              scope === 'session' ? 'Session overrides (TOML)' : 'Environment configuration (TOML)'
            }
            description={scope === 'session' ? 'Session overrides' : 'Environment configuration'}
            repositories={repositories}
            resolution={resolution}
            controls={controls}
            readOnly={disabled || editor.editing}
            error={error}
            unavailable={editor.unavailable}
            onChange={onChange}
          />
        </TabsContent>
        {scope === 'session' && (
          <TabsContent value="environment" keepMounted>
            <ConfigLayer
              scope="environment"
              text={inheritedText ?? ''}
              label="Environment at session creation"
              description={
                environmentName
                  ? environmentName + ' · Session snapshot (read only)'
                  : 'Environment at session creation (read only)'
              }
              repositories={repositories}
              resolution={saved ?? resolution}
            />
          </TabsContent>
        )}
        <TabsContent value="effective">
          {resolution ? (
            <Stack>
              <Notice tone="muted">
                {!editor.preview
                  ? 'Last valid configuration (not up to date)'
                  : changed
                    ? 'Preview including unsaved changes'
                    : 'Effective configuration'}
              </Notice>
              <ConfigView
                scope="effective"
                resolution={resolution}
                saved={editor.preview ? saved : undefined}
              />
            </Stack>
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
      ) : null}
    </Stack>
  )
}
