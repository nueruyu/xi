import { resolve } from 'node:path'
import babel from '@babel/eslint-parser'
import boundaries from 'eslint-plugin-boundaries'
import checkFile from 'eslint-plugin-check-file'

const webSource = 'apps/xi-web/src'
const featureLayers = ['domain', 'application', 'infrastructure', 'presentation']
const forbiddenLayers = {
  domain: ['application', 'infrastructure', 'presentation', 'composition'],
  application: ['infrastructure', 'presentation', 'composition'],
  infrastructure: ['presentation', 'composition'],
  presentation: ['infrastructure', 'composition'],
}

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
    plugins: { boundaries },
    settings: {
      'boundaries/root-path': import.meta.dirname,
      'boundaries/elements': [
        ...featureLayers.map((type) => ({ type, pattern: `${webSource}/${type}/*` })),
        { type: 'composition', pattern: `${webSource}/composition` },
        { type: 'shared', pattern: `${webSource}/lib` },
        { type: 'entry', pattern: webSource },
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
              disallow: featureLayers.map((type) => ({
                to: {
                  element: {
                    type,
                    path: '!{{ from.element.path }}',
                    fileInternalPath: '!index.ts',
                  },
                },
              })),
              message:
                'Import {{to.element.path}} through index.ts, not {{to.element.fileInternalPath}}, when outside the feature.',
            },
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
