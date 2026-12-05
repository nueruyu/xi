import { readFile, writeFile } from 'node:fs/promises'

const source = new URL('../../apps/xi/src/xi/domain/environment-defaults.json', import.meta.url)
const target = new URL('./src/environment-defaults.json', import.meta.url)
const defaults = await readFile(source, 'utf8')

if (process.argv.includes('--check')) {
  if ((await readFile(target, 'utf8')) !== defaults) {
    throw new Error(
      'Environment defaults are out of sync. Run npm run sync-defaults -w @xi/shared.',
    )
  }
} else {
  await writeFile(target, defaults)
}
