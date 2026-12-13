import { defineMigration } from 'json-migration'
import { z } from 'zod'
import { migratePushPolicy } from '../push-policy.js'
import { schema as previousSchema } from './v002.js'

const previous = previousSchema.element
const session = previous.shape.session.extend({
  managedTargets: z
    .array(
      z.object({
        repository: z.string(),
        branch: z.string().nullish(),
        number: z.number().int().positive().nullish(),
      }),
    )
    .optional(),
})

// Both development branches wrote version 2 independently. Preserve existing
// remote heads and managed targets from either branch when reconciling them.
const source = z.array(
  previous.extend({ session, remoteHeads: previous.shape.remoteHeads.optional() }),
)
export const schema = z.array(previous.extend({ session }))

export const migration = defineMigration(3, source, schema, (snapshots) =>
  snapshots.map((snapshot) => ({
    ...snapshot,
    remoteHeads:
      snapshot.remoteHeads ??
      Object.fromEntries(
        snapshot.events.flatMap((event) =>
          event.kind === 'pushed' && event.repository ? [[event.repository, event.text]] : [],
        ),
      ),
    policy: {
      ...snapshot.policy,
      environment: migratePushPolicy(snapshot.policy.environment),
      session: migratePushPolicy(snapshot.policy.session),
    },
  })),
)
