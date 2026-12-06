import { isBuiltin } from 'node:module'
import { dirname, isAbsolute, relative, resolve, sep } from 'node:path'
import { createTypeScriptImportResolver, defaultConditionNames } from 'eslint-import-resolver-typescript'

function matchesModule(module, pattern) {
  const names = module.split('/')
  const parts = pattern.split('/')
  const memo = new Map()
  function match(name, part) {
    const key = `${name}:${part}`
    if (memo.has(key)) return memo.get(key)
    const token = parts[part]
    const result =
      part === parts.length
        ? name === names.length
        : token === '**'
          ? match(name, part + 1) || (name < names.length && match(name + 1, part))
          : name < names.length &&
            (token === '*' || token === names[name]) &&
            match(name + 1, part + 1)
    memo.set(key, result)
    return result
  }
  return match(0, 0)
}

function inside(path, directory) {
  const difference = relative(directory, path)
  return (
    !isAbsolute(difference) &&
    difference !== '..' &&
    !difference.startsWith(`..${sep}`) &&
    !difference.split(sep).includes('node_modules')
  )
}

function matchesSource(filename, point) {
  const difference = relative(point, filename)
  return !isAbsolute(difference) && difference !== '..' && !difference.startsWith(`..${sep}`)
}

export function externalModulesPlugin(root, projects, dependencyRules) {
  const byId = new Map(projects)
  const rules = dependencyRules
    .filter((rule) => rule.language === 'typescript' && rule.allowed_modules != null)
    .map((rule) => {
      for (const pattern of rule.allowed_modules) {
        if (
          pattern.includes('\\') ||
          pattern.split('/').some((part) => !part || part === '.' || part === '..' ||
            (part.includes('*') && part !== '*' && part !== '**'))
        ) {
          throw new Error(`${rule.name}: invalid TypeScript module pattern ${pattern}`)
        }
      }
      return rule
    })
  const resolvers = new Map()

  function isInternal(module, filename, projectId) {
    const project = byId.get(projectId)
    const directory = resolve(root, project.root)
    if (module.startsWith('.')) {
      return inside(resolve(dirname(filename), module), directory)
    }
    if (!resolvers.has(projectId)) {
      resolvers.set(
        projectId,
        createTypeScriptImportResolver({
          ...(project.tsconfig && { project: resolve(directory, project.tsconfig) }),
          conditionNames: ['development', ...defaultConditionNames],
          alwaysTryTypes: false,
        }),
      )
    }
    const target = resolvers.get(projectId).resolve(module, filename)
    return target.found && target.path && inside(target.path, directory)
  }

  return {
    rules: {
      'allowed-external-modules': {
        create(context) {
          const filename = context.filename
          const matching = rules.flatMap((rule) => {
            const projects = new Set(
              rule.sources
                .filter((point) => matchesSource(filename, resolve(root, point.path)))
                .map((point) => point.project),
            )
            return [...projects].map((project) => ({ rule, project }))
          })
          if (!matching.length) return {}

          function check(node) {
            const module = node?.value
            if (typeof module !== 'string' || isBuiltin(module)) return
            for (const { rule, project } of matching) {
              if (
                rule.allowed_modules.some((pattern) => matchesModule(module, pattern)) ||
                isInternal(module, filename, project)
              ) continue
              context.report({
                node,
                message: `${rule.name}: module '${module}' is not allowed`,
              })
            }
          }
          return {
            ImportDeclaration: (node) => check(node.source),
            ExportNamedDeclaration: (node) => check(node.source),
            ExportAllDeclaration: (node) => check(node.source),
            ImportExpression: (node) => check(node.source),
            TSImportType: (node) => check(node.argument),
            TSImportEqualsDeclaration: (node) => check(node.moduleReference?.expression),
            CallExpression: (node) => {
              if (node.callee.type === 'Import' || node.callee.name === 'require') {
                check(node.arguments[0])
              }
            },
          }
        },
      },
    },
  }
}
