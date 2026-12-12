import { createJsonMigrator } from 'json-migration'
import { migration, schema } from './v001'

export { decodeComposer } from './v000'

export function composerMigrator(newSubmissionId: () => string) {
  return createJsonMigrator(schema, [migration(newSubmissionId)])
}
