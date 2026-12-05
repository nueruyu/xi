import { Stack } from 'coding-agent-ui'
import { NetworkSettings } from './network-settings'
import { WebResearchSettings } from './web-research-settings'
import { RepositorySettings } from './repository-settings'
import type { ConfigSettingsProps } from './config-fields'

export function ConfigSettings(props: ConfigSettingsProps) {
  return (
    <Stack gap="lg">
      <NetworkSettings {...props} />
      <WebResearchSettings {...props} />
      <RepositorySettings {...props} />
    </Stack>
  )
}
