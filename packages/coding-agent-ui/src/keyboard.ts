export function isComposing(event: KeyboardEvent): boolean {
  return event.isComposing || event.keyCode === 229
}
