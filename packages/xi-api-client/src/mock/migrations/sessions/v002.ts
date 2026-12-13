import { defineMigration } from 'json-migration'
import { z } from 'zod'
import { migratePushPolicy } from '../push-policy.js'
import { schema as previousSchema } from './v001.js'

const previous = previousSchema.element
const snapshot = previous.extend({
  session: previous.shape.session.extend({
    managedTargets: z
      .array(
        z.object({
          repository: z.string(),
          branch: z.string().nullish(),
          number: z.number().int().positive().nullish(),
        }),
      )
      .optional(),
  }),
})
export const schema = z.array(snapshot)

export const migration = defineMigration(2, previousSchema, schema, (state) =>
  state.map((detail) => ({
    ...detail,
    policy: {
      ...detail.policy,
      environment: migratePushPolicy(detail.policy.environment),
      session: migratePushPolicy(detail.policy.session),
    },
  })),
)
