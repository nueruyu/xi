import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { GenerationPreviewView } from '@/presentation/sessions/generation-preview-view'

it('labels live reasoning separately from generated answers', () => {
  const view = renderToStaticMarkup(
    <GenerationPreviewView
      preview={{
        runId: 'r1',
        text: 'I should inspect the workspace.',
        toolName: null,
        kind: 'reasoning',
      }}
    />,
  )
  expect(view).toContain('Reasoning summary')
  expect(view).toContain('I should inspect the workspace.')
  expect(view).toContain('reasoning-preview')
})

it('keeps tool call arguments labeled as a tool preview', () => {
  const view = renderToStaticMarkup(
    <GenerationPreviewView
      preview={{ runId: 'r1', text: 'command: ls', toolName: 'shell', kind: 'tool' }}
    />,
  )
  expect(view).toContain('Preparing shell')
  expect(view).not.toContain('Reasoning')
})
