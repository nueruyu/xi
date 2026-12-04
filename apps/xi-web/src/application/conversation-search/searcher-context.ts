import { createContext, useContext } from 'react'
import type { MessageMatch, SearchableMessage } from './conversation-search'

export interface ConversationSearcher {
  setMessages(messages: SearchableMessage[]): void
  search(query: string, limit: number, onMatches: (matches: MessageMatch[]) => void): () => void
  close(): void
}

type CreateConversationSearcher = (onError: () => void) => ConversationSearcher

const context = createContext<CreateConversationSearcher | null>(null)
export const ConversationSearcherProvider = context.Provider

export function useCreateConversationSearcher() {
  const createSearcher = useContext(context)
  if (!createSearcher) throw new Error('Missing conversation searcher provider.')
  return createSearcher
}
