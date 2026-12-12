import { legacyPolicy } from '@xi/shared/network-policy'
import { createJsonMigrator, defineMigration } from 'json-migration'
import { z } from 'zod'

const fieldsV0 = z.object({
  name: z.string(),
  image: z.string(),
  repositories: z.string(),
})
const draftV0 = fieldsV0.extend({
  httpsHosts: z.string().optional(),
  repositoryPolicy: z.string().optional(),
})
const v0 = z.object({ drafts: z.record(z.string(), draftV0) })
const draftV1 = fieldsV0.extend({ environmentPolicy: z.string().optional() })
const v1 = z.object({ drafts: z.record(z.string(), draftV1) })

export const environmentDraftMigrator = createJsonMigrator(v1, [
  defineMigration(v0, ({ drafts }) => ({
    drafts: Object.fromEntries(
      Object.entries(drafts).map(([key, { httpsHosts, repositoryPolicy, ...draft }]) => [
        key,
        {
          ...draft,
          environmentPolicy:
            httpsHosts === undefined
              ? repositoryPolicy
              : legacyPolicy(repositoryPolicy ?? '', httpsHosts.split(/\s+/).filter(Boolean)),
        },
      ]),
    ),
  })),
])
