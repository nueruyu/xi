import type { ApiSchemas } from '@xi/api-client'

export type ConfigEdit = ApiSchemas['TomlEditDTO']
export type ConfigResolution = ApiSchemas['EnvironmentConfigResolutionDTO']
export type ConfigPreview = ApiSchemas['EnvironmentConfigPreviewResponse']
export type ConfigScope = 'environment' | 'session'
export type ConfigTarget =
  | { scope: 'environment'; repositories: readonly string[] }
  | { scope: 'session'; sessionId: string }

export { sameConfig } from './config-comparison'
export { useConfigEditor } from './use-config-editor'
export { useSessionConfigEditor } from './use-session-config-editor'
