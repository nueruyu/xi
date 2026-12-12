import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'
import { Disclosure } from '../../src/ui/content/disclosure'
import { Field, Form, Input, Textarea } from '../../src/ui/controls/form'
import { Notice } from '../../src/ui/content/notice'
import { SplitPane } from '../../src/ui/layout/split-pane'
import { StatusIndicator } from '../../src/ui/content/status-indicator'

it('retains native form labels and controls', () => {
  const html = renderToStaticMarkup(
    <Form>
      <Field>
        Name
        <Input name="name" required />
      </Field>
      <Textarea name="instruction" variant="plain" />
    </Form>,
  )
  expect(html).toContain('<form')
  expect(html).toContain('<label')
  expect(html).toContain('name="name"')
  expect(html).toContain('required=""')
  expect(html).toContain('data-variant="plain"')
})

it('uses semantic notice roles and status tones', () => {
  expect(renderToStaticMarkup(<Notice tone="error">Failed</Notice>)).toContain('role="alert"')
  expect(renderToStaticMarkup(<Notice>Loading</Notice>)).toContain('role="status"')
  expect(renderToStaticMarkup(<StatusIndicator tone="success">Done</StatusIndicator>)).toContain(
    'data-tone="success"',
  )
})

it('uses a native disclosure with a summary and controlled open state', () => {
  const html = renderToStaticMarkup(
    <Disclosure open summary="Details" variant="activity">
      Output
    </Disclosure>,
  )
  expect(html).toContain('<details')
  expect(html).toContain('open=""')
  expect(html).toContain('<summary>')
  expect(html).toContain('Output')
})

it('keeps secondary content mounted when closed and makes the primary inert when expanded', () => {
  const render = (mode: 'closed' | 'split' | 'full') =>
    renderToStaticMarkup(
      <SplitPane
        mode={mode}
        widthFraction={0.5}
        onWidthFractionChange={() => {}}
        onCanSplitChange={() => {}}
        resizeLabel="Resize"
        resizeControls="details"
        secondary={<p>Details</p>}
      >
        Conversation
      </SplitPane>,
    )
  expect(render('closed')).toContain('data-slot="split-pane-secondary" hidden=""')
  expect(render('closed')).toContain('Details')
  expect(render('closed')).not.toContain('Resize')
  expect(render('split')).toContain('Resize')
  expect(render('full')).toContain('inert=""')
  expect(render('full')).not.toContain('Resize')
})
