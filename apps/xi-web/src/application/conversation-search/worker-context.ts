import { createContext, useContext } from 'react'
import type { Match, SearchMessage } from './conversation-search'

export interface ConversationSearchWorker {
  setMessages(messages: SearchMessage[]): void
  search(query: string, limit: number, onMatches: (matches: Match[]) => void): () => void
  close(): void
}

type CreateWorker = (onError: () => void) => ConversationSearchWorker

const context = createContext<CreateWorker | null>(null)
export const ConversationSearchWorkerProvider = context.Provider

export function useConversationSearchWorker() {
  const createWorker = useContext(context)
  if (!createWorker) throw new Error('Missing conversation search worker provider.')
  return createWorker
}
