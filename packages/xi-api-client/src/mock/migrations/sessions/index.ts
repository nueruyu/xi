import { createJsonMigrator } from 'json-migration'
import type { StoredSessionSnapshot } from '../../models.js'
import { migration as v001 } from './v001.js'
import { migration as v002 } from './v002.js'
import { migration as v003, schema } from './v003.js'

export const sessionMigrator = createJsonMigrator<readonly StoredSessionSnapshot[]>(3, schema, [
  v001,
  v002,
  v003,
])
