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

async function checkedResponse(path: string, method: string, data?: unknown): Promise<Response> {
  const response = await fetch(`/api${path}`, {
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

export async function requestEmpty(path: string, method: string, data?: unknown): Promise<void> {
  await checkedResponse(path, method, data)
}

export async function request<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await checkedResponse(path, method, data)
  return (
    response.status === 204 || response.headers.get('Content-Length') === '0'
      ? undefined
      : await response.json()
  ) as T
}
