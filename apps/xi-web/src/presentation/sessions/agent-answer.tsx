import { memo, type ReactNode } from 'react'

const heading = /^ {0,3}(#{1,6})[ \t]+(.+)$/
const listItem = /^ {0,3}([-+*]|\d{1,9}[.)])[ \t]+(.+)$/
const fence = /^ {0,3}(`{3,}|~{3,})(.*)$/

function inline(text: string) {
  return text.split(/(`[^`\r\n]+`|\*\*[^*\r\n]+\*\*)/).map((part, index) => {
    if (index % 2 === 0) return part
    return part.startsWith('`') ? <code key={index}>{part.slice(1, -1)}</code>
      : <strong key={index}>{part.slice(2, -2)}</strong>
  })
}

function formattedBlocks(text: string) {
  const lines = text.split(/\r?\n/)
  const blocks: ReactNode[] = []
  let line = 0
  while (line < lines.length) {
    const start = line
    const value = lines[line++]
    if (!value.trim()) continue

    const opening = value.match(fence)
    const title = value.match(heading)
    const item = value.match(listItem)
    if (opening) {
      const marker = opening[1]
      const closing = new RegExp(`^ {0,3}${marker[0]}{${marker.length},}\\s*$`)
      const body: string[] = []
      while (line < lines.length && !closing.test(lines[line])) body.push(lines[line++])
      if (line < lines.length) line++
      blocks.push(<pre key={start} tabIndex={0}><code>{body.join('\n')}</code></pre>)
    } else if (title) {
      const headingLevel = Math.min(title[1].length + 1, 6)
      const Tag = `h${headingLevel}` as 'h2' | 'h3' | 'h4' | 'h5' | 'h6'
      blocks.push(<Tag key={start}>{inline(title[2])}</Tag>)
    } else if (item) {
      const ordered = /^\d/.test(item[1])
      const entries = [item[2]]
      for (; line < lines.length; line++) {
        const next = lines[line].match(listItem)
        if (!next || ordered !== /^\d/.test(next[1])) break
        entries.push(next[2])
      }
      const content = entries.map((entry, index) => <li key={index}>{inline(entry)}</li>)
      blocks.push(ordered ? <ol key={start} start={parseInt(item[1], 10)}>{content}</ol> : <ul key={start}>{content}</ul>)
    } else {
      const paragraph = [value]
      while (line < lines.length && lines[line].trim() &&
        !heading.test(lines[line]) && !listItem.test(lines[line]) && !fence.test(lines[line])) {
        paragraph.push(lines[line++])
      }
      blocks.push(<p key={start}>{inline(paragraph.join('\n'))}</p>)
    }
  }
  return blocks
}

export const AgentAnswer = memo(function AgentAnswer({ text }: { text: string }) {
  // Format common report structure without turning model text into HTML or links.
  return <div className="agent-copy">{formattedBlocks(text)}</div>
})
