import { lazy, memo, Suspense } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { CopyButton } from '../controls/index.js'

const CodeTokens = lazy(() =>
  import('./syntax.js').then(({ CodeTokens }) => ({ default: CodeTokens })),
)

const plugins = [remarkGfm]

export const MessageMarkdown = memo(function MessageMarkdown({ text }: { text: string }) {
  return (
    <div className="message-markdown">
      <Markdown
        remarkPlugins={plugins}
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
        components={{
          h1: ({ children }) => <h2>{children}</h2>,
          pre: ({ node, children }) => {
            const code = node?.children[0]
            const source =
              code?.type === 'element'
                ? code.children.map((child) => (child.type === 'text' ? child.value : '')).join('')
                : ''
            return (
              <div className="code-block copy-group">
                <pre tabIndex={0}>{children}</pre>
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
        }}
      >
        {text}
      </Markdown>
    </div>
  )
})
