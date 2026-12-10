import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { useXiApi } from '@/application/api-context'
import type {
  ConversationRequest,
  InitialConversationSnapshot,
  SessionSearchEntries,
} from '@/application/read-models'
import {
  mergeConversationPage,
  reconcileSearchEntries,
  restoreDeferredMessages,
  retainInstructionText,
  type CachedSession,
} from '@/application/session-cache'
import { historyQueries } from './history'
import { queryKeys } from './keys'

export type SearchIndexText = Pick<SessionSearchEntries, 'runs' | 'events'>

export function useConversationSearchIndex(id: string, enabled: boolean, retainIndex: boolean) {
  const api = useXiApi().history
  const client = useQueryClient()
  const key = queryKeys.conversationSearch(id)
  return useQuery(
    historyQueries.conversationSearch(
      api,
      id,
      (entries) => reconcileSearchEntries(entries, client.getQueryData<SessionSearchEntries>(key)),
      enabled,
      retainIndex,
    ),
  )
}

export function useDiscardConversationSearchIndex(id: string) {
  const client = useQueryClient()
  return useCallback(
    () => client.removeQueries({ queryKey: queryKeys.conversationSearch(id), type: 'inactive' }),
    [client, id],
  )
}

function mergeSearchText<T extends SearchIndexText>(snapshot: T, text: SearchIndexText): T {
  return {
    ...snapshot,
    runs: retainInstructionText(snapshot.runs, text.runs),
    events: restoreDeferredMessages(snapshot.events, text.events),
  }
}

export function useConversationNavigationQueries(id: string) {
  const api = useXiApi().history
  const client = useQueryClient()
  const snapshotKey = queryKeys.sessionSnapshot(id)
  const searchEntries = () =>
    client.getQueryData<SessionSearchEntries>(queryKeys.conversationSearch(id))

  return {
    searchEntries,
    restoreSearchText(text: SearchIndexText) {
      client.setQueryData<CachedSession>(
        snapshotKey,
        (snapshot) => snapshot && mergeSearchText(snapshot, text),
      )
    },
    readPage: (request: ConversationRequest) =>
      client.fetchQuery(historyQueries.conversationPage(api, id, request)),
    mergePage(
      result: InitialConversationSnapshot,
      request: ConversationRequest,
      text?: SearchIndexText,
    ) {
      const snapshot = client.getQueryData<CachedSession>(snapshotKey)
      if (!snapshot) return true
      const merged = mergeConversationPage(
        snapshot,
        text ? mergeSearchText(result, text) : result,
        request,
      )
      if (merged === snapshot && request.direction === 'latest') return false
      client.setQueryData<CachedSession>(snapshotKey, merged)
      return true
    },
  }
}
