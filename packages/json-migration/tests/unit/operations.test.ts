import { expect, it } from 'vitest'
import {
  addProperty,
  atProperty,
  eachItem,
  eachProperty,
  removeProperty,
  renameProperty,
} from '../../src/index.js'

it('renames, removes, and adds properties without modifying the source', () => {
  const source = { title: 'Example', legacy: true, count: 4 }
  const renamed = renameProperty('title', 'name')(source)
  const removed = removeProperty('legacy')(renamed)
  expect(addProperty('enabled', true)(removed)).toEqual({
    name: 'Example',
    count: 4,
    enabled: true,
  })
  expect(source).toEqual({ title: 'Example', legacy: true, count: 4 })
})

it('preserves existing values and rejects a rename collision', () => {
  const source = { name: 'Keep', old: 'Move', empty: null }
  expect(addProperty('empty', 'Default')(source)).toEqual(source)
  expect(renameProperty('missing', 'name')(source)).toEqual(source)
  expect(removeProperty('missing')(source)).toEqual(source)
  expect(renameProperty('name', 'name')(source)).toEqual(source)
  expect(() => renameProperty('old', 'name')(source)).toThrow('existing property')
})

it('composes operations for nested arrays and dictionaries', () => {
  const input = { groups: { a: [{ old: 'A' }], b: [{ old: 'B', enabled: false }] } }
  const migrate = atProperty(
    'groups',
    eachProperty(eachItem(renameProperty('old', 'name'), addProperty('enabled', true))),
  )
  expect(migrate(input)).toEqual({
    groups: { a: [{ name: 'A', enabled: true }], b: [{ name: 'B', enabled: false }] },
  })
  expect(input.groups.a).toEqual([{ old: 'A' }])
})

it('rejects invalid targets rather than treating them as empty collections', () => {
  expect(() => addProperty('name', '')([])).toThrow('Expected a JSON object')
  expect(() => removeProperty('name')(null)).toThrow('Expected a JSON object')
  expect(() => renameProperty('old', 'new')(false)).toThrow('Expected a JSON object')
  expect(() => eachItem()({})).toThrow('Expected a JSON array')
  expect(() => eachProperty()('text')).toThrow('Expected a JSON object')
  expect(() => atProperty('missing')({})).toThrow('Missing property')
})

it('treats special property names as own data properties', () => {
  const source: unknown = JSON.parse('{"old":1}')
  const migrated = renameProperty('old', '__proto__')(source)
  expect(migrated).toEqual(JSON.parse('{"__proto__":1}'))
  expect(Object.getPrototypeOf(migrated)).toBe(Object.prototype)
  expect(addProperty('constructor', null)({})).toEqual({ constructor: null })
})

it('creates independent defaults for each object and each execution', () => {
  const initial = { items: [] }
  const add = addProperty('config', initial)
  const migrated = eachItem(add)([{}, {}])
  expect(migrated).toEqual([{ config: initial }, { config: initial }])
  if (!Array.isArray(migrated)) throw new Error('Expected migrated array')
  expect(migrated[0].config).not.toBe(migrated[1].config)
  expect(migrated[0].config).not.toBe(initial)
})
