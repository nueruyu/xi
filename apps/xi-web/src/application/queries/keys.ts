import type { ConfigTarget } from '@/application/environment-config'
import type { RunPageRequest, MessageTextPart } from '@/application/read-models'
import type { MessageRef } from '@/domain/history'

export const queryKeys = {
  environments: ['environments'] as const,
  sessions: ['sessions'] as const,
  modelProfiles: ['model-profiles'] as const,
  sessionSnapshot: (id: string) => ['session', id] as const,
  sessionSummary: (id: string) => ['session-summary', id] as const,
  runInspections: (id: string) => ['run-inspection', id] as const,
  runInspection: (id: string, runId: string | null) => ['run-inspection', id, runId] as const,
  runPage: (id: string, request: RunPageRequest) => ['run-page', id, request] as const,
  inferenceInspections: (id: string, runId?: string) =>
    runId === undefined ? ['inference-inspection', id] : ['inference-inspection', id, runId],
  inferenceInspection: (id: string, runId: string, modelRequestId: number) =>
    ['inference-inspection', id, runId, modelRequestId] as const,
  toolInspections: (id: string, runId?: string, callId?: string) => {
    const key = ['tool-inspection', id]
    if (runId !== undefined) key.push(runId)
    if (callId !== undefined) key.push(callId)
    return key
  },
  toolInspection: (id: string, runId: string, callId: string, executionId: string) =>
    ['tool-inspection', id, runId, callId, executionId] as const,
  sessionChanges: (id: string) => ['session-changes', id] as const,
  searchableMessages: (id: string) => ['searchable-messages', id] as const,
  closedSearchableMessages: (id: string) => ['closed-searchable-messages', id] as const,
  sessionExport: (id: string) => ['session-export', id] as const,
  instructionDelivery: (id: string) => ['instruction-delivery', id] as const,
  config: (id: string) => ['environment-config', id] as const,
  configPreview: (target: ConfigTarget, text: string) => ['config-preview', target, text] as const,
  catchUp: (id: string) => ['session-catch-up', id] as const,
  tools: (id: string, runId: string, eventId: number) => ['run-tools', id, runId, eventId] as const,
  messageText: (id: string, refs: readonly MessageRef[], part: MessageTextPart) =>
    [part === 'characters' ? 'message-characters' : 'message-bodies', id, refs] as const,
  event: (id: string, eventId: number) => ['session-event', id, eventId] as const,
  patch: (id: string, eventId: number) => ['session-patch', id, eventId] as const,
  approvals: (id: string) => ['publication-approvals', id] as const,
  publicationDiff: (id: string, approvalId: string) =>
    ['publication-diff', id, approvalId] as const,
}
