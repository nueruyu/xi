export function sessionPath(id: string) {
  return `/sessions/${encodeURIComponent(id)}`
}
