import { readFileSync } from 'node:fs'
import { posix, resolve } from 'node:path'
import babel from '@babel/eslint-parser'
import { ESLint } from 'eslint'
import { defaultConditionNames } from 'eslint-import-resolver-typescript'
import boundaries from 'eslint-plugin-boundaries'
import checkFile from 'eslint-plugin-check-file'
import { namingPlugin } from './naming.mjs'
import { externalModulesPlugin } from './external-modules.mjs'

const policyPath = process.argv[2]
if (!policyPath) throw new Error('Pass the resolved architecture policy path.')
const root = process.cwd()
const policy = JSON.parse(readFileSync(policyPath, 'utf8'))
const projects = Object.entries(policy.projects).filter(
  ([, project]) => project.language === 'typescript',
)
const source = (project) => posix.join(project.root, project.source)
const typescriptFiles = (root) => `${root}/**/*.{ts,tsx}`
const layers = projects.flatMap(([id, project]) =>
  Object.entries(project.layers ?? {}).map(([name, layer]) => ({
    type: `${id}:${name}`,
    path: posix.join(project.root, layer.path),
    entry: layer.feature_entry,
  })),
)
const featureLayers = layers.filter((layer) => layer.entry)
const naming = projects.flatMap(([, project]) =>
  (project.naming ?? []).map((rule) => ({
    ...rule,
    files: rule.files.map((path) => posix.join(project.root, path)),
  })),
)

const additionalEntryPoints = projects.flatMap(([id, project]) =>
  (project.additional_entry_points ?? []).map((relative) => {
    const path = posix.join(project.root, relative)
    const layer = featureLayers.find(
      ({ path: root, type }) => type.startsWith(`${id}:`) && path.startsWith(`${root}/`),
    )
    if (
      !layer ||
      !/\.tsx?$/.test(path) ||
      !path.split('/').every((part) => /^[\w-][\w.-]*$/.test(part))
    ) {
      throw new Error(`Invalid TypeScript public entry point in ${policyPath}: ${path}`)
    }
    const [feature, ...file] = path.slice(layer.path.length + 1).split('/')
    if (!file.length)
      throw new Error(`A TypeScript public entry point must be inside a feature: ${path}`)
    return {
      to: { element: { path: `${layer.path}/${feature}`, fileInternalPath: file.join('/') } },
    }
  }),
)

const dependencySelector = ({ path }) => ({ file: { path: [path, `${path}/**`] } })
const dependencyPolicies = policy.dependency_rules
  .filter((rule) => rule.language === 'typescript' && rule.allowed_modules == null)
  .map((rule) => ({
    from: rule.sources.map(dependencySelector),
    disallow: rule.targets.map((point) => ({ to: dependencySelector(point) })),
    message: `${rule.name}: {{from.file.path}} must not import {{to.file.path}}.`,
  }))

const config = [
  { ignores: ['**/dist/**'] },
  {
    files: projects.map(([, project]) => typescriptFiles(project.root)),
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
      'repository-architecture': namingPlugin(root, naming),
      'repository-modules': externalModulesPlugin(root, projects, policy.dependency_rules),
    },
    rules: {
      'repository-architecture/symbol-names': 'error',
      'repository-modules/allowed-external-modules': 'error',
    },
  },
  ...projects.flatMap(([, project]) =>
    (project.jsx_restrictions ?? []).map((rule) => ({
      files: rule.files.map((path) => posix.join(project.root, path)),
      rules: {
        'no-restricted-syntax': [
          'error',
          ...rule.attributes.map((name) => ({
            selector: `JSXAttribute[name.name=${JSON.stringify(name)}]`,
            message: rule.message,
          })),
          ...rule.elements.map((name) => ({
            selector: `JSXOpeningElement[name.type="JSXIdentifier"][name.name=${JSON.stringify(name)}]`,
            message: rule.message,
          })),
        ],
      },
    })),
  ),
  ...projects
    .filter(([, project]) => project.filename_pattern)
    .map(([, project]) => ({
      files: [typescriptFiles(project.root)],
      rules: {
        'check-file/filename-naming-convention': [
          'error',
          { '**/*.{ts,tsx}': project.filename_pattern },
        ],
      },
    })),
  ...projects
    .filter(([, project]) => project.restricted_imports)
    .map(([, project]) => {
      const { packages, allowed_from: allowedFrom, message } = project.restricted_imports
      return {
        files: [typescriptFiles(source(project))],
        ignores: allowedFrom.map((path) => posix.join(project.root, path)),
        rules: {
          'no-restricted-imports': [
            'error',
            {
              paths: packages.map((name) => ({ name, message })),
              patterns: packages.map((name) => ({ group: [`${name}/**`], message })),
            },
          ],
        },
      }
    }),
  {
    files: projects.map(([, project]) => typescriptFiles(source(project))),
    plugins: { boundaries },
    settings: {
      'boundaries/root-path': root,
      'boundaries/elements': [
        ...layers.map(({ type, path, entry }) => ({ type, pattern: entry ? `${path}/*` : path })),
        ...projects.map(([type, project]) => ({ type, pattern: source(project) })),
      ],
    },
    rules: {
      'boundaries/dependencies': [
        'error',
        {
          default: 'allow',
          policies: [
            {
              disallow: featureLayers.map(({ type, entry }) => ({
                to: {
                  element: {
                    type,
                    path: '!{{ from.element.path }}',
                    fileInternalPath: `!${entry}`,
                  },
                },
              })),
              message:
                'Use a public entry point of {{to.element.path}}, not {{to.element.fileInternalPath}}, when outside the feature.',
            },
            ...(additionalEntryPoints.length ? [{ allow: additionalEntryPoints }] : []),
            ...dependencyPolicies,
          ],
        },
      ],
    },
  },
  ...projects.map(([, project]) => ({
    files: [typescriptFiles(source(project))],
    settings: {
      'import/resolver': {
        typescript: {
          ...(project.tsconfig && {
            project: resolve(root, project.root, project.tsconfig),
          }),
          // Use in-repo source exports, including when build output already exists.
          conditionNames: ['development', ...defaultConditionNames],
          alwaysTryTypes: false,
        },
      },
    },
  })),
]

const eslint = new ESLint({ cwd: root, overrideConfigFile: true, overrideConfig: config })
const results = await eslint.lintFiles(projects.map(([, project]) => typescriptFiles(project.root)))
const formatter = await eslint.loadFormatter('stylish')
const report = await formatter.format(results)
if (report) process.stdout.write(report)
process.exitCode = results.some(({ errorCount }) => errorCount > 0) ? 1 : 0
