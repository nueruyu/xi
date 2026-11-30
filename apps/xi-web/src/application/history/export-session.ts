import type { SessionHistoryGateway } from '@/application/ports'
import type { FollowUp } from '@/domain/run'
import { isAssistantMessage, transcriptEventsByRun, type Activity } from '@/domain/history'

// Tool output and patches can contain Markdown fences of their own.
function literal(text: string) {
  let length = 3
  for (const match of text.matchAll(/`+/g)) length = Math.max(length, match[0].length + 1)
  const fence = '`'.repeat(length)
  return `${fence}\n${text}\n${fence}`
}

function toolDetail(event: Activity, detail: string) {
  // Keep legacy, truncated and tool-specific payloads verbatim.
  let value: unknown
  try {
    value = JSON.parse(detail)
  } catch {
    return literal(detail)
  }
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return literal(detail)
  const fields = value as Record<string, unknown>
  if (
    event.kind === 'tool_result' &&
    Object.keys(fields).length === 3 &&
    typeof fields.exit_code === 'number' &&
    typeof fields.stdout === 'string' &&
    typeof fields.stderr === 'string'
  ) {
    return `Exit code: ${fields.exit_code}\n\n**stdout**\n\n${literal(fields.stdout)}\n\n**stderr**\n\n${literal(fields.stderr)}`
  }
  if (event.kind === 'tool_reply' || event.kind === 'tool_rejected') {
    if (
      Object.keys(fields).length === 2 &&
      typeof fields.arguments === 'string' &&
      typeof fields.response === 'string'
    )
      return `**Arguments**\n\n${literal(fields.arguments)}\n\n**Response**\n\n${literal(fields.response)}`
  }
  return literal(detail)
}

function eventMarkdown(event: Activity) {
  const kind = event.kind.replaceAll('_', ' ')
  const tool = event.kind.startsWith('tool_')
  const label = isAssistantMessage(event)
    ? 'Assistant'
    : kind.charAt(0).toUpperCase() + kind.slice(1)
  const parts = [`### ${label}${tool ? ' · ' + event.text : ''}`]
  const metadata = [
    event.toolCallId && `Call: ${event.toolCallId}`,
    event.repository && `Repository: ${event.repository}`,
    event.observedAt,
  ].filter(Boolean)
  if (metadata.length) parts.push(metadata.join(' · '))
  if (!tool && event.text) {
    const patch = event.kind === 'diff' || event.kind === 'run_diff'
    parts.push(patch ? literal(event.text) : event.text)
  }
  if (event.detail !== null)
    parts.push(tool ? toolDetail(event, event.detail) : literal(event.detail))
  return parts.join('\n\n')
}

function followUpMarkdown(input: FollowUp) {
  return `### User · follow-up

${input.id} · ${input.delivered ? 'delivered' : 'undelivered'}

${input.prompt}`
}

export interface SessionExportFile {
  readonly filename: string
  readonly markdown: string
}

export async function exportSession(
  history: Pick<SessionHistoryGateway, 'getSnapshot'>,
  sessionId: string,
): Promise<SessionExportFile> {
  const { session, runs, events, sessionUsage } = await history.getSnapshot(sessionId, 'full')
  const parts = [
    `# ${session.title}`,
    [
      `- Session: ${session.id}`,
      `- Created: ${session.createdAt}`,
      `- Environment: ${session.environmentName}`,
      ...session.repositories.map((repo) => `- Repository: ${repo}`),
    ].join('\n'),
  ]
  if (sessionUsage?.recorded)
    parts.push('**Session usage**', literal(JSON.stringify(sessionUsage, null, 2)))

  const byRun = transcriptEventsByRun(events)
  for (const [index, run] of runs.entries()) {
    parts.push(
      `## Run ${index + 1} · ${run.status}`,
      `${run.id} · ${run.createdAt}`,
      '### User',
      run.prompt,
    )
    const followUps = new Map(run.followUps.map((input) => [input.id, input]))
    let lastAssistantText: string | undefined
    for (const event of byRun.get(run.id) ?? []) {
      if (event.kind === 'follow_up_accepted' && event.detail) {
        const input = followUps.get(event.detail)
        if (input) {
          parts.push(followUpMarkdown(input))
          followUps.delete(input.id)
          continue
        }
      }
      if (event.kind === 'completed' && event.text === lastAssistantText) continue
      if (event.kind === 'text') lastAssistantText = event.text
      parts.push(eventMarkdown(event))
    }
    // Older histories may have a follow-up without an acceptance event.
    for (const input of followUps.values()) parts.push(followUpMarkdown(input))
    if (run.usage) parts.push('**Run usage**', literal(JSON.stringify(run.usage, null, 2)))
  }
  return { filename: `xi-session-${session.id}.md`, markdown: parts.join('\n\n') + '\n' }
}
