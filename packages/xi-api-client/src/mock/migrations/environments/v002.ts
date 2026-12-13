import { defineMigration } from 'json-migration'
import { migratePushPolicy } from '../push-policy.js'
import { schema } from './v001.js'

export { schema, environment } from './v001.js'

export const migration = defineMigration(2, schema, schema, (state) =>
  state.map((environment) => ({
    ...environment,
    environmentPolicy: migratePushPolicy(environment.environmentPolicy),
  })),
)
