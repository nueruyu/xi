import type { ConversationSearcher, MessageMatch } from '@/application/conversation-search'

export function createConversationSearchWorker(onError: () => void): ConversationSearcher {
  const worker = new Worker(new URL('./conversation-search.worker.ts', import.meta.url), {
    type: 'module',
  })
  worker.onerror = onError
  let sequence = 0

  return {
    setMessages: (messages) => worker.postMessage(messages),
    search(query, limit, onMatches) {
      const request = ++sequence
      worker.onmessage = ({ data }: MessageEvent<{ request: number; matches: MessageMatch[] }>) => {
        if (data.request === request) onMatches(data.matches)
      }
      worker.postMessage({ request, query, limit })
      return () => {
        worker.onmessage = null
      }
    },
    close: () => worker.terminate(),
  }
}
