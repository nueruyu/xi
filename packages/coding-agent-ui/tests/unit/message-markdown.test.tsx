import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { MessageMarkdown } from '../../src/ui/content/message-markdown'
import { CodeTokens } from '../../src/ui/content/syntax'

it('renders report headings, lists, inline code and literal HTML from Markdown', () => {
  const text =
    '# Result\n\n- Kept `api()`\n- **Tests passed**\n\n2. Run it\n3. Verify it\n\n<section>Literal</section>'
  const html = renderToStaticMarkup(<MessageMarkdown text={text} />)
  expect(html).toContain('<h2>Result</h2>')
  expect(html).toContain('<li>Kept <code>api()</code></li>')
  expect(html).toContain('<li><strong>Tests passed</strong></li>')
  expect(html).toContain('<ol start="2">')
  expect(html).toContain('<li>Run it</li>')
  expect(html).toContain('<li>Verify it</li>')
  expect(html).toContain('&lt;section&gt;Literal&lt;/section&gt;')
})

it('highlights fenced Python code while preserving its source', () => {
  const html = renderToStaticMarkup(<CodeTokens language="py" source="x = 1" />)
  expect(html).toContain('<span class="hljs-number">1</span>')
  expect(html.replace(/<[^>]+>/g, '')).toBe('x = 1')
})
