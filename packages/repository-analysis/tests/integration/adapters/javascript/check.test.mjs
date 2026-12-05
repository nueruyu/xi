import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const checker = fileURLToPath(new URL('../../../../src/repository_analysis/adapters/javascript/_node/check.mjs', import.meta.url))

test('the TypeScript checker applies the xi policy without loading a repository ESLint config', (t) => {
  const root = mkdtempSync(join(tmpdir(), 'xi-typescript-architecture-'))
  t.after(() => rmSync(root, { recursive: true, force: true }))
  mkdirSync(join(root, 'web', 'src'), { recursive: true })
  writeFileSync(join(root, 'eslint.config.mjs'), 'throw new Error("Unexpected config load")\n')
  const policyPath = join(root, 'policy.json')
  writeFileSync(
    policyPath,
    JSON.stringify({
      projects: {
        web: {
          root: 'web',
          language: 'typescript',
          source: 'src',
          naming: [
            { id: 'adapters', files: ['src/*.ts'], kinds: ['class'], name_pattern: 'Adapter$' },
          ],
        },
      },
      dependency_rules: [],
    }),
  )

  const file = join(root, 'web', 'src', 'example.ts')
  const run = () =>
    spawnSync(process.execPath, [checker, policyPath], { cwd: root, encoding: 'utf8' })
  writeFileSync(file, 'export class Example {}\n')
  const rejected = run()
  assert.equal(rejected.status, 1, rejected.stderr)
  assert.match(rejected.stdout, /\[adapters\] class Example must match Adapter\$/)

  writeFileSync(file, 'export class ExampleAdapter {}\n')
  const accepted = run()
  assert.equal(accepted.status, 0, accepted.stderr || accepted.stdout)
})

test('the JSX policy rejects direct visual overrides and raw layout elements', (t) => {
  const root = mkdtempSync(join(tmpdir(), 'xi-jsx-architecture-'))
  t.after(() => rmSync(root, { recursive: true, force: true }))
  mkdirSync(join(root, 'web', 'src'), { recursive: true })
  const policyPath = join(root, 'policy.json')
  writeFileSync(
    policyPath,
    JSON.stringify({
      projects: {
        web: {
          root: 'web',
          language: 'typescript',
          source: 'src',
          jsx_restrictions: [
            {
              files: ['src/**/*.tsx'],
              attributes: ['className', 'style'],
              elements: ['div'],
              message: 'Use owned appearance.',
            },
          ],
        },
      },
      dependency_rules: [],
    }),
  )

  const file = join(root, 'web', 'src', 'example.tsx')
  const run = () =>
    spawnSync(process.execPath, [checker, policyPath], { cwd: root, encoding: 'utf8' })
  writeFileSync(file, 'export const View = () => <div className="local" style={{}} />\n')
  const rejected = run()
  assert.equal(rejected.status, 1, rejected.stderr)
  assert.equal((rejected.stdout.match(/Use owned appearance/g) ?? []).length, 3, rejected.stdout || rejected.stderr)

  writeFileSync(file, 'export const View = () => <Stack gap="sm"><p>Content</p></Stack>\n')
  const accepted = run()
  assert.equal(accepted.status, 0, accepted.stderr || accepted.stdout)
})
