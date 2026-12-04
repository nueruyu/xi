import { searchMessages, type SearchableMessage } from '@/application/conversation-search'

let messages: SearchableMessage[] = []
const cache = new Map<string, string>()

self.onmessage = ({
  data,
}: MessageEvent<SearchableMessage[] | { request: number; query: string; limit: number }>) => {
  if (Array.isArray(data)) {
    messages = data
    const retained = new Set(messages.map((message) => message.text))
    for (const text of cache.keys()) if (!retained.has(text)) cache.delete(text)
  } else {
    self.postMessage({
      request: data.request,
      matches: searchMessages(messages, data.query, data.limit, cache),
    })
  }
}
