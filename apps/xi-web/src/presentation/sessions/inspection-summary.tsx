import { Grid, MessageMarkdown, Notice, RetryNotice, Text } from 'coding-agent-ui'
import type { ModelProfile } from '@/domain/run'
import { profileLabels } from './format'

export function InspectionSummary({
  summary,
  modelProfile,
  loading,
  error,
  reload,
}: {
  summary?: { title: string | null; content: string } | null
  modelProfile?: ModelProfile
  loading: boolean
  error?: string
  reload: () => void
}) {
  return (
    <Grid>
      {modelProfile && <Text tone="muted">Model profile: {profileLabels[modelProfile]}</Text>}
      {error && <RetryNotice message={error} label="Retry summary" retry={reload} />}
      {summary?.title && <h2>{summary.title}</h2>}
      {summary?.content ? (
        <MessageMarkdown text={summary.content} />
      ) : (
        <Notice>{loading ? 'Loading summary…' : 'No summary available yet.'}</Notice>
      )}
    </Grid>
  )
}
