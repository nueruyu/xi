import { defineMigration } from 'json-migration'
import { z } from 'zod'
import { schema as previousSchema } from './v001.js'

export const schema = z.array(
  previousSchema.element.extend({ remoteHeads: z.record(z.string(), z.string()) }),
)

export const migration = defineMigration(2, previousSchema, schema, (snapshots) =>
  snapshots.map((snapshot) => ({
    ...snapshot,
    remoteHeads: Object.fromEntries(
      snapshot.events.flatMap((event) =>
        event.kind === 'pushed' && event.repository ? [[event.repository, event.text]] : [],
      ),
    ),
  })),
)
