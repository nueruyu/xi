import { spawnSync } from 'node:child_process'
import { writeFile } from 'node:fs/promises'
import openapiTS, { astToString } from 'openapi-typescript'

const root = new URL('../../', import.meta.url)
const schema = spawnSync(
  'uv',
  ['run', '--locked', 'python', '-m', 'xi.presentation.api.export_openapi'],
  {
    cwd: root,
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'inherit'],
  },
)
if (schema.error) throw schema.error
if (schema.status !== 0) throw new Error('Could not export the xi API schema')

const types = await openapiTS(JSON.parse(schema.stdout), { defaultNonNullable: false })
await writeFile(new URL('./src/schema.ts', import.meta.url), astToString(types))
