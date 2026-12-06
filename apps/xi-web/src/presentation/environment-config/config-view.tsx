import { Stack } from 'coding-agent-ui'
import { NetworkSettings } from './network-settings'
import { WebResearchSettings } from './web-research-settings'
import { RepositorySettings } from './repository-settings'
import type { ConfigViewProps } from './config-fields'

export function ConfigView(props: ConfigViewProps) {
  return (
    <Stack gap="lg">
      <NetworkSettings {...props} />
      <WebResearchSettings {...props} />
      <RepositorySettings {...props} />
    </Stack>
  )
}
