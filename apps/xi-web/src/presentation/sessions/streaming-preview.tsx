import { StreamingMessage } from 'coding-agent-ui'
import type { GenerationPreview } from '@/domain/run'

const shortCommandLimit = 800

export function StreamingPreview({ preview }: { preview: GenerationPreview }) {
  const { kind, text, toolName } = preview
  return (
    <StreamingMessage
      kind={kind}
      text={text}
      label={toolName ? `Preparing ${toolName}` : undefined}
      code={Boolean(toolName)}
      animate={!toolName || (toolName === 'shell' && text.length <= shortCommandLimit)}
    />
  )
}
