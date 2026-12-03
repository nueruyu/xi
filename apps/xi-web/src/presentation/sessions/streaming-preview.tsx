import { useLayoutEffect, useRef } from 'react'
import type { GenerationPreview } from '@/domain/run'

const shortPatchLimit = 800
const revealDurationMs = 200
const graphemes = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter() : undefined

export function StreamingPreview({ preview }: { preview: GenerationPreview }) {
  const { text, toolName } = preview
  const output = useRef<HTMLSpanElement>(null)
  const previous = useRef('')
  useLayoutEffect(() => {
    const node = output.current!
    const shown = node.textContent ?? ''
    const appended = text.startsWith(previous.current) && text.startsWith(shown)
    previous.current = text
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    const animate = !toolName || (toolName === 'apply_patch' && text.length <= shortPatchLimit)
    if (!animate || !appended || motion.matches || document.hidden || text.startsWith('…')) {
      node.textContent = text
      return
    }
    const delta = text.slice(shown.length)
    const parts = graphemes
      ? Array.from(graphemes.segment(delta), (g) => g.segment)
      : Array.from(delta)
    if (!parts.length) return
    const start = performance.now()
    const duration = Math.min(revealDurationMs, parts.length * 18)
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
    motion.addEventListener('change', finish)
    document.addEventListener('visibilitychange', finish)
    return () => {
      cancelAnimationFrame(frame)
      motion.removeEventListener('change', finish)
      document.removeEventListener('visibilitychange', finish)
    }
  }, [text, toolName])
  const content = <span ref={output} />
  return (
    <div className="generation-preview">
      {toolName && <span className="quiet">Preparing {toolName}</span>}
      {toolName ? <pre>{content}</pre> : <div>{content}</div>}
    </div>
  )
}
