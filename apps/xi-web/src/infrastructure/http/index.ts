export async function request<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  })
  if (!response.ok) {
    const message: unknown = await response.json().catch(() => null)
    const detail = typeof message === 'object' && message !== null && 'detail' in message ? message.detail : null
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status}).`)
  }
  return (response.status === 204 || response.headers.get('Content-Length') === '0' ? undefined : await response.json()) as T
}
