import { createJsonMigrator } from 'json-migration'
import type { StoredSessionSnapshot } from '../../models.js'
import { migration, schema } from './v001.js'

export const sessionMigrator = createJsonMigrator<readonly StoredSessionSnapshot[]>(1, schema, [
  migration,
])
