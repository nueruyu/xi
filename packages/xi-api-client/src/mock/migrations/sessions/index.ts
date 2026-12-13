import { createJsonMigrator } from 'json-migration'
import type { StoredSessionSnapshot } from '../../models.js'
import { migration as v001 } from './v001.js'
import { migration as v002, schema } from './v002.js'

export const sessionMigrator = createJsonMigrator<readonly StoredSessionSnapshot[]>(2, schema, [
  v001,
  v002,
])
