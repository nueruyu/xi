import { addProperty, defineMigration, eachItem, removeProperty, transform } from 'json-migration'
import { z } from 'zod'
import { environmentV0, schema as previousSchema } from './v000.js'

export const environment = environmentV0.omit({ repositoryPolicy: true }).extend({
  environmentPolicy: z.string(),
  httpsHosts: z.array(z.string()),
})
export const schema = z.array(environment)

function migratePolicy(value: z.infer<typeof environmentV0>) {
  if (value.environmentPolicy !== undefined) return value
  const policy = value.repositoryPolicy ?? ''
  return {
    ...value,
    environmentPolicy:
      policy +
      (policy ? '\n' : '') +
      '[network.allowed_https_hosts]\ninherit = false\nadd = ' +
      JSON.stringify(value.httpsHosts ?? []) +
      '\n',
  }
}

export const migration = defineMigration(1, previousSchema, schema, [
  eachItem(
    transform(environmentV0, migratePolicy),
    removeProperty('repositoryPolicy'),
    addProperty('httpsHosts', []),
  ),
])
