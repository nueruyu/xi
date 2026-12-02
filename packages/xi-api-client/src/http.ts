export class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

function details(detail: unknown): string | undefined {
  if (typeof detail === 'string') return detail
  if (!Array.isArray(detail)) return undefined
  const messages = detail.flatMap((item: unknown) => {
    if (!item || typeof item !== 'object' || !('msg' in item) || typeof item.msg !== 'string')
      return []
    const field = 'loc' in item && Array.isArray(item.loc) ? item.loc.at(-1) : undefined
    return [
      typeof field === 'string' && field !== 'body'
        ? `${field.replaceAll('_', ' ')}: ${item.msg}`
        : item.msg,
    ]
  })
  return messages.length ? messages.join(' ') : undefined
}

export async function checkedResponse(
  fetcher: typeof fetch,
  url: string,
  method: string,
  data?: unknown,
): Promise<Response> {
  const response = await fetcher(url, {
    method,
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (!response.ok) {
    const message: unknown = await response.json().catch(() => null)
    const detail =
      typeof message === 'object' && message !== null && 'detail' in message ? message.detail : null
    throw new HttpError(response.status, details(detail) ?? `Request failed (${response.status}).`)
  }
  return response
}

export function apiUrl(
  baseUrl: string,
  template: string,
  path: object = {},
  query: object = {},
): string {
  let resolvedPath = template
  for (const [name, value] of Object.entries(path)) {
    resolvedPath = resolvedPath.replace(`{${name}}`, encodeURIComponent(String(value)))
  }
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(query)) {
    if (value == null) continue
    for (const item of Array.isArray(value) ? value : [value]) params.append(name, String(item))
  }
  const suffix = params.toString()
  return `${baseUrl}${resolvedPath}${suffix ? `?${suffix}` : ''}`
}
