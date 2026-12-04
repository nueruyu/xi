import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import babel from '@babel/eslint-parser'
import boundaries from 'eslint-plugin-boundaries'
import checkFile from 'eslint-plugin-check-file'
import { namingPlugin } from './tools/architecture-naming.mjs'

const webSource = 'apps/xi-web/src'
const policyPath = process.env.XI_RESOLVED_ARCHITECTURE_POLICY
if (!policyPath) throw new Error('Run npm run web:lint:architecture to load .xi/architecture.toml.')
const { typescript, naming = [] } = JSON.parse(readFileSync(policyPath, 'utf8'))
const layers = Object.entries(typescript.layers)
const featureLayers = layers.filter(([, layer]) => layer.feature_entry)
const forbiddenLayers = Object.entries(typescript.forbidden_layers)
const unknownLayer = forbiddenLayers
  .flatMap(([from, targets]) => [from, ...targets])
  .find((id) => !Object.hasOwn(typescript.layers, id))
if (unknownLayer) throw new Error(`Unknown TypeScript layer ID: ${unknownLayer}`)
const {
  packages: restrictedPackages,
  allowed_from: allowedFrom,
  message,
} = typescript.restricted_imports

const additionalEntryPoints = (typescript.additional_entry_points ?? []).map((path) => {
  const layer = featureLayers.find(([, { path: root }]) => path.startsWith(`${root}/`))?.[1].path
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
    plugins: {
      'check-file': checkFile,
      'xi-architecture': namingPlugin(import.meta.dirname, naming),
    },
    rules: {
      'check-file/filename-naming-convention': [
        'error',
        { '**/*.{ts,tsx}': typescript.filename_pattern },
      ],
      'xi-architecture/symbol-names': 'error',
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
        ...layers.map(([type, { path, feature_entry }]) => ({
          type,
          pattern: feature_entry ? `${path}/*` : path,
        })),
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
              disallow: featureLayers.map(([type, layer]) => ({
                to: {
                  element: {
                    type,
                    path: '!{{ from.element.path }}',
                    fileInternalPath: `!${layer.feature_entry}`,
                  },
                },
              })),
              message:
                'Use a public entry point of {{to.element.path}}, not {{to.element.fileInternalPath}}, when outside the feature.',
            },
            ...(additionalEntryPoints.length ? [{ allow: additionalEntryPoints }] : []),
            ...forbiddenLayers.map(([from, to]) => ({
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
