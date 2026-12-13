import { createJsonMigrator } from 'json-migration'
import type { z } from 'zod'
import { migration as v001 } from './v001.js'
import { type environment, migration as v002, schema } from './v002.js'

export type StoredEnvironment = z.infer<typeof environment>

export const environmentMigrator = createJsonMigrator(2, schema, [v001, v002])
