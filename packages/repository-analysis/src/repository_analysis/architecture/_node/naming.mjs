import { posix, relative, sep } from 'node:path'

const kinds = {
  ClassDeclaration: 'class',
  TSInterfaceDeclaration: 'interface',
  TSEnumDeclaration: 'enum',
  TSTypeAliasDeclaration: 'type_alias',
  FunctionDeclaration: 'function',
}
const exportWrappers = new Set(['ExportNamedDeclaration', 'ExportDefaultDeclaration'])

export function namingPlugin(root, rules) {
  const patterns = new Map()
  return {
    rules: {
      'symbol-names': {
        create(context) {
          const path = relative(root, context.filename).split(sep).join('/')
          const matching = rules
            .filter((rule) => rule.files.some((pattern) => posix.matchesGlob(path, pattern)))
            .map((rule) => {
              if (!patterns.has(rule.name_pattern)) {
                patterns.set(rule.name_pattern, new RegExp(rule.name_pattern, 'u'))
              }
              return { ...rule, pattern: patterns.get(rule.name_pattern) }
            })
          if (!matching.length) return {}

          return Object.fromEntries(
            Object.entries(kinds).map(([nodeType, kind]) => [
              nodeType,
              (node) => {
                const parent = exportWrappers.has(node.parent?.type)
                  ? node.parent.parent
                  : node.parent
                if (!node.id || parent?.type !== 'Program') return
                for (const rule of matching) {
                  if (rule.kinds.includes(kind) && !rule.pattern.test(node.id.name)) {
                    context.report({
                      node: node.id,
                      message: `[${rule.id}] ${kind} ${node.id.name} must match ${rule.name_pattern}`,
                    })
                  }
                }
              },
            ]),
          )
        },
      },
    },
  }
}
