import type { ConfigTarget } from '@/application/environment-config'
import type { ConversationRequest, MessageTextPart } from '@/application/read-models'
import type { MessageRef } from '@/domain/history'

export const queryKeys = {
  environments: ['environments'] as const,
  sessions: ['sessions'] as const,
  sessionSnapshot: (id: string) => ['session', id] as const,
  sessionSummary: (id: string) => ['session-summary', id] as const,
  runInspections: (id: string) => ['run-inspection', id] as const,
  runInspection: (id: string, runId: string | null) => ['run-inspection', id, runId] as const,
  conversationPage: (id: string, request: ConversationRequest) =>
    ['conversation-page', id, request] as const,
  changesIndex: (id: string, open: boolean) => ['changes-index', id, open] as const,
  conversationSearch: (id: string) => ['conversation-search', id] as const,
  closedConversationSearch: (id: string) => ['closed-conversation-search', id] as const,
  archivedRunHistory: (id: string, runIds: readonly string[]) =>
    ['archived-run-history', id, runIds] as const,
  sessionExport: (id: string) => ['session-export', id] as const,
  runs: (id: string) => ['session-runs', id] as const,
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
