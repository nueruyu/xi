import { legacyPolicy } from '@xi/shared/network-policy'
import { createJsonMigrator, defineMigration } from 'json-migration'
import { z } from 'zod'

const fieldsV0 = z.object({
  id: z.string(),
  name: z.string(),
  image: z.string(),
  repositories: z.array(z.string()),
})
const environmentV0 = fieldsV0.extend({
  environmentPolicy: z.string().optional(),
  httpsHosts: z.array(z.string()).optional(),
  repositoryPolicy: z.string().optional(),
})
const environmentV1 = fieldsV0.extend({
  environmentPolicy: z.string(),
  httpsHosts: z.array(z.string()),
})

export type StoredEnvironment = z.infer<typeof environmentV1>

function upgradeEnvironment(value: z.infer<typeof environmentV0>): StoredEnvironment {
  const { environmentPolicy, httpsHosts, repositoryPolicy, ...fields } = value
  const policy = environmentPolicy ?? legacyPolicy(repositoryPolicy ?? '', httpsHosts ?? [])
  return { ...fields, environmentPolicy: policy, httpsHosts: httpsHosts ?? [] }
}

export const environmentMigrator = createJsonMigrator(z.array(environmentV1), [
  defineMigration(z.array(environmentV0), (environments) => environments.map(upgradeEnvironment)),
])
