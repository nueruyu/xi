import { isAssistantMessage } from '@/domain/history'
import {
  buildSessionExportData,
  type SessionExportData,
  type SessionExportEntry,
  type SessionExportRun,
  type ExportToolDetail,
} from '@/application/history'
import type { FullSessionHistory } from '@/application/read-models'
import { markdownCodeBlock } from '@/lib/markdown'

function renderSessionMarkdown({ session, sessionUsage, runs }: SessionExportData) {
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
    !tool && event.text ? (patch ? markdownCodeBlock(event.text) : event.text) : undefined,
    renderDetail(event.detail, toolDetail),
  ])
}

function renderDetail(detail: string | null, tool?: ExportToolDetail) {
  switch (tool?.kind) {
    case 'process':
      return blocks([
        `Exit code: ${tool.exitCode}`,
        '**stdout**',
        markdownCodeBlock(tool.stdout),
        '**stderr**',
        markdownCodeBlock(tool.stderr),
      ])
    case 'reply':
      return blocks([
        '**Arguments**',
        markdownCodeBlock(tool.arguments),
        '**Response**',
        markdownCodeBlock(tool.response),
      ])
    default:
      return detail === null ? undefined : markdownCodeBlock(detail)
  }
}

function usageBlock(label: string, usage: object) {
  return blocks([`**${label}**`, markdownCodeBlock(JSON.stringify(usage, null, 2))])
}

function blocks(parts: readonly (string | undefined)[]) {
  return parts.filter((part) => part !== undefined).join('\n\n')
}

export interface SessionExportFile {
  readonly filename: string
  readonly markdown: string
}

export function exportSession(snapshot: FullSessionHistory): SessionExportFile {
  return {
    filename: `xi-session-${snapshot.session.id}.md`,
    markdown: renderSessionMarkdown(buildSessionExportData(snapshot)),
  }
}
