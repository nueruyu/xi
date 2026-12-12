import { createJsonMigrator } from 'json-migration'
import type { z } from 'zod'
import { type environment, migration, schema } from './v001.js'

export type StoredEnvironment = z.infer<typeof environment>

export const environmentMigrator = createJsonMigrator(1, schema, [migration])
