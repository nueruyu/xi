import { readFileSync } from 'node:fs'
import { basename, resolve } from 'node:path'
import babel from '@babel/eslint-parser'
import boundaries from 'eslint-plugin-boundaries'
import checkFile from 'eslint-plugin-check-file'

const webSource = 'apps/xi-web/src'
const policyPath =
  process.env.XI_ARCHITECTURE_POLICY ?? resolve(import.meta.dirname, '.xi/architecture.json')
const { typescript } = JSON.parse(readFileSync(policyPath, 'utf8'))
const layerRoots = Object.keys(typescript.layers)
const featureLayers = layerRoots.map((root) => ({ type: basename(root), pattern: `${root}/*` }))
const { packages: restrictedPackages, allowedFrom, message } = typescript.restrictedImports

const additionalEntryPoints = typescript.additionalEntryPoints.map((path) => {
  const layer = layerRoots.find((root) => path.startsWith(`${root}/`))
  if (
    !layer ||
    !/\.tsx?$/.test(path) ||
    !path.split('/').every((part) => /^[\w-][\w.-]*$/.test(part))
  ) {
    throw new Error(`Invalid TypeScript public entry point in ${policyPath}: ${path}`)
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
      'check-file/filename-naming-convention': [
        'error',
        { '**/*.{ts,tsx}': typescript.filenamePattern },
      ],
    },
  },
  {
    files: [`${webSource}/**/*.{ts,tsx}`],
    ignores: allowedFrom,
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: restrictedPackages.map((name) => ({ name, message })),
          patterns: restrictedPackages.map((name) => ({ group: [`${name}/**`], message })),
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
            ...Object.entries(typescript.forbiddenLayers).map(([from, to]) => ({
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
