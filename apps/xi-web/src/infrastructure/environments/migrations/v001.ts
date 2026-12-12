import {
  atProperty,
  defineMigration,
  eachProperty,
  removeProperty,
  renameProperty,
  transform,
} from 'json-migration'
import { z } from 'zod'
import { draftV0, schema as previousSchema } from './v000'

const renamedDraft = draftV0.omit({ repositoryPolicy: true }).extend({
  environmentPolicy: z.string().optional(),
})
const draft = renamedDraft.omit({ httpsHosts: true })
export const schema = z.object({ drafts: z.record(z.string(), draft) })

function migrateHosts(value: z.infer<typeof renamedDraft>) {
  if (value.httpsHosts === undefined) return value
  const policy = value.environmentPolicy ?? ''
  const hosts = value.httpsHosts.split(/\s+/).filter(Boolean)
  return {
    ...value,
    environmentPolicy:
      policy +
      (policy ? '\n' : '') +
      '[network.allowed_https_hosts]\ninherit = false\nadd = ' +
      JSON.stringify(hosts) +
      '\n',
  }
}

export const migration = defineMigration(1, previousSchema, schema, [
  atProperty(
    'drafts',
    eachProperty(
      renameProperty('repositoryPolicy', 'environmentPolicy'),
      transform(renamedDraft, migrateHosts),
      removeProperty('httpsHosts'),
    ),
  ),
])
