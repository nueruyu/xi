import { PreformattedText } from 'coding-agent-ui'
import { useLayoutEffect, useRef } from 'react'
import type { GenerationPreview } from '@/domain/run'

const shortCommandLimit = 800
const revealDurationMs = 200
const graphemes = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter() : undefined

export function StreamingPreview({ preview }: { preview: GenerationPreview }) {
  const { kind, text, toolName } = preview
  const output = useRef<HTMLSpanElement>(null)
  const previous = useRef('')
  const deadline = useRef(0)
  useLayoutEffect(() => {
    const node = output.current!
    const shown = node.textContent ?? ''
    const caughtUp = shown === previous.current
    const appended = text.startsWith(previous.current) && text.startsWith(shown)
    previous.current = text
    const animate = !toolName || (toolName === 'shell' && text.length <= shortCommandLimit)
    if (!animate || !appended || document.hidden || text.startsWith('…')) {
      node.textContent = text
      return
    }
    const delta = text.slice(shown.length)
    const parts = graphemes
      ? Array.from(graphemes.segment(delta), (g) => g.segment)
      : Array.from(delta)
    if (!parts.length) return
    const start = performance.now()
    // A burst of incoming updates must not keep restarting the reveal timer.
    if (caughtUp) deadline.current = start + Math.min(revealDurationMs, parts.length * 18)
    const duration = deadline.current - start
    if (duration <= 0) {
      node.textContent = text
      return
    }
    let frame = 0
    let count = 0
    function draw(now: number) {
      const next = Math.min(
        parts.length,
        Math.max(1, Math.ceil((parts.length * (now - start)) / duration)),
      )
      if (next > count) {
        node.textContent = shown + parts.slice(0, next).join('')
        count = next
      }
      if (count < parts.length) frame = requestAnimationFrame(draw)
    }
    function finish() {
      cancelAnimationFrame(frame)
      node.textContent = text
    }
    draw(start)
    document.addEventListener('visibilitychange', finish)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('visibilitychange', finish)
    }
  }, [text, toolName])
  const content = <span ref={output} />
  return (
    <div
      className={
        kind === 'reasoning' ? 'generation-preview reasoning-preview' : 'generation-preview'
      }
    >
      {kind === 'reasoning' && <span className="quiet">Reasoning</span>}
      {toolName && <span className="quiet">Preparing {toolName}</span>}
      {toolName ? (
        <PreformattedText variant="surface">{content}</PreformattedText>
      ) : (
        <div>{content}</div>
      )}
    </div>
  )
}
