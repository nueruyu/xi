import { createJsonMigrator } from 'json-migration'
import { migration, schema } from './v001'

export const environmentDraftMigrator = createJsonMigrator(schema, [migration])
