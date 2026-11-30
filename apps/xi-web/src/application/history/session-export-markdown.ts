import { isAssistantMessage } from '@/domain/history'
import type {
  SessionExportData,
  SessionExportEntry,
  SessionExportRun,
  ToolDetail,
} from './session-export-data'

export function renderSessionMarkdown({ session, sessionUsage, runs }: SessionExportData) {
  return (
    blocks([
      `# ${session.title}`,
      [
        `- Session: ${session.id}`,
        `- Created: ${session.createdAt}`,
        `- Environment: ${session.environmentName}`,
        ...session.repositories.map((repo) => `- Repository: ${repo}`),
      ].join('\n'),
      sessionUsage?.recorded ? usageBlock('Session usage', sessionUsage) : undefined,
      ...runs.map(renderRun),
    ]) + '\n'
  )
}

function renderRun({ run, entries }: SessionExportRun, index: number) {
  return blocks([
    `## Run ${index + 1} · ${run.status}`,
    `${run.id} · ${run.createdAt}`,
    '### User',
    run.prompt,
    ...entries.map(renderEntry),
    run.usage ? usageBlock('Run usage', run.usage) : undefined,
  ])
}

function renderEntry(entry: SessionExportEntry) {
  if (entry.kind === 'follow-up') {
    const { input } = entry
    return blocks([
      '### User · follow-up',
      `${input.id} · ${input.delivered ? 'delivered' : 'undelivered'}`,
      input.prompt,
    ])
  }

  const { event, toolDetail } = entry
  const kind = event.kind.replaceAll('_', ' ')
  const label = isAssistantMessage(event)
    ? 'Assistant'
    : kind.charAt(0).toUpperCase() + kind.slice(1)
  const tool = event.kind.startsWith('tool_')
  const patch = event.kind === 'diff' || event.kind === 'run_diff'
  const metadata = [
    event.toolCallId && `Call: ${event.toolCallId}`,
    event.repository && `Repository: ${event.repository}`,
    event.observedAt,
  ].filter(Boolean)

  return blocks([
    `### ${label}${tool ? ' · ' + event.text : ''}`,
    metadata.length ? metadata.join(' · ') : undefined,
    !tool && event.text ? (patch ? fenced(event.text) : event.text) : undefined,
    renderDetail(event.detail, toolDetail),
  ])
}

function renderDetail(detail: string | null, tool?: ToolDetail) {
  switch (tool?.kind) {
    case 'process':
      return blocks([
        `Exit code: ${tool.exitCode}`,
        '**stdout**',
        fenced(tool.stdout),
        '**stderr**',
        fenced(tool.stderr),
      ])
    case 'reply':
      return blocks([
        '**Arguments**',
        fenced(tool.arguments),
        '**Response**',
        fenced(tool.response),
      ])
    default:
      return detail === null ? undefined : fenced(detail)
  }
}

function usageBlock(label: string, usage: object) {
  return blocks([`**${label}**`, fenced(JSON.stringify(usage, null, 2))])
}

function blocks(parts: readonly (string | undefined)[]) {
  return parts.filter((part) => part !== undefined).join('\n\n')
}

// Tool output and patches can contain Markdown fences of their own.
function fenced(text: string) {
  let length = 3
  for (const match of text.matchAll(/`+/g)) length = Math.max(length, match[0].length + 1)
  const fence = '`'.repeat(length)
  return `${fence}\n${text}\n${fence}`
}
