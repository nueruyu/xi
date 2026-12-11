import { Grid, MessageMarkdown, Notice, RetryNotice } from 'coding-agent-ui'

export function InspectionSummary({
  summary,
  loading,
  error,
  reload,
}: {
  summary?: { title: string | null; content: string } | null
  loading: boolean
  error?: string
  reload: () => void
}) {
  return (
    <Grid>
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
