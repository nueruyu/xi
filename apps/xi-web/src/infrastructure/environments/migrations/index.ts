import { createJsonMigrator } from 'json-migration'
import { migration, schema } from './v001'

export const environmentDraftMigrator = createJsonMigrator(1, schema, [migration])
