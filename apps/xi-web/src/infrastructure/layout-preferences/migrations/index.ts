import { createJsonMigrator } from 'json-migration'
import { schema } from './v000'

export const layoutPreferencesMigrator = createJsonMigrator(0, schema, [])
