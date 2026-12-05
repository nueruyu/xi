import assert from 'node:assert/strict'
import { resolve } from 'node:path'
import test from 'node:test'
import babel from '@babel/eslint-parser'
import { Linter } from 'eslint'
import { namingPlugin } from '../../../../src/repository_analysis/adapters/javascript/_node/naming.mjs'

test('TypeScript naming rules select declarations by kind and repository-relative path', () => {
  const root = process.cwd()
  const files = ['fixtures/**/*.ts']
  const rules = [
    { id: 'classes', files, kinds: ['class'], name_pattern: 'Adapter$' },
    { id: 'interfaces', files, kinds: ['interface'], name_pattern: 'Port$' },
    { id: 'enums', files, kinds: ['enum'], name_pattern: 'State$' },
    { id: 'python-only', files: ['**/*.py'], kinds: ['class'], name_pattern: '(?i)Model$' },
  ]
  const config = [
    {
      files,
      languageOptions: {
        parser: babel,
        parserOptions: {
          requireConfigFile: false,
          babelOptions: {
            babelrc: false,
            configFile: false,
            parserOpts: { plugins: ['typescript'] },
          },
        },
      },
      plugins: { architecture: namingPlugin(root, rules) },
      rules: { 'architecture/symbol-names': 'error' },
    },
  ]
  const source = `
    export class FileAdapter {}
    export default class File {}
    export interface SomePort {}
    interface Other {}
    enum ReadyState {}
    export enum Broken {}
    type Untargeted = string
    function wrapper() { class Nested {} }
  `
  const messages = new Linter().verify(source, config, resolve(root, 'fixtures/sub/test.ts'))
  assert.deepEqual(
    messages.map(({ message }) => message),
    [
      '[classes] class File must match Adapter$',
      '[interfaces] interface Other must match Port$',
      '[enums] enum Broken must match State$',
    ],
  )
})
