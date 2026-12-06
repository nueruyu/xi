// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import {
  StatusLabel,
  Switch,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '../../../src/index.js'

afterEach(cleanup)

it('reports switch state and emits changes without submitting a form', () => {
  const change = vi.fn()
  const submit = vi.fn()
  const { rerender } = render(
    <form onSubmit={submit}>
      <Switch label="Allow host" checked={false} onChange={change} />
    </form>,
  )
  const toggle = screen.getByRole('switch', { name: 'Allow host' })
  expect(toggle.getAttribute('aria-checked')).toBe('false')
  fireEvent.click(toggle)
  expect(change).toHaveBeenCalledWith(true)
  expect(submit).not.toHaveBeenCalled()
  rerender(
    <form onSubmit={submit}>
      <Switch label="Allow host" checked disabled onChange={change} />
    </form>,
  )
  expect(toggle.getAttribute('aria-checked')).toBe('true')
  fireEvent.click(toggle)
  expect(change).toHaveBeenCalledTimes(1)
})

it('keeps accessible status text when only an icon is visible', () => {
  render(
    <StatusLabel tone="positive" iconOnly>
      Allowed
    </StatusLabel>,
  )
  expect(screen.getByText('Allowed')).toBeTruthy()
})

it('uses independent orientation for nested tabs', () => {
  render(
    <Tabs defaultValue="outer">
      <TabsList aria-label="Outer tabs">
        <TabsTrigger value="outer">Outer</TabsTrigger>
      </TabsList>
      <TabsContent value="outer">
        <Tabs orientation="vertical" defaultValue="inner">
          <TabsList aria-label="Inner tabs">
            <TabsTrigger value="inner">Inner</TabsTrigger>
          </TabsList>
          <TabsContent value="inner">Content</TabsContent>
        </Tabs>
      </TabsContent>
    </Tabs>,
  )
  const outer = screen.getByRole('tablist', { name: 'Outer tabs' })
  const inner = screen.getByRole('tablist', { name: 'Inner tabs' })
  expect(outer.getAttribute('data-orientation')).toBe('horizontal')
  expect(inner.getAttribute('aria-orientation')).toBe('vertical')
  expect(inner.getAttribute('data-orientation')).toBe('vertical')
})
