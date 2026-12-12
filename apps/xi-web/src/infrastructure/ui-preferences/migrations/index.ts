import { createJsonMigrator } from 'json-migration'
import { schema } from './v000'

export const uiPreferencesMigrator = createJsonMigrator(0, schema, [])
