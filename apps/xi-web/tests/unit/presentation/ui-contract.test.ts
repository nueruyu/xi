import type { ComponentProps } from 'react'
import { expect, it } from 'vitest'
import type { Button, Row, SplitPane, Input, Disclosure } from 'coding-agent-ui'

type HasAppearanceOverride<T> = T extends { className?: infer C; style?: infer S }
  ? Exclude<C | S, undefined> extends never
    ? false
    : true
  : false

it('public controls reject consumer appearance overrides', () => {
  const contract: [
    HasAppearanceOverride<ComponentProps<typeof Button>>,
    HasAppearanceOverride<ComponentProps<typeof Row>>,
    HasAppearanceOverride<ComponentProps<typeof SplitPane>>,
    HasAppearanceOverride<ComponentProps<typeof Input>>,
    HasAppearanceOverride<ComponentProps<typeof Disclosure>>,
  ] = [false, false, false, false, false]
  expect(contract.every((value) => value === false)).toBe(true)
})
