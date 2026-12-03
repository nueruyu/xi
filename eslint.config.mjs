import { basename, resolve } from 'node:path'
import babel from '@babel/eslint-parser'
import boundaries from 'eslint-plugin-boundaries'
import checkFile from 'eslint-plugin-check-file'
import architecture from './architecture.json' with { type: 'json' }

const webSource = 'apps/xi-web/src'
const { typescript } = architecture
const layerRoots = Object.keys(typescript.layers)
const featureLayers = layerRoots.map((root) => ({ type: basename(root), pattern: `${root}/*` }))
const forbiddenLayers = {
  domain: ['application', 'infrastructure', 'presentation', 'composition'],
  application: ['infrastructure', 'presentation', 'composition'],
  infrastructure: ['presentation', 'composition'],
  presentation: ['infrastructure', 'composition'],
}

const additionalEntryPoints = typescript.additionalEntryPoints.map((path) => {
  const layer = layerRoots.find((root) => path.startsWith(`${root}/`))
  if (
    !layer ||
    !/\.tsx?$/.test(path) ||
    !path.split('/').every((part) => /^[\w-][\w.-]*$/.test(part))
  ) {
    throw new Error(`Invalid TypeScript public entry point in architecture.json: ${path}`)
  }
  const [feature, ...file] = path.slice(layer.length + 1).split('/')
  if (!file.length) {
    throw new Error(`A TypeScript public entry point must be inside a feature: ${path}`)
  }
  return { to: { element: { path: `${layer}/${feature}`, fileInternalPath: file.join('/') } } }
})

export default [
  { ignores: ['**/dist/**'] },
  {
    files: ['apps/xi-web/**/*.{ts,tsx}', 'packages/**/*.{ts,tsx}'],
    languageOptions: {
      parser: babel,
      parserOptions: {
        requireConfigFile: false,
        babelOptions: {
          babelrc: false,
          configFile: false,
          parserOpts: { plugins: ['typescript', 'jsx'] },
        },
      },
    },
    plugins: { 'check-file': checkFile },
    rules: {
      'check-file/filename-naming-convention': ['error', { '**/*.{ts,tsx}': '!(_*)' }],
    },
  },
  {
    files: [`${webSource}/**/*.{ts,tsx}`],
    ignores: [`${webSource}/application/queries/**`, `${webSource}/composition/app.tsx`],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              regex: '^@tanstack/(react-query|query-core)(/|$)',
              message: 'Keep TanStack Query operations in application/queries.',
            },
          ],
        },
      ],
    },
  },
  {
    files: [`${webSource}/**/*.{ts,tsx}`, 'packages/*/{src,web}/**/*.{ts,tsx}'],
    plugins: { boundaries },
    settings: {
      'boundaries/root-path': import.meta.dirname,
      'boundaries/elements': [
        ...featureLayers,
        { type: 'composition', pattern: `${webSource}/composition` },
        { type: 'shared', pattern: `${webSource}/lib` },
        { type: 'entry', pattern: webSource },
        { type: 'workspace', pattern: 'packages/*/{src,web}' },
      ],
      'import/resolver': {
        typescript: {
          project: resolve(import.meta.dirname, 'apps/xi-web/tsconfig.json'),
          alwaysTryTypes: false,
        },
      },
    },
    rules: {
      'boundaries/dependencies': [
        'error',
        {
          default: 'allow',
          policies: [
            {
              disallow: featureLayers.map(({ type }) => ({
                to: {
                  element: {
                    type,
                    path: '!{{ from.element.path }}',
                    fileInternalPath: '!index.ts',
                  },
                },
              })),
              message:
                'Use a public entry point of {{to.element.path}}, not {{to.element.fileInternalPath}}, when outside the feature.',
            },
            ...(additionalEntryPoints.length ? [{ allow: additionalEntryPoints }] : []),
            ...Object.entries(forbiddenLayers).map(([from, to]) => ({
              from: { element: { type: from } },
              disallow: to.map((type) => ({ to: { element: { type } } })),
              message:
                'The {{from.element.types.[0]}} layer must not depend on {{to.element.types.[0]}}.',
            })),
          ],
        },
      ],
    },
  },
]
