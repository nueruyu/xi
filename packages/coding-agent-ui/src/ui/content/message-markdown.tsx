import { lazy, memo, Suspense, useEffect, useState } from 'react'
import Markdown, { type Components } from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkMath from 'remark-math'
import remarkGfm from 'remark-gfm'
import { CopyButton } from '../controls/index.js'

const CodeTokens = lazy(() =>
  import('./syntax.js').then(({ CodeTokens }) => ({ default: CodeTokens })),
)

const plugins = [remarkGfm, remarkMath]
const diagramDelayMs = 200

function MermaidDiagram({ source }: { source: string }) {
  const [url, setUrl] = useState<string>()
  useEffect(() => {
    let active = true
    const timer = setTimeout(async () => {
      try {
        const { render } = await import('mermaid')
        if (!active) return
        const { svg } = await render('diagram', source)
        if (active) setUrl(`data:image/svg+xml,${encodeURIComponent(svg)}`)
      } catch {
        // Keep the source visible for incomplete or invalid diagrams.
      }
    }, diagramDelayMs)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [source])
  return url ? (
    <img className="mermaid-diagram" alt="Mermaid diagram" src={url} />
  ) : (
    <pre tabIndex={0}>{source}</pre>
  )
}

const components: Components = {
  h1: ({ children }) => <h2>{children}</h2>,
  pre: ({ node, children }) => {
    const code = node?.children[0]
    const source =
      code?.type === 'element'
        ? code.children.map((child) => (child.type === 'text' ? child.value : '')).join('')
        : ''
    const classes = code?.type === 'element' && code.properties.className
    const diagram = Array.isArray(classes) && classes.includes('language-mermaid')
    return (
      <div className="code-block copy-group">
        {diagram ? (
          <MermaidDiagram key={source} source={source} />
        ) : (
          <pre tabIndex={0}>{children}</pre>
        )}
        <CopyButton label="Copy code" text={source} />
      </div>
    )
  },
  code: ({ className, children }) => {
    const language = className?.match(/(?:^|\s)language-([^\s]+)/)?.[1]
    return (
      <code className={className}>
        {language && typeof children === 'string' ? (
          <Suspense fallback={children}>
            <CodeTokens language={language.toLowerCase()} source={children} />
          </Suspense>
        ) : (
          children
        )}
      </code>
    )
  },
  table: ({ children }) => (
    <div className="markdown-table" tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
  img: ({ alt }) => <em>{alt || 'Image'}</em>,
  a: ({ href, children }) =>
    href && /^https?:\/\//i.test(href) ? (
      <a href={href} target="_blank" rel="noreferrer">
        {children}
      </a>
    ) : (
      <>{children}</>
    ),
}

export const MessageMarkdown = memo(function MessageMarkdown({ text }: { text: string }) {
  return (
    <div className="message-markdown">
      <Markdown
        remarkPlugins={plugins}
        rehypePlugins={[rehypeKatex]}
        remarkRehypeOptions={{
          handlers: {
            html: (_, node) => ({
              type: 'element',
              tagName: 'span',
              properties: {},
              children: [{ type: 'text', value: node.value }],
            }),
          },
        }}
        components={components}
      >
        {text}
      </Markdown>
    </div>
  )
})
